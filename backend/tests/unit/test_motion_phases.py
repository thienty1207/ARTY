"""The experimental ``kick_leg_speed`` phases on synthetic skeletons (S003-T03, contact rules).

A synthetic shot proves the rules behave as written, not that they are right for real football.
"""

import math
from itertools import accumulate

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, PhaseInterval
from app.modules.motion.geometry import np
from app.modules.motion.phases import PhaseConfig, _backswing
from app.modules.pose.ports import InputError

from tests.support import pose_synthetic as synthetic


def _phases(motion: ClipMotion) -> dict[str, PhaseInterval]:
    return {p.phase_id: p for p in motion.phases}


def _check_order(motion: ClipMotion) -> None:
    previous_end = 0
    for phase in motion.phases:
        if phase.status == "observed":
            assert phase.start_pts_ms is not None and phase.end_pts_ms is not None
            assert previous_end <= phase.start_pts_ms < phase.end_pts_ms
            assert phase.validity == "experimental_not_coach_validated"
            previous_end = phase.end_pts_ms
        else:
            assert (phase.start_pts_ms, phase.end_pts_ms) == (None, None)
            assert phase.reason


def _within(phase: PhaseInterval, start: tuple[int, int], end: tuple[int, int]) -> None:
    assert phase.status == "observed", phase.reason
    assert phase.start_pts_ms is not None and phase.end_pts_ms is not None
    assert start[0] <= phase.start_pts_ms <= start[1], phase
    assert end[0] <= phase.end_pts_ms <= end[1], phase


def _expect_shot(motion: ClipMotion) -> None:
    phases = _phases(motion)
    _within(phases["approach"], (0, 200), (950, 1200))
    _within(phases["preparation"], (950, 1200), (1330, 1450))
    _within(phases["swing"], (1330, 1450), (1450, 1700))
    _within(phases["follow_through"], (1450, 1700), (1600, 2100))
    assert phases["preparation"].end_pts_ms == phases["swing"].start_pts_ms
    assert phases["swing"].end_pts_ms == phases["follow_through"].start_pts_ms
    assert phases["swing"].end_event == "peak_ankle_speed"
    _check_order(motion)


@pytest.mark.parametrize("fps", [24.0, 30.0, 60.0])
def test_a_synthetic_shot_gives_four_ordered_phases_at_any_frame_rate(fps: float) -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick, fps=fps), dominant_foot="right")
    assert motion.kicking_side.side == "right"
    assert motion.kicking_side.source == "user_dominant_foot"
    assert motion.kicking_side.image_side is None  # side view: the hips overlap
    assert motion.contact.status == "unknown"
    _expect_shot(motion)


def test_facing_the_camera_the_right_leg_appears_on_the_left_of_the_picture() -> None:
    def facing(t: float) -> synthetic.Body:
        body = synthetic.kick(t)
        return {
            name: (x + (-60 if name.startswith("right") else 60), y)
            for name, (x, y) in body.items()
        }

    motion = analyze_clip(synthetic.clip(facing), dominant_foot="right")
    assert motion.kicking_side.image_side == "left"
    assert motion.kicking_side.mirrored == "not_detectable"


def test_s003_t03_variable_frame_rate_uses_real_timestamps() -> None:
    steps = [20, 50, 33, 45, 16, 60] * 13
    pts = [t for t in accumulate(steps, initial=0) if t < 2600]
    motion = analyze_clip(synthetic.clip(synthetic.kick, pts_ms=pts), dominant_foot="right")
    _expect_shot(motion)


def test_a_faster_jump_after_the_strike_does_not_move_it() -> None:
    """Android against Python showed it: a noisy landing after the kick was a little faster."""

    def noisy(t: float) -> synthetic.Body:
        body = synthetic.kick(t)
        bend = {2100: 55, 2133: 110, 2167: 110, 2200: 55}.get(round(t * 1000), 0)
        if bend:  # the right shank swings away and back over a few frames
            knee, ankle = body["right_knee"], body["right_ankle"]
            shank = math.atan2(ankle[0] - knee[0], ankle[1] - knee[1]) - math.radians(bend)
            length = math.dist(knee, ankle)
            body["right_ankle"] = (
                knee[0] + length * math.sin(shank),
                knee[1] + length * math.cos(shank),
            )
        return body

    clean = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right")
    motion = analyze_clip(synthetic.clip(noisy), dominant_foot="right")
    _expect_shot(motion)
    assert _phases(motion)["swing"] == _phases(clean)["swing"]


def test_a_fast_running_step_before_the_kick_is_not_the_strike() -> None:
    """A step bends the knee and can be even faster, but it keeps the foot low."""

    def running_step(t: float) -> synthetic.Body:
        body = synthetic.kick(t)
        if 0.3 <= t <= 0.95:
            hip_x = body["right_hip"][0] - 4.0  # side_view offsets the right hip by 4 px
            swing = -15 * synthetic.smooth(t, 0.35, 0.45) + 45 * synthetic.smooth(t, 0.5, 0.6)
            swing -= 30 * synthetic.smooth(t, 0.75, 0.9)
            knee = 175 - 75 * synthetic.smooth(t, 0.35, 0.47) + 75 * synthetic.smooth(t, 0.5, 0.58)
            stepped = synthetic.side_view(hip_x, (swing, knee), (0.0, 176.0))
            body.update({k: v for k, v in stepped.items() if k.startswith("right")})
        return body

    clean = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right")
    motion = analyze_clip(synthetic.clip(running_step), dominant_foot="right")
    _expect_shot(motion)
    assert _phases(motion)["swing"] == _phases(clean)["swing"]


