import json

import pytest
import structlog
from app.core.config import Settings
from app.core.logging import REDACTED, configure_logging, redact_sensitive
from app.main import create_app
from fastapi.testclient import TestClient


def test_redacts_sensitive_keys_and_nested_values() -> None:
    event = {
        "event": "login",
        "email": "player@example.com",
        "Authorization": "Bearer abc.def.ghi",
        "headers": {"cookie": "sid=1", "accept": "application/json"},
        "note": "retry with Bearer abc.def.ghi please",
        "url": "https://r2.example/obj?X-Amz-Signature=deadbeef&x=1",
        "status": 200,
    }
    out = redact_sensitive(None, "info", dict(event))
    assert out["email"] == REDACTED
    assert out["Authorization"] == REDACTED
    assert out["headers"] == {"cookie": REDACTED, "accept": "application/json"}
    assert "abc.def.ghi" not in out["note"]
    assert "deadbeef" not in out["url"]
    assert out["status"] == 200


def test_request_log_has_request_id_and_never_logs_query_string(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    app = create_app(Settings(), readiness_checks={})
    with TestClient(app) as client:
        response = client.get("/healthz?token=super-secret-token")
    lines = [
        json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")
    ]
    completed = [line for line in lines if line["event"] == "request.completed"]
    assert completed, "request.completed was not logged"
    assert completed[-1]["request_id"] == response.headers["x-request-id"]
    assert completed[-1]["path"] == "/healthz"
    assert "super-secret-token" not in json.dumps(lines)


def test_logger_never_serialises_locals_in_tracebacks(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    log = structlog.get_logger("test")
    try:
        secret_local = "locals-must-not-appear"  # noqa: F841, S105
        raise ValueError("boom")
    except ValueError:
        log.error("failed", exc_info=True)
    assert "locals-must-not-appear" not in capsys.readouterr().out
