"""The rule of S4 (prompt19-speed-criteria.json, ``after_the_first_three``): which pictures away
from the mark the model does not look at. The expected pictures are worked out by hand from its
words."""

import json
import os
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from random import Random
from types import SimpleNamespace
from typing import Any

import pytest
from app.modules.pose.ports import DecodedFrame

from tests.support import sampling

AWAY: dict[str, Any] = {
    "mark_ms": None,
    "choices_ms": (),
    "last_look_ms": 0,
    "followed_surely": True,
}


def at_rate(fps: float, count: int) -> list[int]:
    return [round(i * 1000 / fps) for i in range(count)]


@pytest.mark.parametrize(
    ("fps", "looked_at"),
    [
        (24, [0, 1, 2, 3, 4, 5, 6, 7, 8]),
        (25, [0, 1, 2, 3, 4, 5, 6, 7, 8]),
        (30, [0, 2, 4, 6, 8]),
        (50, [0, 3, 6, 8]),
        (60, [0, 4, 8]),
    ],
)
def test_the_looks_of_each_rate_by_hand(fps: float, looked_at: list[int]) -> None:
    """60: 0, 67, 133 ms. 50: three steps of 20 ms, a fourth would be 80. 24 and 25: two steps are
    83 and 80 ms, so every picture. The last picture is always looked at."""
    assert sampling.looked_at(at_rate(fps, 9), mark_ms=None) == looked_at


def test_uneven_times_by_hand() -> None:
    """0 -> 60 (67 is allowed, 90 is not) -> 90 (160 is too far) -> 160 -> 227 exactly 67 later."""
    times = [0, 20, 60, 90, 160, 200, 227, 300]
    assert sampling.looked_at(times, mark_ms=None) == [0, 2, 3, 4, 6, 7]


@pytest.mark.parametrize(
    ("at_ms", "looks"), [(6999, False), (7000, True), (10000, True), (11500, True), (11501, False)]
)
def test_the_window_of_the_mark_holds_its_ends(at_ms: int, looks: bool) -> None:
    given = AWAY | {"mark_ms": 10000, "last_look_ms": at_ms - 20}
    assert sampling.looks_at(at_ms, at_ms + 20, **given) is looks


@pytest.mark.parametrize(
    "changed",
    [
        {"last_look_ms": None},
        {"followed_surely": False},
        {"choices_ms": (5, 20)},
        {"next_ms": None},
        {"next_ms": 68},
    ],
    ids=["first picture", "not sure of him", "somebody chose on it", "last picture", "too far"],
)
def test_each_reason_to_look_is_enough(changed: dict[str, Any]) -> None:
    given = {"at_ms": 20, "next_ms": 67, **AWAY}
    assert sampling.looks_at(**given) is False
    assert sampling.looks_at(**(given | changed)) is True


def test_no_two_looks_are_further_apart_than_allowed_unless_the_video_is() -> None:
    random = Random(19)  # noqa: S311 - a test
    for _ in range(300):
        times = [0]
        for _ in range(random.randint(1, 120)):
            times.append(times[-1] + random.choice((1, 8, 17, 33, 34, 40, 67, 68, 150)))
        mark = random.choice([None, random.randint(0, times[-1])])
        kept = sampling.looked_at(times, mark_ms=mark)
        assert kept[0] == 0 and kept[-1] == len(times) - 1
        for a, b in pairwise(kept):
            assert b == a + 1 or times[b] - times[a] <= 67
        if mark is not None:
            near = [i for i, t in enumerate(times) if mark - 3000 <= t <= mark + 1500]
            assert set(near) <= set(kept)


class Video:
    decoder, display_size = "the decoder", (100, 200)

    def __init__(self, times: Sequence[int | None]) -> None:
        self.times = times

    def frames(self) -> Any:
        return (DecodedFrame(at, None) for at in self.times)


def run(times: Sequence[int | None], states: dict[int, str], choices: Sequence[int] = (0,)) -> Any:
    """What a follower that is ``following`` except at the times of ``states`` is given."""
    follower: Any = SimpleNamespace(trace=[])
    fewer = sampling.FewerLooks(Video(times), follower, choices)
    given: list[int | None] = []
    for frame in fewer.frames():
        given.append(frame.source_pts_ms)
        state = states.get(frame.source_pts_ms or 0, "following")
        follower.trace.append(SimpleNamespace(state=state))
    return given, fewer


def test_the_follower_decides_inside_the_loop() -> None:
    """Lost sight of on 67: the next pictures are looked at until he is sure again on 133."""
    times = at_rate(30, 10)  # 0 33 67 100 133 167 200 233 267 300
    given, fewer = run(times, {67: "unsure", 100: "provisional"})
    assert given == [0, 67, 100, 133, 200, 267, 300]
    assert fewer.looks() == {"decoded": 10, "looked_at": [0, 2, 3, 4, 6, 8, 9]}
    assert (fewer.decoder, fewer.display_size) == ("the decoder", (100, 200))


def test_choices_count_from_the_first_picture_as_the_engine_counts() -> None:
    times = [1000 + t for t in at_rate(30, 7)]
    assert run(times, {}, [0, 100])[0] == [1000, 1067, 1100, 1167, 1200]


def test_a_picture_without_a_usable_time_is_handed_on_and_hides_nothing() -> None:
    """The engine has to say why it is not read, and must see the good time before it."""
    given, _ = run([0, 20, 40, None, 60, 50, 80, 100, 120, 140], {})
    assert given == [0, 40, None, 60, 50, 120, 140]


def test_the_numbers_are_those_of_the_criteria() -> None:
    here = Path(__file__).resolve().parents[3] / "tests/evidence/SPEC-003"
    evidence = Path(os.environ.get("ARTY_EVIDENCE", here))
    criteria = evidence / "benchmarks/prompt19-speed-criteria.json"
    rule = json.loads(criteria.read_text(encoding="utf-8"))["after_the_first_three"]["S4"]
    assert f"more than {sampling.BEFORE_MS} ms before or {sampling.AFTER_MS} ms after" in rule
    assert f"at most {sampling.GAP_MS} ms after the last one" in rule


def test_the_truth_of_a_result_is_that_of_its_looks() -> None:
    rows = [{"time_ms": t} for t in (0, 33, 67)]
    assert sampling.rows_of({}, rows) is rows
    looks = {"decoded": 3, "looked_at": [0, 2]}
    assert sampling.rows_of({"looks": looks}, rows) == [rows[0], rows[2]]
    with pytest.raises(ValueError, match="decoded"):
        sampling.rows_of({"looks": looks | {"decoded": 4}}, rows)
