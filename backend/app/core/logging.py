"""Structlog configuration with request correlation and sensitive-data redaction."""

import json
import logging
import re
import sys
import traceback
import warnings
from collections.abc import MutableMapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Any, cast

import structlog

from app.core.request_context import get_request_id

REDACTED = "[REDACTED]"

# A key is redacted when it contains one of these fragments (case-insensitive).
_SENSITIVE_KEY_FRAGMENTS = (
    "authorization",
    "cookie",
    "token",
    "password",
    "passwd",
    "secret",
    "api_key",
    "apikey",
    "signature",
    "signed_url",
    "credential",
    "email",
)

_BEARER_RE = re.compile(r"(?i)\b(bearer\s+)[\w\-.~+/=]+")
_SENSITIVE_QUERY_RE = re.compile(
    r"(?i)([?&](?:x-amz-signature|x-amz-credential|signature|sig|token|access_token|api_key|key)=)"
    r"[^&\s]+"
)

# Anything after `?` in a URL, and the password in `scheme://user:password@host`.
_URL_QUERY_RE = re.compile(r"(\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s?#\"']*)\?[^\s\"']*")
_URL_CREDENTIALS_RE = re.compile(r"(\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s/:@]*:)[^\s/@]+@")
# Absolute file-system paths (Windows drive paths and common Linux roots) inside free text.
_ABSOLUTE_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s:'\"]+|(?<![\w./])/(?:usr|opt|home|Users|root|tmp|var|app|workspace)/[^\s:'\"]+"
)

EventDict = MutableMapping[str, Any]

# Exception logging keeps only the exception type and where it was raised. Messages, notes,
# source lines and locals are dropped because they can carry tokens or personal data, and
# redaction by key name cannot find a secret inside free text.
_APP_ROOT = Path(__file__).resolve().parents[2].as_posix().rstrip("/") + "/"
_MAX_CHAIN = 8
_MAX_FRAMES = 40


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(fragment in lowered for fragment in _SENSITIVE_KEY_FRAGMENTS)


def _scrub_string(value: str) -> str:
    value = _BEARER_RE.sub(rf"\1{REDACTED}", value)
    value = _ABSOLUTE_PATH_RE.sub(lambda match: _safe_path(match.group(0)), value)
    value = _URL_CREDENTIALS_RE.sub(rf"\1{REDACTED}@", value)
    value = _URL_QUERY_RE.sub(rf"\1?{REDACTED}", value)
    return _SENSITIVE_QUERY_RE.sub(rf"\1{REDACTED}", value)


def _scrub(value: object) -> object:
    if isinstance(value, str):
        return _scrub_string(value)
    if isinstance(value, dict):
        mapping = cast("dict[object, object]", value)
        return {
            k: (REDACTED if isinstance(k, str) and _is_sensitive_key(k) else _scrub(v))
            for k, v in mapping.items()
        }
    if isinstance(value, (list, tuple)):
        items = cast("Sequence[object]", value)
        return [_scrub(item) for item in items]
    return value


def redact_sensitive(_logger: object, _method: str, event_dict: EventDict) -> EventDict:
    """Remove secrets and personal identifiers before an event is rendered."""
    for key in list(event_dict):
        if key == "event":
            event_dict[key] = _scrub(event_dict[key])
        elif _is_sensitive_key(key):
            event_dict[key] = REDACTED
        else:
            event_dict[key] = _scrub(event_dict[key])
    return event_dict


def _safe_path(filename: str) -> str:
    """Hide machine-specific prefixes (user names, drive letters, virtualenv locations)."""
    normalized = filename.replace("\\", "/")
    marker = "/site-packages/"
    if marker in normalized:
        return "site-packages/" + normalized.split(marker, 1)[1]
    if normalized.lower().startswith(_APP_ROOT.lower()):
        return normalized[len(_APP_ROOT) :]
    return normalized.rsplit("/", 1)[-1]


def _type_name(exc: BaseException) -> str:
    kind = type(exc)
    return f"{kind.__module__}.{kind.__qualname__}"


