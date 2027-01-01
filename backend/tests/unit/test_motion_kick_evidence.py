"""ADR-034, checked from outside: which leg may be named when the evidence is thin, and what must
not change the answer. Synthetic poses only."""

import json
from collections.abc import Callable, Sequence

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Side
from app.modules.motion.reliability import assess, gate
from app.modules.pose.domain import PoseSequence

from tests.support import pose_synthetic as synthetic
from tests.support.motion_cases import kick_after_a_step_of_the_other_leg, running_in_place
from tests.unit.test_motion_kicking_leg import EXAMPLE, _document  # pyright: ignore[reportPrivateUsage]

Motion = Callable[[float], synthetic.Body]


def at_rate(fps: float, seconds: float) -> list[int]:
    return [round(i * 1000 / fps) for i in range(round(seconds * fps) + 1)]


def recording(
    motion: Motion,
    times: list[int],
    start: float = 0.0,
    unseen: str | None = None,
    unseen_from: int = 0,
) -> PoseSequence:
    """``motion`` from ``start`` seconds on; ``unseen`` is hidden from picture ``unseen_from``."""
    return synthetic.clip(
        lambda t: motion(t + start),
        pts_ms=times,
        hidden=lambda i: (unseen,) if unseen and i >= unseen_from else (),
    )


def check(sequence: PoseSequence, mark: int, foot: Side | None = None) -> ClipMotion:
    return analyze_clip(sequence, dominant_foot=foot, contact_pts_ms=mark)


# --- a leg that was not seen is no evidence for the other one -------------------------------


@pytest.mark.parametrize("unseen", ["left_ankle", "right_ankle"])
def test_no_leg_when_the_other_ankle_was_never_seen_in_a_very_short_clip(unseen: str) -> None:
    """0.2 s of running in place. One ankle is in no picture at all."""
    body = running_in_place(1.3)
    if unseen == "right_ankle":
        body = synthetic.mirrored(body)
    motion = check(recording(body, at_rate(25, 0.2), start=1.4, unseen=unseen), mark=200)
    assert (motion.kicking_side.side, motion.contact.motion_check) == (None, "not_supported")


# The step is the left leg's, the kick the right leg's. The clip ends just after the strike and
# the pose model loses the kicking ankle for the last pictures.
LOST_AT_THE_END = [
    # gap_ms, swing_deg, start_s, end_s, pictures unseen at the end, mark_ms
    pytest.param(150, 70, 1.15, 1.70, 5, 350, id="mark on the strike, 0.5 s clip"),
    pytest.param(150, 80, 0.40, 1.75, 6, 1100, id="mark before the strike, 1.3 s clip"),
    pytest.param(400, 70, 0.40, 1.75, 6, 800, id="mark on the step, 1.3 s clip"),
]


@pytest.mark.parametrize(("gap", "swing", "start", "end", "lost", "mark"), LOST_AT_THE_END)
def test_the_step_leg_is_not_named_when_the_kicking_ankle_is_lost_at_the_end(
    gap: int, swing: float, start: float, end: float, lost: int, mark: int
) -> None:
    times = at_rate(30, end - start)
    body = kick_after_a_step_of_the_other_leg(gap, swing_deg=swing)
    sequence = recording(body, times, start, "right_ankle", len(times) - lost)
    assert check(sequence, mark).kicking_side.side in (None, "right")


def test_uneven_pictures_do_not_name_the_step_leg() -> None:
    body = synthetic.mirrored(kick_after_a_step_of_the_other_leg(150, swing_deg=55))
    times = [0, 33, 93, 153, 203, 243, 283, 303]
    sequence = recording(body, times, 1.3, "left_ankle", times.index(243))
    assert check(sequence, mark=200).kicking_side.side in (None, "left")


# --- what must not change the answer ---------------------------------------------------------

KICKS: dict[str, Motion] = {
    "kick": synthetic.kick,
    "step then kick": synthetic.quick_step_then_kick,
    "kick and flick": synthetic.kick_and_flick,
    "step 450 ms before": kick_after_a_step_of_the_other_leg(450, swing_deg=70),
}
NOT_KICKS: dict[str, Motion] = {
    "walking": synthetic.walking,
    "standing": synthetic.standing,
    "heels up": synthetic.heels_up,
    "running in place": running_in_place(2.0),
}
# When the ball is met, and the leg must be named. With a step 450 ms before, no leg is an answer.
STRIKE_MS = {"kick": 1600, "step then kick": 1350, "kick and flick": 1600}
RATES = [24, 25, 30, 50, 60]
UNEVEN = [sum([16, 50, 33, 20, 60, 33, 40][j % 7] for j in range(i)) for i in range(75)]


