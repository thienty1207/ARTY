"""Explanation provider port. Gemini is wired in by a later SPEC; S001 ships only a fake."""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Explanation:
    text: str
    provider: str


class ExplanationProvider(Protocol):
    async def explain(self, evidence_summary: str) -> Explanation:
        """Explain already-measured evidence. Providers never produce measurements."""
        ...


@dataclass(slots=True)
class FakeExplanationProvider:
    """Deterministic stand-in: no network, no cost, records what it was asked."""

    calls: list[str] = field(default_factory=lambda: [])

    async def explain(self, evidence_summary: str) -> Explanation:
        self.calls.append(evidence_summary)
        return Explanation(text="[fake explanation]", provider="fake")
