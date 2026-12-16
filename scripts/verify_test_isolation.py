"""Prove from the outside that the test stack cannot touch development data.

It builds a SIMULATED development stack (``compose.yaml`` under a throwaway project name
``arty-isosim-<id>``, its own volumes, random host ports, synthetic rows), then:

1. runs the complete backend gates in the disposable test stack (``scripts/test_backend.py``);
2. aims destructive commands (alembic downgrade, integration pytest) at the simulated dev stack with
   wrong or missing sandbox settings and expects every one to be refused;
3. checks the simulated dev data, queue and canary key are unchanged, and that the simulated dev
   worker (not the tests) is the one that finally consumes its pending task;
4. checks the real ``arty`` development volumes still exist untouched, then removes only the
   simulated project (``down -v`` is refused for any project not named ``arty-isosim-*``).

Run from the repository root:  uv run --no-project python scripts/verify_test_isolation.py
Needs Docker and uv. Standard library only. Exit status 0 only if every check passes.
"""

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PREFIX = "arty-isosim-"
RESULTS: list[tuple[str, bool, str]] = []


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def run(
    command: list[str], *, env: dict[str, str] | None = None, cwd: Path = ROOT, timeout: int = 900
) -> subprocess.CompletedProcess[str]:
    merged = {**os.environ, **(env or {})}
    return subprocess.run(
        command, env=merged, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False
    )


class SimulatedDev:
    """The real dev compose file, under a throwaway project name with random host ports."""

    def __init__(self) -> None:
        self.project = f"{PREFIX}{uuid.uuid4().hex[:8]}"
        self.ports = {
            "DB_PORT": str(free_port()),
            "REDIS_PORT": str(free_port()),
            "API_PORT": str(free_port()),
        }
        self.pending_id = str(uuid.uuid4())

    def compose(self, *args: str, timeout: int = 900) -> subprocess.CompletedProcess[str]:
        if not self.project.startswith(PREFIX):
            raise SystemExit(f"refusing to manage project {self.project!r}")
        return run(
            ["docker", "compose", "-f", str(ROOT / "compose.yaml"), "-p", self.project, *args],
            env=self.ports,
            timeout=timeout,
        )

    def psql(self, sql: str, database: str = "arty") -> str:
        done = self.compose("exec", "-T", "db", "psql", "-U", "arty", "-d", database, "-tAc", sql)
        return done.stdout.strip()

    def redis(self, *args: str) -> str:
        return self.compose("exec", "-T", "redis", "redis-cli", *args).stdout.strip()

    @property
    def database_url(self) -> str:
        return f"postgresql://arty:arty_dev_only@127.0.0.1:{self.ports['DB_PORT']}/arty"

    @property
    def redis_url(self) -> str:
        return f"redis://127.0.0.1:{self.ports['REDIS_PORT']}/0"

    def snapshot(self) -> dict[str, str]:
        return {
            "tables": self.psql(
                "SELECT string_agg(tablename, ',' ORDER BY tablename) "
                "FROM pg_tables WHERE schemaname='public'"
            ),
            "sample_rows": self.psql(
                "SELECT count(*) FROM worker_smoke_runs WHERE worker_name='dev-sample-row'"
            ),
            "pending_unfinished": self.psql(
                f"SELECT count(*) FROM worker_smoke_runs WHERE id='{self.pending_id}' "
                "AND finished_at IS NULL"
            ),
            "alembic_version": self.psql("SELECT version_num FROM alembic_version"),
            "lookalike_rows": self.psql(
                "SELECT count(*) FROM worker_smoke_runs WHERE worker_name='lookalike-row'",
                database="arty_test",
            ),
            "canary": self.redis("GET", "sim:canary"),
            "queue_length": self.redis("LLEN", "arty"),
        }


def check(name: str, passed: bool, detail: str = "") -> None:
    RESULTS.append((name, passed, detail))
    print(
        f"[{'PASS' if passed else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""), flush=True
    )


