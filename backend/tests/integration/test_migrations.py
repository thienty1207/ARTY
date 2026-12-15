"""Needs a live PostgreSQL (ARTY_DATABASE_URL). Run via compose or CI."""

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from sqlalchemy import create_engine, inspect, text

pytestmark = pytest.mark.integration


def _alembic() -> Config:
    return Config("alembic.ini")


def test_upgrade_creates_only_the_s001_table_and_downgrade_removes_it() -> None:
    command.downgrade(_alembic(), "base")
    command.upgrade(_alembic(), "head")
    engine = create_engine(get_settings().sync_database_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names()) - {"alembic_version"}
        assert tables == {"worker_smoke_runs"}
        columns = {c["name"] for c in inspector.get_columns("worker_smoke_runs")}
        assert columns == {"id", "created_at", "finished_at", "worker_name"}
        pk = inspector.get_pk_constraint("worker_smoke_runs")
        assert pk["name"] == "pk_worker_smoke_runs"
        with engine.connect() as connection:
            version = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()
        assert version == "0001"
    finally:
        engine.dispose()

    command.downgrade(_alembic(), "base")
    command.upgrade(_alembic(), "head")  # leave the database migrated for other tests
