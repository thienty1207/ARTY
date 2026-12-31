"""P18-B3c: the top of the backswing is the frame where the knee is bent most.

In real kicks (11 people with optical markers) the foot already moves at about 55 % of its top
speed when the knee is bent most, and at about 77 % in the last frame within 5 degrees of that. The
leg below is built to do the same; its times come from how it is built, not from the engine.
"""

import math
from collections.abc import Callable

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, PhaseInterval
from app.modules.motion.phases import PhaseConfig

from tests.support import pose_synthetic as synthetic
from tests.support.motion_cases import BENT_MOST_MS, bend_then_travel, flying_turn, turning_late

SPARSE = PhaseConfig(max_step_ms=1000, max_top_gap_ms=1000)
GUESS = PhaseConfig(guess_without_mark=True)


def _phase(motion: ClipMotion, name: str) -> PhaseInterval:
    return next(p for p in motion.phases if p.phase_id == name)


def _foot_speed(body: Callable[[float], synthetic.Body], t: float) -> float:
    """Pixels a second of the ankle against its hip, from the movement itself."""

    def foot(at: float) -> tuple[float, float]:
        (x, y), (u, v) = body(at)["right_ankle"], body(at)["right_hip"]
        return x - u, y - v

    return math.dist(foot(t + 1e-4), foot(t - 1e-4)) / 2e-4


def test_the_leg_turns_as_fast_as_in_real_kicks() -> None:
    top = max(_foot_speed(flying_turn, i / 1000) for i in range(800, 1600))
    assert _foot_speed(flying_turn, BENT_MOST_MS / 1000) / top == pytest.approx(0.55, abs=0.03)
    late = max(_foot_speed(turning_late, i / 1000) for i in range(800, 1600))
    assert _foot_speed(turning_late, 1.2) / late > 0.7


@pytest.mark.parametrize("fps", [30, 60, 120])
@pytest.mark.parametrize("mirrored", [False, True])
def test_a_foot_that_flies_through_the_turn_has_a_swing(fps: int, mirrored: bool) -> None:
    body = synthetic.mirrored(flying_turn) if mirrored else flying_turn
    foot = "left" if mirrored else "right"
    motion = analyze_clip(synthetic.clip(body, fps=fps), dominant_foot=foot, contact_pts_ms=1200)
    swing, before = _phase(motion, "swing"), _phase(motion, "preparation")
    assert (swing.start_pts_ms, swing.end_pts_ms) == (BENT_MOST_MS, 1200)
    assert before.end_pts_ms == BENT_MOST_MS


def test_the_top_is_the_same_moment_with_a_mark_and_without() -> None:
    pose = synthetic.clip(synthetic.kick, fps=60)  # bent most at 1400 ms, by construction
    for mark in (None, 1600):
        motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark, config=GUESS)
        assert _phase(motion, "swing").start_pts_ms == 1400


def test_a_knee_bent_most_when_the_foot_is_already_fast_has_no_top() -> None:
    motion = analyze_clip(
        synthetic.clip(turning_late, fps=60), dominant_foot="right", contact_pts_ms=1250
    )
    assert _phase(motion, "swing").reason == "no_backswing_observed"


def test_a_mark_while_the_knee_is_still_bent_is_a_conflict() -> None:
    # 1117 ms: one picture after the deepest bend and still within 5 degrees of it.
    motion = analyze_clip(
        synthetic.clip(flying_turn, fps=60), dominant_foot="right", contact_pts_ms=1117
    )
    assert _phase(motion, "swing").reason == "contact_mark_conflicts_with_motion"


@pytest.mark.parametrize(
    ("step_ms", "limit", "start"),
    [
        (50, None, 300),  # the foot was elsewhere 100 ms before the top: too short to count
        (51, None, None),  # 102 ms
        (51, 102, 306),
        (50, 99, None),
    ],
)
def test_how_long_the_foot_may_travel_with_a_bent_knee(
    step_ms: int, limit: int | None, start: int | None
) -> None:
    config = (
        SPARSE
        if limit is None
        else PhaseConfig(max_step_ms=1000, max_top_gap_ms=1000, max_turn_ms=limit)
    )
    pose = bend_then_travel(step_ms)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=8 * step_ms, config=config)
    assert _phase(motion, "swing").start_pts_ms == start


@pytest.mark.parametrize("fps", [30, 60])
def test_from_the_front_an_angle_that_stays_the_same_says_nothing(fps: int) -> None:
    pose = synthetic.clip(synthetic.turned(synthetic.kick, 90), fps=fps)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=1600)
    assert _phase(motion, "swing").status == "unknown"
