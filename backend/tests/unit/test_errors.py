from app.core.config import Settings
from app.main import create_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


class Payload(BaseModel):
    duration_ms: int


def _app_with_failing_routes() -> FastAPI:
    app = create_app(Settings(), readiness_checks={})

    @app.post("/test/validate")
    async def validate(payload: Payload) -> Payload:  # pyright: ignore[reportUnusedFunction]
        return payload

    @app.get("/test/boom")
    async def boom() -> None:  # pyright: ignore[reportUnusedFunction]
        raise RuntimeError("db password=hunter2 leaked in message")

    return app


def test_validation_error_is_422_envelope_and_does_not_echo_input() -> None:
    with TestClient(_app_with_failing_routes()) as client:
        response = client.post("/test/validate", json={"duration_ms": "private@example.com"})
    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "validation_error"
    assert "private@example.com" not in response.text
    assert body["error"]["request_id"] == response.headers["x-request-id"]


def test_unhandled_exception_is_500_envelope_without_stack_or_message() -> None:
    with TestClient(_app_with_failing_routes(), raise_server_exceptions=False) as client:
        response = client.get("/test/boom")
    body = response.json()
    assert response.status_code == 500
    assert body["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
    assert "Traceback" not in response.text
    assert body["error"]["request_id"] == response.headers["x-request-id"]
