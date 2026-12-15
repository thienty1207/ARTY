"""API-side enqueue by name -> real Redis broker -> embedded worker -> PostgreSQL."""

import time
import uuid

import pytest
from app.core.config import get_settings
from app.core.db import make_sync_engine
from app.modules.foundation.smoke import create_smoke_run, get_smoke_run
from app.workers.celery_app import SMOKE_TASK_NAME, celery_app
from celery.contrib.testing.worker import start_worker
from sqlalchemy.orm import Session

pytestmark = pytest.mark.integration


def test_worker_executes_smoke_task_by_id_and_result_is_observable_in_postgres() -> None:
    engine = make_sync_engine(get_settings())
    try:
        with Session(engine) as session, session.begin():
            run_id = create_smoke_run(session)

        with start_worker(celery_app, perform_ping_check=False, pool="solo", loglevel="WARNING"):
            celery_app.send_task(SMOKE_TASK_NAME, args=[str(run_id)])
            deadline = time.monotonic() + 20
            finished = None
            while time.monotonic() < deadline and finished is None:
                with Session(engine) as session:
                    row = get_smoke_run(session, uuid.UUID(str(run_id)))
                    finished = row.finished_at if row else None
                time.sleep(0.2)

        assert finished is not None, "worker did not finish the smoke run within 20 s"
        with Session(engine) as session:
            row = get_smoke_run(session, uuid.UUID(str(run_id)))
            assert row is not None and row.worker_name
    finally:
        engine.dispose()


def test_duplicate_delivery_is_idempotent() -> None:
    engine = make_sync_engine(get_settings())
    try:
        from app.modules.foundation.smoke import complete_smoke_run

        with Session(engine) as session, session.begin():
            run_id = create_smoke_run(session)
        with Session(engine) as session, session.begin():
            assert complete_smoke_run(session, run_id, "worker-a") is True
        with Session(engine) as session, session.begin():
            assert complete_smoke_run(session, run_id, "worker-b") is False
        with Session(engine) as session:
            row = get_smoke_run(session, run_id)
            assert row is not None and row.worker_name == "worker-a"
    finally:
        engine.dispose()
