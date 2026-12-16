"""Smoke-test the development Compose stack in a throwaway project (never the real `arty` one).

It starts compose.yaml under the project name ``arty-smoke-<id>`` with its own volumes and
random host
ports, then checks the API, the worker, the log privacy of the real containers, Redis loss and
recovery, and the OpenAPI contract. It removes only that project (``down -v``) at the end.

Run from the repository root:  uv run --no-project python scripts/smoke_backend_stack.py
Needs Docker. Standard library only. Exit status 0 only if every check passes.
"""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "arty-smoke-"
FAKES = (
    "FAKE_ONLY_TOKEN_54",
    "FAKE_SMOKE_PATH_55",
    "fake.smoke@example.com",
    "FAKE_SMOKE_BEARER_56",
)
RESULTS: list[tuple[str, bool]] = []


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def check(name: str, passed: bool, detail: str = "") -> None:
    RESULTS.append((name, passed))
    print(
        f"[{'PASS' if passed else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""), flush=True
    )


def http(url: str, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(url, headers=headers or {})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def main() -> int:
    project = f"{PREFIX}{uuid.uuid4().hex[:8]}"
    ports = {
        "DB_PORT": str(free_port()),
        "REDIS_PORT": str(free_port()),
        "API_PORT": str(free_port()),
    }
    base = f"http://127.0.0.1:{ports['API_PORT']}"

    def compose(*args: str, timeout: int = 900) -> subprocess.CompletedProcess[str]:
        assert project.startswith(PREFIX)
        return subprocess.run(
            ["docker", "compose", "-f", str(ROOT / "compose.yaml"), "-p", project, *args],
            env={**os.environ, **ports},
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    print(f"smoke project: {project}", flush=True)
    try:
        up = compose("up", "-d", "--build", "--wait", "db", "redis", "api", "worker")
        check(
            "compose up: db, redis, migrate, api, worker",
            up.returncode == 0,
            up.stderr[-300:] if up.returncode else "",
        )

        status, headers, body = http(f"{base}/healthz?token=FAKE_ONLY_TOKEN_54")
        check("GET /healthz -> 200", status == 200 and json.loads(body) == {"status": "ok"})
        health_id = headers.get("x-request-id", "")
        status, _, body = http(f"{base}/readyz")
        check(
            "GET /readyz -> 200 with postgres and redis ok",
            status == 200 and json.loads(body)["checks"] == {"postgres": "ok", "redis": "ok"},
        )
        status, headers404, body = http(
            f"{base}/FAKE_SMOKE_PATH_55?email=fake.smoke@example.com",
            {"Authorization": "Bearer FAKE_SMOKE_BEARER_56"},
        )
        not_found_id = headers404.get("x-request-id", "")
        check(
            "unknown path -> 404 envelope with the same request ID",
            status == 404 and json.loads(body)["error"]["request_id"] == not_found_id != "",
        )

        logs = compose("logs", "--no-color", "api", "worker").stdout
        leaked = [fake for fake in FAKES if fake in logs]
        check(
            "api and worker container logs hold no fake token, path, e-mail or header",
            not leaked,
            str(leaked),
        )
        check(
            "uvicorn access lines are absent from the api log",
            "HTTP/1.1" not in logs and "GET /healthz" not in logs,
        )
        lines = [
            json.loads(line.split("|", 1)[1])
            for line in logs.splitlines()
            if "|" in line and line.split("|", 1)[1].strip().startswith("{")
        ]
        by_id = {
            line["request_id"]: line
            for line in lines
            if line.get("event") == "request.completed" and "request_id" in line
        }
        check(
            "request ID from the response header finds its log line (route template only)",
            by_id.get(health_id, {}).get("route") == "/healthz"
            and by_id.get(not_found_id, {}).get("route") == "(unmatched)"
            and by_id.get(not_found_id, {}).get("error_code") == "not_found",
        )

        worker = compose("exec", "-T", "worker", "python", "-m", "app.tools.worker_smoke")
        result = json.loads(worker.stdout.strip().splitlines()[-1]) if worker.stdout.strip() else {}
        check(
            "worker executes the smoke task through Redis and PostgreSQL",
            worker.returncode == 0 and result.get("ok") is True,
            json.dumps({k: v for k, v in result.items() if k != "smoke_run_id"}),
        )

        contract = json.loads(
            (ROOT / "tests" / "contract" / "openapi.json").read_text(encoding="utf-8")
        )
        status, _, body = http(f"{base}/openapi.json")
        check(
            "served OpenAPI equals the committed contract",
            status == 200 and json.loads(body) == contract,
        )

        compose("stop", "redis")
        status, headers503, body = http(f"{base}/readyz")
        live, _, _ = http(f"{base}/healthz")
        envelope = json.loads(body)["error"] if status == 503 else {}
        check(
            "Redis stopped: /readyz -> 503 dependency_unavailable (retryable), /healthz -> 200",
            status == 503
            and envelope.get("code") == "dependency_unavailable"
            and envelope.get("retryable") is True
            and live == 200
            and envelope.get("request_id") == headers503.get("x-request-id"),
        )
        compose("start", "redis")
        recovered = False
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and not recovered:
            try:
                recovered = http(f"{base}/readyz")[0] == 200
            except OSError:
                recovered = False
            time.sleep(1)
        check("Redis restarted: /readyz -> 200 again without restarting the API", recovered)
        logs_after = compose("logs", "--no-color", "api", "worker").stdout
        check(
            "logs still hold no fake values after the Redis outage",
            not [f for f in FAKES if f in logs_after],
        )
    finally:
        removed = compose("down", "-v", "--remove-orphans", timeout=300)
        check("smoke project removed (only that project)", removed.returncode == 0, project)
    failed = [name for name, passed in RESULTS if not passed]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
