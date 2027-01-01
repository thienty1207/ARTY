"""A strike is not one beat of a rhythm (ADR-034, candidates K2 and K3 of the kick benchmark).

The expected answers come from how the movements are built: a step of the other leg that is as fast
as the "strike" shortly before it is running, and a clip that does not show that time says nothing.
The times of the steps are written in the tests; the kick of ``synthetic.kick`` strikes at 1600 ms.
"""

import math
from collections.abc import Callable

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion
from app.modules.motion.geometry import pixel_points
from app.modules.motion.phases import PhaseConfig, kinematics

from tests.support import pose_synthetic as synthetic
from tests.support.motion_cases import _mirrored

Motion = Callable[[float], synthetic.Body]


def _step(t: float, at_s: float, scale: float) -> tuple[float, float]:
    """One leg that swings forward and back within 0.3 s, fastest close to ``at_s``."""
    u = (t - at_s) / 0.3 + 0.5
    up = scale * (1 - math.cos(2 * math.pi * u)) / 2 if 0 < u < 1 else 0.0
    return 60 * up, 175 - 130 * up


def _last_two_steps(before: float, apart_s: float = 0.35) -> Motion:
    """A run that stops: a left step, ``apart_s`` later the last right one at 1.6 s, then none."""

    def body(t: float) -> synthetic.Body:
        return synthetic.side_view(400, _step(t, 1.6, 1.0), _step(t, 1.6 - apart_s, before))

    return body


def _from(motion: Motion, start_s: float) -> Motion:
    """The same movement in a clip that starts later."""
    return lambda t: motion(t + start_s)


def _called(motion: ClipMotion) -> bool:
    return any(
        p.status == "observed" and p.phase_id in ("swing", "follow_through") for p in motion.phases
    )


LEGS = {"right": lambda m: m, "left": _mirrored}


@pytest.mark.parametrize("leg", LEGS)
@pytest.mark.parametrize("fps", [30, 60])
@pytest.mark.parametrize("apart_s", [0.3, 0.35, 0.4])
def test_the_last_step_of_a_run_is_not_a_kick(leg: str, fps: int, apart_s: float) -> None:
    run = LEGS[leg](_last_two_steps(1.0, apart_s))
    motion = analyze_clip(synthetic.clip(run, fps=fps), dominant_foot=leg, contact_pts_ms=1600)
    assert motion.kicking_side.side is None
    assert motion.kicking_side.reason == "kicking_side_ambiguous"
    assert not _called(motion)


@pytest.mark.parametrize("leg", LEGS)
def test_a_slower_step_before_the_fast_leg_is_a_run_up(leg: str) -> None:
    """A step with a third of the movement is a third as fast: well under 1 / 1.5."""
    motion = analyze_clip(
        synthetic.clip(LEGS[leg](_last_two_steps(1 / 3))), dominant_foot=None, contact_pts_ms=1600
    )
    assert motion.kicking_side.side == leg


@pytest.mark.parametrize("leg", LEGS)
def test_a_kick_at_the_first_pictures_is_not_told_from_a_step(leg: str) -> None:
    """The strike lies 100 ms after the start: a step before it would not be in the clip."""
    kick = LEGS[leg](_from(synthetic.kick, 1.5))
    motion = analyze_clip(synthetic.clip(kick), dominant_foot=leg, contact_pts_ms=100)
    assert motion.kicking_side.side is None
    assert motion.kicking_side.reason == "leg_not_seen_near_mark"


@pytest.mark.parametrize("leg", LEGS)
def test_a_clip_may_end_right_after_the_kick(leg: str) -> None:
    """The last picture is 100 ms after the strike; the time before it is there to compare with."""
    motion = analyze_clip(
        synthetic.clip(LEGS[leg](synthetic.kick), seconds=1.72),
        dominant_foot=leg,
        contact_pts_ms=1600,
    )
    assert motion.kicking_side.side == leg


@pytest.mark.parametrize("leg", LEGS)
@pytest.mark.parametrize("fps", [30, 60])
def test_a_quarter_of_a_second_before_the_strike_is_enough(leg: str, fps: int) -> None:
    """From 250 ms before the strike to 300 ms after it."""
    kick = LEGS[leg](_from(synthetic.kick, 1.3))
    motion = analyze_clip(
        synthetic.clip(kick, fps=fps, seconds=0.65), dominant_foot=None, contact_pts_ms=300
    )
    assert motion.kicking_side.side == leg


# At the edge of a clip a step may be cut off: then twice as fast is asked, not 1.5 times ---------
#
# A step with 0.7 of the movement is between 1 / 2 and 1 / 1.5 as fast, one with 0.6 is slower than
# half and one with 0.8 faster than 1 / 1.5. The first test makes sure of it.


def _ask_cut(before: float, start_s: float, end_s: float, leg: str) -> ClipMotion:
    """The two steps at 1.35 and 1.6 s, in a clip from ``start_s`` to ``end_s``."""
    run = LEGS[leg](_from(_last_two_steps(before, 0.25), start_s))
    return analyze_clip(
        synthetic.clip(run, fps=60, seconds=end_s - start_s),
        dominant_foot=None,
        contact_pts_ms=round((1.6 - start_s) * 1000),
    )


WHOLE = (0.9, 2.3)
STARTS_LATE = (1.4, 2.3)  # the foot is fastest 267 ms after this start, and the step still shows
ENDS_EARLY = (0.9, 1.7)


@pytest.mark.parametrize(
    ("before", "low", "high"), [(0.6, 0, 0.5), (0.7, 0.5, 2 / 3), (0.8, 2 / 3, 1)]
)
def test_the_steps_are_as_fast_as_said(before: float, low: float, high: float) -> None:
    pose = synthetic.clip(_last_two_steps(before, 0.25), fps=60)
    moves = kinematics(pose, pixel_points(pose), PhaseConfig())
    right, left = (max(s for s in moves.ankle_speed[leg] if s == s) for leg in LEGS)
    assert low < left / right < high


@pytest.mark.parametrize("leg", LEGS)
@pytest.mark.parametrize(
    ("before", "cut", "kicks"),
    [
        (0.7, WHOLE, True),
        (0.7, STARTS_LATE, False),
        (0.7, ENDS_EARLY, False),
        (0.6, WHOLE, True),
        (0.6, STARTS_LATE, True),
        (0.6, ENDS_EARLY, True),
        (0.8, WHOLE, False),
    ],
)
def test_at_the_edge_of_a_clip_the_leg_must_be_twice_as_fast(
    before: float, cut: tuple[float, float], kicks: bool, leg: str
) -> None:
    side = _ask_cut(before, *cut, leg).kicking_side
    assert (side.side, side.reason) == ((leg, None) if kicks else (None, "kicking_side_ambiguous"))
