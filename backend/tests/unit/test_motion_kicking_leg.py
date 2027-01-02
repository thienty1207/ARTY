"""W36 and W37 (ADR-034): the movement around the mark says which leg kicked and whether the mark
is on a kick; the dominant foot decides neither.

The synthetic shot at 30 fps, marked at 1600 ms, has the kicking knee at 145 degrees
(175 - 105 + 100 * 0.75 in ``synthetic.kick``) and the standing knee at 176.
"""

import json
import math
import os
from collections.abc import Callable
from pathlib import Path
from random import Random
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import PHASE_METHOD_VERSION, ClipMotion, MetricObservation
from app.modules.motion.reliability import ReliabilityRules, assess, gate
from app.modules.pose.domain import PoseSequence
from pydantic import ValidationError

from tests.support import pose_synthetic as synthetic
from tests.support.motion_cases import _mirrored

Motion = Callable[[float], synthetic.Body]
FEET = [None, "right", "left"]
LEGS = {"right": synthetic.kick, "left": _mirrored(synthetic.kick)}
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
EXAMPLE = CONTRACT_DIR / "pose_motion.v1.example.json"


def _jump(right: float, left: float) -> Motion:
    """Both heels up behind, then down; the arguments scale each leg."""

    def body(t: float) -> synthetic.Body:
        up = synthetic.smooth(t, 1.4, 1.6) - synthetic.smooth(t, 1.6, 1.8)
        legs = [(-10 * up * scale, 176 - 140 * up * scale) for scale in (right, left)]
        return synthetic.side_view(400, legs[0], legs[1])

    return body


def _running_in_place(right: float, left: float, hz: float) -> Motion:
    def body(t: float) -> synthetic.Body:
        legs = []
        for scale, phase in ((right, 0.0), (left, math.pi)):
            up = (1 - math.cos(2 * math.pi * hz * t + phase)) / 2
            legs.append((60 * scale * up, 175 - 130 * scale * up))
        return synthetic.side_view(400, legs[0], legs[1])

    return body


def _standing_leg_swings_early(t: float) -> synthetic.Body:
    """The left leg swings fast at 0.25-0.55 s; the right-footed shot starts at 1 s."""
    if t >= 1.0:
        return synthetic.kick(t - 1.0)
    up = synthetic.smooth(t, 0.35, 0.45) - synthetic.smooth(t, 0.45, 0.55)
    bend = synthetic.smooth(t, 0.25, 0.35) - synthetic.smooth(t, 0.45, 0.55)
    return synthetic.side_view(200, (0.0, 175.0), (130 * up, 176 - 130 * bend))


def _run(
    motion: Motion, foot: Any, mark: int | None = 1600, **kw: Any
) -> tuple[PoseSequence, ClipMotion]:
    seq = synthetic.clip(motion, **kw)
    return seq, analyze_clip(seq, dominant_foot=foot, contact_pts_ms=mark)


def _at_mark(motion: ClipMotion) -> dict[str, MetricObservation]:
    return {o.metric_id: o for o in motion.observations if o.statistic == "at_mark"}


def _gated(seq: PoseSequence, motion: ClipMotion) -> ClipMotion:
    return gate(motion, assess(seq, motion))


def _values(motion: ClipMotion) -> dict[str, float | None]:
    return {name: o.value for name, o in _at_mark(motion).items()}


def _check(motion: ClipMotion) -> tuple[Any, Any]:
    contact = motion.contact.model_dump()
    return contact.get("motion_check", "<absent>"), contact.get("motion_reason", "<absent>")


def _swung(motion: ClipMotion) -> bool:
    return any(
        p.status == "observed" and p.phase_id in ("swing", "follow_through") for p in motion.phases
    )


def _assert_says_one_thing(motion: ClipMotion) -> None:
    side = motion.kicking_side
    assert (side.side is None) == (side.reason is not None), side
    assert side.source == (None if side.side is None else "motion_inference"), side
    check, reason = _check(motion)
    if motion.contact.pts_ms is None:
        assert (check, reason) == (None, None)
    else:
        assert check == ("supported" if _swung(motion) else "not_supported")
        assert (reason is not None) == (check == "not_supported"), (check, reason)