def _describe_exception(exc: BaseException) -> dict[str, object]:
    frames = traceback.extract_tb(exc.__traceback__)[-_MAX_FRAMES:]
    entry: dict[str, object] = {
        "type": _type_name(exc),
        "frames": [
            {"file": _safe_path(frame.filename), "line": frame.lineno, "function": frame.name}
            for frame in frames
        ],
    }
    if isinstance(exc, BaseExceptionGroup):
        group = cast("BaseExceptionGroup[BaseException]", exc)
        members: Sequence[BaseException] = group.exceptions
        entry["sub_exception_types"] = [_type_name(member) for member in members]
    return entry


def safe_exception_chain(exc: BaseException) -> list[dict[str, object]]:
    """Describe ``exc`` and its causes by type and location only, never by message."""
    chain: list[dict[str, object]] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    relation: str | None = None
    while current is not None and id(current) not in seen and len(chain) < _MAX_CHAIN:
        seen.add(id(current))
        entry = _describe_exception(current)
        if relation is not None:
            entry["relation"] = relation
        chain.append(entry)
        if current.__cause__ is not None:
            current, relation = current.__cause__, "cause"
        elif current.__context__ is not None and not current.__suppress_context__:
            current, relation = current.__context__, "context"
        else:
            current = None
    return chain


def render_safe_exception(_logger: object, _method: str, event_dict: EventDict) -> EventDict:
    """Replace ``exc_info`` with a message-free ``exception`` list (type and location)."""
    exc_info = event_dict.pop("exc_info", None)
    if not exc_info:
        return event_dict
    exc: BaseException | None
    if isinstance(exc_info, BaseException):
        exc = exc_info
    elif isinstance(exc_info, tuple):
        candidate = cast("tuple[object, ...]", exc_info)[1]
        exc = candidate if isinstance(candidate, BaseException) else None
    else:
        exc = sys.exc_info()[1]
    if exc is not None:
        event_dict["exception"] = safe_exception_chain(exc)
    return event_dict


class _ExceptionStub:
    """Stands in for an exception object inside log arguments: prints its type, not its message."""

    def __init__(self, exc: BaseException) -> None:
        self._name = _type_name(exc)

    def __str__(self) -> str:
        return self._name

    __repr__ = __str__


def _stub_exceptions(value: object) -> object:
    return _ExceptionStub(value) if isinstance(value, BaseException) else value


def _safe_args(args: object) -> object:
    if isinstance(args, tuple):
        return tuple(_stub_exceptions(item) for item in cast("tuple[object, ...]", args))
    if isinstance(args, dict):
        mapping = cast("dict[object, object]", args)
        return {key: _stub_exceptions(item) for key, item in mapping.items()}
    return args


def _safe_message(record: logging.LogRecord) -> str:
    """Format the message with exception arguments reduced to their type, then scrub it."""
    template = str(record.msg)
    try:
        message = template % _safe_args(record.args) if record.args else template
    except TypeError, ValueError, KeyError:
        message = template
    return _scrub_string(message)


# Extra record attributes that are safe by construction and useful for tracing.
_SAFE_RECORD_FIELDS = ("task_id", "task_name", "error_type", "location")


