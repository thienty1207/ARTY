"""Celery tasks. Each task calls an application service; it holds no business logic."""

import uuid
from socket import gethostname

import structlog
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import make_sync_engine
from app.modules.foundation.smoke import complete_smoke_run
from app.workers.celery_app import SMOKE_TASK_NAME, celery_app

_log = structlog.get_logger("arty.worker")


@celery_app.task(name=SMOKE_TASK_NAME)  # pyright: ignore[reportUntypedFunctionDecorator]
def smoke(smoke_run_id: str) -> None:
    """Mark a smoke run finished. Receives only the run ID; safe to deliver twice."""
    run_id = uuid.UUID(smoke_run_id)
    engine = make_sync_engine(get_settings())
    try:
        with engine.begin() as connection, Session(bind=connection) as session:
            changed = complete_smoke_run(session, run_id, worker_name=gethostname())
        _log.info("worker.smoke.done", smoke_run_id=smoke_run_id, first_delivery=changed)
    finally:
        engine.dispose()
