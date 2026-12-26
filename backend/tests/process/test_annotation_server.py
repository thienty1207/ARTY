"""P14-ANNOTATE: the local page and what its server refuses, over real HTTP on this machine."""

import http.client
import json
import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from app.tools.annotation import labels
from app.tools.annotation.server import MAX_BODY, STATIC, AnnotationServer
from app.tools.annotation.session import Session

from tests.support.annotation import JPEG, ONE_KICK, Json, prepared

pytestmark = pytest.mark.process


@pytest.fixture
def server(tmp_path: Path) -> Iterator[AnnotationServer]:
    running = AnnotationServer(Session(prepared(tmp_path), "annotator-a"))
    thread = threading.Thread(target=running.serve_forever, args=(0.02,))
    thread.start()
    yield running
    running.shutdown()
    running.server_close()
    thread.join()


class _AnyClient(http.client.HTTPConnection):
    """Sends an address as it is, also one that a well-behaved client would refuse."""

    def _encode_request(self, request: str) -> bytes:
        return request.encode("latin-1")


def _ask(
    server: AnnotationServer,
    what: str,
    body: Any = None,
    *,
    path: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    port = int(server.server_address[1])
    connection = _AnyClient("127.0.0.1", port, timeout=10)
    sent = {"Host": server.host}
    content = None
    if body is not None:
        content = body if isinstance(body, bytes) else json.dumps(body).encode()
        sent |= {"Origin": f"http://{server.host}", "Content-Type": "application/json"}
    sent |= headers or {}
    try:
        target = path if path is not None else f"/{server.token}/{what}"
        connection.request(
            "GET" if body is None else "POST",
            target,
            content,
            {k: v for k, v in sent.items() if v},
        )
        answer = connection.getresponse()
        return answer.status, {k.lower(): v for k, v in answer.getheaders()}, answer.read()
    finally:
        connection.close()


def _post(server: AnnotationServer, what: str, body: Json) -> tuple[int, Json]:
    status, _, content = _ask(server, what, body)
    return status, json.loads(content)


def test_the_page_comes_from_this_machine_only(server: AnnotationServer) -> None:
    for what, kind in (("", "text/html"), ("app.js", "text/javascript"), ("style.css", "text/css")):
        status, headers, content = _ask(server, what)
        assert status == 200 and headers["content-type"].startswith(kind)
        assert "default-src 'none'" in headers["content-security-policy"]
        assert "unsafe" not in headers["content-security-policy"]
        assert headers["referrer-policy"] == "no-referrer"
        assert headers["cache-control"] == "no-store"
        assert b"https://" not in content
        links = {link for link in re.findall(rb"http://[^\"'\s]+", content)}
        assert links <= {b"http://www.w3.org/2000/svg"}  # the name of SVG, never fetched
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "style=" not in page and not re.search(r"<script(?![^>]*src=)|\son\w+=", page)


def test_the_state_and_the_pictures(server: AnnotationServer) -> None:
    status, _, content = _ask(server, "state")
    state = json.loads(content)
    assert status == 200 and len(state["clip"]["frames"]) == 25
    assert state["draft"]["annotator"] == "annotator-a" and "annotation" not in state["item"]
    status, headers, content = _ask(server, "frames/24")
    assert (status, headers["content-type"], content) == (200, "image/jpeg", JPEG + b"24")
    assert _ask(server, "frames/25")[0] == 404


@pytest.mark.parametrize(
    "what",
    [
        "frames/../facts.json",
        "frames/%2e%2e/facts.json",
        "frames/..%5cfacts.json",
        "frames/000000.jpg",
        "frames/-1",
        "frames/\u0661".encode().decode("latin-1"),
        "../../facts.json",
        "facts.json",
        "draft.json",
        "static/app.js",
        "C:/Windows/win.ini",
        "state?x=1",
        "frames/",
        "app.js/",
    ],
)
def test_no_address_reaches_a_file(server: AnnotationServer, what: str) -> None:
    status, _, content = _ask(server, what)
    assert (status, json.loads(content)) == (404, {"error": "not_found"})


def test_without_the_secret_there_is_nothing(server: AnnotationServer) -> None:
    wrong = "x" * len(server.token)
    for path in ("/", "/state", f"/{wrong}/state", f"/{server.token}", "//state", "/é/state"):
        safe = path.encode().decode("latin-1")
        assert _ask(server, "", path=safe)[0] == 404, path
    assert _ask(server, "", {"type": "x"}, path=f"/{wrong}/edit")[0] == 404
    assert len(server.token) >= 43


@pytest.mark.parametrize("host", ["localhost", "evil.example", "127.0.0.1", "[::1]"])
def test_another_name_for_this_machine_is_refused(server: AnnotationServer, host: str) -> None:
    port = server.server_address[1]
    for name in {host, f"{host}:{port}"} - {server.host}:
        assert _ask(server, "state", headers={"Host": name})[0] == 403
        assert _ask(server, "undo", {}, headers={"Host": name})[0] == 403


@pytest.mark.parametrize(
    "origin", ["", "null", "http://evil.example", "http://localhost", "https://{host}"]
)
def test_a_change_comes_from_the_page_itself(server: AnnotationServer, origin: str) -> None:
    sent = {"Origin": origin.replace("{host}", server.host)}
    status, _, content = _ask(
        server, "edit", {"type": "set_action", "value": "one_kick"}, headers=sent
    )
    assert (status, json.loads(content)) == (403, {"error": "origin"})
    assert server.session.draft["action"] == "not_stated"


@pytest.mark.parametrize(
    ("body", "headers", "status"),
    [
        (b"{" + b" " * MAX_BODY + b"}", {}, 413),
        (b" " * 900_000, {}, 413),
        (b"{}", {"Content-Type": "text/plain"}, 415),
        (b"{}", {"Content-Type": "application/x-www-form-urlencoded"}, 415),
        (b"not json", {}, 400),
        (b"[]", {}, 400),
        (b'{"type": NaN}', {}, 400),
        (b"[" * 16_000, {}, 400),
        (b"\xff\xfe", {}, 400),
        (b"{}", {"Content-Length": "abc"}, 411),
    ],
)
def test_only_small_json_is_read(
    server: AnnotationServer, body: bytes, headers: dict[str, str], status: int
) -> None:
    assert _ask(server, "edit", body, headers=headers)[0] == status
    assert server.session.state()["can_undo"] == 0


def test_only_get_and_post_exist(server: AnnotationServer) -> None:
    connection = http.client.HTTPConnection("127.0.0.1", int(server.server_address[1]), timeout=10)
    connection.request("DELETE", f"/{server.token}/state")
    answer = connection.getresponse()
    assert (answer.status, json.loads(answer.read())) == (501, {"error": "failed"})
    connection.close()


@pytest.mark.parametrize("address", ["0.0.0.0", "", "localhost", "192.168.1.5", "::1"])  # noqa: S104
def test_it_listens_on_this_machine_only(tmp_path: Path, address: str) -> None:
    session = Session(prepared(tmp_path), "annotator-a")
    with pytest.raises(ValueError, match=r"only listens on 127\.0\.0\.1"):
        AnnotationServer(session, address=address)


def test_a_click_becomes_a_point_of_the_picture(server: AnnotationServer) -> None:
    # The 200x100 picture in a 400x400 stage: scale 2, 100 px of bar above. (150, 250) is (75, 75).
    click: Json = {
        "type": "click",
        "frame": 2,
        "landmark": "left_knee",
        "uncertainty_px": 2,
        "stage": {"x": 150, "y": 250, "width": 400, "height": 400},
        "view": {"x": 0, "y": 0, "width": 200, "height": 100},
    }
    status, answer = _post(server, "edit", click)
    assert status == 200
    spot = {"x": 0.375, "y": 0.75, "uncertainty_px": 2}
    assert answer["state"]["draft"]["points"] == {"2": {"left_knee": spot}}
    beside = click | {"stage": click["stage"] | {"y": 50}}
    assert _post(server, "edit", beside) == (422, {"error": "outside_picture"})
    for broken in ({"stage": None}, {"view": click["view"] | {"width": 0}}, {"stage": {"x": 1}}):
        assert _post(server, "edit", click | broken) == (422, {"error": "invalid_value"})
    status, answer = _post(server, "undo", {})
    assert answer["state"]["draft"]["points"] == {} and answer["state"]["can_undo"] == 0
    assert _post(server, "undo", {}) == (422, {"error": "nothing_to_undo"})


def test_a_person_labels_and_exports_over_http(server: AnnotationServer) -> None:
    assert _post(server, "export", {}) == (422, {"error": "not_valid"})
    for edit in ONE_KICK:
        status, answer = _post(server, "edit", edit)
        assert status == 200
    assert answer["state"]["problems"] == []
    status, answer = _post(server, "export", {})
    assert status == 200 and answer["exported"]["version"] == 1
    assert answer["exported"]["files"]["dataset"] == "syn-clip.annotator-a.v1.dataset.json"
    assert _post(server, "nothing", {})[0] == 404


def test_a_full_disk_is_an_answer_and_keeps_the_draft(
    server: AnnotationServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(_source: Any, _target: Any) -> None:
        raise OSError("no space left at a private path")

    monkeypatch.setattr("app.tools.annotation.session.os.replace", full)
    edit = {"type": "set_action", "value": "one_kick"}
    assert _post(server, "edit", edit) == (500, {"error": "storage_failed"})
    assert server.session.draft["action"] == "not_stated"


def test_the_page_has_words_for_every_code_and_choice() -> None:
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    others = ("draft_changed_elsewhere", "nothing_to_undo", "not_valid", "storage_failed")
    wanted = {
        *labels.EDIT_ERRORS,
        *labels.PROBLEMS,
        *labels.NO_ANGLE,
        *labels.PHASES,
        *labels.ACTIONS,
        *labels.LANDMARKS,
        *labels.METRIC_POINTS,
        *others,
    }
    missing = {code for code in wanted if not re.search(rf"^\s*{code}: \"", script, re.MULTILINE)}
    assert not missing
    # Each edit the rules know can be made from the page (a click places the point).
    for edit in set(labels.EDITS) - {"place_point"} | {"click"}:
        assert f'"{edit}"' in script, edit


def test_every_element_the_script_uses_is_on_the_page() -> None:
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'\$\("([a-z0-9-]+)"\)', script))
    assert used and used <= set(re.findall(r'id="([a-z0-9-]+)"', page))
