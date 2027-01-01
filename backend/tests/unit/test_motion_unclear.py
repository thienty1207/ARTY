"""P17-01: an ankle faster than in walking but slower than in a kick seen from the side.

Without a contact mark the engine says that the motion is unclear; with one near the fastest moment
the user has said that there is a kick, and its phases are looked for. The numbers of ``stepped``
are worked out by hand: at 3 units of a 4-unit trunk in 125 ms the ankle makes 6 torso lengths a
second.
"""

import os
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Side
from app.modules.motion.phases import PhaseConfig
from app.modules.motion.reliability import ReliabilityRules, assess
from app.modules.pose.domain import PoseSequence

from tests.support import motion_cases
from tests.support import pose_synthetic as synthetic

CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
UNCLEAR, NOTHING = "unclear_kick_motion", "no_kick_motion"
CONFLICT = "contact_mark_conflicts_with_motion"
# Without a mark the engine gives no phases (rule 1 of P17-AI-7); the guess is still tested, as an
# option. The pictures of ``stepped`` are 125 ms apart, so the top of its backswing is unknown with
# the default of rule 3, 100 ms.
GUESS = PhaseConfig(guess_without_mark=True, max_top_gap_ms=synthetic.STEP_MS)
FASTEST_MS = 875  # frame 7 of ``stepped``: the first of its three fast steps


def _reasons(motion: ClipMotion) -> set[str | None]:
    assert {p.status for p in motion.phases} == {"unknown"}
    return {p.reason for p in motion.phases}


def _times(motion: ClipMotion) -> dict[str, tuple[int | None, int | None]]:
    return {p.phase_id: (p.start_pts_ms, p.end_pts_ms) for p in motion.phases}


def _analyze(
    pose: PoseSequence, mark: int | None = None, foot: Side | None = "right"
) -> ClipMotion:
    return analyze_clip(pose, dominant_foot=foot, contact_pts_ms=mark, config=GUESS)


@pytest.mark.parametrize("foot", ["right", None])
@pytest.mark.parametrize(
    ("units", "step_ms", "reason"),
    [
        (3, 126, NOTHING),  # 5.95
        (3, 125, UNCLEAR),  # exactly 6
        (4, 125, UNCLEAR),  # 8
        (5, 126, UNCLEAR),  # 9.92
    ],
)
def test_without_a_mark_the_speed_says_unclear_or_nothing(
    units: int, step_ms: int, reason: str, foot: Side | None
) -> None:
    motion = _analyze(synthetic.stepped(units, step_ms=step_ms), foot=foot)
    assert _reasons(motion) == {reason}
    assert (motion.kicking_side.side, motion.kicking_side.reason) == (None, reason)


@pytest.mark.parametrize("mark", [None, FASTEST_MS])
def test_at_exactly_ten_nothing_changes(mark: int | None) -> None:
    motion = _analyze(synthetic.stepped(5), mark)
    assert _times(motion) == {
        "approach": (None, None),
        "preparation": (375, 750),  # the last straight frame, and the most bent one
        "swing": (750, FASTEST_MS),
        "follow_through": (FASTEST_MS, 1250),  # still from frame 10 on
    }


@pytest.mark.parametrize("foot", ["right", None])
@pytest.mark.parametrize("units", [3, 4])
def test_with_a_mark_at_the_fastest_ankle_the_phases_are_found(
    units: int, foot: Side | None
) -> None:
    motion = _analyze(synthetic.stepped(units), FASTEST_MS, foot)
    assert (motion.kicking_side.side, motion.kicking_side.reason) == ("right", None)
    assert _times(motion) == {
        "approach": (None, None),
        "preparation": (375, 750),
        "swing": (750, FASTEST_MS),
        "follow_through": (FASTEST_MS, 1250),
    }


@pytest.mark.parametrize("mark", [None, FASTEST_MS])
def test_pictures_125_ms_apart_do_not_show_the_top(mark: int | None) -> None:
    config = PhaseConfig(guess_without_mark=True)
    motion = analyze_clip(
        synthetic.stepped(5), dominant_foot="right", contact_pts_ms=mark, config=config
    )
    times = _times(motion)
    assert (times["preparation"], times["swing"]) == ((None, None), (None, None))
    # The mark itself is where the user put it, so what comes after it is still known.
    assert times["follow_through"] == ((None, None) if mark is None else (FASTEST_MS, 1250))


