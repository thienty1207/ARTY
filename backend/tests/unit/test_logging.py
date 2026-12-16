import json
import logging
import os

import pytest
import structlog
from app.core.config import Settings
from app.core.logging import (
    REDACTED,
    configure_logging,
    redact_sensitive,
    render_safe_exception,
)
from app.main import create_app
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Synthetic values only. None of these is a real credential or person.
FAKE_SECRETS = (
    "FAKE-TOKEN-abc123",
    "fake.person@example.com",
    "4111-FAKE-CARD",
    "FAKE-SIGNATURE-xyz",
    "fake-local-variable-value",
    "fake-note-text",
    "hunter2-fake",
)


def _json_lines(output: str) -> list[dict[str, object]]:
    return [json.loads(line) for line in output.splitlines() if line.startswith("{")]


def _app_that_crashes_with_secrets() -> FastAPI:
    app = create_app(Settings(), readiness_checks={})

    @app.get("/test/boom")
    async def boom() -> None:  # pyright: ignore[reportUnusedFunction]
        fake_local = "fake-local-variable-value"  # noqa: F841
        try:
            raise ValueError("inner: fake.person@example.com card 4111-FAKE-CARD")
        except ValueError as inner:
            error = RuntimeError(
                "failed token=FAKE-TOKEN-abc123 "
                "https://files.example/x?X-Amz-Signature=FAKE-SIGNATURE-xyz password=hunter2-fake"
            )
            error.add_note("fake-note-text")
            raise error from inner

    return app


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
    assert completed[-1]["route"] == "/healthz"  # the route template, never the raw path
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


def test_unhandled_500_log_keeps_request_id_type_and_location_but_no_secrets(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    with TestClient(_app_that_crashes_with_secrets(), raise_server_exceptions=False) as client:
        response = client.get("/test/boom")
    output = capsys.readouterr().out

    # Response: generic envelope, same request ID as the header.
    body = response.json()
    request_id = response.headers["x-request-id"]
    assert response.status_code == 500
    assert body["error"] == {
        "code": "internal_error",
        "message": "Internal server error",
        "retryable": False,
        "request_id": request_id,
    }

    # Log: nothing sensitive anywhere in the output.
    for secret in FAKE_SECRETS:
        assert secret not in output, f"{secret!r} leaked into the log"
    assert "Traceback" not in output

    lines = _json_lines(output)
    crashed = [line for line in lines if line["event"] == "request.unhandled_exception"]
    assert len(crashed) == 1
    entry = crashed[0]
    assert entry["request_id"] == request_id
    assert entry["exc_type"] == "RuntimeError"

    # Still useful for debugging: exception types in the chain and where they were raised.
    chain = entry["exception"]
    assert isinstance(chain, list)
    assert [item["type"] for item in chain] == ["builtins.RuntimeError", "builtins.ValueError"]
    assert chain[1]["relation"] == "cause"
    frames = chain[0]["frames"]
    assert any(
        f["file"] == "tests/unit/test_logging.py" and f["function"] == "boom" for f in frames
    )
    for item in chain:
        assert set(item) <= {"type", "frames", "relation", "sub_exception_types"}
        for frame in item["frames"]:
            assert set(frame) == {"file", "line", "function"}
            assert not os.path.isabs(frame["file"]), "absolute machine path leaked"
            assert ":" not in frame["file"] and "\\" not in frame["file"]

    # The request is still reported as completed with status 500 and the same ID.
    completed = [line for line in lines if line["event"] == "request.completed"]
    assert completed[-1]["status"] == 500
    assert completed[-1]["request_id"] == request_id


def test_render_safe_exception_drops_messages_notes_and_survives_cycles() -> None:
    first = ValueError("fake.person@example.com")
    first.add_note("fake-note-text")
    second = KeyError("FAKE-TOKEN-abc123")
    first.__context__ = second
    second.__context__ = first  # pathological cycle must not loop forever

    out = render_safe_exception(None, "error", {"event": "x", "exc_info": first})

    assert "exc_info" not in out
    rendered = json.dumps(out)
    for secret in FAKE_SECRETS:
        assert secret not in rendered
    assert [item["type"] for item in out["exception"]] == [
        "builtins.ValueError",
        "builtins.KeyError",
    ]
    assert out["exception"][1]["relation"] == "context"


def test_render_safe_exception_without_exception_leaves_event_untouched() -> None:
    event = {"event": "x", "exc_info": None}
    out = render_safe_exception(None, "info", dict(event))
    assert out == {"event": "x"}


def test_render_safe_exception_lists_exception_group_member_types_only() -> None:
    group = ExceptionGroup("fake-note-text", [ValueError("fake.person@example.com"), KeyError("k")])
    out = render_safe_exception(None, "error", {"event": "x", "exc_info": group})
    entry = out["exception"][0]
    assert entry["type"] == "builtins.ExceptionGroup"
    assert entry["sub_exception_types"] == ["builtins.ValueError", "builtins.KeyError"]
    assert "fake" not in json.dumps(out)


def test_standard_library_logging_does_not_print_exception_messages(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    try:
        raise ValueError("fake.person@example.com FAKE-TOKEN-abc123")
    except ValueError:
        logging.getLogger("third.party").error("library failure", exc_info=True)
    output = capsys.readouterr().out
    assert "library failure" in output
    assert "ValueError" in output
    assert "fake.person@example.com" not in output
    assert "FAKE-TOKEN-abc123" not in output
    assert "Traceback" not in output
