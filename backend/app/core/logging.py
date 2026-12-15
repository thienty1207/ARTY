"""Structlog configuration with request correlation and sensitive-data redaction."""

import logging
import re
import sys
from collections.abc import MutableMapping, Sequence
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


def add_request_id(_logger: object, _method: str, event_dict: EventDict) -> EventDict:
    request_id = get_request_id()
    if request_id is not None:
        event_dict.setdefault("request_id", request_id)
    return event_dict


def configure_logging(level: str = "INFO") -> None:
    """Configure JSON logs on stdout. Safe to call more than once."""
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level, force=True)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            add_request_id,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            # Never serialise local variables: they can hold tokens or personal data.
            structlog.processors.ExceptionRenderer(
                structlog.tracebacks.ExceptionDictTransformer(show_locals=False)
            ),
            redact_sensitive,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=False,
    )
