"""Error envelope shared by every non-2xx API response (ARCHITECTURE §6)."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_context import REQUEST_ID_HEADER, get_request_id, record_error_code


class ErrorBody(BaseModel):
    code: str
    message: str
    retryable: bool
    request_id: str | None


class ErrorEnvelope(BaseModel):
    error: ErrorBody


_STATUS_CODES: dict[int, str] = {
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limited",
    503: "unavailable",
}

# Reused in OpenAPI so clients see the same shape for every failure.
ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    422: {"model": ErrorEnvelope, "description": "Request validation failed"},
    503: {"model": ErrorEnvelope, "description": "A required dependency is unavailable"},
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    retryable: bool = False,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build the envelope with the current request ID, also echoed in ``X-Request-ID``."""
    record_error_code(code)
    request_id = get_request_id()
    envelope = ErrorEnvelope(
        error=ErrorBody(code=code, message=message, retryable=retryable, request_id=request_id)
    )
    out_headers = dict(headers or {})
    if request_id is not None:
        out_headers[REQUEST_ID_HEADER] = request_id
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json"),
        headers=out_headers,
    )


async def _http_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise TypeError("handler registered for StarletteHTTPException only")
    code = _STATUS_CODES.get(exc.status_code, "http_error")
    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "Request failed"
    retryable = exc.status_code in (429, 503)
    return error_response(
        exc.status_code,
        code,
        message,
        retryable=retryable,
        headers=dict(exc.headers) if exc.headers else None,
    )


async def _validation_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise TypeError("handler registered for RequestValidationError only")
    # Deliberately generic: echoing rejected input could leak personal data into responses.
    return error_response(422, "validation_error", "Request validation failed")


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
