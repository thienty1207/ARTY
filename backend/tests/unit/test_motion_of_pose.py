"""P14-07, W25, P14-19: a motion says only what its own pose can support.

Each case takes a document the engine wrote and contradicts it in one place. The codes follow the
rules in tests/evidence/SPEC-003/contracts/README.md ("Phần motion"), not the reader.
"""

import copy
import math
import os
import random
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.reliability import assess, gate
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence
from app.modules.pose.extract import extract_pose
from app.modules.pose.ports import RawLandmark

from tests.support import motion_cases
from tests.support.pose_synthetic import clip, kick, landmarks, sequence, standing

# The same place as the other contracts: the test stack mounts tests/contract at /contract.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent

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


# --- W25: a measurement needs the landmarks it is made of, not only a person in the frame


NAMES = {"left_shoulder": 11, "right_shoulder": 12, "right_wrist": 16}
NAMES |= {"left_knee": 25, "right_knee": 26, "left_ankle": 27, "right_ankle": 28}
UNUSABLE: dict[str, tuple[int, float | None]] = {
    # reason -> the column of [x, y, z, visibility, presence] that gives it, and its value
    "low_presence": (4, 0.0),
    "low_visibility": (3, 0.0),
    "out_of_frame": (0, 1.9),
    "non_finite": (1, None),
}
NEEDED_BY = {
    "right_knee": {"right_knee_angle", "right_hip_angle"},
    "left_knee": {"left_knee_angle", "left_hip_angle"},
    "right_ankle": {"right_knee_angle"},
    "right_wrist": {"right_elbow_angle"},
    "right_shoulder": {"right_hip_angle", "right_elbow_angle", "trunk_lean_image_plane"},
}


def _full_kick(foot: str = "right") -> PoseSequence:
    """78 frames of one person; the left-footed kick is the same body with its sides swapped."""

    def swapped(t: float) -> dict[str, Any]:
        other = {"left": "right", "right": "left"}
        sides = ((name.split("_", 1), point) for name, point in kick(t).items())
        return {f"{other[side]}_{joint}": point for (side, joint), point in sides}

    return clip(kick if foot == "right" else swapped)


def _document(pose: PoseSequence, foot: Any = "right", mark: int | None = MARK) -> dict[str, Any]:
    motion = analyze_clip(pose, dominant_foot=foot, contact_pts_ms=mark)
    return ClipAnalysis(pose=pose, motion=motion).model_dump(mode="json")


def _lose(pose: dict[str, Any], landmark: str, reason: str, frames: range) -> None:
    """What a producer writes when it cannot use the landmark on these frames."""
    column, value = UNUSABLE[reason]
    for i in frames:
        frame = pose["frames"][i]
        frame["landmarks"][NAMES[landmark]][column] = value
        frame["unusable"].setdefault(reason, []).append(NAMES[landmark])


def _again(data: dict[str, Any], foot: Any = "right") -> dict[str, Any]:
    """The document the engine writes for the pose of ``data``; the reader has taken it."""
    mark = data["motion"]["contact"]["pts_ms"]
    return _document(PoseSequence.model_validate(data["pose"]), foot, mark)


def _message(data: dict[str, Any]) -> str:
    with pytest.raises(ValidationError) as caught:
        ClipAnalysis.model_validate(data)
    return " | ".join(e["msg"] for e in caught.value.errors())


@pytest.mark.parametrize("reason", UNUSABLE)
@pytest.mark.parametrize("landmark", NEEDED_BY)
@pytest.mark.parametrize(
    "frames", [range(FRAMES), range(10, 20), range(48, 49)], ids=["all", "some", "at the mark"]
)
def test_a_value_without_its_landmark_is_refused(reason: str, landmark: str, frames: range) -> None:
    data = _document(_full_kick())
    _lose(data["pose"], landmark, reason, frames)
    assert "value_mismatch" in _message(data)
    # Measured again, the same pose is read: what is gone is unknown and the rest is as it was.
    again = _again(data)
    for before, after in zip(data["motion"]["series"], again["motion"]["series"], strict=True):
        lost = frames if before["metric_id"] in NEEDED_BY[landmark] else ()
        assert after["values"] == [None if i in lost else v for i, v in enumerate(before["values"])]


