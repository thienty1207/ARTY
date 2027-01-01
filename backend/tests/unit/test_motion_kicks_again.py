"""P17-QA-5: the kick phase rules once more, on invented players with run-ups of 1 to 4 steps.

The truth of every clip is how it is built: the leg is at the top of its backswing at ``top_ms``.
A phase may be unknown with a reason; it may not be the phase of another movement. Without a mark
there are no phases (P17-AI-7). The old guess stays as an option, ``GUESS``; the strict ``xfail``
tests are its known limits.
"""

import math
from random import Random

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion
from app.modules.motion.phases import PhaseConfig
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence
from app.modules.pose.extract import extract_pose
from app.modules.pose.ports import RawLandmark

from tests.support import pose_synthetic as synthetic
from tests.support.motion_cases import HIDDEN_TOP, USELESS_MARK, Run
from tests.support.motion_cases import run_pose as _pose
from tests.support.pose_synthetic import Body, side_view, smooth

GUESS = PhaseConfig(guess_without_mark=True)


def _spans(motion: ClipMotion) -> dict[str, tuple[int | None, int | None]]:
    return {p.phase_id: (p.start_pts_ms, p.end_pts_ms) for p in motion.phases}


def _of_the_kick(kick: Run, motion: ClipMotion) -> None:
    """Preparation ends and the swing starts at the top of the kick's backswing, or are unknown."""
    preparation_end = _spans(motion)["preparation"][1]
    swing_start = _spans(motion)["swing"][0]
    for name, ms in (("preparation end", preparation_end), ("swing start", swing_start)):
        assert ms is None or abs(ms - kick.top_ms) <= 100, (name, ms, kick.top_ms)


# --- what holds --------------------------------------------------------------------------------


def _random_run(random: Random) -> Run:
    return Run(
        steps=random.randint(1, 4),
        hz=random.choice([1.0, 1.4, 1.8, 2.2]),
        amp=random.choice([15, 30, 45]),
        step_knee=random.choice([60, 90, 120]),
        back_s=random.choice([0.2, 0.3, 0.45]),
        strike_s=random.choice([0.25, 0.35, 0.5]),
        back_thigh=random.choice([15, 30, 55]),
        knee=random.choice([50, 80, 110, 135]),
        front_thigh=random.choice([30, 70, 100]),
    )


@pytest.mark.parametrize("seed", range(4))
def test_a_mark_up_to_150_ms_off_never_gives_another_movement(seed: int) -> None:
    random = Random(seed)  # noqa: S311
    swings = 0
    for _ in range(12):
        kick = _random_run(random)
        fps = random.choice([24, 30, 60])
        pose = _pose(kick, fps=fps, view=random.choice([0, 30, 60]))
        mark = max(0, min(pose.duration_ms, kick.contact_ms + random.randint(-150, 150)))
        result = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark)
        _of_the_kick(kick, result)
        swings += _spans(result)["swing"][0] is not None
    assert swings >= 4  # an engine that always says unknown would pass the line above


def _skip(t: float) -> Body:
    """A hop with one knee coming up."""
    up = smooth(t, 0.3, 0.55) - smooth(t, 0.55, 0.85)
    body = side_view(400, (35 * up, 176 - 100 * up), (0.0, 176.0))
    return {name: (x, y - 40 * up) for name, (x, y) in body.items()}


@pytest.mark.parametrize("seed", range(3))
def test_a_skip_before_one_clear_kick_is_not_taken_for_it(seed: int) -> None:
    random = Random(seed)  # noqa: S311
    swings = 0
    for _ in range(8):
        kick = _random_run(random)
        kick = Run(**{**kick.__dict__, "steps": 0})

        def motion(t: float, kick: Run = kick) -> Body:
            return _skip(t) if t < 1.0 else kick.body(t - 1.0)

        pose = synthetic.clip(motion, seconds=kick.seconds + 1.0, fps=random.choice([30, 60]))
        start = _spans(analyze_clip(pose, dominant_foot="right", config=GUESS))["swing"][0]
        assert start is None or abs(start - kick.top_ms - 1000) <= 100, (kick, start)
        swings += start is not None
    assert swings >= 4


