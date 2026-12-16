"""Per-request correlation shared by the response header, error envelope and logs."""

from contextvars import ContextVar
from dataclasses import dataclass

REQUEST_ID_HEADER = "X-Request-ID"


@dataclass
class RequestOutcome:
    """Mutable facts about the current request that the logging middleware reports at the end.

    A shared mutable object (not a ContextVar value) so a change made in a worker thread or a
    nested handler is still visible to the middleware.
    """

    error_code: str | None = None


_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_outcome: ContextVar[RequestOutcome | None] = ContextVar("request_outcome", default=None)


def get_request_id() -> str | None:
    return _request_id.get()


def set_request_id(value: str | None) -> None:
    _request_id.set(value)


def get_outcome() -> RequestOutcome | None:
    return _outcome.get()


def set_outcome(value: RequestOutcome | None) -> None:
    _outcome.set(value)


def record_error_code(code: str) -> None:
    """Remember the public error code of this request (the ``error.code`` in the envelope)."""
    outcome = _outcome.get()
    if outcome is not None:
        outcome.error_code = code
