import pytest
from app.core.config import Settings


def test_driver_urls_are_derived_from_one_plain_url() -> None:
    settings = Settings(database_url="postgresql://u:p@db:5432/arty")
    assert settings.async_database_url == "postgresql+asyncpg://u:p@db:5432/arty"
    assert settings.sync_database_url == "postgresql+psycopg://u:p@db:5432/arty"


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTY_REDIS_URL", "redis://cache:6379/1")
    monkeypatch.setenv("ARTY_ENVIRONMENT", "ci")
    settings = Settings()
    assert settings.redis_url == "redis://cache:6379/1"
    assert settings.environment == "ci"


def test_invalid_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTY_ENVIRONMENT", "prod-ish")
    with pytest.raises(ValueError, match="environment"):
        Settings()
