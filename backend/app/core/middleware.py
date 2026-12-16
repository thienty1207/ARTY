"""Pure-ASGI middleware: assigns ``request_id``, logs the request, converts crashes to 500.

What a request log line may contain: method, status, duration, ``request_id``, the registered
route template (``/users/{user_id}``, never the concrete path), the module that served the route
and the public error code. Paths, query strings and headers are never logged: they carry IDs,
tokens and signed URLs.
"""

import time
import uuid

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response
from app.core.request_context import (
    REQUEST_ID_HEADER,
    RequestOutcome,
    set_outcome,
    set_request_id,
)

_log = structlog.get_logger("arty.request")

# Logged instead of the path when no registered route matched (404, scanners, typos).
UNMATCHED_ROUTE = "(unmatched)"


def _route_fields(scope: Scope) -> dict[str, str]:
    """Route template and serving module, read from what the router stored in ``scope``."""
    route = scope.get("route")
    template = getattr(route, "path", None)
    fields = {"route": template if isinstance(template, str) else UNMATCHED_ROUTE}
    module = getattr(scope.get("endpoint"), "__module__", None)
    if isinstance(module, str):
        fields["module"] = module
    return fields


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always generated server-side so a caller cannot inject values into our logs.
        request_id = str(uuid.uuid4())
        outcome = RequestOutcome()
        set_request_id(request_id)
        set_outcome(outcome)
        scope.setdefault("state", {})["request_id"] = request_id

        started = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_with_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = int(message["status"])
                header_name = REQUEST_ID_HEADER.lower().encode()
                # This middleware is the single source of the header: error handlers also set
                # it, so drop any existing value to avoid "id, id" duplicates.
                headers: list[tuple[bytes, bytes]] = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != header_name
                ]
                headers.append((header_name, request_id.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            outcome.error_code = "internal_error"
            # exc_info is rendered by logging.render_safe_exception: exception types and
            # raise locations only, never the message, notes, source lines or locals.
            _log.error(
                "request.unhandled_exception",
                exc_type=type(exc).__name__,
                error_code=outcome.error_code,
                response_started=response_started,
                **_route_fields(scope),
                exc_info=True,
            )
            if response_started:
                # A second response cannot be sent. Re-raise so the server logs the failure
                # (through the same safe formatter) and closes the connection.
                raise
            status_code = 500
            response = error_response(
                500, "internal_error", "Internal server error", retryable=False
            )
            await response(scope, receive, send)
        finally:
            fields = _route_fields(scope)
            if outcome.error_code is not None:
                fields["error_code"] = outcome.error_code
            _log.info(
                "request.completed",
                method=scope["method"],
                status=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                **fields,
            )
            set_request_id(None)
            set_outcome(None)
