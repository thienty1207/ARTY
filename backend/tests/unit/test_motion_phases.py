"""The experimental ``kick_leg_speed`` phases on synthetic skeletons (S003-T03, contact rules).

A synthetic shot proves the rules behave as written, not that they are right for real football.
"""

import math
from collections.abc import Sequence
from itertools import accumulate

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, PhaseInterval
from app.modules.motion.geometry import np
from app.modules.motion.phases import PhaseConfig, _backswing
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import InputError

from tests.support import pose_synthetic as synthetic

# Without a mark the engine gives no phases (rule 1 of P17-AI-7, tested in
# test_motion_kicks_again.py). The rules that found them without one are still tested, as an option.
GUESS = PhaseConfig(guess_without_mark=True)
# For movements with 125 ms between the pictures, where the top is unknown by default (rule 3).
SPARSE = PhaseConfig(guess_without_mark=True, max_top_gap_ms=synthetic.STEP_MS)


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
    motion = analyze_clip(
        synthetic.clip(synthetic.kick, fps=fps), dominant_foot="right", config=GUESS
    )
    assert motion.kicking_side.side == "right"
    assert motion.kicking_side.source == "motion_inference"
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

    motion = analyze_clip(synthetic.clip(facing), dominant_foot="right", config=GUESS)
    assert motion.kicking_side.image_side == "left"
    assert motion.kicking_side.mirrored == "not_detectable"


def test_s003_t03_variable_frame_rate_uses_real_timestamps() -> None:
    steps = [20, 50, 33, 45, 16, 60] * 13
    pts = [t for t in accumulate(steps, initial=0) if t < 2600]
    motion = analyze_clip(
        synthetic.clip(synthetic.kick, pts_ms=pts), dominant_foot="right", config=GUESS
    )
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

    clean = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right", config=GUESS)
    motion = analyze_clip(synthetic.clip(noisy), dominant_foot="right", config=GUESS)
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

    clean = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right", config=GUESS)
    motion = analyze_clip(synthetic.clip(running_step), dominant_foot="right", config=GUESS)
    _expect_shot(motion)
    assert _phases(motion)["swing"] == _phases(clean)["swing"]


def test_a_knee_bent_again_on_the_fastest_frame_keeps_its_backswing() -> None:
    """A 10-bit copy of a real clip showed it: landmark noise bent the knee on the peak frame."""
    angles = np.array([150.0, 92.0, 123.0, 94.0])
    assert _backswing([0, 33, 67, 100], angles, 3, PhaseConfig()) == 1


def test_the_reference_foot_is_inferred_from_motion_not_copied_from_the_user() -> None:
    motion = analyze_clip(
        synthetic.clip(synthetic.kick, role="reference"), dominant_foot=None, config=GUESS
    )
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
    # Rule 2 of P17-AI-7: nor is it known which movement the kick's preparation belongs to.
    assert phases["preparation"].reason == "contact_mark_conflicts_with_motion"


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
    motion = analyze_clip(
        synthetic.clip(motion_fn, seconds=seconds), dominant_foot="right", config=GUESS
    )
    assert _reasons(motion) == {reason}


def test_still_legs_without_a_dominant_foot_name_no_side() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.standing), dominant_foot=None, config=GUESS)
    assert motion.kicking_side.side is None
    assert _reasons(motion) == {"no_kick_motion"}


def test_the_leg_that_kicked_is_segmented_when_the_user_names_the_other_one() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="left", config=GUESS)
    assert motion.kicking_side.dominant_foot == "left"
    assert (motion.kicking_side.side, motion.kicking_side.reason) == ("right", None)
    _expect_shot(motion)


def test_several_people_give_no_phases() -> None:
    seq = synthetic.clip(synthetic.kick, people=lambda i: 2 if i % 5 == 0 else 1)
    motion = analyze_clip(seq, dominant_foot="right", config=GUESS)
    assert seq.coverage.frames_multiple_people > 0
    assert _reasons(motion) == {"multiple_people"}


def test_hidden_legs_give_no_phases() -> None:
    seq = synthetic.clip(
        synthetic.kick,
        hidden=lambda i: () if i % 6 == 0 else ("right_ankle", "right_knee", "left_ankle"),
    )
    motion = analyze_clip(seq, dominant_foot="right", contact_pts_ms=1600)
    assert _reasons(motion) == {"leg_not_seen_near_mark"}


def test_a_short_gap_keeps_the_phases_and_lowers_their_coverage() -> None:
    seq = synthetic.clip(synthetic.kick, hidden=lambda i: ("right_knee",) if i == 44 else ())
    motion = analyze_clip(seq, dominant_foot="right", config=GUESS)
    covered = [p.coverage for p in motion.phases if p.coverage is not None]
    assert any(c.numerator == c.denominator - 1 for c in covered)


