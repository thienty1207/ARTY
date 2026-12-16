"""A real uvicorn process: nothing sensitive on stdout or stderr, including plain-text lines.

The server runs ``tests.support.probe_app`` (synthetic routes). Its two streams are read from files,
so every byte the process writes is checked, whatever logger or library wrote it.
"""

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests.support.logcheck import assert_clean, json_lines, non_json_lines

pytestmark = pytest.mark.process
BACKEND_DIR = Path(__file__).resolve().parents[2]
FACTORY = "tests.support.probe_app:create_probe_app_from_environment"


@dataclass
class Server:
    port: int
    stdout_file: Path
    stderr_file: Path

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def output(self) -> tuple[str, str]:
        return (
            self.stdout_file.read_text(encoding="utf-8", errors="replace"),
            self.stderr_file.read_text(encoding="utf-8", errors="replace"),
        )


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _start(tmp_path: Path, extra_args: tuple[str, ...]) -> Iterator[Server]:
    port = _free_port()
    stdout_file, stderr_file = tmp_path / "server.out", tmp_path / "server.err"
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("ARTY_")},
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": str(BACKEND_DIR),
    }
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        FACTORY,
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        *extra_args,
    ]
    with stdout_file.open("wb") as out, stderr_file.open("wb") as err:
        process = subprocess.Popen(command, cwd=BACKEND_DIR, env=env, stdout=out, stderr=err)  # noqa: S603
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1).close()
                    break
                except urllib.error.URLError, ConnectionError, TimeoutError:
                    if process.poll() is not None:
                        raise RuntimeError("uvicorn exited before it was ready") from None
                    time.sleep(0.2)
            else:
                raise RuntimeError("uvicorn did not become ready")
            yield Server(port, stdout_file, stderr_file)
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


@pytest.fixture(params=[(), ("--access-log",)], ids=["defaults", "explicit-access-log"])
def server(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Server]:
    """Uvicorn started with its defaults, and again with the access log explicitly requested."""
    yield from _start(tmp_path, request.param)


def _get(url: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def _settle() -> None:
    time.sleep(0.7)  # let the server finish writing after the response


def test_access_log_does_not_print_the_query_string_or_dynamic_path(server: Server) -> None:
    _get(server.url("/healthz?token=FAKE_ACCESS_TOKEN_601"))
    _get(server.url("/probe/users/FAKE_ACCESS_PATH_602?email=fake.access@example.com"))
    _get(server.url("/probe/not-a-route/FAKE_ACCESS_404_603"))
    _settle()
    out, err = server.output()
    fakes = (
        "FAKE_ACCESS_TOKEN_601",
        "FAKE_ACCESS_PATH_602",
        "fake.access@example.com",
        "FAKE_ACCESS_404_603",
    )
    assert_clean(out + err, fakes, where="uvicorn stdout/stderr")
    routes = {line.get("route") for line in json_lines(out) if line["event"] == "request.completed"}
    assert {"/healthz", "/probe/users/{user_id}", "(unmatched)"} <= routes
    assert "GET /healthz" not in out + err, "uvicorn's own access line is still printed"


def test_every_line_the_server_writes_is_json(server: Server) -> None:
    _get(server.url("/healthz"))
    _settle()
    out, err = server.output()
    assert non_json_lines(out + err) == []
    started = [line["event"] for line in json_lines(out + err)]
    assert any("Uvicorn running" in event for event in started)


def test_unhandled_500_over_a_real_server_is_filtered(server: Server) -> None:
    status, body = _get(server.url("/probe/boom?token=FAKE_QUERY_500_606"))
    _settle()
    out, err = server.output()
    assert status == 500
    assert b"FAKE_BOOM_MESSAGE_306" not in body
    assert_clean(
        out + err,
        ("FAKE_QUERY_500_606", "FAKE_BOOM_MESSAGE_306", "FAKE_CAUSE_MESSAGE_305", "FAKE_NOTE_308"),
        where="uvicorn stdout/stderr",
    )
    entries = [line for line in json_lines(out) if line["event"] == "request.unhandled_exception"]
    assert len(entries) == 1 and entries[0]["error_code"] == "internal_error"


def test_failure_after_the_response_started_is_filtered_and_not_swallowed(server: Server) -> None:
    """A BackgroundTask raises after the 200 was sent: one response, filtered log, error kept."""
    with socket.create_connection(("127.0.0.1", server.port), timeout=10) as connection:
        connection.sendall(
            b"GET /probe/background-fail?token=FAKE_QUERY_BG_204 HTTP/1.1\r\n"
            b"Host: x\r\nConnection: close\r\n\r\n"
        )
        raw = b""
        while chunk := connection.recv(65536):
            raw += chunk
    _settle()
    out, err = server.output()

    assert raw.count(b"HTTP/1.1 ") == 1, "a second HTTP response was written"
    assert raw.startswith(b"HTTP/1.1 200")
    assert b"response-sent-before-failure" in raw

    assert_clean(
        out + err,
        ("FAKE_QUERY_BG_204", "FAKE_BACKGROUND_MESSAGE_204", "fake.background@example.com"),
        where="uvicorn stdout/stderr",
    )
    lines = json_lines(out + err)
    ours = [line for line in lines if line["event"] == "request.unhandled_exception"]
    assert len(ours) == 1
    assert ours[0]["response_started"] is True
    assert ours[0]["exc_type"] == "ValueError"
    assert ours[0]["route"] == "/probe/background-fail"
    # uvicorn logs the same failure on its own logger: it must be filtered and still be there.
    server_side = [
        line for line in lines if line.get("logger") == "uvicorn.error" and "exception" in line
    ]
    assert server_side, "the exception was swallowed: uvicorn.error has no entry for it"
    assert server_side[0]["exception"][0]["type"] == "builtins.ValueError"
    assert server_side[0]["exception"][0]["frames"]
