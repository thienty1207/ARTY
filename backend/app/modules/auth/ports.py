"""ARTY session port (ADR-021). S001 ships only a fake; real sessions arrive in S007."""

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class SessionIdentity:
    user_id: uuid.UUID


class SessionVerifier(Protocol):
    async def verify(self, bearer_token: str) -> SessionIdentity | None:
        """Return the identity for a valid, unrevoked token, otherwise ``None``."""
        ...


class FakeSessionVerifier:
    """Accepts a fixed synthetic token. Never touches the network or a database."""

    FAKE_TOKEN = "fake-session-token"  # noqa: S105 - public synthetic value, not a secret
    FAKE_USER_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")

    async def verify(self, bearer_token: str) -> SessionIdentity | None:
        if bearer_token == self.FAKE_TOKEN:
            return SessionIdentity(user_id=self.FAKE_USER_ID)
        return None