def test_observations_are_summarised_per_observed_phase() -> None:
    motion = analyze_clip(synthetic.clip(synthetic.kick), dominant_foot="right", config=GUESS)
    by_phase = {o.phase_id: o for o in motion.observations if o.metric_id == "right_knee_angle"}
    assert set(by_phase) == {None, "approach", "preparation", "swing", "follow_through"}
    preparation = by_phase["preparation"]
    assert preparation.value is not None and preparation.value < 175
    assert preparation.coverage.ratio == 1.0
    assert preparation.min_visibility == pytest.approx(0.99)


# --- P17-13 to P17-18: with a mark, the kick is the movement that the mark points at --------------
#
# The times come from how each movement in pose_synthetic is built, never from the engine.

UNKNOWN = {"preparation": "no_knee_flexion_observed", "swing": "no_backswing_observed"}


def _swing(motion: ClipMotion) -> tuple[int | None, int | None]:
    swing = _phases(motion)["swing"]
    return swing.start_pts_ms, swing.end_pts_ms


@pytest.mark.parametrize("fps", [15, 24, 30, 60, 120])
def test_a_step_before_the_marked_kick_is_not_the_kick(fps: int) -> None:
    pose = synthetic.clip(synthetic.kick_after_a_step(70, 20), fps=fps)
    phases = _phases(analyze_clip(pose, dominant_foot="right", contact_pts_ms=1368))
    _within(phases["swing"], (1050, 1250), (1368, 1368))  # furthest back at 1150
    # The knee is straight from 750, when the step ends, until the leg goes back at 900.
    _within(phases["preparation"], (750, 1000), (1050, 1250))


@pytest.mark.parametrize("fps", [30, 60])
def test_without_a_mark_a_step_and_a_kick_are_unclear(fps: int) -> None:
    # The heel of the step comes higher than the foot in the strike, 1150 to 1450.
    pose = synthetic.clip(synthetic.kick_after_a_step(70, 45), fps=fps)
    motion = analyze_clip(pose, dominant_foot="right", config=GUESS)
    assert {p.reason for p in motion.phases} == {"unclear_kick_motion"}
    phases = _phases(analyze_clip(pose, dominant_foot="right", contact_pts_ms=1350))
    _within(phases["swing"], (1050, 1250), (1350, 1350))  # the mark says which one


@pytest.mark.parametrize("fps", [30, 60])
def test_without_a_mark_the_higher_kick_after_a_step_is_the_strike(fps: int) -> None:
    pose = synthetic.clip(synthetic.kick_after_a_step(70, 90), fps=fps)
    phases = _phases(analyze_clip(pose, dominant_foot="right", config=GUESS))
    _within(phases["swing"], (1050, 1250), (1250, 1450))


@pytest.mark.parametrize(
    ("first", "second", "bend", "start"),
    [
        (4, 3, 3, None),  # fast again, at 0.75 of the first time
        (3, 2, 3, 360),  # at 0.67 it is a slower movement after the strike
        (4, 3, 2, 360),  # the knee is at 153 degrees: no backswing
    ],
)
def test_fast_twice_without_a_mark(first: int, second: int, bend: int, start: int | None) -> None:
    motion = analyze_clip(
        synthetic.fast_twice(first, second, bend), dominant_foot="right", config=GUESS
    )
    assert _swing(motion)[0] == start
    if start is None:
        assert {p.reason for p in motion.phases} == {"unclear_kick_motion"}


def test_the_mark_chooses_between_two_strikes() -> None:
    pose = synthetic.fast_twice(4, 3, 3)  # each strike lasts 180 ms
    for mark, start in ((540, 360), (1440, 1260)):
        motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark)
        assert _swing(motion) == (start, mark)


@pytest.mark.parametrize("fps", [30, 60])
def test_a_step_before_a_slow_marked_kick_is_not_its_preparation(fps: int) -> None:
    # Only the step, 350 to 750, is faster than walking. The mark is in the kick after it.
    pose = synthetic.clip(synthetic.slow_kick_after_a_step, fps=fps)
    phases = _phases(analyze_clip(pose, dominant_foot="right", contact_pts_ms=1800))
    # Rule 2 of P17-AI-7: all four, the preparation as well ("no_knee_flexion_observed" before).
    assert {p.reason for p in phases.values()} == {"contact_mark_conflicts_with_motion"}


def test_a_marked_kick_with_a_straight_knee_has_no_swing_of_the_step() -> None:
    pose = synthetic.clip(synthetic.kick_after_a_step(156, 60))
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=1274)
    phases = _phases(motion)
    assert {name: phases[name].reason for name in UNKNOWN} == UNKNOWN
    assert phases["follow_through"].start_pts_ms == 1274


