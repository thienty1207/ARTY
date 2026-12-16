"""Celery application. Queue payloads carry IDs only, never media or tokens."""

from celery import Celery

from app.core.config import get_settings
from app.core.logging import configure_logging

# Task names are constants so the API can enqueue by name without importing task code.
SMOKE_TASK_NAME = "foundation.smoke"


def make_celery(broker_url: str | None = None, queue: str | None = None) -> Celery:
    """Build the Celery app. ``queue`` exists for tests; the product uses ``ARTY_CELERY_QUEUE``."""
    settings = get_settings()
    configure_logging(settings.log_level)
    app = Celery("arty", broker=broker_url or settings.redis_url, include=["app.workers.tasks"])
    app.conf.update(
        task_default_queue=queue or settings.celery_queue,
        task_serializer="json",
        accept_content=["json"],
        # Results are authoritative in PostgreSQL, never in the Redis result backend.
        task_ignore_result=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        worker_concurrency=1,
        # Proposed limits from ARCHITECTURE §5 (clip-sized work); revisit with measurements.
        task_soft_time_limit=120,
        task_time_limit=180,
        broker_connection_retry_on_startup=True,
        broker_transport_options={"visibility_timeout": 600},
        worker_hijack_root_logger=False,
    )
    return app


celery_app = make_celery()
