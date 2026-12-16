"""A real Celery worker process on the disposable broker: failures, retries and results are safe.

The worker runs ``tests.support.celery_probe`` (the product app plus synthetic tasks). Task
arguments, return values and exception messages below are fake secrets; none may reach the worker's
stdout or stderr, while task ID, task name and exception type must stay for debugging.
"""

import os
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from app.core.config import get_settings
from redis import Redis

from tests.support.celery_probe import app as probe_app
from tests.support.logcheck import assert_clean, json_lines
from tests.support.probe_tasks import FAKE_RETURN_VALUE

pytestmark = pytest.mark.integration
BACKEND_DIR = Path(__file__).resolve().parents[2]

FAKE_ARGS = ("FAKE_ARG_091", "fake.worker.arg@example.com")
FAKE_KWARGS = {"email": "fake.worker.kwarg@example.com", "token": "FAKE_KWARG_TOKEN_092"}
FAKE_FAILURE = (
    "FAKE_CELERY_MESSAGE_093",
    "FAKE_CAUSE_MESSAGE_093",
    "FAKE_CELERY_NOTE_094",
    "fake.worker@example.com",
)
FAKE_RETRY = "FAKE_RETRY_MESSAGE_095"
ALL_FAKES = (
    *FAKE_ARGS,
    FAKE_KWARGS["email"],
    FAKE_KWARGS["token"],
    *FAKE_FAILURE,
    FAKE_RETRY,
    FAKE_RETURN_VALUE,
)


@dataclass
class WorkerRun:
    stdout: str
    stderr: str
    ids: dict[str, str]
    retry_attempts: int
    queue_length: int
    unacknowledged: int


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


@pytest.fixture(scope="module")
def worker_run(tmp_path_factory: pytest.TempPathFactory) -> Iterator[WorkerRun]:
    settings = get_settings()
    redis: Redis = Redis.from_url(settings.redis_url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
    folder = tmp_path_factory.mktemp("celery-worker")
    stdout_file, stderr_file = folder / "worker.out", folder / "worker.err"
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONPATH": str(BACKEND_DIR)}
    command = [
        sys.executable,
        "-m",
        "celery",
        "-A",
        "tests.support.celery_probe:app",
        "worker",
        "--pool=solo",
        "--concurrency=1",
        "--loglevel=INFO",
        "--without-gossip",
        "--without-mingle",
        "--without-heartbeat",
    ]
    retry_key = uuid.uuid4().hex
    ids: dict[str, str] = {}
    with stdout_file.open("wb") as out, stderr_file.open("wb") as err:
        process = subprocess.Popen(command, cwd=BACKEND_DIR, env=env, stdout=out, stderr=err)  # noqa: S603
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and "ready" not in _read(stdout_file) + _read(
                stderr_file
            ):
                if process.poll() is not None:
                    raise RuntimeError("worker exited early: " + _read(stderr_file)[-500:])
                time.sleep(0.3)
            ids["fail"] = probe_app.send_task(
                "qa.synthetic_fail", args=list(FAKE_ARGS), kwargs=FAKE_KWARGS
            ).id
            ids["ok"] = probe_app.send_task(
                "qa.synthetic_ok", args=list(FAKE_ARGS), kwargs=FAKE_KWARGS
            ).id
            ids["retry"] = probe_app.send_task("qa.synthetic_retry", args=[retry_key]).id
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                text = _read(stdout_file) + _read(stderr_file)
                if text.count("raised unexpected") >= 2 and "succeeded in" in text:
                    break
                time.sleep(0.3)
            time.sleep(1.5)  # allow the acknowledgement of the last message
            run = WorkerRun(
                stdout=_read(stdout_file),
                stderr=_read(stderr_file),
                ids=ids,
                retry_attempts=int(redis.get(f"qa:attempts:{retry_key}") or 0),  # pyright: ignore[reportUnknownMemberType,reportArgumentType]
                queue_length=int(redis.llen(settings.celery_queue)),  # pyright: ignore[reportUnknownMemberType,reportArgumentType]
                unacknowledged=int(redis.hlen("unacked")),  # pyright: ignore[reportUnknownMemberType,reportArgumentType]
            )
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
            redis.delete(f"qa:attempts:{retry_key}")
            redis.close()
    # Shutdown lines count too.
    run.stdout, run.stderr = _read(stdout_file), _read(stderr_file)
    yield run


def test_worker_output_has_no_exception_text_arguments_results_or_paths(
    worker_run: WorkerRun,
) -> None:
    token = get_settings().sandbox_token
    assert token is not None
    fakes = (*ALL_FAKES, token.get_secret_value())
    assert_clean(worker_run.stdout + worker_run.stderr, fakes, where="celery worker output")


def test_failed_task_keeps_task_id_name_error_type_and_location(worker_run: WorkerRun) -> None:
    entries = [
        line
        for line in json_lines(worker_run.stdout + worker_run.stderr)
        if line.get("task_id") == worker_run.ids["fail"] and "raised unexpected" in line["event"]
    ]
    assert len(entries) == 1, worker_run.stdout[-2000:]
    entry = entries[0]
    assert entry["task_name"] == "qa.synthetic_fail"
    assert entry["error_type"] == "builtins.ValueError"
    assert entry["level"] == "error"
    assert entry["event"].endswith("raised unexpected: builtins.ValueError")
    chain = entry["exception"]
    assert [item["type"] for item in chain] == ["builtins.ValueError", "builtins.KeyError"]
    assert any(frame["function"] == "synthetic_fail" for frame in chain[0]["frames"])


def test_successful_task_logs_id_name_and_runtime_but_not_the_result(worker_run: WorkerRun) -> None:
    entries = [
        line
        for line in json_lines(worker_run.stdout + worker_run.stderr)
        if line.get("task_id") == worker_run.ids["ok"] and "succeeded in" in line["event"]
    ]
    assert len(entries) == 1
    assert entries[0]["task_name"] == "qa.synthetic_ok"
    assert FAKE_RETURN_VALUE not in entries[0]["event"]


def test_retry_still_happens_and_every_message_is_acknowledged(worker_run: WorkerRun) -> None:
    assert worker_run.retry_attempts == 2, "the task must run once and be retried once"
    assert worker_run.queue_length == 0
    assert worker_run.unacknowledged == 0, "a message was left unacknowledged"
    retry_lines = [
        line
        for line in json_lines(worker_run.stdout + worker_run.stderr)
        if line.get("task_id") == worker_run.ids["retry"]
    ]
    assert any("retry" in line["event"] for line in retry_lines)
    assert any("raised unexpected" in line["event"] for line in retry_lines)
