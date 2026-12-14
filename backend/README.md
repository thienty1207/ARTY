# ARTY backend

The MVP uses one Python project for FastAPI and Celery, with separate processes and shared domain types. No code or infrastructure has been provisioned. [SPEC-001](../docs/specs/SPEC-001-FOUNDATION.md) sets up Linux containers via Docker Compose on Windows, pins dependencies and documents the local commands.

## Python environment

[uv](https://docs.astral.sh/uv/) manages the Python interpreter, the local virtual environment and project dependencies. Uvicorn serves the FastAPI application. S001 records the chosen Python version in `.python-version` and declares dependencies in `pyproject.toml`. Commit [`uv.lock`](https://docs.astral.sh/uv/concepts/projects/layout/) alongside those files. Keep `.venv` local.

Use [`uv sync --locked`](https://docs.astral.sh/uv/concepts/projects/sync/) in CI so a stale lockfile is reported. Install video dependencies through a worker extra and keep development tools in a separate group. The API can enqueue a task by name without importing the video processing libraries.

## Database changes

SQLAlchemy defines how Python reads and writes PostgreSQL data. [Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html) records how to move an existing database from one schema version to the next.

For example, S007 could introduce the `users` table and S009 could add an `analysis_jobs` table referencing those users. The second migration adds the new table and its constraints while preserving existing accounts. Each environment runs the pending migrations in order. Keep migration files in Git with the code that needs them.

Review every [generated migration](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) before applying it. Alembic may interpret a column rename as dropping a column and adding a new one. Confirm data preservation, deployment order and recovery before applying the change. Run migrations as a separate step outside API and worker startup.

Use Pyright strict, Ruff and pytest in CI. Start debugging with the response's `X-Request-ID` and the matching API log. From S009, use `job_id`, `stage` and `attempt` to locate a worker failure. See [ARCHITECTURE](../docs/ARCHITECTURE.md).

[ADR-021](../docs/DECISIONS.md#adr-021) assigns email verification, account recovery and revocable sessions to ARTY in FastAPI/PostgreSQL. S001 uses a fake session adapter. Real authentication starts in S007.

Flutter UI Preview uses fake backend/provider adapters and synthetic data by default. Do not point the preview at production services or credentials. Preview run and review requirements are in [UI-REVIEW](../docs/UI-REVIEW.md).
