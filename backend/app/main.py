"""FastAPI application factory."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api import health
from app.core.config import Settings, get_settings
from app.core.db import make_async_engine
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware


def _postgres_check(engine: AsyncEngine) -> health.ReadinessCheck:
    async def check() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    return check


def _redis_check(client: Redis) -> health.ReadinessCheck:
    async def check() -> None:
        await client.ping()  # pyright: ignore[reportUnknownMemberType]

    return check


def create_app(
    settings: Settings | None = None,
    readiness_checks: dict[str, health.ReadinessCheck] | None = None,
) -> FastAPI:
    """Build the app. Tests pass ``readiness_checks`` to avoid live dependencies."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        engine: AsyncEngine | None = None
        client: Redis | None = None
        if readiness_checks is None:
            # Connections are opened lazily, so the API starts even if a dependency is down.
            engine = make_async_engine(settings)
            client = Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
                settings.redis_url,
                socket_connect_timeout=settings.dependency_timeout_seconds,
                socket_timeout=settings.dependency_timeout_seconds,
            )
            app.state.readiness_checks = {
                "postgres": _postgres_check(engine),
                "redis": _redis_check(client),
            }
        try:
            yield
        finally:
            if client is not None:
                await client.aclose()
            if engine is not None:
                await engine.dispose()

    app = FastAPI(
        title="ARTY API",
        version="0.1.0",
        description="ARTY backend. Business endpoints will live under /v1 (none in S001).",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.readiness_checks = readiness_checks or {}
    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(health.router)
    return app
