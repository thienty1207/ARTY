"""The measurement of a mark that is a moment off, on a leg whose knee turns evenly."""

import pytest

pytest.importorskip("numpy")

import numpy as np

from tests.support.kick_eval import AWAY_MM, Body, Camera
from tests.support.mark_eval import OFF_MS, changes, over_the_group

RATE, THIGH, SHANK = 250.0, 400.0, 400.0


def leg_that_opens(degrees_a_second: float, seconds: float = 1.0) -> Body:
    """Seen from the side: both hips and knees stand still, the right shank turns evenly."""
    times = np.arange(round(seconds * RATE) + 1) / RATE
    still = np.zeros((len(times), 3))
    sideways, front, up = (np.broadcast_to(way, still.shape) for way in np.eye(3)[[1, 0, 2]])
    hip, knee = (THIGH + SHANK) * up, SHANK * up
    bend = np.radians(120 - degrees_a_second * times)
    ankle = knee + SHANK * np.stack([-np.sin(bend), 0 * bend, -np.cos(bend)], axis=1)
    joints = {"right_hip": hip, "right_knee": knee, "right_ankle": ankle}
    joints |= {"left_hip": hip, "left_knee": knee, "left_ankle": still}
    joints |= {name: path + 100 * sideways for name, path in joints.items() if "left" in name}
    return Body(RATE, joints, up, front, THIGH + SHANK)


def from_the_side() -> Camera:
    return Camera(np.array([0.0, -AWAY_MM, 800.0]), np.array([0.0, 1.0, 0.0]))


def test_an_even_turn_changes_the_angle_by_its_speed_times_the_time() -> None:
    found = changes(leg_that_opens(100), "right", 0.5, from_the_side())
    for off in OFF_MS:
        assert found["knee_kicking", off] == pytest.approx(100 * off / 1000, abs=0.05)
        assert found["knee_standing", off] == pytest.approx(0, abs=1e-6)


def test_a_moment_outside_the_recording_has_no_value() -> None:
    found = changes(leg_that_opens(100), "right", 0.95, from_the_side())
    assert ("knee_kicking", 50) in found
    assert ("knee_kicking", 100) not in found


def test_below_five_people_nothing_but_the_count_is_said() -> None:
    row = over_the_group([{("side", "knee_kicking", 17): [3.0, -5.0]}] * 4)
    assert row["side"]["knee_kicking"]["+17 ms"]["median"] is None
    row = over_the_group([{("side", "knee_kicking", 17): [3.0, -5.0]}] * 5)
    assert row["side"]["knee_kicking"]["+17 ms"]["median"] == 4.0
