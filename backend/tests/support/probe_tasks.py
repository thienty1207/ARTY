"""Synthetic Celery tasks for the worker-logging tests (never registered by the product)."""

import os
from typing import Any

from app.workers.celery_app import celery_app
from redis import Redis

FAKE_RETURN_VALUE = "FAKE_RETURN_VALUE_731"


def _counter(task_key: str) -> int:
    client: Redis = Redis.from_url(os.environ["ARTY_REDIS_URL"], decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
    try:
        return int(client.incr(f"qa:attempts:{task_key}"))  # pyright: ignore[reportUnknownMemberType,reportUnknownArgumentType]
    finally:
        client.close()


@celery_app.task(name="qa.synthetic_fail")  # pyright: ignore[reportUntypedFunctionDecorator]
def synthetic_fail(*args: Any, **kwargs: Any) -> None:
    try:
        raise KeyError("FAKE_CAUSE_MESSAGE_093")
    except KeyError as inner:
        error = ValueError("FAKE_CELERY_MESSAGE_093 fake.worker@example.com")
        error.add_note("FAKE_CELERY_NOTE_094")
        raise error from inner


@celery_app.task(name="qa.synthetic_ok")  # pyright: ignore[reportUntypedFunctionDecorator]
def synthetic_ok(*args: Any, **kwargs: Any) -> str:
    return FAKE_RETURN_VALUE


@celery_app.task(bind=True, name="qa.synthetic_retry", max_retries=1)  # pyright: ignore[reportUntypedFunctionDecorator]
def synthetic_retry(self: Any, key: str) -> None:
    attempt = _counter(key)
    raise self.retry(exc=ValueError(f"FAKE_RETRY_MESSAGE_095 attempt={attempt}"), countdown=0)