def answer(motion: ClipMotion) -> tuple[object, ...]:
    return (
        motion.kicking_side.side,
        motion.contact.motion_check,
        tuple((p.phase_id, p.status) for p in motion.phases),
    )


def assert_nothing_at_an_unsupported_mark(sequence: PoseSequence, motion: ClipMotion) -> None:
    shown = gate(motion, assess(sequence, motion))
    at_mark = [o.value for o in shown.observations if o.statistic == "at_mark"]
    assert at_mark
    if motion.contact.motion_check != "supported":
        assert at_mark == [None] * len(at_mark)
    else:
        assert motion.kicking_side.side is not None


def times_of(rate: int | None) -> list[int]:
    return UNEVEN if rate is None else at_rate(rate, 2.5)


@pytest.mark.parametrize("rate", [*RATES, None])
@pytest.mark.parametrize("name", KICKS)
def test_a_kick_gives_its_own_leg_whatever_rate_foot_or_clock(name: str, rate: int | None) -> None:
    body, times = KICKS[name], times_of(rate)
    for motion_fn, leg in (
        (body, "right"),
        (synthetic.mirrored(body), "left"),
    ):
        sequence = recording(motion_fn, times)
        for mark in (1350, 1600, 1850, 400):
            got = check(sequence, mark)
            assert got.kicking_side.side in (leg, None)
            if mark == STRIKE_MS.get(name):
                assert (got.kicking_side.side, got.contact.motion_check) == (leg, "supported")
            feet: Sequence[Side] = ("left", "right")
            for foot in feet:
                named = check(sequence, mark, foot)
                assert answer(named) == answer(got)
                assert [o.value for o in named.observations] == [o.value for o in got.observations]
            assert_nothing_at_an_unsupported_mark(sequence, got)


@pytest.mark.parametrize("rate", [*RATES, None])
@pytest.mark.parametrize("name", NOT_KICKS)
def test_what_is_not_a_kick_names_no_leg_and_shows_nothing_at_the_mark(
    name: str, rate: int | None
) -> None:
    for body in (NOT_KICKS[name], synthetic.mirrored(NOT_KICKS[name])):
        sequence = recording(body, times_of(rate))
        for mark in (400, 1350, 1600, 1850):
            got = check(sequence, mark, "right")
            assert (got.kicking_side.side, got.contact.motion_check) == (None, "not_supported")
            assert_nothing_at_an_unsupported_mark(sequence, got)


@pytest.mark.parametrize("name", [*KICKS, *NOT_KICKS])
def test_the_shape_of_the_picture_changes_nothing(name: str) -> None:
    """The same body on a landscape, an upright, a square and a small upright picture."""
    body, times = {**KICKS, **NOT_KICKS}[name], at_rate(30, 2.5)
    answers: set[tuple[tuple[object, ...], ...]] = set()
    for width, height, scale in ((1280, 720, 1), (720, 1280, 1), (1080, 1080, 1), (360, 640, 0.5)):
        seen = [
            {
                joint: (((x - 640) * 0.5 + 360) * scale, (y * 0.5 + 200) * scale)
                for joint, (x, y) in body(t / 1000).items()
            }
            for t in times
        ]
        people = [[synthetic.landmarks(points, width, height)] for points in seen]
        sequence = synthetic.sequence(people, times, width=width, height=height)
        answers.add(tuple(answer(check(sequence, mark)) for mark in (400, 1350, 1600, 1850)))
    assert len(answers) == 1


@pytest.mark.parametrize("name", [*KICKS, *NOT_KICKS])
def test_moving_every_time_by_the_same_amount_changes_nothing(name: str) -> None:
    sequence = recording({**KICKS, **NOT_KICKS}[name], at_rate(30, 2.5))
    frames = [
        f.model_copy(update={"pts_ms": None if f.pts_ms is None else f.pts_ms + 7001})
        for f in sequence.frames
    ]
    later = sequence.model_copy(
        update={"frames": frames, "duration_ms": sequence.duration_ms + 7001}
    )
    for mark in (400, 1600):
        before, after = check(sequence, mark), check(later, mark + 7001)
        assert answer(before) == answer(after)
        assert [o.value for o in before.observations] == [o.value for o in after.observations]


# --- documents -------------------------------------------------------------------------------


def test_a_version_1_document_is_written_back_unchanged() -> None:
    document = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    assert PoseMotionResult.model_validate(document).model_dump(mode="json") == document


def test_phases_of_a_leg_that_is_unknown_are_refused() -> None:
    document = _document(synthetic.kick)
    document["clips"][0]["motion"]["kicking_side"] = {
        "dominant_foot": None,
        "side": None,
        "source": None,
        "image_side": None,
        "reason": "kicking_side_ambiguous",
    }
    with pytest.raises(ValueError, match="phase_inconsistent"):
        PoseMotionResult.model_validate(document)
