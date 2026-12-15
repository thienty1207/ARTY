"""Infrastructure probes. ``/healthz`` = process alive; ``/readyz`` = dependencies reachable."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.errors import ERROR_RESPONSES, error_response

ReadinessCheck = Callable[[], Awaitable[None]]

router = APIRouter(tags=["infrastructure"])
_log = structlog.get_logger("arty.health")


class HealthStatus(BaseModel):
    status: Literal["ok"]


class ReadyStatus(BaseModel):
    status: Literal["ready"]
    checks: dict[str, Literal["ok"]]


@router.get("/healthz", response_model=HealthStatus, summary="Liveness")
async def healthz() -> HealthStatus:
    """Returns 200 whenever the process can serve requests. Touches no dependency."""
    return HealthStatus(status="ok")


async def _run_check(name: str, check: ReadinessCheck, limit_seconds: float) -> str | None:
    """Return the dependency name if it is unavailable, otherwise ``None``."""
    try:
        async with asyncio.timeout(limit_seconds):
            await check()
    except Exception as exc:
        # Only the exception type is logged: messages can contain connection strings.
        _log.warning("readiness.check_failed", dependency=name, exc_type=type(exc).__name__)
        return name
    return None


@router.get(
    "/readyz",
    response_model=ReadyStatus,
    responses=ERROR_RESPONSES,
    summary="Readiness",
)
async def readyz(request: Request) -> ReadyStatus | JSONResponse:
    """200 when PostgreSQL and Redis answer within the timeout, otherwise 503 with the envelope."""
    checks: dict[str, ReadinessCheck] = request.app.state.readiness_checks
    limit_seconds: float = request.app.state.settings.dependency_timeout_seconds
    results = await asyncio.gather(*(_run_check(n, c, limit_seconds) for n, c in checks.items()))
    failed = sorted(name for name in results if name is not None)
    if failed:
        return error_response(
            503,
            "dependency_unavailable",
            f"Not ready: {', '.join(failed)} unavailable",
            retryable=True,
            headers={"Retry-After": "5"},
        )
    return ReadyStatus(status="ready", checks=dict.fromkeys(checks, "ok"))
