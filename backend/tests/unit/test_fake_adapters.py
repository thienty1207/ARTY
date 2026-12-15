import socket

import pytest
from app.modules.auth.ports import FakeSessionVerifier
from app.modules.coaching.ports import FakeExplanationProvider


async def test_fake_session_accepts_only_the_synthetic_token() -> None:
    verifier = FakeSessionVerifier()
    identity = await verifier.verify(FakeSessionVerifier.FAKE_TOKEN)
    assert identity is not None
    assert identity.user_id == FakeSessionVerifier.FAKE_USER_ID
    assert await verifier.verify("anything-else") is None


async def test_fake_explanation_is_deterministic_and_records_calls() -> None:
    provider = FakeExplanationProvider()
    first = await provider.explain("knee flexion 92 deg")
    second = await provider.explain("knee flexion 92 deg")
    assert first == second
    assert first.provider == "fake"
    assert provider.calls == ["knee flexion 92 deg", "knee flexion 92 deg"]


def test_unit_tests_cannot_open_network_connections() -> None:
    """S001-T02: guards that fake-adapter tests cannot reach a paid or real service."""
    with pytest.raises(RuntimeError, match="Network access is blocked"):
        socket.create_connection(("example.com", 443))
