"""Candidate S4 of prompt19-speed-criteria.json: away from the mark the model looks at fewer
pictures. An experiment: nothing in the app uses it.

Every picture is decoded and keeps its own time. ``looks_at`` decides for one picture, from times
that the video states and from what the last look showed; it knows no rate. A picture that is not
looked at is no observation: it is in no result, and a result says how many were decoded and which
were looked at. Standard library only, because the container of ``select_run`` imports it.
"""

import hashlib
from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from typing import Any

BEFORE_MS = 3000
AFTER_MS = 1500
GAP_MS = 67


def looks_at(
    at_ms: int,
    next_ms: int | None,
    *,
    mark_ms: int | None,
    choices_ms: Sequence[int],
    last_look_ms: int | None,
    followed_surely: bool,
) -> bool:
    """Whether the model looks at the picture of ``at_ms``.

    ``next_ms``: the time of the picture after it, None when there is none or it has no usable time.
    ``last_look_ms``: None before the first look. All times count from the first picture."""
    if last_look_ms is None or next_ms is None or not followed_surely:
        return True
    if mark_ms is not None and mark_ms - BEFORE_MS <= at_ms <= mark_ms + AFTER_MS:
        return True
    return at_ms in choices_ms or next_ms - last_look_ms > GAP_MS


def looked_at(
    times_ms: Sequence[int],
    *,
    mark_ms: int | None,
    choices_ms: Sequence[int] = (),
    followed_surely: Callable[[int], bool] = lambda _: True,
) -> list[int]:
    """The places of the pictures looked at. ``followed_surely`` is asked about the last look."""
    kept: list[int] = []
    for i, now in enumerate(times_ms):
        if looks_at(
            now,
            times_ms[i + 1] if i + 1 < len(times_ms) else None,
            mark_ms=mark_ms,
            choices_ms=choices_ms,
            last_look_ms=times_ms[kept[-1]] if kept else None,
            followed_surely=bool(kept) and followed_surely(kept[-1]),
        ):
            kept.append(i)
    return kept


class FewerLooks:
    """The pictures of ``source`` that are looked at, in a clip without a mark. ``follower`` is the
    ``SelectedSubject`` that gets them: its last step says whether he was followed surely, so a
    picture is decided on only after the one before it was answered."""

    def __init__(self, source: Any, follower: Any, choices_ms: Sequence[int]) -> None:
        self._source, self._follower, self._choices = source, follower, tuple(choices_ms)
        self.decoder, self.display_size = source.decoder, source.display_size
        self._decoded = 0
        self._looked_at: list[int] = []

    def frames(self) -> Generator[Any]:
        coming = iter(self._source.frames())
        now = next(coming, None)
        origin: int | None = None
        previous = last_look = None
        while now is not None:
            then, raw = next(coming, None), now.source_pts_ms
            place, self._decoded = self._decoded, self._decoded + 1
            origin = raw if origin is None else origin
            if raw is None or origin is None or (previous is not None and raw <= previous):
                look = True  # the engine does not read it, and says why
            else:
                previous = raw
                after = None if then is None else then.source_pts_ms
                trace = self._follower.trace
                look = looks_at(
                    raw - origin,
                    after - origin if after is not None and after > raw else None,
                    mark_ms=None,
                    choices_ms=self._choices,
                    last_look_ms=last_look,
                    followed_surely=bool(trace) and trace[-1].state == "following",
                )
                last_look = raw - origin if look else last_look
            if look:
                self._looked_at.append(place)
                yield now
            now = then

    def looks(self) -> dict[str, Any]:
        """``looked_at``: places among the decoded pictures, from 0."""
        return {"decoded": self._decoded, "looked_at": self._looked_at}


def stamp() -> dict[str, Any]:
    """What a result says of the rate it was made at, beside its method (W39)."""
    code = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return {
        "rule": "fewer_looks_away_from_the_mark",
        "gap_ms": GAP_MS,
        "code_sha256": hashlib.sha256(code).hexdigest(),
    }


def rows_of(content: dict[str, Any], rows: Sequence[Any]) -> Sequence[Any]:
    """The truth of the pictures that a result is about: all, unless it says which it looked at."""
    looks = content.get("looks")
    if looks is None:
        return rows
    if looks["decoded"] != len(rows):
        raise ValueError(f"{looks['decoded']} decoded pictures for {len(rows)}")
    return [rows[i] for i in looks["looked_at"]]
