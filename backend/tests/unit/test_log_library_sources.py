"""Records from standard-library loggers, HTTPX, warnings and Celery's trace logger."""

import logging
import warnings

import pytest
from app.core.logging import CeleryTaskLogFilter, configure_logging

from tests.support.logcheck import assert_clean, json_lines


def _emit(logger: str, level: int, message: str, *args: object, **kwargs: object) -> None:
    logging.getLogger(logger).log(level, message, *args, **kwargs)  # pyright: ignore[reportArgumentType]


def test_exception_objects_in_log_arguments_are_reduced_to_their_type(
    capfd: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    error = ValueError("FAKE_ARG_EXC_701 fake.arg@example.com")
    _emit("third.party", logging.ERROR, "failed: %s | %r", error, error)
    _emit("third.party", logging.ERROR, "mapping: %(exc)s", {"exc": error})
    output = capfd.readouterr()
    assert_clean(output.out + output.err, ("FAKE_ARG_EXC_701", "fake.arg@example.com"))
    events = [line["event"] for line in json_lines(output.out)]
    assert "failed: builtins.ValueError | builtins.ValueError" in events
    assert "mapping: builtins.ValueError" in events


def test_urls_in_library_messages_lose_query_strings_and_passwords(
    capfd: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    _emit(
        "third.party", logging.WARNING, "GET %s", "https://api.example/v1/x?token=FAKE_URL_702&a=1"
    )
    _emit("third.party", logging.WARNING, "connect redis://user:FAKE_PASSWORD_703@cache:6379/0")
    output = capfd.readouterr()
    assert_clean(output.out + output.err, ("FAKE_URL_702", "FAKE_PASSWORD_703"))
    events = [line["event"] for line in json_lines(output.out)]
    assert any(event.startswith("GET https://api.example/v1/x?") for event in events)
    assert any("redis://user:[REDACTED]@cache:6379/0" in event for event in events)


def test_noisy_libraries_are_held_at_warning_even_when_the_app_logs_at_debug(
    capfd: pytest.CaptureFixture[str],
) -> None:
    configure_logging("DEBUG")
    for name in ("httpx", "httpx2", "httpcore", "httpcore2", "sqlalchemy.engine", "urllib3"):
        _emit(name, logging.INFO, "HTTP Request: GET http://x/?token=FAKE_NOISY_704")
        _emit(name, logging.DEBUG, "detail FAKE_NOISY_704")
    output = capfd.readouterr()
    assert "FAKE_NOISY_704" not in output.out + output.err


def test_uvicorn_access_log_is_disabled_but_server_events_still_flow(
    capfd: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    _emit("uvicorn.access", logging.INFO, '%s - "GET /healthz?token=FAKE_ACCESS_705 HTTP/1.1" 200')
    _emit("uvicorn.error", logging.INFO, "Application startup complete.")
    output = capfd.readouterr()
    assert "FAKE_ACCESS_705" not in output.out + output.err
    assert any(line["event"] == "Application startup complete." for line in json_lines(output.out))


def test_warnings_are_logged_with_a_relative_location_not_an_absolute_path(
    capfd: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    warnings.warn(
        "FAKE_WARNING_TEXT_706 for /opt/venv/lib/python3.14/x.py",
        UserWarning,
        stacklevel=1,
    )
    output = capfd.readouterr()
    assert_clean(output.out + output.err, ())
    entries = [line for line in json_lines(output.out) if line.get("logger") == "py.warnings"]
    assert len(entries) == 1
    assert entries[0]["event"].startswith("UserWarning: FAKE_WARNING_TEXT_706")
    assert entries[0]["location"].startswith("tests/unit/test_log_library_sources.py:")


def _celery_record(
    message: str, args: dict[str, object], exc: BaseException | None = None
) -> logging.LogRecord:
    exc_info = (type(exc), exc, None) if exc is not None else None
    record = logging.LogRecord(
        "celery.app.trace", logging.ERROR, __file__, 1, message, (args,), exc_info
    )
    record.data = dict(args)  # Celery attaches the same context under extra={"data": ...}
    return record


def test_celery_filter_replaces_exception_text_result_args_and_keeps_ids() -> None:
    error = ValueError("FAKE_FILTER_MESSAGE_707")
    record = _celery_record(
        "Task %(name)s[%(id)s] %(description)s: %(exc)s",
        {
            "name": "qa.task",
            "id": "abc-123",
            "description": "raised unexpected",
            "exc": "ValueError('FAKE_FILTER_MESSAGE_707')",
            "args": "('FAKE_FILTER_ARG_708',)",
            "kwargs": "{'token': 'FAKE_FILTER_KWARG_709'}",
            "traceback": "FAKE_FILTER_TRACEBACK_710",
        },
        error,
    )
    assert CeleryTaskLogFilter().filter(record) is True
    message = record.getMessage()
    assert message == "Task qa.task[abc-123] raised unexpected: builtins.ValueError"
    assert record.task_id == "abc-123"  # pyright: ignore[reportAttributeAccessIssue]
    assert record.task_name == "qa.task"  # pyright: ignore[reportAttributeAccessIssue]
    assert record.error_type == "builtins.ValueError"  # pyright: ignore[reportAttributeAccessIssue]
    assert not hasattr(record, "data")
    assert "FAKE_FILTER" not in repr(record.args) + str(record.msg)


def test_celery_filter_hides_return_values_and_unknown_exception_text() -> None:
    success = _celery_record(
        "Task %(name)s[%(id)s] succeeded in %(runtime)ss: %(return_value)s",
        {"name": "qa.task", "id": "abc", "runtime": 0.5, "return_value": "FAKE_RESULT_711"},
    )
    retry = _celery_record(
        "Task %(name)s[%(id)s] retry: %(exc)s",
        {"name": "qa.task", "id": "abc", "exc": "Retry in 5s: ValueError('FAKE_RETRY_712')"},
    )
    for record in (success, retry):
        CeleryTaskLogFilter().filter(record)
        assert "FAKE_" not in record.getMessage()
    assert success.getMessage() == "Task qa.task[abc] succeeded in 0.5s: [REDACTED]"
    assert retry.getMessage() == "Task qa.task[abc] retry: [REDACTED]"


def test_celery_filter_ignores_records_that_are_not_task_outcomes() -> None:
    record = logging.LogRecord(
        "celery.app.trace", logging.INFO, __file__, 1, "plain %s", ("x",), None
    )
    assert CeleryTaskLogFilter().filter(record) is True
    assert record.getMessage() == "plain x"