def test_a_mark_does_not_make_a_kick_of_a_walk() -> None:
    just_below = synthetic.stepped(3, step_ms=126)
    assert _reasons(_analyze(just_below, 876)) == {NOTHING}
    walk = synthetic.clip(synthetic.walking, seconds=3.0)
    for foot in ("right", None):
        for mark in range(0, walk.duration_ms, 100):
            assert _reasons(_analyze(walk, mark, foot)) == {NOTHING}


@pytest.mark.parametrize("foot", ["right", None])
@pytest.mark.parametrize(
    ("mark", "opens"),
    [
        (0, False),
        (374, False),
        (375, True),
        (1375, True),
        (1376, True),
        (1625, True),
    ],
)
def test_a_mark_opens_only_within_half_a_second_of_a_fast_ankle(
    mark: int, opens: bool, foot: Side | None
) -> None:
    """The three fast steps are equally fast and end at 875, 1000 and 1125 ms."""
    motion = _analyze(synthetic.stepped(3), mark, foot)
    if not opens:
        assert _reasons(motion) == {UNCLEAR}
        return
    # As far as that from the strike it still contradicts the motion, which stays as strict. Rule 2
    # of P17-AI-7: then the preparation is unknown too.
    assert _reasons(motion) == {CONFLICT}


@pytest.mark.parametrize("foot", ["right", "left", None])
@pytest.mark.parametrize(
    ("right", "left", "mark", "leg", "reason"),
    [
        (3, 2, FASTEST_MS, "right", None),  # 6 against 4: exactly 1.5 times
        (3, 2, None, None, UNCLEAR),
        (3, 2, 374, None, UNCLEAR),
        (4, 3, FASTEST_MS, None, "kicking_side_ambiguous"),  # 8 against 6
        (4, 3, None, None, UNCLEAR),
        (4, 5, FASTEST_MS, None, "kicking_side_ambiguous"),  # 8 against 10
        (4, 5, None, None, "kicking_side_ambiguous"),
        (3, 5, FASTEST_MS, "left", None),  # 6 against 10
    ],
)
def test_both_legs_move(
    right: int, left: int, mark: int | None, leg: Side | None, reason: str | None, foot: Side | None
) -> None:
    """The movement decides, whichever foot the user named (ADR-034)."""
    motion = _analyze(synthetic.stepped(right, left), mark, foot)
    assert (motion.kicking_side.side, motion.kicking_side.reason) == (leg, reason)
    if leg is None:
        assert _reasons(motion) == {reason}
    else:
        assert _times(motion)["swing"] == (750, FASTEST_MS)


# --- P17-12: from the front the foot goes back about as fast as it comes forward in the picture

TURNED = [0, 15, 30, 40, 45, 50, 55, 60, 65, 70, 75, 80]
SIDE_VIEW = 45  # up to here the turned kick still reaches 10 torso lengths a second


def _swing_starts_at_the_top(motion: ClipMotion) -> bool:
    """The knee is bent most at 1.4 s, whichever way the camera looks."""
    top = _times(motion)["swing"][0]
    return top is not None and 1330 <= top <= 1450


@pytest.mark.parametrize("foot", ["right", None])
@pytest.mark.parametrize("degrees", TURNED)
def test_a_turned_kick_starts_its_swing_at_the_top(degrees: int, foot: Side | None) -> None:
    seen = synthetic.clip(synthetic.turned(synthetic.kick, degrees))
    motion = _analyze(seen, 1600, foot)
    assert motion.kicking_side.side == "right"
    assert _swing_starts_at_the_top(motion)
    times = _times(motion)
    assert times["swing"][1] == times["follow_through"][0] == 1600
    settled = times["follow_through"][1]
    assert settled is not None and 1700 <= settled <= 2100  # the leg stops at 1.9 s
    plain = _analyze(seen, None, foot)
    if degrees <= SIDE_VIEW:
        assert _swing_starts_at_the_top(plain)
    else:
        assert _reasons(plain) == {UNCLEAR}
        assert _reasons(_analyze(seen, 300, foot)) == {UNCLEAR}


