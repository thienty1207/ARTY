"""Application service for the worker smoke run. The queue only ever carries the run ID."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.modules.foundation.models import WorkerSmokeRun


def create_smoke_run(session: Session) -> uuid.UUID:
    run = WorkerSmokeRun()
    session.add(run)
    session.flush()
    return run.id


def complete_smoke_run(session: Session, run_id: uuid.UUID, worker_name: str) -> bool:
    """Mark a run finished. Idempotent: a repeated delivery changes nothing and returns False."""
    result = session.execute(
        update(WorkerSmokeRun)
        .where(WorkerSmokeRun.id == run_id, WorkerSmokeRun.finished_at.is_(None))
        .values(finished_at=datetime.now(UTC), worker_name=worker_name)
    )
    return result.rowcount == 1  # pyright: ignore[reportAttributeAccessIssue,reportUnknownVariableType,reportUnknownMemberType]


def get_smoke_run(session: Session, run_id: uuid.UUID) -> WorkerSmokeRun | None:
    return session.get(WorkerSmokeRun, run_id)
