"""W11: why a clip cannot be analysed: nobody, several people, or too little to go on.

Priority: no usable timestamp, then nobody, then several people (over 10 % of decoded frames),
then too few frames with exactly one person; no measurement is reported for any of them.
"""

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion
from app.modules.pose.domain import PoseSequence

from tests.support import pose_synthetic as synthetic


def _reasons(motion: ClipMotion) -> set[str | None]:
    assert {p.status for p in motion.phases} == {"unknown"}
    return {p.reason for p in motion.phases}


def _analyse(seq: PoseSequence, foot: str | None = "right", mark: int | None = None) -> ClipMotion:
    return analyze_clip(seq, dominant_foot=foot, contact_pts_ms=mark)  # type: ignore[arg-type]


def test_two_people_in_every_frame_are_several_people_not_nobody() -> None:
    seq = synthetic.clip(synthetic.kick, people=lambda _i: 2)
    assert seq.coverage.frames_multiple_people == seq.coverage.frames_decoded
    assert _reasons(_analyse(seq)) == {"multiple_people"}


def test_nobody_in_any_frame_is_no_person() -> None:
    seq = synthetic.clip(synthetic.kick, people=lambda _i: 0)
    assert _reasons(_analyse(seq)) == {"no_person"}


def test_one_person_in_every_frame_is_analysed() -> None:
    # Rule 1 of P17-AI-7: phases need the mark, which is where the foot meets the ball.
    motion = _analyse(synthetic.clip(synthetic.kick), mark=1600)
    assert [p.status for p in motion.phases] == ["observed"] * 4


def test_few_crowded_frames_and_otherwise_nobody_is_too_little() -> None:
    seq = synthetic.clip(synthetic.kick, people=lambda i: 2 if i < 2 else 0)
    assert _reasons(_analyse(seq)) == {"insufficient_coverage"}


def test_many_crowded_frames_among_empty_ones_are_several_people() -> None:
    seq = synthetic.clip(synthetic.kick, people=lambda i: 2 if i % 4 == 0 else 0)
    assert _reasons(_analyse(seq)) == {"multiple_people"}


@pytest.mark.parametrize(("crowded", "refused"), [(6, False), (7, True)])
def test_the_threshold_is_ten_percent_of_the_decoded_frames(crowded: int, refused: bool) -> None:
    seq = synthetic.clip(synthetic.kick, seconds=2.0, people=lambda i: 2 if i < crowded else 1)
    assert seq.coverage.frames_decoded == 60
    motion = _analyse(seq)
    assert ({p.reason for p in motion.phases} == {"multiple_people"}) is refused


@pytest.mark.parametrize(
    ("crowded", "reason"), [(6, "insufficient_coverage"), (7, "multiple_people")]
)
def test_the_threshold_without_any_single_person_frame(crowded: int, reason: str) -> None:
    seq = synthetic.clip(synthetic.kick, seconds=2.0, people=lambda i: 2 if i < crowded else 0)
    assert _reasons(_analyse(seq)) == {reason}


def test_frames_without_a_usable_time_are_said_so() -> None:
    bodies = [[synthetic.landmarks(synthetic.standing(0), 1280, 720)]] * 30
    seq = synthetic.sequence(bodies, [None] * 30)
    assert seq.coverage.frames_analyzed == 0
    assert _reasons(_analyse(seq)) == {"no_usable_timestamp"}


def test_landmarks_that_cannot_be_used_are_said_so() -> None:
    names = tuple(synthetic.standing(0))
    seq = synthetic.clip(synthetic.standing, hidden=lambda _i: names)
    assert _reasons(_analyse(seq)) == {"landmarks_unusable"}


@pytest.mark.parametrize("share", [0.2, 1.0])
def test_a_refused_input_reports_no_measurement(share: float) -> None:
    """The single-person frames of a crowded clip may show different people: nothing is read."""
    seq = synthetic.clip(synthetic.kick, people=lambda i: 2 if i < 78 * share else 1)
    motion = _analyse(seq, mark=1500)
    assert motion.observations
    assert {(o.validity, o.value, o.min_visibility) for o in motion.observations} == {
        ("unknown", None, None)
    }
    assert {o.uncertainty_reason for o in motion.observations} == {"multiple_people"}
    assert {v for s in motion.series for v in s.values} == {None}
    assert seq.coverage.frames_multiple_people == pytest.approx(78 * share, abs=1)


def test_an_inferred_side_of_a_refused_input_names_the_input_problem() -> None:
    motion = _analyse(synthetic.clip(synthetic.kick, people=lambda _i: 2), foot=None)
    side = motion.kicking_side
    assert (side.side, side.source, side.reason) == (None, None, "multiple_people")


def test_the_users_foot_is_kept_for_a_refused_input_but_not_segmented() -> None:
    motion = _analyse(synthetic.clip(synthetic.kick, people=lambda _i: 2))
    side = motion.kicking_side
    assert (side.side, side.source, side.reason) == (
        "right",
        "user_dominant_foot",
        "multiple_people",
    )
    assert side.image_side is None