def _assert_nothing_at_mark(seq: PoseSequence, motion: ClipMotion) -> None:
    gated = _gated(seq, motion)
    assert _at_mark(gated), "the values at the mark are stated as unknown, not dropped"
    assert _values(gated) == dict.fromkeys(_values(gated))  # every one None, not 0
    assert gated.series == motion.series
    check, reason = _check(gated)
    assert check == "not_supported" and reason
    for name, before in _at_mark(motion).items():
        after = _at_mark(gated)[name]
        assert after.validity == "unknown" and after.uncertainty_reason
        if before.validity == "measured":
            assert after.uncertainty_reason == reason, name


# 1 and 6: the leg that moved is the leg, whatever foot the user named --------------------------


@pytest.mark.parametrize("leg", ["right", "left"])
@pytest.mark.parametrize("foot", ["right", "left"])
def test_the_dominant_foot_changes_nothing_but_itself(leg: str, foot: str) -> None:
    seq, named = _run(LEGS[leg], foot)
    _, unnamed = _run(LEGS[leg], None)
    assert unnamed.kicking_side.side == leg
    assert named.kicking_side.dominant_foot == foot
    assert named.kicking_side.model_dump() == {
        **unnamed.kicking_side.model_dump(),
        "dominant_foot": foot,
    }
    assert named.phases == unnamed.phases
    assert named.contact == unnamed.contact
    assert _gated(seq, named).observations == _gated(seq, unnamed).observations


@pytest.mark.parametrize("foot", FEET)
def test_a_mirrored_clip_gives_the_mirrored_leg_and_the_same_knees(foot: Any) -> None:
    seq_r, right = _run(LEGS["right"], foot)
    seq_l, left = _run(LEGS["left"], foot)
    assert (right.kicking_side.side, left.kicking_side.side) == ("right", "left")
    assert right.phases == left.phases
    a, b = _values(_gated(seq_r, right)), _values(_gated(seq_l, left))
    assert a["right_knee_angle"] == b["left_knee_angle"]
    assert a["left_knee_angle"] == b["right_knee_angle"]


@pytest.mark.parametrize("leg", ["right", "left"])
@pytest.mark.parametrize("foot", FEET)
def test_a_proper_kick_gives_the_knee_of_the_leg_that_kicked(leg: str, foot: Any) -> None:
    seq, motion = _run(LEGS[leg], foot)
    assert motion.kicking_side.side == leg
    assert _values(_gated(seq, motion))[f"{leg}_knee_angle"] == pytest.approx(145, abs=0.1)
    assert _swung(motion)


# 2, 3 and 4: no leg is claimed that the movement does not show ---------------------------------

BOTH_LEGS = {
    "walking": synthetic.walking,
    "jump": _jump(1, 1),
    "jump_right_a_bit_more": _jump(1, 0.93),
    "jump_left_a_bit_more": _jump(0.93, 1),
    "running_right_a_bit_more": _running_in_place(1, 0.93, 3.2),
    "running_left_a_bit_more": _running_in_place(0.93, 1, 3.2),
    "fast_running_right_a_bit_more": _running_in_place(1, 0.93, 3.6),
    "fast_running_left_a_bit_more": _running_in_place(0.93, 1, 3.6),
}


@pytest.mark.parametrize("name", BOTH_LEGS)
@pytest.mark.parametrize("foot", FEET)
def test_two_legs_that_move_alike_are_no_kicking_leg(name: str, foot: Any) -> None:
    seq, motion = _run(BOTH_LEGS[name], foot)
    assert motion.kicking_side.side is None, motion.kicking_side
    assert motion.kicking_side.reason
    _assert_nothing_at_mark(seq, motion)
    _assert_says_one_thing(motion)


@pytest.mark.parametrize("leg,other", [("right", "left"), ("left", "right")])
@pytest.mark.parametrize("since_ms", [1100, 1400])
@pytest.mark.parametrize("foot", FEET)
def test_a_hidden_kicking_leg_does_not_make_the_other_one_kick(
    leg: str, other: str, since_ms: int, foot: Any
) -> None:
    def hidden(i: int) -> tuple[str, ...]:
        return (f"{leg}_knee", f"{leg}_ankle") if since_ms <= i * 1000 / 30 <= 2200 else ()

    seq, motion = _run(LEGS[leg], foot, hidden=hidden)
    assert motion.kicking_side.side != other, motion.kicking_side
    _assert_nothing_at_mark(seq, motion)
    _assert_says_one_thing(motion)


