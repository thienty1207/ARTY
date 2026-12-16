"""Helpers for integration tests that create throwaway databases inside the test sandbox."""

import contextlib
import re
import uuid
from collections.abc import Iterator

from app.core.config import Settings
from app.core.safety import SANDBOX_GUC
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url


def _maintenance_engine(settings: Settings) -> Engine:
    url = make_url(settings.sync_database_url).set(database="postgres")
    return create_engine(url, isolation_level="AUTOCOMMIT")


def database_url_for(settings: Settings, name: str) -> str:
    """Plain ``postgresql://`` URL for database ``name`` on the sandbox server."""
    url = make_url(settings.database_url).set(database=name)
    return url.render_as_string(hide_password=False)


@contextlib.contextmanager
def scratch_database(settings: Settings, *, prefix: str, marked: bool) -> Iterator[str]:
    """Create ``<prefix>_<random>`` on the sandbox server, yield its name, drop it afterwards.

    ``marked`` writes the sandbox marker into the new database, as ``compose.test.yaml`` does for
    the main one. Unmarked databases are how the tests imitate a database that must be protected.
    """
    name = f"{prefix}_{uuid.uuid4().hex[:10]}"
    token = settings.sandbox_token.get_secret_value() if settings.sandbox_token else ""
    engine = _maintenance_engine(settings)
    try:
        with engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
            if marked:
                # DDL cannot take bind parameters; the token is validated as plain hex first.
                assert re.fullmatch(r"[0-9a-f]{32,}", token), "sandbox token must be hex"
                statement = f"ALTER DATABASE \"{name}\" SET {SANDBOX_GUC} = '{token}'"
                connection.execute(text(statement))
        try:
            yield name
        finally:
            with engine.connect() as connection:
                connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    finally:
        engine.dispose()
