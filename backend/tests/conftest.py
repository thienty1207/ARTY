"""Shared fixtures. Unit tests are blocked from opening network sockets (see ``no_network``)."""

import socket
from collections.abc import Iterator
from typing import Any

import pytest


@pytest.fixture(autouse=True)
def no_network(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Unit tests must never reach a real service (S001-T02).

    Integration tests may use localhost. ``socket.socketpair`` is the one exception: on Windows
    the stdlib builds it from a loopback connect that every asyncio event loop needs.
    """
    if (
        request.node.get_closest_marker("integration") is not None
        or request.node.get_closest_marker("process") is not None
    ):
        yield
        return

    real_connect = socket.socket.connect
    real_socketpair = socket.socketpair
    in_socketpair = False

    def guarded_connect(self: socket.socket, address: Any) -> None:
        if in_socketpair:
            real_connect(self, address)
            return
        raise RuntimeError("Network access is blocked in unit tests")

    def guarded_create_connection(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("Network access is blocked in unit tests")

    def allowed_socketpair(*args: Any, **kwargs: Any) -> tuple[socket.socket, socket.socket]:
        nonlocal in_socketpair
        in_socketpair = True
        try:
            return real_socketpair(*args, **kwargs)
        finally:
            in_socketpair = False

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create_connection)
    monkeypatch.setattr(socket, "socketpair", allowed_socketpair)
    yield


def pytest_collection_finish(session: pytest.Session) -> None:
    """Stop before the first test when integration tests would run against a non-sandbox target.

    Integration tests run migrations down to ``base`` and flush queues. They are allowed only
    against the disposable stack of ``compose.test.yaml`` (``scripts/test_backend.py``), verified
    by ``app.core.safety`` through the sandbox marker, never by a name or one variable.
    """
    if not any(item.get_closest_marker("integration") is not None for item in session.items):
        return
    from app.core.config import Settings
    from app.core.safety import UnsafeTargetError, require_disposable_stack

    try:
        require_disposable_stack(Settings())
    except UnsafeTargetError as exc:
        pytest.exit(
            f"Refusing to run integration tests: {exc}. They need the disposable stack: run "
            "`python scripts/test_backend.py` from the repository root, or deselect them with "
            '`-m "not integration"`. No test was run and no data was touched.',
            returncode=2,
        )