class SafeFormatter(logging.Formatter):
    """JSON lines for standard-library records (uvicorn, Celery, libraries).

    Same guarantees as the structlog pipeline: exceptions by type and location only, exception
    objects in log arguments reduced to their type, URL query strings and credentials removed.
    Free text written by a library is scrubbed by pattern only; it cannot be proven clean, so
    noisy libraries are also held at WARNING (see ``configure_logging``).
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "event": _safe_message(record),
            "level": record.levelname.lower(),
            "logger": record.name,
            "timestamp": datetime.fromtimestamp(record.created, UTC)
            .isoformat(timespec="microseconds")
            .replace("+00:00", "Z"),
        }
        request_id = get_request_id()
        if request_id is not None:
            payload["request_id"] = request_id
        for name in _SAFE_RECORD_FIELDS:
            value = getattr(record, name, None)
            if isinstance(value, str):
                payload[name] = value
        exc = record.exc_info[1] if record.exc_info else None
        if exc is not None:
            payload["exception"] = safe_exception_chain(exc)
        return json.dumps(cast("EventDict", _scrub(payload)), separators=(",", ":"))

    def formatException(
        self,
        ei: tuple[type[BaseException], BaseException, TracebackType | None]
        | tuple[None, None, None],
    ) -> str:
        exc = ei[1]
        if exc is None:
            return ""
        return json.dumps(safe_exception_chain(exc), separators=(",", ":"))


def _exception_type_of(record: logging.LogRecord) -> str | None:
    exc = record.exc_info[1] if record.exc_info else None
    return _type_name(exc) if exc is not None else None


class CeleryTaskLogFilter(logging.Filter):
    """Make Celery's task outcome lines safe without changing task state, retries or acks.

    Celery formats ``Task name[id] raised unexpected: <repr of the exception>`` and
    ``... succeeded in 0.1s: <return value>`` itself, so the exception text and the result reach the
    message before any formatter runs. The filter keeps task id, name, runtime and the exception
    type, and replaces the exception text, the return value, args, kwargs and traceback text.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        context = record.args
        if not isinstance(context, dict):
            return True
        values: dict[str, object] = dict(context)
        task_id, task_name = values.get("id"), values.get("name")
        if isinstance(task_id, str):
            record.task_id = task_id
        if isinstance(task_name, str):
            record.task_name = task_name
        error_type = _exception_type_of(record)
        if error_type is not None:
            record.error_type = error_type
        if "exc" in values:
            values["exc"] = error_type or REDACTED
        if "return_value" in values:
            values["return_value"] = REDACTED
        for unsafe in ("args", "kwargs", "traceback"):
            values.pop(unsafe, None)
        record.args = values
        record.__dict__.pop("data", None)  # Celery's structured copy of the same context
        return True


def add_request_id(_logger: object, _method: str, event_dict: EventDict) -> EventDict:
    request_id = get_request_id()
    if request_id is not None:
        event_dict.setdefault("request_id", request_id)
    return event_dict


# Libraries that log URLs, SQL or payload details at INFO/DEBUG. Held at WARNING at least.
_QUIET_LOGGERS = (
    "httpx",
    "httpx2",
    "httpcore",
    "httpcore2",
    "sqlalchemy.engine",
    "sqlalchemy.pool",
    "urllib3",
)


def _route_server_logs(level: int) -> None:
    """Send uvicorn's own logs through the safe formatter and silence its access log.

    The access log prints the raw request target (path and query string). The request middleware
    already logs method, status, duration and request ID safely, so the access logger is disabled
    here, which also covers every way of starting the server (Compose, ``uvicorn ...`` locally,
    ``--reload``, ``--factory``) without relying on a command-line flag.
    """
    for name in ("uvicorn", "uvicorn.error"):
        server_logger = logging.getLogger(name)
        server_logger.handlers.clear()
        server_logger.propagate = True
        server_logger.setLevel(level)
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
    access.setLevel(logging.CRITICAL + 1)
    access.disabled = True


def configure_logging(level: str = "INFO") -> None:
    """Configure JSON logs on stdout. Safe to call more than once."""
    numeric_level = logging.getLevelNamesMapping()[level]
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(SafeFormatter())
    logging.basicConfig(handlers=[handler], level=level, force=True)
    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(max(numeric_level, logging.WARNING))
    _route_server_logs(numeric_level)
    warnings.showwarning = _log_warning
    trace_logger = logging.getLogger("celery.app.trace")
    if not any(isinstance(existing, CeleryTaskLogFilter) for existing in trace_logger.filters):
        trace_logger.addFilter(CeleryTaskLogFilter())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_request_id,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            # Type and location only: exception messages and locals can hold tokens or PII.
            render_safe_exception,
            redact_sensitive,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=False,
    )


def _log_warning(
    message: Warning | str,
    category: type[Warning],
    filename: str,
    lineno: int,
    file: object = None,
    line: str | None = None,
) -> None:
    """Replace ``warnings.showwarning``: stderr text carries absolute paths and source lines."""
    del file, line
    logging.getLogger("py.warnings").warning(
        "%s: %s",
        category.__name__,
        str(message),  # a str: exception objects in arguments are reduced to their type
        extra={"location": f"{_safe_path(filename)}:{lineno}"},
    )