def test_a_knee_that_is_never_seen_is_unknown_and_not_the_old_170_degrees() -> None:
    """The reproduction of W25."""
    data = _document(_full_kick())
    assert (_find(data["motion"], None)["value"], FRAMES) == (170.003, 78)
    _lose(data["pose"], "right_knee", "low_presence", range(FRAMES))
    knee = _find(_again(data)["motion"], None)
    assert (knee["value"], knee["uncertainty_reason"]) == (None, "landmarks_unusable")
    assert knee["coverage"] == _counts(0, FRAMES)
    message = _message(data)
    assert "value_mismatch" in message and "170.003" not in message


def test_a_landmark_no_metric_needs_may_be_missing() -> None:
    data = _document(_full_kick())
    for frame in data["pose"]["frames"]:  # the nose, which the synthetic body never shows
        frame["landmarks"][0] = [None] * 5
        frame["unusable"]["low_visibility"].remove(0)
        frame["unusable"]["non_finite"] = [0]
    assert ClipAnalysis.model_validate(data).motion.model_dump(mode="json") == data["motion"]
    assert _again(data)["motion"] == data["motion"]


def test_a_missing_landmark_that_nobody_flagged_is_still_missing() -> None:
    data = _document(_full_kick())
    data["pose"]["frames"][5]["landmarks"][NAMES["right_knee"]][2] = None  # z alone
    assert "value_mismatch" in _message(data)
    assert _series(_again(data)["motion"])["values"][5] is None


def _forget_frame_5(motion: Motion) -> None:
    """The right knee is left out on one frame, and every count says so."""
    _series(motion)["values"][5] = None
    for o in motion["observations"]:
        inside = o["start_pts_ms"] <= 167 <= o["end_pts_ms"]
        if o["metric_id"] == "right_knee_angle" and o["statistic"] == "median" and inside:
            counts = o["coverage"]
            o["coverage"] = _counts(counts["numerator"] - 1, counts["denominator"])


def test_a_value_that_the_landmarks_allow_is_not_left_out() -> None:
    data = _document(_full_kick())
    _forget_frame_5(data["motion"])
    assert "value_mismatch" in _message(data)


@pytest.mark.parametrize("landmark", ["left_ankle", "right_ankle", "right_wrist"])
def test_a_value_of_other_coordinates_is_refused(landmark: str) -> None:
    """Every landmark stays usable; one moves by the last decimal that is written, on one frame."""
    data = _document(_full_kick())
    data["pose"]["frames"][30]["landmarks"][NAMES[landmark]][0] += 1e-5
    assert "value_mismatch" in _message(data)
    assert _again(data)["motion"]["series"] != data["motion"]["series"]


def test_an_angle_does_not_depend_on_where_the_body_is() -> None:
    """The reader compares values, so a body that has moved as a whole keeps its motion."""
    data = _document(_full_kick())
    for frame in data["pose"]["frames"]:
        for row in frame["landmarks"]:
            row[0] += 0.01
    ClipAnalysis.model_validate(data)


@pytest.mark.parametrize("foot", ["right", "left"])
def test_a_phase_counts_the_frames_that_show_the_kicking_leg(foot: str) -> None:
    data = _document(_full_kick(foot), foot)
    end = _phase(data["motion"], "swing")["end_pts_ms"]
    last = next(i for i, f in enumerate(data["pose"]["frames"]) if f["pts_ms"] == end)
    other = "left" if foot == "right" else "right"
    _lose(data["pose"], f"{foot}_ankle", "low_visibility", range(last, last + 1))
    _lose(data["pose"], f"{other}_ankle", "low_visibility", range(last - 3, last))
    again = _again(data, foot)
    counts = _phase(again["motion"], "swing")["coverage"]
    assert counts["denominator"] - counts["numerator"] == 1  # the other leg is not the kick
    for numerator in (counts["numerator"] - 1, counts["numerator"] + 1):
        wrong = copy.deepcopy(again)
        _phase(wrong["motion"], "swing")["coverage"] = _counts(numerator, counts["denominator"])
        assert "coverage_mismatch" in _message(wrong)