@pytest.mark.parametrize("foot", FEET)
def test_a_standing_leg_that_moved_earlier_is_not_the_kicking_leg(foot: Any) -> None:
    seq, motion = _run(_standing_leg_swings_early, foot, mark=2600, seconds=3.6)
    assert motion.kicking_side.side == "right", motion.kicking_side
    assert _values(_gated(seq, motion))["right_knee_angle"] == pytest.approx(145, abs=0.1)
    assert _swung(motion)
    _assert_says_one_thing(motion)


# 5: a mark that is not on a kick gives no value ------------------------------------------------

NOT_ON_A_KICK: dict[str, tuple[Motion, int, dict[str, Any]]] = {
    "walking": (synthetic.walking, 1600, {}),
    "standing": (synthetic.standing, 1600, {}),
    "jump": (_jump(1, 1), 1600, {}),
    "mark_at_0": (synthetic.kick, 0, {}),
    "mark_at_the_top_of_the_backswing": (synthetic.kick, 1433, {}),
    "mark_after_the_foot_settled": (synthetic.kick, 1900, {}),
    "mark_long_after": (synthetic.kick, 3400, {"seconds": 3.6}),
    "two_people": (synthetic.kick, 1600, {"people": lambda _i: 2}),
}


@pytest.mark.parametrize("name", NOT_ON_A_KICK)
@pytest.mark.parametrize("foot", FEET)
def test_a_mark_that_is_not_on_a_kick_gives_no_value(name: str, foot: Any) -> None:
    motion_fn, mark, kw = NOT_ON_A_KICK[name]
    seq, motion = _run(motion_fn, foot, mark=mark, **kw)
    _assert_nothing_at_mark(seq, motion)
    _assert_says_one_thing(motion)


@pytest.mark.parametrize("motion_fn,leg", [(synthetic.kick, "right"), (synthetic.walking, None)])
@pytest.mark.parametrize("foot", FEET)
def test_every_mark_says_one_thing(motion_fn: Motion, leg: str | None, foot: Any) -> None:
    for mark in range(0, 2600, 100):
        seq, motion = _run(motion_fn, foot, mark=mark)
        assert motion.kicking_side.side in (None, leg), (mark, motion.kicking_side)
        _assert_says_one_thing(motion)
        if _check(motion)[0] != "supported":
            _assert_nothing_at_mark(seq, motion)


# 7, 8 and 9 ------------------------------------------------------------------------------------


@pytest.mark.parametrize("foot", [None, "right"])
def test_a_reference_clip_is_judged_on_its_own_movement(foot: Any) -> None:
    seq, motion = _run(LEGS["left"], foot, role="reference")
    assert motion.kicking_side.side == "left"
    assert _values(_gated(seq, motion))["left_knee_angle"] == pytest.approx(145, abs=0.1)
    assert _check(motion) == ("supported", None)


def _uneven(seed: int) -> list[int]:
    random, times = Random(seed), [0]  # noqa: S311
    while times[-1] < 2600:
        times.append(times[-1] + random.randint(15, 55))
    return times


RATES: dict[str, dict[str, Any]] = {
    **{f"{fps}fps": {"fps": fps} for fps in (24, 25, 30, 50, 60)},
    **{f"uneven{seed}": {"pts_ms": _uneven(seed)} for seed in (1, 2, 3)},
}


@pytest.mark.parametrize("rate", RATES)
@pytest.mark.parametrize("leg,other", [("right", "left"), ("left", "right")])
def test_the_frame_rate_changes_neither_the_leg_nor_the_check(
    rate: str, leg: str, other: str
) -> None:
    for foot in (other, None):  # the wrong foot first
        _, motion = _run(LEGS[leg], foot, **RATES[rate])
        assert motion.kicking_side.side == leg, (foot, motion.kicking_side)
        assert _swung(motion)
        assert _check(motion) == ("supported", None)
    seq, walk = _run(synthetic.walking, other, **RATES[rate])
    assert walk.kicking_side.side is None, walk.kicking_side
    _assert_nothing_at_mark(seq, walk)


