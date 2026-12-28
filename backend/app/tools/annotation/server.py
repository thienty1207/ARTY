"""Serves one annotator's session to a browser on this machine. Standard library only.

Listens on 127.0.0.1 and nowhere else. Every address starts with a secret made at the start, the
``Host`` has to be the address it listens on (another site's name that resolves here is refused),
and a change has to come from the page itself. A picture is asked for by number; no part of an
address becomes a path.
"""

import json
import re
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from app.tools.annotation.geometry import (
    Box,
    Edges,
    click_to_picture,
    moved_box,
    new_box,
    resized_box,
)
from app.tools.annotation.labels import Json, LabelError
from app.tools.annotation.session import Session

ADDRESS = "127.0.0.1"
MAX_BODY = 16 * 1024
LEAST_LENGTH = 1e-3  # px of a stage or a view: no screen has less, and dividing by it is safe
HANDLES = ("new", "move", "n", "s", "e", "w", "ne", "nw", "se", "sw")  # what a drag holds
STATIC = Path(__file__).parent / "static"
PAGE = {
    "": ("index.html", "text/html; charset=utf-8"),
    "app.js": ("app.js", "text/javascript; charset=utf-8"),
    "style.css": ("style.css", "text/css; charset=utf-8"),
}
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class Refused(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status, self.code = status, code


def _not_a_number(text: str) -> Any:
    raise ValueError(text)


def _numbers(value: Any, names: tuple[str, ...]) -> list[float]:
    given = [value[name] for name in names]
    if not all(type(n) in (int, float) and abs(n) < 1e6 for n in given):
        raise ValueError("not a coordinate")
    return given


def _seen(edit: Json) -> tuple[tuple[float, float], Box]:
    """The stage and the visible part of the picture, as the page had them."""
    stage = _numbers(edit["stage"], ("width", "height"))
    view = Box(*_numbers(edit["view"], ("x", "y", "width", "height")))
    if min(*stage, view.width, view.height) < LEAST_LENGTH:
        raise ValueError("no area")
    return (stage[0], stage[1]), view


def _spot(value: Any) -> tuple[float, float]:
    x, y = _numbers(value, ("x", "y"))
    return x, y


def _size(session: Session) -> tuple[int, int]:
    return session.clip["width"], session.clip["height"]


def place_click(session: Session, edit: Json) -> Json:
    """A click as the page saw it -> the point it means. The page never works out a coordinate."""
    try:
        click, (stage, view) = _spot(edit["stage"]), _seen(edit)
    except (KeyError, TypeError, ValueError) as error:
        raise LabelError("invalid_value") from error
    spot = click_to_picture(click, stage, view, _size(session))
    if spot is None:
        raise LabelError("outside_picture")
    kept = {k: v for k, v in edit.items() if k not in ("stage", "view")}
    return kept | {"type": "place_point", "x": spot[0], "y": spot[1]}


def place_drag(session: Session, edit: Json) -> Json:
    """A drag as the page saw it -> the performer's box it means.

    ``new`` draws one. ``move`` and the handles change the one in the draft, not one the page sends.
    """
    handle = edit.get("handle")
    if not isinstance(handle, str) or handle not in HANDLES:
        raise LabelError("invalid_value")
    try:
        start, end, (stage, view) = _spot(edit["from"]), _spot(edit["to"]), _seen(edit)
    except (KeyError, TypeError, ValueError) as error:
        raise LabelError("invalid_value") from error
    seen = (start, end, stage, view, _size(session))
    if handle == "new":
        box = new_box(*seen)
        if box is None:
            raise LabelError("outside_picture")
    else:
        mark = session.draft["performer"].get(str(edit.get("frame")), {})
        if "box" not in mark:
            raise LabelError("nothing_there")
        box = Edges(**mark["box"])
        box = moved_box(box, *seen) if handle == "move" else resized_box(box, handle, *seen)
    kept = {k: edit.get(k) for k in ("frame", "uncertainty_px")}
    return kept | {"type": "set_performer_box"} | box._asdict()


# What the page sends about the screen -> the edit it means.
FROM_THE_SCREEN = {"click": place_click, "drag_performer": place_drag}


class AnnotationServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64  # the page asks for all pictures at once
    allow_reuse_address = False  # Windows would let a second program share the port

    def __init__(self, session: Session, port: int = 0, address: str = ADDRESS) -> None:
        if address != ADDRESS:
            raise ValueError("this tool only listens on 127.0.0.1")
        self.session = session
        self.token = secrets.token_urlsafe(32)
        super().__init__((address, port), Handler)
        self.host = f"{ADDRESS}:{self.server_address[1]}"
        self.url = f"http://{self.host}/{self.token}/"

    def handle_error(self, request: Any, client_address: Any) -> None:
        """A browser that closes a connection early is not worth a traceback."""
        if not isinstance(sys.exception(), ConnectionError | TimeoutError):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: AnnotationServer  # pyright: ignore[reportIncompatibleVariableOverride]
    server_version = "arty-annotation"
    sys_version = ""
    timeout = 15

    def log_message(self, format: str, *args: Any) -> None:
        """Nothing is logged: every address holds the secret."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._json({"error": "bad_request" if code < 500 else "failed"}, code)

    def _send(self, content: bytes, kind: str, status: int = 200) -> None:
        self.send_response(status)
        for name, value in HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)

    def _json(self, value: Any, status: int = 200) -> None:
        self._send(json.dumps(value).encode(), "application/json; charset=utf-8", status)

    def _what(self) -> str:
        """The part of the address after the secret."""
        if self.headers.get_all("Host") != [self.server.host]:
            raise Refused(403, "host")
        token, slash, rest = self.path.removeprefix("/").partition("/")
        if not slash or not secrets.compare_digest(token.encode(), self.server.token.encode()):
            raise Refused(404, "not_found")
        return rest

    def _answer(self, respond: Any) -> None:
        try:
            respond()
        except Refused as error:
            self._json({"error": error.code}, error.status)
        except LabelError as error:
            self._json({"error": error.code}, 422)
        except OSError as error:
            if isinstance(error, ConnectionError | TimeoutError):
                raise
            self._json({"error": "storage_failed"}, 500)

    def do_GET(self) -> None:
        self._answer(self._get)

    def _get(self) -> None:
        what = self._what()
        session = self.server.session
        if what in PAGE:
            name, kind = PAGE[what]
            self._send((STATIC / name).read_bytes(), kind)
        elif what == "state":
            self._json(session.state())
        elif re.fullmatch(r"frames/[0-9]{1,6}", what):
            picture = session.frame(int(what.removeprefix("frames/")))
            if picture is None:
                raise Refused(404, "not_found")
            self._send(picture, "image/jpeg")
        else:
            raise Refused(404, "not_found")

    def do_POST(self) -> None:
        self._answer(self._post)

    def _body(self) -> Json:
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,12}", length) or "Transfer-Encoding" in self.headers:
            raise Refused(411, "length_required")
        if int(length) > MAX_BODY:
            left = min(int(length), 1024 * 1024)  # taken in, or the browser misses the answer
            while left > 0 and (part := self.rfile.read1(min(left, 65536))):
                left -= len(part)
            raise Refused(413, "too_large")
        content = self.rfile.read(int(length))
        if self.headers.get_content_type() != "application/json":
            raise Refused(415, "not_json")
        try:
            value = json.loads(content, parse_constant=_not_a_number)
        except (ValueError, RecursionError) as error:
            raise Refused(400, "not_json") from error
        if not isinstance(value, dict):
            raise Refused(400, "not_json")
        return value  # pyright: ignore[reportUnknownVariableType]

    def _post(self) -> None:
        what = self._what()
        if self.headers.get_all("Origin") != [f"http://{self.server.host}"]:
            raise Refused(403, "origin")
        body = self._body()
        session = self.server.session
        exported = None
        if what == "edit":
            place = FROM_THE_SCREEN.get(str(body.get("type")))
            session.edit(place(session, body) if place else body)
        elif what == "undo":
            session.undo()
        elif what == "export":
            exported = session.export()
        else:
            raise Refused(404, "not_found")
        self._json({"state": session.state(), "exported": exported})
