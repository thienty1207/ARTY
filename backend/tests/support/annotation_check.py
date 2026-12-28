"""A second implementation of how two people's performer marks are compared.

Written from section 6 of ``tests/evidence/SPEC-003/subject/prompt16-performer-contract.md``
alone, before the product's comparison was read:

* the frames both people marked are compared on state, the three questions, and the
  overlap of the boxes against a limit the person running the command states;
* a frame only one person marked, or that either marked ``unknown``, is not compared;
* with no frame compared there is not enough data;
* swapping A and B gives the same answer.

It takes plain values and imports nothing from the product.
"""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
from typing import NamedTuple

QUESTIONS = ("occluded", "truncated", "overlapped")


class Mark(NamedTuple):
    state: str
    box: tuple[float, float, float, float] | None = None
    answers: tuple[bool, bool, bool] | None = None


class Frame(NamedTuple):
    compared: bool
    overlap: Fraction | None
    differs: frozenset[str]  # "state", "overlap" or a question


def area(left: Fraction, top: Fraction, right: Fraction, bottom: Fraction) -> Fraction:
    return max(Fraction(0), right - left) * max(Fraction(0), bottom - top)


def overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> Fraction:
    """Intersection over union of two rectangles, exact for the numbers as they are written, so
    that a box pair lying on the limit is not decided by rounding."""
    one, two = ([Fraction(repr(float(v))) for v in box] for box in (a, b))
    inner = area(max(one[0], two[0]), max(one[1], two[1]), min(one[2], two[2]), min(one[3], two[3]))
    return inner / (area(*one) + area(*two) - inner)


def frame(a: Mark | None, b: Mark | None, limit: float) -> Frame:
    if a is None or b is None or "unknown" in (a.state, b.state):
        return Frame(False, None, frozenset())
    if a.state != b.state:
        return Frame(True, None, frozenset({"state"}))
    if a.state != "visible":
        return Frame(True, None, frozenset())
    assert a.box is not None and b.box is not None
    assert a.answers is not None and b.answers is not None
    value = overlap(a.box, b.box)
    differs = {name for name, x, y in zip(QUESTIONS, a.answers, b.answers, strict=True) if x != y}
    if value < Fraction(repr(float(limit))):
        differs.add("overlap")
    return Frame(True, value, frozenset(differs))


def compare(
    a: Mapping[int, Mark], b: Mapping[int, Mark], limit: float
) -> tuple[str, dict[int, Frame]]:
    frames = {time: frame(a.get(time), b.get(time), limit) for time in sorted({*a, *b})}
    compared = [each for each in frames.values() if each.compared]
    if not compared:
        return "insufficient_data", frames
    if any(each.differs for each in compared):
        return "disagree", frames
    return "agree", frames
