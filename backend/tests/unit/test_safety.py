"""Rules of the destructive-operation guard. Checks that fail before connecting need no network."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from app.core import safety
from app.core.config import Settings
from app.core.safety import (
    UnsafeTargetError,
    require_disposable_postgres,
    require_disposable_redis,
)

TOKEN = "t" * 48
BACKEND_DIR = Path(__file__).resolve().parents[2]


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "test",
        "sandbox_token": TOKEN,
        "database_url": f"postgresql://arty_test:{TOKEN}@test-db:5432/arty_test",
        "redis_url": f"redis://:{TOKEN}@test-redis:6379/0",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize("environment", ["local", "ci", "staging", "production"])
def test_refuses_every_environment_except_test(environment: str) -> None:
    with pytest.raises(UnsafeTargetError, match="ARTY_ENVIRONMENT"):
        require_disposable_postgres(_settings(environment=environment))
    with pytest.raises(UnsafeTargetError, match="ARTY_ENVIRONMENT"):
        require_disposable_redis(_settings(environment=environment))


@pytest.mark.parametrize("token", [None, "", "short", "x" * 31])
def test_refuses_missing_or_weak_token(token: str | None) -> None:
    with pytest.raises(UnsafeTargetError, match="SANDBOX_TOKEN"):
        require_disposable_postgres(_settings(sandbox_token=token))


@pytest.mark.parametrize("host_port", ["localhost:15432", "127.0.0.1:15432"])
def test_refuses_the_development_default_address_even_with_a_test_name(host_port: str) -> None:
    url = f"postgresql://arty_test:{TOKEN}@{host_port}/arty_test"
    with pytest.raises(UnsafeTargetError, match="development default"):
        require_disposable_postgres(_settings(database_url=url))


@pytest.mark.parametrize("name", ["arty", "arty_prod", "postgres", "test_arty"])
def test_refuses_database_names_outside_the_sandbox_prefix(name: str) -> None:
    url = f"postgresql://arty_test:{TOKEN}@test-db:5432/{name}"
    with pytest.raises(UnsafeTargetError, match="database name"):
        require_disposable_postgres(_settings(database_url=url))


def test_refusal_message_never_contains_url_password_or_token() -> None:
    url = f"postgresql://arty:hunter2-fake@127.0.0.1:1/arty_test_x?sslmode=disable#{TOKEN}"
    with pytest.raises(UnsafeTargetError) as info:
        require_disposable_postgres(_settings(database_url=url))  # nothing listens on port 1
    message = str(info.value)
    assert "hunter2-fake" not in message and TOKEN not in message and "127.0.0.1" not in message


def test_redis_refuses_a_password_that_is_not_the_token() -> None:
    with pytest.raises(UnsafeTargetError, match="password"):
        require_disposable_redis(_settings(redis_url="redis://:another-password@test-redis:6379/0"))
    with pytest.raises(UnsafeTargetError, match="password"):
        require_disposable_redis(_settings(redis_url="redis://test-redis:6379/0"))


def test_redis_refuses_the_development_default_address() -> None:
    with pytest.raises(UnsafeTargetError, match="development default"):
        require_disposable_redis(_settings(redis_url=f"redis://:{TOKEN}@localhost:16379/0"))


class _FakeRedis:
    def __init__(self, config: dict[str, str]) -> None:
        self._config = config

    @classmethod
    def with_config(cls, config: dict[str, str]) -> type[_FakeRedis]:
        return type("Bound", (cls,), {"from_url": classmethod(lambda _c, *_a, **_k: cls(config))})

    def ping(self) -> bool:
        return True

    def config_get(self, name: str) -> dict[str, str]:
        return {name: self._config[name]}

    def close(self) -> None:
        return None


def test_redis_refuses_an_instance_with_persistence_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(safety, "Redis", _FakeRedis.with_config({"appendonly": "yes", "save": ""}))
    with pytest.raises(UnsafeTargetError, match="persistence"):
        require_disposable_redis(_settings())
    monkeypatch.setattr(
        safety, "Redis", _FakeRedis.with_config({"appendonly": "no", "save": "3600 1"})
    )
    with pytest.raises(UnsafeTargetError, match="persistence"):
        require_disposable_redis(_settings())


def test_redis_accepts_a_matching_non_persistent_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(safety, "Redis", _FakeRedis.with_config({"appendonly": "no", "save": ""}))
    require_disposable_redis(_settings())


def test_pytest_stops_before_any_test_when_integration_tests_have_no_sandbox() -> None:
    """A bare ``pytest`` on a developer machine must not reach any database."""
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("ARTY_")},
        "ARTY_ENVIRONMENT": "local",
        "ARTY_DATABASE_URL": "postgresql://arty:arty_dev_only@127.0.0.1:1/arty",
        "ARTY_REDIS_URL": "redis://127.0.0.1:1/0",
    }
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/integration/test_migrations.py",
            "-p",
            "no:cacheprovider",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    output = completed.stdout + completed.stderr
    assert completed.returncode == 2, output
    assert "Refusing to run integration tests" in output
    assert "ARTY_ENVIRONMENT" in output
    assert "passed" not in output and "failed" not in output