def test_a_phase_is_of_a_leg() -> None:
    data = _document(_full_kick())
    data["motion"]["kicking_side"] = {
        "dominant_foot": None, "side": None, "source": None, "image_side": None,
        "mirrored": "not_detectable", "reason": "no_kick_motion",
    }  # fmt: skip
    assert "phase_inconsistent" in _message(data)


# --- a clip that was refused: no value, and the counts of its pose


def _two_people() -> PoseSequence:
    """One person on 26 of 78 frames, and the right knee hidden on 13 of those."""
    return clip(
        kick,
        people=lambda i: 1 if i % 3 == 0 else 2,
        hidden=lambda i: ("right_knee",) if i % 6 == 0 else (),
    )


def _all_unknown(motion: Motion) -> None:
    _no_values(motion)
    for o in motion["observations"]:
        counts = o["coverage"]
        if o["statistic"] == "at_mark":
            o["coverage"] = _counts(0, counts["denominator"])
        o.update(value=None, min_visibility=None, validity="unknown")
        o["uncertainty_reason"] = "multiple_people"


def _phases_unknown(motion: Motion) -> None:
    for phase in motion["phases"]:
        phase.update(dict.fromkeys(("start_pts_ms", "end_pts_ms", "start_event", "end_event")))
        phase.update(status="unknown", validity="unknown", coverage=None, reason="multiple_people")
    motion["observations"] = [o for o in motion["observations"] if o["phase_id"] is None]


def test_the_counts_of_a_refused_clip_are_those_of_its_landmarks() -> None:
    data = _document(_two_people())
    assert _find(data["motion"], None)["coverage"] == _counts(13, 78)
    assert _find(data["motion"], None, "at_mark")["coverage"] == _counts(0, 1)
    for phase_and_statistic, wrong in (
        ((None, "median"), _counts(12, 78)),
        ((None, "median"), _counts(26, 78)),  # the frames with a person, not with the knee
        ((None, "at_mark"), _counts(1, 1)),
    ):
        changed = copy.deepcopy(data)
        _find(changed["motion"], *phase_and_statistic)["coverage"] = wrong
        assert "coverage_mismatch" in _message(changed)


def test_a_refused_clip_has_no_visibility_of_what_it_did_not_use() -> None:
    data = _document(_two_people())
    _find(data["motion"], None)["min_visibility"] = 0.99
    assert "value_mismatch" in _message(data)


@pytest.mark.parametrize("others", [0, 26])
def test_a_clip_that_shows_no_joint_well_enough_is_read_refused_or_not(others: int) -> None:
    """Nothing can be measured either way. At the mark the engine states the visibility of the
    frame, but not of a clip it refused for a second person; a mix of the two is of neither."""
    data = _document(clip(kick, people=lambda i: 2 if i < others else 1))
    for joint in range(33):
        for frame in data["pose"]["frames"][others:]:
            frame["landmarks"][joint][3] = 0.1
            frame["unusable"] = {"low_visibility": list(range(33))}
    pose = PoseSequence.model_validate(data["pose"])
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=pose.frames[40].pts_ms)
    data = ClipAnalysis(pose=pose, motion=motion).model_dump(mode="json")
    seen = {o["min_visibility"] for o in data["motion"]["observations"] if o["phase_id"] is None}
    assert seen == ({None} if others else {None, 0.1})
    marked = _find(data["motion"], None, "at_mark")
    marked["min_visibility"] = 0.1 if others else None
    assert "value_mismatch" in _message(data)


def test_a_clip_of_one_person_is_not_refused() -> None:
    """Without a second person in any frame nothing entitles the document to keep values back."""
    data = _document(_full_kick())
    _all_unknown(data["motion"])
    _phases_unknown(data["motion"])
    assert "value_mismatch" in _message(data)


def test_a_refused_clip_has_no_phase() -> None:
    data = _document(clip(kick, people=lambda i: 2 if i in (3, 4) else 1))
    _all_unknown(data["motion"])
    assert "phase_inconsistent" in _message(data)