@pytest.mark.parametrize("fps", [15, 60])
@pytest.mark.parametrize("degrees", TURNED)
def test_a_turned_kick_at_other_frame_rates(degrees: int, fps: int) -> None:
    seen = synthetic.clip(synthetic.turned(synthetic.kick, degrees), fps=fps)
    assert _swing_starts_at_the_top(_analyze(seen, 1600))


@pytest.mark.parametrize("degrees", TURNED)
def test_a_turned_kick_of_the_left_foot(degrees: int) -> None:
    seen = synthetic.clip(synthetic.turned(synthetic.mirrored(synthetic.kick), degrees))
    assert _swing_starts_at_the_top(_analyze(seen, 1600, "left"))


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("degrees", [0, 45, 50, 55, 60, 65])
def test_a_turned_kick_with_a_pixel_of_noise(degrees: int, seed: int) -> None:
    seen = synthetic.clip(synthetic.turned(synthetic.kick, degrees))
    assert _swing_starts_at_the_top(_analyze(synthetic.noisy(seen, seed), 1600))


@pytest.mark.parametrize("foot", ["right", None])
def test_straight_from_the_front_the_top_is_not_seen(foot: Side | None) -> None:
    """The knee angle is 0 or 180 degrees there, and 0 lasts into the strike: no top of a backswing.
    The mark and the slowing of the foot are still seen."""
    seen = synthetic.clip(synthetic.turned(synthetic.kick, 90))
    motion = _analyze(seen, 1600, foot)
    reasons = {p.phase_id: p.reason for p in motion.phases}
    assert reasons["preparation"] == "no_knee_flexion_observed"
    assert reasons["swing"] == "no_backswing_observed"
    assert _times(motion)["follow_through"][0] == 1600


@pytest.mark.parametrize("degrees", [0, 30, 45, 60, 80])
def test_a_deeper_bend_after_the_strike_does_not_make_it_a_backswing(degrees: int) -> None:
    """After this strike the knee opens, bends deeper than before it, and opens fast again."""
    seen = synthetic.clip(synthetic.turned(synthetic.kick_and_flick, degrees), seconds=2.8)
    assert _swing_starts_at_the_top(_analyze(seen, 1600))


@pytest.mark.parametrize("degrees", [0, 45, 60, 80])
def test_two_turned_kicks_stay_two_actions(degrees: int) -> None:
    seen = synthetic.clip(synthetic.turned(synthetic.two_kicks, degrees), seconds=3.6)
    assert _reasons(_analyze(seen, 1600)) == {"multiple_actions"}


def test_the_nudged_measurement_uses_the_mark_too() -> None:
    """Else every value of a phase found by the mark would count as one that vanished."""
    seen = synthetic.clip(synthetic.turned(synthetic.kick, 70))
    verdicts = assess(seen, _analyze(seen, 1600, None), ReliabilityRules())
    knee = [v for v in verdicts if v.metric_id == "right_knee_angle" and v.phase_id == "swing"]
    assert [v.probe_shift_degrees is None for v in knee] == [False]


def test_the_two_limits_can_be_set() -> None:
    raised = PhaseConfig(max_walking_speed=8.5)
    motion = analyze_clip(
        synthetic.stepped(4), dominant_foot="right", contact_pts_ms=FASTEST_MS, config=raised
    )
    assert _reasons(motion) == {NOTHING}


# --- the licensed kick filmed from the front (18 frames, the poses of the shared file)


def _licensed_kick() -> PoseSequence:
    cases = motion_cases.read(CONTRACT_DIR / "motion_cases.v1.json.gz")["cases"]
    (kick,) = (c for c in cases if c["name"] == "single_kick_lite_python")
    return PoseSequence.model_validate(kick["pose"])


@pytest.mark.parametrize("foot", ["right", None])
def test_the_licensed_kick(foot: Side | None) -> None:
    """Its fastest ankle is on the frame at 367 ms. That the phases are found says nothing about
    how right they are: nobody has labelled this clip."""
    pose = _licensed_kick()
    assert _reasons(_analyze(pose, foot=foot)) == {UNCLEAR}
    motion = _analyze(pose, 367, foot)
    assert motion.kicking_side.side == "right"
    assert _times(motion) == {
        "approach": (None, None),
        "preparation": (133, 300),
        "swing": (300, 367),
        "follow_through": (367, 467),
    }
