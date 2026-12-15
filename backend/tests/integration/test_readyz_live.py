import pytest
from app.core.config import Settings, get_settings
from app.main import create_app
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration


def test_readyz_is_ready_against_live_postgres_and_redis() -> None:
    with TestClient(create_app(get_settings())) as client:
        response = client.get("/readyz")
    assert response.status_code == 200, response.text
    assert response.json()["checks"] == {"postgres": "ok", "redis": "ok"}


def test_readyz_503_when_redis_is_unreachable() -> None:
    settings = get_settings().model_copy(
        update={"redis_url": "redis://127.0.0.1:1/0", "dependency_timeout_seconds": 1.0}
    )
    assert isinstance(settings, Settings)
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
        health = client.get("/healthz")
    assert response.status_code == 503
    assert "redis" in response.json()["error"]["message"]
    assert "postgres" not in response.json()["error"]["message"]
    assert health.status_code == 200  # liveness is independent of dependencies


def test_readyz_503_when_postgres_is_unreachable() -> None:
    settings = get_settings().model_copy(
        update={
            "database_url": "postgresql://arty:x@127.0.0.1:1/arty",
            "dependency_timeout_seconds": 1.0,
        }
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    assert "postgres" in response.json()["error"]["message"]
    assert "redis" not in response.json()["error"]["message"]