# --- P14-19: metadata the engine never writes


@pytest.mark.parametrize("lowest", [0.0, 0.98, 1.0, None])
@pytest.mark.parametrize("scope", [(None, "median"), ("swing", "median"), (None, "at_mark")])
def test_the_lowest_visibility_is_the_one_of_the_landmarks_used(
    scope: tuple[str | None, str], lowest: float | None
) -> None:
    data = _document(_full_kick())
    one = _find(data["motion"], *scope)
    assert (one["validity"], one["min_visibility"]) == ("measured", 0.99)
    one["min_visibility"] = lowest
    message = _message(data)
    assert ("observation_inconsistent" if lowest is None else "value_mismatch") in message


def test_the_lowest_visibility_is_of_the_frames_with_a_value() -> None:
    """Out of the picture at frame 20 with a visibility of 0.6, and 0.7 seen on frame 21."""
    data = _document(_full_kick())
    _lose(data["pose"], "right_knee", "out_of_frame", range(20, 21))
    for i, seen in ((20, 0.6), (21, 0.7)):
        data["pose"]["frames"][i]["landmarks"][NAMES["right_knee"]][3] = seen
    again = _again(data)
    assert _find(again["motion"], None)["min_visibility"] == 0.7
    _find(again["motion"], None)["min_visibility"] = 0.6
    assert "value_mismatch" in _message(again)


def test_a_mark_without_a_value_still_says_how_visible_its_landmarks_are() -> None:
    data = _document(clip(kick, hidden=lambda i: ("right_knee",) if i == 48 else ()))
    marked = _find(data["motion"], None, "at_mark")
    assert (marked["value"], marked["min_visibility"]) == (None, 0.1)
    marked["min_visibility"] = 0.99
    assert "value_mismatch" in _message(data)


def test_a_visibility_of_zero_is_measured_where_the_threshold_is_zero() -> None:
    data = _document(_full_kick())
    data["pose"]["thresholds"].update(min_visibility=0.0, min_presence=0.0)
    for frame in data["pose"]["frames"]:
        frame["unusable"] = {}
        frame["landmarks"][NAMES["right_knee"]][3] = 0.0
    knee = _find(_again(data)["motion"], None)
    assert (knee["validity"], knee["value"], knee["min_visibility"]) == ("measured", 170.003, 0.0)


def _version(metric: str, version: int) -> Edit:
    """The series and its summaries agree with each other."""

    def change(motion: Motion) -> None:
        for one in (*motion["series"], *motion["observations"]):
            if one["metric_id"] == metric:
                one["method_version"] = version

    return change


def _phase_method(phase: str, **said: Any) -> Edit:
    return lambda motion: _phase(motion, phase).update(said)


METADATA: dict[str, Edit] = {
    "a negative version": _version("right_knee_angle", -1),
    "a version of phases, not of angles": _version("right_knee_angle", 0),
    "a version that does not exist yet": _version("right_knee_angle", 99),
    "a negative version of the lean": _version("trunk_lean_image_plane", -1),
    "another phase method": _phase_method("swing", method="ball_detector"),
    "a phase method without a name": _phase_method("swing", method=""),
    "the method of a metric": _phase_method(
        "swing", method="angle_2d_display_pixels", method_version=1),
    "a negative phase version": _phase_method("swing", method_version=-1),
    "a phase version that does not exist yet": _phase_method("swing", method_version=99),
}  # fmt: skip


@pytest.mark.parametrize("change", METADATA.values(), ids=METADATA)
def test_a_method_the_engine_does_not_have_is_refused(change: Edit) -> None:
    data = _document(_full_kick())
    change(data["motion"])
    message = _message(data)
    assert "unknown_metric" in message and "ball_detector" not in message


def test_an_unknown_phase_names_a_real_method_too() -> None:
    data = _document(clip(standing), None)
    assert {(p["status"], p["method_version"]) for p in data["motion"]["phases"]} == {
        ("unknown", 3)
    }
    data["motion"]["phases"][0]["method"] = "ball_detector"
    assert "unknown_metric" in _message(data)


