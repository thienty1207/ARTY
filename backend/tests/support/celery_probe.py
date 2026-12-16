"""Celery entry point for the worker-logging tests: the product app plus synthetic tasks."""

from app.workers.celery_app import celery_app as app

from tests.support import probe_tasks  # noqa: F401  # registers the synthetic tasks

__all__ = ["app"]
