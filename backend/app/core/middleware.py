"""Pure-ASGI middleware: assigns ``request_id``, logs the request, converts crashes to 500."""

import time
import uuid

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response
from app.core.request_context import REQUEST_ID_HEADER, set_request_id

_log = structlog.get_logger("arty.request")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Always generated server-side so a caller cannot inject values into our logs.
        request_id = str(uuid.uuid4())
        set_request_id(request_id)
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
            # exc_info is rendered by logging.render_safe_exception: exception types and
            # raise locations only, never the message, notes, source lines or locals.
            _log.error(
                "request.unhandled_exception",
                exc_type=type(exc).__name__,
                exc_info=True,
            )
            if response_started:
                raise
            status_code = 500
            response = error_response(
                500, "internal_error", "Internal server error", retryable=False
            )
            await response(scope, receive, send)
        finally:
            _log.info(
                "request.completed",
                method=scope["method"],
                # Path only: query strings can carry tokens or signed URLs.
                path=scope["path"],
                status=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
            )
            set_request_id(None)