@pytest.mark.parametrize("foot", ["right", "left"])
def test_without_a_mark_the_foot_decides_nothing_and_nothing_is_checked(foot: str) -> None:
    _, named = _run(synthetic.kick, foot, mark=None)
    _, unnamed = _run(synthetic.kick, None, mark=None)
    assert named.kicking_side.side in (None, "right"), named.kicking_side
    assert named.kicking_side.side == unnamed.kicking_side.side
    assert named.phases == unnamed.phases
    assert not _at_mark(named)
    assert _check(named) == (None, None)


# Contract v2, and v1 left as it was ------------------------------------------------------------


def _document(motion_fn: Motion, mark: int | None = 1600) -> dict[str, Any]:
    seq, motion = _run(motion_fn, "right", mark=mark)
    clips = [ClipAnalysis(pose=seq, motion=_gated(seq, motion))]
    return PoseMotionResult(session_id=None, clips=clips).model_dump(mode="json")


def test_the_versions_are_the_new_ones() -> None:
    assert ReliabilityRules().version == "arty.reliability/1"
    assert PHASE_METHOD_VERSION == 3
    _, motion = _run(synthetic.kick, None)
    assert {p.method_version for p in motion.phases} == {3}


@pytest.mark.parametrize("motion_fn", [synthetic.kick, synthetic.walking])
def test_the_engine_writes_version_2_and_reads_it_back(motion_fn: Motion) -> None:
    document = _document(motion_fn)
    assert document["schema_version"] == 2
    assert PoseMotionResult.model_validate(document).model_dump(mode="json") == document


NO_LEG = {"side": None, "source": None, "image_side": None, "reason": None}
NO_REASON = {"motion_reason": None}
REFUSED = {"motion_check": "not_supported", "motion_reason": "x"}
SUPPORTED = {"motion_check": "supported", **NO_REASON}
KICK, WALK = (synthetic.kick, 1600), (synthetic.walking, 1600)
CONTRADICTIONS: dict[str, tuple[tuple[Motion, int | None], str, dict[str, Any]]] = {
    "the_v1_source": (KICK, "kicking_side", {"source": "user_dominant_foot"}),
    "a_leg_and_a_reason": (KICK, "kicking_side", {"reason": "no_kick_motion"}),
    "no_leg_and_no_reason": (KICK, "kicking_side", NO_LEG),
    "a_mark_unchecked": (KICK, "contact", {"motion_check": None}),
    "supported_with_a_reason": (KICK, "contact", {"motion_reason": "x"}),
    "refused_without_a_reason": (WALK, "contact", NO_REASON),
    "supported_without_a_swing": (WALK, "contact", SUPPORTED),
    "refused_with_a_swing": (KICK, "contact", REFUSED),
    "checked_without_a_mark": ((synthetic.kick, None), "contact", SUPPORTED),
}


@pytest.mark.parametrize("name", CONTRADICTIONS)
def test_a_version_2_document_that_contradicts_itself_is_refused(name: str) -> None:
    case, section, update = CONTRADICTIONS[name]
    document = _document(*case)
    assert document["schema_version"] == 2
    PoseMotionResult.model_validate(document)
    document["clips"][0]["motion"][section].update(update)
    with pytest.raises(ValidationError):
        PoseMotionResult.model_validate(document)


@pytest.mark.parametrize("only_one_phase", [True, False])
def test_phases_of_the_other_contract_are_refused(only_one_phase: bool) -> None:
    """Version 3 of the phases checks the mark and version 2 of the document says so."""
    old, new = json.loads(EXAMPLE.read_text(encoding="utf-8")), _document(synthetic.kick)
    for document, version in ((old, 3), (new, 2)):
        PoseMotionResult.model_validate(document)
        phases = document["clips"][0]["motion"]["phases"]
        for phase in phases[:1] if only_one_phase else phases:
            phase["method_version"] = version
        with pytest.raises(ValidationError, match="phase_inconsistent"):
            PoseMotionResult.model_validate(document)


@pytest.mark.parametrize("reason", [None, "other_leg_moves_faster"])
def test_a_version_1_document_stays_readable(reason: str | None) -> None:
    document = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    document["clips"][0]["motion"]["kicking_side"]["reason"] = reason
    read = PoseMotionResult.model_validate(document)
    side = read.clips[0].motion.kicking_side
    assert read.schema_version == 1
    assert (side.side, side.source, side.reason) == ("right", "user_dominant_foot", reason)
