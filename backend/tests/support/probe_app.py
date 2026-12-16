"""Test-only FastAPI app used to exercise logging end to end. Never imported by the product.

Every message below is synthetic. The routes raise exceptions that carry fake secrets so the tests
can prove none of them reaches stdout or stderr.
"""

from collections.abc import Mapping

from app.api.health import ReadinessCheck
from app.core.config import Settings
from app.main import create_app
from fastapi import BackgroundTasks, FastAPI

FAKE_READINESS_MESSAGE = "FAKE_READINESS_PASSWORD_sk-fake-503"


async def _ok() -> None:
    return None


async def _down() -> None:
    raise ConnectionRefusedError(f"postgresql://arty:{FAKE_READINESS_MESSAGE}@db/arty refused")


def _fail_in_background() -> None:
    raise ValueError("FAKE_BACKGROUND_MESSAGE_204 fake.background@example.com")


def create_probe_app(
    settings: Settings | None = None,
    readiness_checks: Mapping[str, ReadinessCheck] | None = None,
) -> FastAPI:
    checks = dict(readiness_checks) if readiness_checks is not None else {"redis": _down}
    app = create_app(settings or Settings(), readiness_checks=checks)

    @app.get("/probe/users/{user_id}")
    async def user(user_id: str) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"ok": "yes", "length": str(len(user_id))}

    @app.get("/probe/items/{item_id}")
    async def item(item_id: int) -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        return {"item": item_id}

    @app.get("/probe/boom")
    async def boom() -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            raise KeyError("FAKE_CAUSE_MESSAGE_305")
        except KeyError as inner:
            error = RuntimeError("FAKE_BOOM_MESSAGE_306 token=FAKE_BOOM_TOKEN_307")
            error.add_note("FAKE_NOTE_308 https://files.example/x?X-Amz-Signature=FAKE_SIGNED_309")
            raise error from inner

    @app.get("/probe/group")
    async def group() -> None:  # pyright: ignore[reportUnusedFunction]
        raise ExceptionGroup(
            "FAKE_GROUP_MESSAGE_401",
            [ValueError("FAKE_MEMBER_ONE_402"), TypeError("FAKE_MEMBER_TWO_403")],
        )

    @app.get("/probe/background-fail")
    async def background_fail(tasks: BackgroundTasks) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        tasks.add_task(_fail_in_background)
        return {"status": "response-sent-before-failure"}

    return app


def create_probe_app_from_environment() -> FastAPI:
    """Entry point for ``uvicorn ... --factory`` (the settings come from the environment)."""
    return create_probe_app()
