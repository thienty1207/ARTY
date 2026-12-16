"""The test stack cannot touch development data, and destructive steps refuse other targets.

Everything here runs inside the disposable sandbox: throwaway databases are created next to the
main test database and dropped afterwards. ``scripts/verify_test_isolation.py`` repeats the key
claims from outside, against a simulated development stack.
"""

import time
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import Settings, get_settings
from app.core.safety import UnsafeTargetError, require_disposable_redis
from app.workers.celery_app import make_celery
from celery import Celery
from celery.contrib.testing.worker import start_worker
from redis import Redis
from sqlalchemy import create_engine, inspect, text

from tests.support.sandbox import database_url_for, scratch_database

pytestmark = pytest.mark.integration


@pytest.fixture
def sandbox_settings() -> Settings:
    return get_settings()


def _use_database(monkeypatch: pytest.MonkeyPatch, url: str, **env: str) -> None:
    """Point Alembic's env.py (which reads ``get_settings()``) at ``url``."""
    monkeypatch.setenv("ARTY_DATABASE_URL", url)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _restore_settings() -> Iterator[None]:  # pyright: ignore[reportUnusedFunction]
    yield
    get_settings.cache_clear()


def _alembic() -> Config:
    return Config("alembic.ini")


def _tables(url: str) -> set[str]:
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        return set(inspect(engine).get_table_names()) - {"alembic_version"}
    finally:
        engine.dispose()


def _insert_sample_row(url: str) -> None:
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO worker_smoke_runs (id, created_at, worker_name) "
                    "VALUES (gen_random_uuid(), now(), 'sample-row')"
                )
            )
    finally:
        engine.dispose()


def _sample_rows(url: str) -> int:
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    try:
        with engine.connect() as connection:
            return connection.execute(
                text("SELECT count(*) FROM worker_smoke_runs WHERE worker_name = 'sample-row'")
            ).scalar_one()
    finally:
        engine.dispose()