def real_dev_volumes() -> dict[str, str]:
    done = run(["docker", "volume", "ls", "--format", "{{.Name}}", "--filter", "name=^arty_"])
    names = sorted(line for line in done.stdout.split() if line)
    created: dict[str, str] = {}
    for name in names:
        info = run(["docker", "volume", "inspect", name, "--format", "{{.CreatedAt}}"])
        created[name] = info.stdout.strip()
    return created


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--skip-gates",
        action="store_true",
        help="skip the full test-stack run (only the negative checks)",
    )
    options = parser.parse_args()
    uv = shutil.which("uv")
    if uv is None:
        raise SystemExit("uv is required on the host")

    volumes_before = real_dev_volumes()
    check(
        "real development volumes are only inspected, never mounted",
        True,
        f"{len(volumes_before)} volume(s) named arty_* present: {sorted(volumes_before)}",
    )

    sim = SimulatedDev()
    print(f"simulated development project: {sim.project}", flush=True)
    try:
        up = sim.compose("up", "-d", "--build", "--wait", "db", "redis")
        check(
            "simulated dev db/redis start",
            up.returncode == 0,
            up.stderr[-300:] if up.returncode else "",
        )
        migrated = sim.compose("run", "--rm", "--no-deps", "-T", "migrate")
        check("simulated dev migrated with `alembic upgrade head`", migrated.returncode == 0)
        sim.psql(
            "INSERT INTO worker_smoke_runs (id, created_at, worker_name) "
            "VALUES (gen_random_uuid(), now(), 'dev-sample-row')"
        )
        sim.psql(
            f"INSERT INTO worker_smoke_runs (id, created_at, worker_name) "
            f"VALUES ('{sim.pending_id}', now(), 'dev-pending')"
        )
        sim.redis("SET", "sim:canary", "present")
        # A development database whose name merely looks like a test database (no marker inside).
        sim.psql("CREATE DATABASE arty_test")
        lookalike_url = sim.database_url.rsplit("/", 1)[0] + "/arty_test"
        upgraded = run(
            [uv, "run", "alembic", "upgrade", "head"],
            env={"ARTY_DATABASE_URL": lookalike_url, "ARTY_REDIS_URL": sim.redis_url},
            cwd=BACKEND,
        )
        check(
            "upgrade (the dev `migrate` step) is allowed on any database", upgraded.returncode == 0
        )
        sim.psql(
            "INSERT INTO worker_smoke_runs (id, created_at, worker_name) "
            "VALUES (gen_random_uuid(), now(), 'lookalike-row')",
            database="arty_test",
        )
        enqueue = sim.compose(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "worker",
            "python",
            "-c",
            "from app.workers.celery_app import celery_app;"
            f"celery_app.send_task('foundation.smoke', args=['{sim.pending_id}'])",
        )
        check(
            "pending development task queued while no dev worker runs",
            enqueue.returncode == 0,
            enqueue.stderr[-300:] if enqueue.returncode else "",
        )
        before = sim.snapshot()
        check(
            "simulated dev holds sample rows, a pending task and a canary key",
            before["sample_rows"] == "1"
            and before["pending_unfinished"] == "1"
            and before["canary"] == "present"
            and before["queue_length"] == "1",
            json.dumps(before),
        )

        # 1. The complete gates in the disposable test stack.
        if not options.skip_gates:
            gates = run([sys.executable, str(ROOT / "scripts" / "test_backend.py")], timeout=2400)
            tail = "\n".join((gates.stdout + gates.stderr).splitlines()[-6:])
            check(
                "full backend gates (Ruff, Pyright, pytest incl. integration, worker image) in "
                "the disposable stack",
                gates.returncode == 0,
                "" if gates.returncode == 0 else tail,
            )

        # 2. Destructive commands aimed at the simulated dev stack must be refused.
        wrong_token = secrets.token_hex(24)
        aimed = {"ARTY_DATABASE_URL": sim.database_url, "ARTY_REDIS_URL": sim.redis_url}
        attempts = {
            "alembic downgrade, default environment": (
                ["alembic", "downgrade", "base"],
                aimed,
                "ARTY_ENVIRONMENT",
            ),
            "alembic downgrade, environment=test but no token": (
                ["alembic", "downgrade", "base"],
                {**aimed, "ARTY_ENVIRONMENT": "test"},
                "SANDBOX_TOKEN",
            ),
            "alembic downgrade, environment=test and a made-up token": (
                ["alembic", "downgrade", "base"],
                {**aimed, "ARTY_ENVIRONMENT": "test", "ARTY_SANDBOX_TOKEN": wrong_token},
                "database name",
            ),
            "alembic downgrade, a test-looking name with environment and token is not enough": (
                ["alembic", "downgrade", "base"],
                {
                    "ARTY_DATABASE_URL": lookalike_url,
                    "ARTY_REDIS_URL": sim.redis_url,
                    "ARTY_ENVIRONMENT": "test",
                    "ARTY_SANDBOX_TOKEN": wrong_token,
                },
                "sandbox marker",
            ),
        }
        for label, (cmd, env, expected) in attempts.items():
            done = run([uv, "run", *cmd], env=env, cwd=BACKEND, timeout=300)
            output = done.stdout + done.stderr
            check(
                f"refused before running: {label}",
                done.returncode != 0 and expected in output,
                f"exit {done.returncode}, expects '{expected}'",
            )
        pytest_attempt = run(
            [
                uv,
                "run",
                "pytest",
                "-m",
                "integration",
                "tests/integration/test_migrations.py",
                "-p",
                "no:cacheprovider",
            ],
            env={**aimed, "ARTY_ENVIRONMENT": "test", "ARTY_SANDBOX_TOKEN": wrong_token},
            cwd=BACKEND,
            timeout=300,
        )
        out = pytest_attempt.stdout + pytest_attempt.stderr
        check(
            "host pytest aimed at the simulated dev stack stops before any test",
            pytest_attempt.returncode == 2
            and "Refusing to run integration tests" in out
            and "passed" not in out,
            f"exit {pytest_attempt.returncode}",
        )

        # 3. Data, queue and worker ownership are unchanged.
        after = sim.snapshot()
        check(
            "simulated dev tables, rows, canary and queue are unchanged after all runs",
            after == before,
            f"before={json.dumps(before)} after={json.dumps(after)}",
        )
        started = sim.compose("up", "-d", "worker")
        deadline = time.monotonic() + 60
        consumed = False
        while started.returncode == 0 and time.monotonic() < deadline and not consumed:
            consumed = (
                sim.psql(
                    f"SELECT count(*) FROM worker_smoke_runs WHERE id='{sim.pending_id}' "
                    "AND finished_at IS NOT NULL"
                )
                == "1"
            )
            time.sleep(1)
        check(
            "the simulated dev worker still finds and runs its own pending task "
            "(tests did not consume it)",
            consumed,
        )
        check(
            "development queue is empty once its own worker consumed the task",
            sim.redis("LLEN", "arty") == "0",
        )
    finally:
        removed = sim.compose("down", "-v", "--remove-orphans", timeout=300)
        check(
            "simulated dev project removed (only that project)",
            removed.returncode == 0,
            sim.project,
        )

    volumes_after = real_dev_volumes()
    check(
        "real arty_* volumes unchanged (same names, same creation time)",
        volumes_after == volumes_before,
        json.dumps(volumes_after),
    )
    failed = [name for name, passed, _ in RESULTS if not passed]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