def test_what_the_extractor_writes_about_a_level_pose_is_read_again() -> None:
    """Shoulders and hips two units of the fifth decimal apart or less, some out of sight."""
    random = Random(7)  # noqa: S311
    steps = [0.0, 5e-6, -5e-6, 1e-5, -1e-5, 1e-9, -1e-9, 4.999999e-6, 5.000001e-6]
    turned = 0
    for _ in range(600):
        base = random.choice([0.3, 0.400005, 0.700005])
        body = [
            RawLandmark(
                0.5,
                base + random.choice(steps),
                0.0,
                0.1 if i in (11, 12, 23, 24) and random.random() < 0.25 else 0.99,
                0.99,
            )
            for i in range(33)
        ]
        written, _ = extract_pose(
            clip_id="c",
            role="single",
            source_kind="fake",
            source=FakeFrameSource([0], width=1280, height=720),
            estimator=FakeEstimator(lambda _i, body=body: [body]),
        )
        PoseSequence.model_validate_json(written.model_dump_json())
        turned += "upside_down" in (written.frames[0].unusable or {})
    assert turned > 100


def test_the_clips_of_the_defects_are_right_or_unknown_when_nothing_is_hidden() -> None:
    for kick in (USELESS_MARK, HIDDEN_TOP, HIDDEN_WITHOUT_A_MARK):
        result = analyze_clip(_pose(kick), dominant_foot="right", config=GUESS)
        _of_the_kick(kick, result)


# --- defects A and B, and the limits C, D and E of the guess without a mark ----------------------

HIDDEN_WITHOUT_A_MARK = Run(amp=45)


@pytest.mark.parametrize("where", ["at_the_start", "at_the_end"])
def test_a_mark_away_from_every_movement_does_not_choose_a_running_step(where: str) -> None:
    pose = _pose(USELESS_MARK)
    mark = 0 if where == "at_the_start" else pose.duration_ms
    result = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark)
    _of_the_kick(USELESS_MARK, result)
    assert [(p.status, p.reason) for p in result.phases] == [
        ("unknown", "contact_mark_conflicts_with_motion")
    ] * 4


@pytest.mark.parametrize("marked", [False, True], ids=["no_mark", "mark_80_ms_early"])
def test_a_hidden_top_of_the_backswing_is_not_taken_from_the_edge_of_the_gap(marked: bool) -> None:
    kick = HIDDEN_TOP
    pose = _pose(kick, hidden_ms=(-250, 0))
    mark = kick.contact_ms - 80 if marked else None
    result = analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark, config=GUESS)
    _of_the_kick(kick, result)


# C was that the guess took the run-up step for the whole kick. Without the user's foot (ADR-034)
# the two legs of the run are about as fast as each other, and the guess names neither.


def test_a_hidden_strike_without_a_mark_does_not_make_a_running_step_the_kick() -> None:
    pose = _pose(HIDDEN_WITHOUT_A_MARK, hidden_ms=(-150, 150))
    result = analyze_clip(pose, dominant_foot="right", config=GUESS)
    _of_the_kick(HIDDEN_WITHOUT_A_MARK, result)
    assert {p.reason for p in result.phases} == {"kicking_side_ambiguous"}


