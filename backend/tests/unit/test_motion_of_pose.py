"""P14-07: a motion says only what its own pose can support.

Each case takes a document the engine wrote and contradicts it in one place. The codes follow the
rules in tests/evidence/SPEC-003/contracts/README.md ("Phần motion"), not the reader.
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from pydantic import ValidationError

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.reliability import assess, gate
from app.modules.pose.domain import PoseSequence

from tests.support.pose_synthetic import clip, kick, standing

FRAMES = 78  # 2.6 s at 30 frames a second, the last one at 2567 ms
MARK = 1600  # exactly the time of frame 48
Motion = dict[str, Any]
Edit = Callable[[Motion], None]


def _pose() -> PoseSequence:
    """A right-footed kick without a person on frames 3 and 4."""
    return clip(kick, people=lambda i: 0 if i in (3, 4) else 1)


@pytest.fixture(scope="module")
def document() -> dict[str, Any]:
    pose = _pose()
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=MARK)
    return ClipAnalysis(pose=pose, motion=motion).model_dump(mode="json")


def _find(motion: Motion, phase: str | None, statistic: str = "median") -> dict[str, Any]:
    """The right knee, which this clip measures in every scope."""
    return next(
        o
        for o in motion["observations"]
        if (o["phase_id"], o["statistic"]) == (phase, statistic)
        and o["metric_id"] == "right_knee_angle"
    )


def _change(phase: str | None, statistic: str = "median", **fields: Any) -> Edit:
    return lambda motion: _find(motion, phase, statistic).update(fields)


def _counts(numerator: int, denominator: int) -> dict[str, Any]:
    ratio = round(numerator / denominator, 4) if denominator else None
    return {"numerator": numerator, "denominator": denominator, "ratio": ratio}


def _phase(motion: Motion, phase: str) -> dict[str, Any]:
    return next(p for p in motion["phases"] if p["phase_id"] == phase)


def _move_phase(phase: str, end: int) -> Edit:
    """The phase and its own observations agree with each other, not with the clip."""

    def change(motion: Motion) -> None:
        _phase(motion, phase)["end_pts_ms"] = end
        for o in motion["observations"]:
            if o["phase_id"] == phase:
                o["end_pts_ms"] = end

    return change


def _phase_counts(numerator: int, denominator: int) -> Edit:
    def change(motion: Motion) -> None:
        _phase(motion, "swing")["coverage"] = _counts(numerator, denominator)

    return change


def _series(motion: Motion, metric: str = "right_knee_angle") -> dict[str, Any]:
    return next(s for s in motion["series"] if s["metric_id"] == metric)


def _value_without_a_pose(motion: Motion) -> None:
    _series(motion)["values"][3] = 90.0


def _no_values(motion: Motion) -> None:
    for series in motion["series"]:
        series["values"] = [None] * FRAMES


def _keep(kept: Callable[[dict[str, Any]], bool]) -> Edit:
    def change(motion: Motion) -> None:
        motion["observations"] = [o for o in motion["observations"] if kept(o)]

    return change


def _mark_seen_by_one_metric_only(motion: Motion) -> None:
    _find(motion, None, "at_mark").update(
        start_pts_ms=None, end_pts_ms=None, coverage=_counts(0, 0), value=None,
        min_visibility=None, validity="unknown", uncertainty_reason="no_frame_near_mark",
    )  # fmt: skip


CONTRADICTIONS: dict[str, tuple[Edit, str]] = {
    "clip scope past the clip": (_change(None, end_pts_ms=999999), "observation_scope"),
    "clip scope shorter than the clip": (_change(None, end_pts_ms=1), "observation_scope"),
    "mark value from another frame": (
        _change(None, "at_mark", start_pts_ms=100, end_pts_ms=100), "observation_scope"),
    "mark value from outside the clip": (
        _change(None, "at_mark", start_pts_ms=999999, end_pts_ms=999999), "observation_scope"),
    "no frame at a mark that is on a frame": (
        _mark_seen_by_one_metric_only, "observation_scope"),
    "phase past the clip": (_move_phase("follow_through", 999999), "phase_inconsistent"),
    "phase that ends between two frames": (
        _move_phase("follow_through", 2001), "phase_inconsistent"),
    "more frames than the clip has": (
        _change(None, coverage=_counts(100000, 100000)), "coverage_mismatch"),
    "fewer frames than the clip has": (
        _change(None, coverage=_counts(70, 70)), "coverage_mismatch"),
    "more usable frames than values": (
        _change(None, coverage=_counts(77, 78)), "coverage_mismatch"),
    "more frames than its phase has": (
        _change("swing", coverage=_counts(500, 500)), "coverage_mismatch"),
    "phase with more frames than the clip": (
        _phase_counts(100000, 100000), "coverage_mismatch"),
    "a value on a frame without a pose": (_value_without_a_pose, "value_mismatch"),
    "a mark value unlike the series": (_change(None, "at_mark", value=1.0), "value_mismatch"),
    "a median unlike the series": (_change(None, value=0.5), "value_mismatch"),
    "a phase median unlike the series": (_change("swing", value=0.5), "value_mismatch"),
    "measured from a series without a value": (_no_values, "coverage_mismatch"),
    "no observations": (_keep(lambda _o: False), "observations_incomplete"),
    "unknown observations left out": (
        _keep(lambda o: o["metric_id"] != "left_elbow_angle"), "observations_incomplete"),
    "a phase without its observations": (
        _keep(lambda o: o["phase_id"] != "swing"), "observations_incomplete"),
    "a mark without its observations": (
        _keep(lambda o: o["statistic"] == "median"), "observations_incomplete"),
    "no series": (lambda m: m["series"].clear(), "series_incomplete"),
    "one series left out": (lambda m: m["series"].pop(), "series_incomplete"),
    "another method version than the series": (
        _change(None, method_version=99), "unknown_metric"),
}  # fmt: skip


@pytest.mark.parametrize(("change", "code"), CONTRADICTIONS.values(), ids=CONTRADICTIONS)
def test_a_motion_that_contradicts_its_clip_is_refused(
    document: dict[str, Any], change: Edit, code: str
) -> None:
    data = copy.deepcopy(document)
    ClipAnalysis.model_validate(data)
    change(data["motion"])
    assert data != document
    with pytest.raises(ValidationError) as caught:
        ClipAnalysis.model_validate(data)
    message = " | ".join(e["msg"] for e in caught.value.errors())
    assert code in message
    assert "999999" not in message and "100000" not in message


def test_the_document_is_the_one_the_cases_assume(document: dict[str, Any]) -> None:
    motion = document["motion"]
    assert (len(document["pose"]["frames"]), document["pose"]["duration_ms"]) == (FRAMES, 2567)
    assert [p["status"] for p in motion["phases"]] == ["observed"] * 4
    assert len(motion["observations"]) == 7 * (1 + 4 + 1)
    assert _find(motion, None)["coverage"] == _counts(76, 78)
    assert _find(motion, None, "at_mark")["start_pts_ms"] == MARK


# --- and everything the engine does write stays readable


def _no_frames() -> PoseSequence:
    """A document may hold no frame although a decoder refuses such a video."""
    data = clip(kick, pts_ms=[0]).model_dump(mode="json")
    counts = {k: 0 for k in data["coverage"] if k.startswith("frames_")}
    coverage = {**data["coverage"], **counts, "pose_ratio": None}
    empty = {"frames": [], "duration_ms": 0, "start_source_pts_ms": None, "coverage": coverage}
    return PoseSequence.model_validate(data | empty)


CLIPS: dict[str, Callable[[], PoseSequence]] = {
    "a kick with lost frames": _pose,
    "a person who stands": lambda: clip(standing),
    "no frame at all": lambda: _no_frames(),
    "one frame": lambda: clip(kick, pts_ms=[0]),
    "nobody in the picture": lambda: clip(kick, people=lambda _i: 0),
    "two people, refused": lambda: clip(kick, people=lambda _i: 2),
    "one person long enough to be refused with values": lambda: clip(
        kick, people=lambda i: 1 if i % 3 == 0 else 2
    ),
    "a hidden elbow": lambda: clip(kick, hidden=lambda _i: ("right_elbow",)),
    "a hidden hip on most frames": lambda: clip(
        kick, hidden=lambda i: ("right_hip",) if i % 4 else ()
    ),
    "a variable frame rate": lambda: clip(
        kick, pts_ms=[round(i * 25 + 9 * (i % 3)) for i in range(100)]
    ),
}


@pytest.mark.parametrize("foot", ["right", "left", None])
@pytest.mark.parametrize("make", CLIPS.values(), ids=CLIPS)
def test_what_the_engine_writes_is_read(make: Callable[[], PoseSequence], foot: Any) -> None:
    pose = make()
    seen = 0
    for mark in (None, 0, pose.duration_ms // 2, pose.duration_ms):
        motion = analyze_clip(pose, dominant_foot=foot, contact_pts_ms=mark)
        for one in (motion, gate(motion, assess(pose, motion))):
            text = ClipAnalysis(pose=pose, motion=one).model_dump_json()
            assert ClipAnalysis.model_validate_json(text).motion == one
            seen += 1
    assert seen == 8


def test_a_mark_far_from_every_frame_has_no_frame_and_is_read() -> None:
    pose = clip(kick, pts_ms=[0, 33, 67, 1000, 1033])
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=500)
    marked = [o for o in motion.observations if o.statistic == "at_mark"]
    assert {(o.start_pts_ms, o.uncertainty_reason) for o in marked} == {
        (None, "no_frame_near_mark")
    }
    ClipAnalysis(pose=pose, motion=motion)


def test_a_mark_between_two_frames_takes_the_earlier_one() -> None:
    pose = clip(kick, pts_ms=[0, 40, 80])
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=60)
    data = ClipAnalysis(pose=pose, motion=motion).model_dump(mode="json")
    marked = [o for o in data["motion"]["observations"] if o["statistic"] == "at_mark"]
    assert {o["start_pts_ms"] for o in marked} == {40}
    for o in marked:
        o["start_pts_ms"] = o["end_pts_ms"] = 80
    with pytest.raises(ValidationError, match="observation_scope"):
        ClipAnalysis.model_validate(data)


def test_a_refused_clip_keeps_its_counts_and_no_value() -> None:
    """The counts are of the pose; a value would need the person it is of (W11)."""
    pose = clip(kick, people=lambda i: 1 if i % 3 == 0 else 2)
    motion = analyze_clip(pose, dominant_foot="right")
    data = ClipAnalysis(pose=pose, motion=motion).model_dump(mode="json")
    assert _find(data["motion"], None)["coverage"] == _counts(26, 78)
    assert all(v is None for s in data["motion"]["series"] for v in s["values"])
    _find(data["motion"], None)["coverage"] = _counts(27, 78)  # one more than there are poses
    with pytest.raises(ValidationError, match="coverage_mismatch"):
        ClipAnalysis.model_validate(data)
