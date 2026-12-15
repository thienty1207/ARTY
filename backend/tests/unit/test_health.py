import asyncio
import re

import pytest
from app.api.health import ReadinessCheck
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


async def _ok() -> None:
    return None


async def _down() -> None:
    raise ConnectionRefusedError("postgresql://arty:secret-password@db:5432/arty is unreachable")


async def _hang() -> None:
    await asyncio.sleep(30)


def _client(checks: dict[str, ReadinessCheck], timeout: float = 0.2) -> TestClient:
    settings = Settings(dependency_timeout_seconds=timeout)
    return TestClient(create_app(settings, readiness_checks=checks))


def test_healthz_is_ok_and_touches_no_dependency() -> None:
    with _client({"postgres": _down, "redis": _down}) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_ready_when_all_dependencies_answer() -> None:
    with _client({"postgres": _ok, "redis": _ok}) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"postgres": "ok", "redis": "ok"}}


def test_readyz_503_envelope_names_failed_dependency_only() -> None:
    with _client({"postgres": _down, "redis": _ok}) as client:
        response = client.get("/readyz")
    body = response.json()
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    assert body["error"]["code"] == "dependency_unavailable"
    assert body["error"]["retryable"] is True
    assert "postgres" in body["error"]["message"]
    assert "redis" not in body["error"]["message"]
    # The exception text contained a connection string with a password: it must not leak.
    assert "secret-password" not in response.text


def test_readyz_times_out_a_hanging_dependency() -> None:
    with _client({"redis": _hang}, timeout=0.1) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert "redis" in response.json()["error"]["message"]


def test_request_id_header_is_a_fresh_uuid4_per_request() -> None:
    with _client({}) as client:
        first = client.get("/healthz").headers["x-request-id"]
        second = client.get("/healthz").headers["x-request-id"]
    assert UUID_RE.match(first)
    assert first != second


def test_client_supplied_request_id_is_ignored() -> None:
    with _client({}) as client:
        response = client.get("/healthz", headers={"X-Request-ID": "attacker\nforged-line"})
    assert response.headers["x-request-id"] != "attacker\nforged-line"
    assert UUID_RE.match(response.headers["x-request-id"])


@pytest.mark.parametrize("path", ["/missing", "/healthz/extra"])
def test_unknown_route_uses_error_envelope_with_matching_request_id(path: str) -> None:
    with _client({}) as client:
        response = client.get(path)
    body = response.json()
    assert response.status_code == 404
    assert body["error"]["code"] == "not_found"
    assert body["error"]["retryable"] is False
    assert body["error"]["request_id"] == response.headers["x-request-id"]
