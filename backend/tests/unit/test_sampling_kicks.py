"""What S4 (``sampling``) leaves as it was around the mark of a kick, and what it does not. The
comparison itself is tried on recordings that differ in one known way."""

import pytest

pytest.importorskip("numpy")  # the engine of the joints

from tests.support import sampling
from tests.support import sampling_kicks as s

SCENES = {(one.base, one.movement): one for one in s.scenes() if one.leg == "right"}


def both(base: str, movement: str, rate: str) -> dict[str, object]:
    scene = SCENES[base, movement]
    times = s.times_at(rate)
    mark = min(times, key=lambda t: abs(t - scene.marks_ms[0]))
    pose = s.recorded(scene.motion, times, None)
    fewer = s.thinned(pose, mark)
    assert len(fewer.frames) < 0.75 * len(pose.frames)
    full, less = (s.answers(one, mark)["engine"] for one in (pose, fewer))
    assert full.kicking_side.side == "right"
    assert full.contact.motion_check == "supported"
    return s.differences(full, less)


@pytest.mark.parametrize("rate", ["30", "60", "uneven"])
def test_the_engine_measures_a_kick_after_a_stand_the_same(rate: str) -> None:
    found = both("standing", "step and kick", rate)
    assert found["near_the_mark"] == []
    start = found["approach_start_ms"]
    assert isinstance(start, int) and start <= s.START_MS
    assert s.breaks(found) == []


def test_the_median_of_a_long_approach_moves_more_than_the_criterion_allows() -> None:
    """He runs from the first picture on: most of the approach is looked at half as often."""
    found = both("running", "shot", "30")
    assert found["near_the_mark"] == []
    assert s.breaks(found) == ["approach medians"]


def test_pictures_skipped_inside_the_window_are_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sampling, "BEFORE_MS", 0)
    monkeypatch.setattr(sampling, "AFTER_MS", 0)
    assert "near the mark" in s.breaks(both("standing", "step and kick", "30"))


def test_a_clip_of_24_pictures_a_second_is_left_as_it_is() -> None:
    pose = s.recorded(SCENES["standing", "shot"].motion, s.times_at("24")[:48], None)
    assert s.thinned(pose, None) == pose


def test_an_approach_that_only_one_of_the_two_has_breaks_the_criterion() -> None:
    found = {"near_the_mark": [], "approach_start_ms": float("inf"), "approach_degrees": None}
    assert s.breaks(found) == ["approach start"]