def test_a_strike_with_the_trunk_past_level_does_not_make_a_running_step_the_kick() -> None:
    kick = HIDDEN_WITHOUT_A_MARK
    low, high = kick.contact_ms / 1000 - 0.15, kick.contact_ms / 1000 + 0.15

    def lying_back(t: float) -> Body:
        body = kick.body(t)
        angle = math.radians(100) * (smooth(t, low - 0.1, low) - smooth(t, high, high + 0.1))
        x0 = (body["left_hip"][0] + body["right_hip"][0]) / 2
        y0 = body["right_hip"][1]
        for name, (x, y) in list(body.items()):
            if name.split("_")[1] in ("shoulder", "elbow", "wrist"):
                dx, dy = x - x0, y - y0
                body[name] = (
                    x0 + dx * math.cos(angle) + dy * math.sin(angle),
                    y0 - dx * math.sin(angle) + dy * math.cos(angle),
                )
        return body

    times = [round(i * 1000 / 30) for i in range(int(kick.seconds * 30))]
    bodies = [[synthetic.landmarks(lying_back(t / 1000), 1280, 720)] for t in times]
    pose, _ = extract_pose(
        clip_id="c",
        role="single",
        source_kind="fake",
        source=FakeFrameSource(times, width=1280, height=720),
        estimator=FakeEstimator(lambda i: bodies[i]),
    )
    dropped = [f for f in pose.frames if "upside_down" in (f.unusable or {})]
    if not dropped:
        raise RuntimeError("the fixture no longer leans past level")
    result = analyze_clip(pose, dominant_foot="right", config=GUESS)
    _of_the_kick(kick, result)
    assert {p.reason for p in result.phases} == {"kicking_side_ambiguous"}


# The kick is faster than the step before it in both clips below, so neither is the step "much
# faster than the strike" that phases.py names as a limit.

DEEPER_STEP = Run(
    hz=1.0, amp=15, back_s=0.3, strike_s=0.25, back_thigh=55, knee=135, front_thigh=70
)
BEND_INSIDE_THE_BURST = Run(
    steps=3, hz=1.0, amp=45, back_s=0.2, strike_s=0.25, back_thigh=30, knee=110, front_thigh=70
)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="D: guessing, the swing starts at the deeper knee bend of the step before",
)
def test_the_swing_does_not_start_at_the_deeper_bend_of_the_step_before() -> None:
    pose = _pose(DEEPER_STEP, fps=60, view=30)
    _of_the_kick(DEEPER_STEP, analyze_clip(pose, dominant_foot="right", config=GUESS))


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="E: guessing, a slower step is the kick: the kick's burst starts before its bend",
)
def test_a_slower_step_is_not_taken_when_the_kick_is_fast_from_its_backswing_on() -> None:
    pose = _pose(BEND_INSIDE_THE_BURST, view=60)
    _of_the_kick(BEND_INSIDE_THE_BURST, analyze_clip(pose, dominant_foot="right", config=GUESS))


def test_without_a_mark_there_are_no_phases() -> None:
    """The clips of the defects, and a kick that nothing is wrong with: no phase and one reason,
    also where the guess gives phases."""
    clean = Run(steps=0)
    guessed = analyze_clip(_pose(clean), dominant_foot="right", config=GUESS)
    assert _spans(guessed)["swing"][0] is not None
    for pose in (
        _pose(clean),
        _pose(HIDDEN_TOP, hidden_ms=(-250, 0)),
        _pose(HIDDEN_WITHOUT_A_MARK, hidden_ms=(-150, 150)),
        _pose(DEEPER_STEP, fps=60, view=30),
        _pose(BEND_INSIDE_THE_BURST, view=60),
    ):
        result = analyze_clip(pose, dominant_foot="right")
        assert [(p.status, p.start_pts_ms, p.end_pts_ms, p.reason) for p in result.phases] == [
            ("unknown", None, None, "contact_not_marked")
        ] * 4
        assert not [o for o in result.observations if o.phase_id and o.value is not None]


@pytest.mark.parametrize(
    ("kick", "fps", "view"), [(DEEPER_STEP, 60, 30), (BEND_INSIDE_THE_BURST, 30, 60)]
)
def test_a_mark_settles_the_clips_of_defects_d_and_e(kick: Run, fps: int, view: int) -> None:
    pose = _pose(kick, fps=fps, view=view)
    result = analyze_clip(pose, dominant_foot="right", contact_pts_ms=kick.contact_ms)
    _of_the_kick(kick, result)
