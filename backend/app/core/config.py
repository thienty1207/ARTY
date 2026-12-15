"""Runtime configuration read from ``ARTY_*`` environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    """Process settings. Defaults are safe local-development values, never secrets."""

    model_config = SettingsConfigDict(env_prefix="ARTY_", extra="ignore")

    environment: Literal["local", "ci", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Plain ``postgresql://`` URL; the driver is chosen per use (see properties below).
    database_url: str = "postgresql://arty:arty_dev_only@localhost:15432/arty"
    redis_url: str = "redis://localhost:16379/0"
    dependency_timeout_seconds: float = 2.0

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
