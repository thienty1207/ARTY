"""W10: no contact mark, clip or gap may make phases overlap or run backwards.

On the synthetic shot the top of the backswing is at 1433 ms and the foot has settled at 1867 ms.
"""

from itertools import accumulate
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, PhaseInterval
from app.modules.motion.phases import PhaseConfig
from app.modules.pose.domain import PoseSequence
from pydantic import ValidationError

from tests.support import pose_synthetic as synthetic
from tests.support.phases import assert_phase_invariants

CONFLICT = "contact_mark_conflicts_with_motion"
# Without a mark the engine gives no phases (rule 1 of P17-AI-7, tested in
# test_motion_kicks_again.py). The rules that found them without one are still tested, as an option.
GUESS = PhaseConfig(guess_without_mark=True)


def _phases(motion: ClipMotion) -> dict[str, PhaseInterval]:
    return {p.phase_id: p for p in motion.phases}


def _shot(mark: int | None = None) -> tuple[PoseSequence, ClipMotion]:
    seq = synthetic.clip(synthetic.kick)
    return seq, analyze_clip(seq, dominant_foot="right", contact_pts_ms=mark, config=GUESS)


def _unknown(motion: ClipMotion, name: str) -> str | None:
    phase = _phases(motion)[name]
    assert phase.status == "unknown", phase
    return phase.reason


@pytest.mark.parametrize(
    "mark", [None, 0, 200, 1050, 1067, 1200, 1350, 1433, 1450, 1500, 1600, 1867, 1900, 2300, 2567]
)
def test_no_contact_mark_makes_the_phases_overlap(mark: int | None) -> None:
    seq, motion = _shot(mark)
    assert_phase_invariants(motion, seq.duration_ms)
    assert motion.contact.pts_ms == mark  # the user's mark is kept, never moved
    assert motion.contact.status == ("unknown" if mark is None else "user_marked")


@pytest.mark.parametrize("before_the_top", [1200, 1350])
def test_a_mark_before_the_backswing_ends_conflicts(before_the_top: int) -> None:
    """Rule 2 of P17-AI-7: the foot only goes back there, so the preparation is unknown too. It
    was the one of the strike that comes later."""
    _, motion = _shot(before_the_top)
    assert {_unknown(motion, name) for name in _phases(motion)} == {CONFLICT}


def test_a_mark_at_the_top_of_the_backswing_keeps_the_preparation() -> None:
    _, plain = _shot()
    _, motion = _shot(1433)
    assert _phases(motion)["preparation"] == _phases(plain)["preparation"]
    assert _unknown(motion, "swing") == CONFLICT
    assert _unknown(motion, "follow_through") == CONFLICT


@pytest.mark.parametrize("after_settling", [1867, 1900, 2000])
def test_a_mark_after_the_foot_has_settled_conflicts(after_settling: int) -> None:
    _, plain = _shot()
    assert _phases(plain)["follow_through"].end_event == "ankle_slowed"
    _, motion = _shot(after_settling)
    assert _unknown(motion, "swing") == CONFLICT
    assert _unknown(motion, "follow_through") == CONFLICT


def test_a_mark_inside_the_swing_ends_it() -> None:
    _, motion = _shot(1500)
    phases = _phases(motion)
    # The knee is bent most at 1400; 1433 is only the last picture near it (version 1).
    assert (phases["swing"].start_pts_ms, phases["swing"].end_pts_ms) == (1400, 1500)
    assert phases["follow_through"].start_pts_ms == 1500


def test_a_swing_of_one_frame_is_not_observed() -> None:
    # 20 pictures a second: 1400, where the knee is bent most, is the only one up to the mark.
    seq = synthetic.clip(synthetic.kick, fps=20)
    motion = analyze_clip(seq, dominant_foot="right", contact_pts_ms=1420, config=GUESS)
    assert _unknown(motion, "swing") == "insufficient_coverage"
    assert _phases(motion)["follow_through"].status == "observed"


def test_an_unknown_phase_gets_no_angles() -> None:
    _, motion = _shot(1433)
    assert {o.phase_id for o in motion.observations} == {None, "approach", "preparation"}


def test_a_result_with_overlapping_phases_cannot_be_built() -> None:
    _, motion = _shot()
    data: dict[str, Any] = motion.model_dump()
    data["phases"][2]["start_pts_ms"] = data["phases"][1]["start_pts_ms"]
    with pytest.raises(ValidationError):
        ClipMotion.model_validate(data)


def _variable_rate() -> PoseSequence:
    pts = [t for t in accumulate([20, 50, 33, 45, 16, 60] * 13, initial=0) if t < 2600]
    return synthetic.clip(synthetic.kick, pts_ms=pts)


@pytest.mark.parametrize(
    "build",
    [
        _variable_rate,
        lambda: synthetic.clip(synthetic.kick, fps=12.0),
        lambda: synthetic.clip(synthetic.kick, seconds=1.2),
        lambda: synthetic.clip(synthetic.kick, seconds=1.5),
        lambda: synthetic.clip(synthetic.kick, seconds=0.3),
        lambda: synthetic.clip(synthetic.two_kicks, seconds=4.0),
        lambda: synthetic.clip(synthetic.walking, seconds=3.0),
        lambda: synthetic.clip(synthetic.standing, seconds=2.0),
        lambda: synthetic.clip(
            synthetic.kick, hidden=lambda i: ("right_ankle",) if 38 <= i < 46 else ()
        ),
    ],
    ids=["vfr", "12fps", "cut_at_1.2s", "cut_at_1.5s", "too_short", "twice", "walking",
         "standing", "lost_ankle"],
)  # fmt: skip
@pytest.mark.parametrize("share", [None, 0.0, 0.45, 0.55, 0.62, 0.75, 1.0])
def test_every_kind_of_clip_keeps_the_invariant(build: Any, share: float | None) -> None:
    seq = build()
    mark = None if share is None else round(seq.duration_ms * share)
    motion = analyze_clip(seq, dominant_foot="right", contact_pts_ms=mark, config=GUESS)
    assert_phase_invariants(motion, seq.duration_ms)
