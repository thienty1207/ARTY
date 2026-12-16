"""Every request outcome logs a safe route, request ID and error code, and nothing else sensitive.

Output is captured at file-descriptor level, so JSON, plain text from libraries (HTTPX, uvicorn
helpers) and anything written by other loggers all count. Every case uses its own fake strings.
"""

from dataclasses import dataclass

import pytest
from app.core.config import Settings
from fastapi.testclient import TestClient

from tests.support.logcheck import assert_clean, json_lines
from tests.support.probe_app import FAKE_READINESS_MESSAGE, create_probe_app

REQUEST_HEADERS = {
    "X-Request-ID": "FAKE_CLIENT_REQUEST_ID_108",
    "Authorization": "Bearer FAKE_BEARER_109",
    "Cookie": "sid=FAKE_COOKIE_110",
}
HEADER_FAKES = ("FAKE_CLIENT_REQUEST_ID_108", "FAKE_BEARER_109", "FAKE_COOKIE_110")


@dataclass(frozen=True)
class Case:
    name: str
    url: str
    status: int
    route: str
    error_code: str | None
    module: str | None
    fakes: tuple[str, ...]


CASES = [
    Case(
        "ok-dynamic-route",
        "/probe/users/FAKE_PATH_USER_101?token=FAKE_QUERY_TOKEN_102",
        200,
        "/probe/users/{user_id}",
        None,
        "tests.support.probe_app",
        ("FAKE_PATH_USER_101", "FAKE_QUERY_TOKEN_102"),
    ),
    Case(
        "not-found",
        "/probe/missing/FAKE_PATH_404_103?sig=FAKE_QUERY_104&email=fake.404@example.com",
        404,
        "(unmatched)",
        "not_found",
        None,
        ("FAKE_PATH_404_103", "FAKE_QUERY_104", "fake.404@example.com"),
    ),
    Case(
        "validation-422",
        "/probe/items/FAKE_PATH_422_105?email=fake.422@example.com",
        422,
        "/probe/items/{item_id}",
        "validation_error",
        "tests.support.probe_app",
        ("FAKE_PATH_422_105", "fake.422@example.com"),
    ),
    Case(
        "unhandled-500",
        "/probe/boom?token=FAKE_QUERY_500_106",
        500,
        "/probe/boom",
        "internal_error",
        "tests.support.probe_app",
        (
            "FAKE_QUERY_500_106",
            "FAKE_BOOM_MESSAGE_306",
            "FAKE_BOOM_TOKEN_307",
            "FAKE_CAUSE_MESSAGE_305",
            "FAKE_NOTE_308",
            "FAKE_SIGNED_309",
        ),
    ),
    Case(
        "exception-group-500",
        "/probe/group?token=FAKE_QUERY_GROUP_404",
        500,
        "/probe/group",
        "internal_error",
        "tests.support.probe_app",
        (
            "FAKE_QUERY_GROUP_404",
            "FAKE_GROUP_MESSAGE_401",
            "FAKE_MEMBER_ONE_402",
            "FAKE_MEMBER_TWO_403",
        ),
    ),
    Case(
        "dependency-503",
        "/readyz?signature=FAKE_QUERY_503_107",
        503,
        "/readyz",
        "dependency_unavailable",
        "app.api.health",
        ("FAKE_QUERY_503_107", FAKE_READINESS_MESSAGE),
    ),
]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_request_outcome_is_logged_with_route_template_ids_and_no_sensitive_text(
    case: Case, capfd: pytest.CaptureFixture[str]
) -> None:
    app = create_probe_app(Settings(dependency_timeout_seconds=0.5))
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(case.url, headers=REQUEST_HEADERS)
    captured = capfd.readouterr()
    output = captured.out + captured.err

    assert response.status_code == case.status
    request_id = response.headers["x-request-id"]
    assert request_id != "FAKE_CLIENT_REQUEST_ID_108"  # client-supplied IDs are never adopted
    if case.error_code is not None:
        assert response.json()["error"]["request_id"] == request_id
        assert response.json()["error"]["code"] == case.error_code

    assert_clean(output, (*case.fakes, *HEADER_FAKES), where=case.name)

    mine = [line for line in json_lines(output) if line.get("request_id") == request_id]
    completed = [line for line in mine if line["event"] == "request.completed"]
    assert len(completed) == 1, f"expected one request.completed for {request_id}: {mine}"
    entry = completed[0]
    assert entry["method"] == "GET"
    assert entry["status"] == case.status
    assert entry["route"] == case.route
    assert "path" not in entry and "query" not in entry
    assert isinstance(entry["duration_ms"], int | float)
    assert entry.get("error_code") == case.error_code
    assert entry.get("module") == case.module
    # No log line of this request carries a raw path or query string.
    assert all("?" not in str(line.get("route", "")) for line in mine)


@pytest.mark.parametrize("case", [c for c in CASES if c.status == 500], ids=lambda c: c.name)
def test_unhandled_exception_entry_has_debugging_fields(
    case: Case, capfd: pytest.CaptureFixture[str]
) -> None:
    app = create_probe_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(case.url)
    request_id = response.headers["x-request-id"]
    entries = [
        line
        for line in json_lines(capfd.readouterr().out)
        if line["event"] == "request.unhandled_exception" and line["request_id"] == request_id
    ]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["error_code"] == "internal_error"
    assert entry["route"] == case.route
    assert entry["module"] == case.module
    assert entry["exc_type"] in {"RuntimeError", "ExceptionGroup"}
    chain = entry["exception"]
    assert chain[0]["frames"], "raise location (file, line, function) must stay available"
    assert {"file", "line", "function"} == set(chain[0]["frames"][-1])
    if case.name == "exception-group-500":
        assert chain[0]["sub_exception_types"] == ["builtins.ValueError", "builtins.TypeError"]
    else:
        assert [item["type"] for item in chain] == ["builtins.RuntimeError", "builtins.KeyError"]