def test_a_knee_bent_again_on_the_fastest_frame_keeps_its_backswing() -> None:
    """A 10-bit copy of a real clip showed it: landmark noise bent the knee on the peak frame."""
    angles = np.array([150.0, 92.0, 123.0, 94.0])
    assert _backswing([0, 33, 67, 100], angles, 3, PhaseConfig()) == 1


def test_the_reference_foot_is_inferred_from_motion_not_copied_from_the_user() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick, role="reference"), dominant_foot=None)
    assert motion.kicking_side.dominant_foot is None
    assert (motion.kicking_side.side, motion.kicking_side.source) == ("right", "motion_inference")
    _expect_shot(motion)


def test_a_user_contact_mark_bounds_the_swing() -> None:
    motion = analyze_clip(
        synthetic.clip(synthetic.kick), dominant_foot="right", contact_pts_ms=1600
    )
    phases = _phases(motion)
    assert (motion.contact.status, motion.contact.pts_ms) == ("user_marked", 1600)
    assert phases["swing"].end_pts_ms == 1600
    assert phases["swing"].end_event == "user_contact_mark"
    assert phases["follow_through"].start_pts_ms == 1600
    at_mark = [o for o in motion.observations if o.statistic == "at_mark"]
    assert at_mark and all(o.start_pts_ms is not None for o in at_mark)
    _check_order(motion)


def test_a_contact_mark_far_from_the_motion_is_reported_not_used() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right", contact_pts_ms=200)
    phases = _phases(motion)
    assert motion.contact.status == "user_marked"
    for name in ("swing", "follow_through"):
        assert (phases[name].status, phases[name].reason) == (
            "unknown",
            "contact_mark_conflicts_with_motion",
        )
    assert phases["preparation"].status == "observed"


def test_a_contact_mark_outside_the_clip_is_refused() -> None:
    with pytest.raises(InputError, match="contact_mark_outside_clip"):
        analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right", contact_pts_ms=60_000)


def _reasons(motion: ClipMotion) -> set[str | None]:
    assert {p.status for p in motion.phases} == {"unknown"}
    return {p.reason for p in motion.phases}


@pytest.mark.parametrize(
    ("motion_fn", "seconds", "reason"),
    [
        (synthetic.standing, 2.0, "no_kick_motion"),
        (synthetic.walking, 3.0, "no_kick_motion"),
        (synthetic.two_kicks, 4.0, "multiple_actions"),
    ],
)
def test_no_shot_or_several_shots_give_no_phases(motion_fn, seconds: float, reason: str) -> None:
    motion = analyze_clip(synthetic.clip(motion_fn, seconds=seconds), dominant_foot="right")
    assert _reasons(motion) == {reason}


def test_still_legs_without_a_dominant_foot_name_no_side() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.standing), dominant_foot=None)
    assert motion.kicking_side.side is None
    assert _reasons(motion) == {"no_kick_motion"}


def test_the_other_leg_kicking_is_said_not_segmented() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="left")
    assert motion.kicking_side.reason == "other_leg_moves_faster"
    assert _reasons(motion) == {"other_leg_moves_faster"}


def test_several_people_give_no_phases() -> None:
    seq = synthetic.clip(synthetic.kick, people=lambda i: 2 if i % 5 == 0 else 1)
    motion = analyze_clip(seq, dominant_foot="right")
    assert seq.coverage.frames_multiple_people > 0
    assert _reasons(motion) == {"multiple_people"}


def test_hidden_legs_give_no_phases() -> None:
    seq = synthetic.clip(
        synthetic.kick,
        hidden=lambda i: () if i % 6 == 0 else ("right_ankle", "right_knee", "left_ankle"),
    )
    motion = analyze_clip(seq, dominant_foot="right")
    assert _reasons(motion) == {"insufficient_coverage"}


def test_a_short_gap_keeps_the_phases_and_lowers_their_coverage() -> None:
    seq = synthetic.clip(synthetic.kick, hidden=lambda i: ("right_knee",) if i == 44 else ())
    motion = analyze_clip(seq, dominant_foot="right")
    covered = [p.coverage for p in motion.phases if p.coverage is not None]
    assert any(c.numerator == c.denominator - 1 for c in covered)


def test_observations_are_summarised_per_observed_phase() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right")
    by_phase = {o.phase_id: o for o in motion.observations if o.metric_id == "right_knee_angle"}
    assert set(by_phase) == {None, "approach", "preparation", "swing", "follow_through"}
    preparation = by_phase["preparation"]
    assert preparation.value is not None and preparation.value < 175
    assert preparation.coverage.ratio == 1.0
    assert preparation.min_visibility == pytest.approx(0.99)