def test_a_brand_new_database_migrates_from_empty_and_back(
    sandbox_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scratch_database(sandbox_settings, prefix="arty_test_fresh", marked=True) as name:
        url = database_url_for(sandbox_settings, name)
        assert _tables(url) == set()
        _use_database(monkeypatch, url)
        command.upgrade(_alembic(), "head")
        assert _tables(url) == {"worker_smoke_runs"}
        command.downgrade(_alembic(), "base")
        assert _tables(url) == set()
        command.upgrade(_alembic(), "head")
        assert _tables(url) == {"worker_smoke_runs"}


@pytest.mark.parametrize(
    ("case", "prefix", "marked", "env", "refusal"),
    [
        ("no marker in the database", "arty_test_unmarked", False, {}, "sandbox marker"),
        ("name outside the sandbox prefix", "arty_dev_like", True, {}, "database name"),
        (
            "environment is not test",
            "arty_test_env",
            True,
            {"ARTY_ENVIRONMENT": "local"},
            "ARTY_ENVIRONMENT",
        ),
        (
            "environment is production",
            "arty_test_prod",
            True,
            {"ARTY_ENVIRONMENT": "production"},
            "ARTY_ENVIRONMENT",
        ),
        (
            "token differs from the marker",
            "arty_test_token",
            True,
            {"ARTY_SANDBOX_TOKEN": "w" * 48},
            "sandbox marker",
        ),
        ("token missing", "arty_test_notoken", True, {"ARTY_SANDBOX_TOKEN": ""}, "SANDBOX_TOKEN"),
    ],
)
def test_downgrade_is_refused_before_it_runs_when_the_target_is_not_a_verified_sandbox(
    sandbox_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
    prefix: str,
    marked: bool,
    env: dict[str, str],
    refusal: str,
) -> None:
    with scratch_database(sandbox_settings, prefix=prefix, marked=marked) as name:
        url = database_url_for(sandbox_settings, name)
        # Build the "development-like" data first. An upgrade never needs the sandbox.
        _use_database(monkeypatch, url)
        command.upgrade(_alembic(), "head")
        _insert_sample_row(url)

        _use_database(monkeypatch, url, **env)
        with pytest.raises(UnsafeTargetError, match=refusal):
            command.downgrade(_alembic(), "base")

        assert _tables(url) == {"worker_smoke_runs"}, case
        assert _sample_rows(url) == 1, case


def test_upgrade_and_read_only_commands_still_work_on_an_unmarked_database(
    sandbox_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The development ``migrate`` step is an upgrade and must keep working without a sandbox."""
    with scratch_database(sandbox_settings, prefix="arty_dev_like", marked=False) as name:
        url = database_url_for(sandbox_settings, name)
        _use_database(monkeypatch, url, ARTY_ENVIRONMENT="local", ARTY_SANDBOX_TOKEN="")
        command.upgrade(_alembic(), "head")
        command.current(_alembic())
        command.history(_alembic())
        assert _tables(url) == {"worker_smoke_runs"}
        command.upgrade(_alembic(), "head")  # idempotent


def test_redis_guard_accepts_the_sandbox_and_refuses_a_wrong_password(
    sandbox_settings: Settings,
) -> None:
    require_disposable_redis(sandbox_settings)
    other = sandbox_settings.model_copy(
        update={"redis_url": sandbox_settings.redis_url.replace(":", ":x", 2)}
    )
    with pytest.raises(UnsafeTargetError):
        require_disposable_redis(other)


def test_test_and_development_workers_do_not_consume_each_others_queues(
    sandbox_settings: Settings,
) -> None:
    dev_queue, test_queue = "arty", sandbox_settings.celery_queue
    assert test_queue != dev_queue
    run = uuid.uuid4().hex
    consumed_key = f"qa:consumed:{run}"
    redis: Redis = Redis.from_url(sandbox_settings.redis_url, decode_responses=True)  # pyright: ignore[reportUnknownMemberType]

    def build(queue: str, label: str) -> Celery:
        app = make_celery(queue=queue)

        @app.task(name=f"qa.queue_probe_{label}")  # pyright: ignore[reportUntypedFunctionDecorator]
        def probe() -> None:  # pyright: ignore[reportUnusedFunction]
            redis.rpush(consumed_key, label)

        return app

    def wait_for(label: str) -> None:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if label in redis.lrange(consumed_key, 0, -1):  # pyright: ignore[reportUnknownMemberType,reportUnknownVariableType,reportGeneralTypeIssues]
                return
            time.sleep(0.2)
        raise AssertionError(f"{label} worker did not consume its task")

    test_app, dev_app = build(test_queue, "test"), build(dev_queue, "dev")
    try:
        with start_worker(test_app, perform_ping_check=False, pool="solo", loglevel="WARNING"):
            dev_app.send_task("qa.queue_probe_dev", queue=dev_queue)
            test_app.send_task("qa.queue_probe_test", queue=test_queue)
            wait_for("test")
            time.sleep(2)  # give a wrongly bound worker time to take the development task
        assert redis.lrange(consumed_key, 0, -1) == ["test"]  # pyright: ignore[reportUnknownMemberType]
        assert redis.llen(dev_queue) == 1  # pyright: ignore[reportUnknownMemberType]

        test_app.send_task("qa.queue_probe_test", queue=test_queue)
        with start_worker(dev_app, perform_ping_check=False, pool="solo", loglevel="WARNING"):
            wait_for("dev")
            time.sleep(2)
        assert sorted(redis.lrange(consumed_key, 0, -1)) == ["dev", "test"]  # pyright: ignore[reportUnknownMemberType]
        assert redis.llen(test_queue) == 1  # pyright: ignore[reportUnknownMemberType]
    finally:
        redis.delete(consumed_key, dev_queue, test_queue)  # pyright: ignore[reportUnknownMemberType]
        redis.close()
