"""Run the backend quality gates in a disposable stack (PostgreSQL, Redis, Celery queue).

    python scripts/test_backend.py                       # all gates: Ruff, Pyright, pytest
    python scripts/test_backend.py -- tests/unit -k log   # only pytest, with these arguments

Every run gets a random sandbox token and a unique Compose project name, and removes only that
project afterwards (``down -v``). It never touches compose.yaml, the ``arty`` project or its
volumes.
Standard library only.
"""

import argparse
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = ROOT / "compose.test.yaml"
PROJECT_PREFIX = "arty-test-"


def compose(project: str, *args: str, token: str, check: bool = False) -> int:
    if not project.startswith(PROJECT_PREFIX):
        raise SystemExit(f"refusing to manage project {project!r}")
    env = {**os.environ, "ARTY_SANDBOX_TOKEN": token}
    command = ["docker", "compose", "-f", str(COMPOSE_FILE), "-p", project, *args]
    return subprocess.run(command, env=env, cwd=ROOT, check=check).returncode


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "pytest_args", nargs="*", help="after `--`: run only pytest with these arguments"
    )
    parser.add_argument(
        "--skip-worker-image", action="store_true", help="skip the worker-image import check"
    )
    options = parser.parse_args()

    token = secrets.token_hex(24)
    project = f"{PROJECT_PREFIX}{uuid.uuid4().hex[:8]}"
    print(f"[test_backend] disposable project: {project}", flush=True)
    status = 1
    try:
        run = ["run", "--rm", "--build", "-T", "check"]
        if options.pytest_args:
            run += ["pytest", "-ra", *options.pytest_args]
        status = compose(project, *run, token=token)
        if status == 0 and not options.pytest_args and not options.skip_worker_image:
            status = compose(
                project,
                "--profile",
                "worker-image",
                "run",
                "--rm",
                "--build",
                "-T",
                "worker-libs",
                token=token,
            )
    finally:
        compose(project, "--profile", "worker-image", "down", "-v", "--remove-orphans", token=token)
        print(f"[test_backend] removed project {project}; exit status {status}", flush=True)
    return status


if __name__ == "__main__":
    sys.exit(main())