@pytest.mark.parametrize(
    ("pose", "mark", "swing"),
    [
        # Exactly a quarter of the trunk is still the same place; half of it is not.
        (synthetic.forward_and_back(1), 720, (360, 720)),
        (synthetic.forward_and_back(2), 720, (None, None)),
        (synthetic.bent_while_moving(1), 1000, (750, 1000)),
        (synthetic.bent_while_moving(2), 1000, (None, None)),
        # The knee is bent most at 600: a strike lasts 600 ms at most.
        (synthetic.forward_and_back(1, 100), 1200, (600, 1200)),
        (synthetic.forward_and_back(1, 100), 1201, (None, None)),
    ],
)
def test_the_limits_of_one_marked_strike(
    pose: PoseSequence, mark: int, swing: tuple[int | None, int | None]
) -> None:
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark, config=SPARSE)
    assert _swing(motion) == swing
    if swing == (None, None):
        assert _phases(motion)["swing"].reason


@pytest.mark.parametrize("mark", [None, 1600], ids=["guess", "mark"])
@pytest.mark.parametrize(
    ("hidden", "seen"),
    [
        # 30 frames a second: the knee is bent most on frames 42 and 43 (1400 and 1433 ms).
        (range(0), True),
        ((44, 45), True),  # the next known angle is at 1533, 100 ms after 1433
        ((44, 45, 46), False),  # 1567
        ((40, 41), True),
        (range(38, 43), False),  # before 1433 the last known angle is at 1233
    ],
)
def test_the_top_near_a_gap_is_unknown(hidden: Sequence[int], seen: bool, mark: int | None) -> None:
    """Rule 3 of P17-AI-7. Only the knee is hidden: the foot, so the strike, is seen throughout."""
    pose = synthetic.clip(synthetic.kick, hidden=lambda i: ("right_knee",) if i in hidden else ())
    phases = _phases(analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark, config=GUESS))
    if seen:
        _within(phases["preparation"], (950, 1200), (1390, 1440))
        assert phases["swing"].start_pts_ms == phases["preparation"].end_pts_ms
        return
    assert {name: phases[name].reason for name in UNKNOWN} == UNKNOWN
    assert phases["follow_through"].start_pts_ms == mark


@pytest.mark.parametrize(("gap_ms", "seen"), [(99, False), (100, True)])
def test_how_near_the_next_picture_must_be_can_be_set(gap_ms: int, seen: bool) -> None:
    config = PhaseConfig(max_top_gap_ms=gap_ms)
    pose = synthetic.forward_and_back(1, 100)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=1200, config=config)
    assert _swing(motion) == ((600, 1200) if seen else (None, None))


def test_how_far_a_foot_may_move_and_stay_can_be_set() -> None:
    pose = synthetic.forward_and_back(2)
    config = PhaseConfig(same_place=0.5)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=720, config=config)
    assert _swing(motion) == (360, 720)


@pytest.mark.parametrize(
    ("right", "left", "kick"),
    # The other foot goes along at 1 / 1.5 of the speed (then neither is the kicking one) or at 0.6.
    [(6, 4, False), (5, 3, True), (6, 0, True)],
)
def test_two_feet_that_go_along_are_not_a_kick(right: int, left: int, kick: bool) -> None:
    motion = analyze_clip(
        synthetic.stepped(right, left, step_ms=100), dominant_foot="right", config=SPARSE
    )
    if kick:
        assert _swing(motion) == (750, 850)
    else:
        assert _reasons(motion) == {"unclear_kick_motion"}


@pytest.mark.parametrize("fps", [30, 60, 120])
@pytest.mark.parametrize(
    ("mark", "reason"), [(None, "contact_not_marked"), (1300, "kicking_side_ambiguous")]
)
def test_both_heels_up_is_not_a_kick(fps: int, mark: int | None, reason: str) -> None:
    pose = synthetic.clip(synthetic.heels_up, seconds=2.0, fps=fps)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark)
    assert _reasons(motion) == {reason}


def test_a_follow_through_without_a_mark_needs_a_backswing() -> None:
    still = synthetic.clip(synthetic.standing, seconds=1.0, fps=120)
    for seed in range(10):
        phases = _phases(
            analyze_clip(synthetic.noisy(still, seed, 3.0), dominant_foot="right", config=GUESS)
        )
        assert phases["follow_through"].status == "unknown", seed


@pytest.mark.parametrize("seed", range(6))
def test_marked_kicks_after_a_step_never_start_in_the_step(seed: int) -> None:
    """Invented kicks: any knee bend, follow-through, view, frame rate and up to 1% of jitter."""
    rng = np.random.default_rng(seed)
    for _ in range(12):
        knee, front = float(rng.uniform(50, 165)), float(rng.uniform(15, 90))
        view, fps = float(rng.uniform(0, 90)), float(rng.choice([15, 24, 30, 60, 120]))
        body = synthetic.kick_after_a_step(knee, front)
        mark = next(
            ms for ms in range(1150, 1451)
            if body(ms / 1000)["right_ankle"][0] >= body(ms / 1000)["right_hip"][0]
        )  # fmt: skip
        pose = synthetic.clip(synthetic.turned(body, view), fps=fps)
        pose = synthetic.noisy(pose, seed, float(rng.uniform(0, 1.5)))
        start, end = _swing(analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark))
        if start is not None:
            assert 1050 <= start <= 1250, (knee, front, view, fps)
            assert end == mark
