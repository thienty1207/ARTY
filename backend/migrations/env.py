"""Alembic environment. Run as its own step (``alembic upgrade head``), never at app startup.

Upgrades run against any configured database. Anything that is not provably an upgrade
(``downgrade``, ``stamp`` backwards, ``--purge``) is refused unless the target is a verified
disposable test database (see ``app.core.safety``). The check runs before the first migration step.
"""

from collections.abc import Callable, Iterable, Sequence
from logging.config import fileConfig
from typing import Any

from alembic import context
from app.core.config import get_settings
from app.core.db import Base
from app.core.safety import require_disposable_postgres

# Import every module's models so autogenerate sees them.
from app.modules.foundation import models as _foundation_models  # noqa: F401  # pyright: ignore[reportUnusedImport]
from sqlalchemy import create_engine, pool

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().sync_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _guard_destructive_steps() -> None:
    """Wrap the step planner so a destructive plan is verified before any step runs."""
    migration_context = context.get_context()
    planner: Callable[..., Iterable[Any]] | None = migration_context._migrations_fn  # pyright: ignore[reportPrivateUsage]
    if planner is None:
        return  # commands such as ``current`` plan no steps and touch no data

    def guarded(heads: Sequence[str], ctx: Any) -> Iterable[Any]:
        steps = list(planner(heads, ctx))
        destructive = bool(getattr(migration_context, "purge", False)) or any(
            not step.is_upgrade for step in steps
        )
        if destructive:
            require_disposable_postgres(get_settings())
        return steps

    migration_context._migrations_fn = guarded  # pyright: ignore[reportPrivateUsage]


def run_migrations_online() -> None:
    engine = create_engine(get_settings().sync_database_url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        _guard_destructive_steps()
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
