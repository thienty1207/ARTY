"""Runtime configuration read from ``ARTY_*`` environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    """Process settings. Defaults are safe local-development values, never secrets."""

    model_config = SettingsConfigDict(env_prefix="ARTY_", extra="ignore")

    # "test" is the only environment where destructive database operations may ever be allowed,
    # and only together with a matching sandbox marker (see app.core.safety).
    environment: Literal["local", "ci", "test", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Plain ``postgresql://`` URL; the driver is chosen per use (see properties below).
    database_url: str = "postgresql://arty:arty_dev_only@localhost:15432/arty"
    redis_url: str = "redis://localhost:16379/0"
    dependency_timeout_seconds: float = 2.0
    # Celery queue this deployment publishes to and consumes from. Each environment uses its own
    # queue so a worker never picks up another environment's tasks.
    celery_queue: str = "arty"
    # Random per-run secret shared by the disposable test stack (compose.test.yaml). Never set in
    # development, staging or production.
    sandbox_token: SecretStr | None = None

    @property
    def async_database_url(self) -> str:
        """URL for SQLAlchemy asyncio engines (asyncpg driver)."""
        url = make_url(self.database_url).set(drivername="postgresql+asyncpg")
        return url.render_as_string(hide_password=False)

    @property
    def sync_database_url(self) -> str:
        """URL for Alembic and the Celery worker (psycopg driver)."""
        url = make_url(self.database_url).set(drivername="postgresql+psycopg")
        return url.render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
