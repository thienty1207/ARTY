"""Structlog configuration with request correlation and sensitive-data redaction."""

import json
import logging
import re
import sys
import traceback
from collections.abc import MutableMapping, Sequence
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


class SafeFormatter(logging.Formatter):
    """Standard-library records (uvicorn, Celery, libraries) get the same exception treatment."""

    def formatException(
        self,
        ei: tuple[type[BaseException], BaseException, TracebackType | None]
        | tuple[None, None, None],
    ) -> str:
        exc = ei[1]
        if exc is None:
            return ""
        return json.dumps(safe_exception_chain(exc), separators=(",", ":"))


def add_request_id(_logger: object, _method: str, event_dict: EventDict) -> EventDict:
    request_id = get_request_id()
    if request_id is not None:
        event_dict.setdefault("request_id", request_id)
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    """Configure JSON logs on stdout. Safe to call more than once."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(SafeFormatter("%(message)s"))
    logging.basicConfig(handlers=[handler], level=level, force=True)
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
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=False,
    )