# --- the reader and the engine agree


CASES = motion_cases.read(CONTRACT_DIR / "motion_cases.v1.json.gz")


@pytest.mark.parametrize("case", CASES["cases"], ids=[c["name"] for c in CASES["cases"]])
def test_every_shared_case_is_read(case: dict[str, Any]) -> None:
    """The recorded answer, which the Dart engine gives too, and the one of this engine."""
    _document(
        PoseSequence.model_validate(case["pose"]), case["dominant_foot"], case["contact_pts_ms"]
    )
    if case["kind"] != "geometry":
        ClipAnalysis.model_validate({"pose": case["pose"], "motion": case["expected"]})


def test_every_shared_session_is_read() -> None:
    for session in CASES["sessions"]:
        for role, motion in zip(("personal", "reference"), session["expected"], strict=True):
            ClipAnalysis.model_validate({"pose": session[role], "motion": motion})
    assert (len(CASES["sessions"]), len(CASES["cases"]) > 20) == (2, True)


@pytest.mark.parametrize("seed", range(30))
def test_bodies_of_any_shape_are_read(seed: int) -> None:
    """Random joints, also equal or in one line, missing, outside, in portrait and landscape."""
    rng = random.Random(seed)  # noqa: S311
    grid = rng.choice([0.5, 1e-1, 1e-5])

    def joint() -> RawLandmark:
        x, y = (round(rng.uniform(-0.2, 1.2) / grid) * grid for _ in range(2))
        seen, there = (rng.choice([1.0, 0.9, 0.5, rng.random()]) for _ in range(2))
        return RawLandmark(math.nan if rng.random() < 0.02 else x, y, 0.0, seen, there)

    people = [rng.choices([0, 1, 2], [1, 20, rng.choice([0, 3])])[0] for _ in range(40)]
    bodies = [[[joint() for _ in range(33)]] * n for n in people]
    times = [i * 33 if rng.random() < 0.95 else None for i in range(40)]
    width, height = rng.choice([(1280, 720), (720, 1280), (3840, 2160)])
    pose = sequence(bodies, times, width=width, height=height)
    for foot in ("left", "right", None):
        _document(pose, foot, rng.randint(0, pose.duration_ms))


# --- P17-19: pictures on which the model puts the hips above the shoulders


def test_pictures_seen_upside_down_are_unknown_and_the_others_are_as_before() -> None:
    """The kick, with its first ten pictures turned half round about the middle of the picture:
    turned, a knee or an elbow would measure the same, so only the rule takes them away."""

    def first_turned(t: float) -> dict[str, tuple[float, float]]:
        body = kick(t)
        if t >= 0.333:  # frame 10 is at 333 ms
            return body
        return {name: (1280 - x, 720 - y) for name, (x, y) in body.items()}

    times = [round(i * 1000 / 30) for i in range(FRAMES)]
    pictures = [[landmarks(first_turned(t / 1000), 1280, 720)] for t in times]
    pose, _ = extract_pose(
        clip_id="clip-synthetic",
        role="single",
        source_kind="fake",
        source=FakeFrameSource(times, width=1280, height=720),
        estimator=FakeEstimator(lambda i: pictures[i]),
    )
    upright = analyze_clip(clip(kick), dominant_foot="right", contact_pts_ms=MARK)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=MARK)

    assert pose.coverage == clip(kick).coverage  # there is a person on every picture
    assert [bool(f.usable_landmarks()) for f in pose.frames] == [False] * 10 + [True] * 68
    assert len(motion.series) == len(upright.series) == 7
    for got, whole in zip(motion.series, upright.series, strict=True):
        assert None not in whole.values
        assert got.values == [None] * 10 + whole.values[10:]
    knee = next(
        o
        for o in motion.observations
        if (o.metric_id, o.phase_id, o.statistic) == ("right_knee_angle", None, "median")
    )
    assert (knee.coverage.numerator, knee.coverage.denominator) == (68, 78)
    text = ClipAnalysis(pose=pose, motion=motion).model_dump_json()
    assert ClipAnalysis.model_validate_json(text).motion == motion
