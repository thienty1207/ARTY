"""The comparison tool on synthetic data: it must see differences and only real ones."""

import json
import math
import random
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Coverage, MetricObservation
from app.modules.motion.phases import PhaseConfig
from app.modules.pose.domain import PoseSequence
from app.tools.pose_parity import compare, main, observation_differences

from tests.support.pose_synthetic import clip, kick, landmarks, standing
from tests.support.pose_synthetic import sequence as synthetic_sequence


def _android(sequence: PoseSequence) -> PoseSequence:
    return sequence.model_copy(update={"source": "android_native"})


def test_the_same_extraction_differs_in_nothing() -> None:
    sequence = clip(kick)
    report = compare(sequence, _android(sequence), "right")
    assert report["all_source_pts_equal"] is True
    assert report["frames_matched_by_source_pts"] == len(sequence.frames)
    assert report["joint_offset_in_torso_lengths"]["max"] == 0
    assert report["angle_difference_degrees"]["right_knee_angle"]["max"] == 0
    assert report["other"]["phases"] == report["reference"]["phases"]


def test_a_moved_knee_and_a_lost_frame_are_reported() -> None:
    sequence = clip(kick)
    data = sequence.model_dump()
    frame = data["frames"][10]
    x, y, z, v, p = frame["landmarks"][26]  # right knee
    frame["landmarks"][26] = (x + 0.05, y, z, v, p)
    del data["frames"][20]
    for index, kept in enumerate(data["frames"]):
        kept["index"] = index
    data["coverage"]["frames_decoded"] -= 1
    data["coverage"]["frames_analyzed"] -= 1
    data["coverage"]["frames_with_one_pose"] -= 1
    report = compare(sequence, PoseSequence.model_validate(data), "right")
    assert report["all_source_pts_equal"] is False
    assert report["frames_matched_by_source_pts"] == len(sequence.frames) - 1
    assert report["joint_offset_in_torso_lengths"]["max"] > 0.3  # 64 px against a 150 px torso
    assert report["angle_difference_degrees"]["right_knee_angle"]["max"] > 5
    assert report["angle_difference_degrees"]["left_knee_angle"]["max"] == 0


def test_visibility_usability_and_phases_are_compared() -> None:
    sequence = clip(kick)
    report = compare(sequence, _android(sequence), "right")
    assert report["same_thresholds"] is True and report["same_num_poses"] is True
    assert report["all_relative_pts_equal"] is True
    assert report["visibility_difference"]["max"] == 0
    assert report["landmarks_usable_on_one_side_only"] == 0
    assert report["observations"]["validity_differs"] == []
    assert report["observations"]["value_difference_degrees"]["max"] == 0
    swing = report["phase_boundary_difference_ms"]["swing"]
    assert swing == {"start": 0, "end": 0}

    data = sequence.model_dump()
    frame = data["frames"][10]
    x, y, z, _v, p = frame["landmarks"][26]  # right knee seen badly by the other side
    frame["landmarks"][26] = (x, y, z, 0.1, p)
    unusable = dict(frame["unusable"] or {})
    unusable["low_visibility"] = sorted([*unusable.get("low_visibility", []), 26])
    frame["unusable"] = unusable
    changed = compare(sequence, PoseSequence.model_validate(data), "right")
    assert changed["visibility_difference"]["max"] > 0.5
    assert changed["landmarks_usable_on_one_side_only"] == 1
    assert changed["angle_difference_degrees"]["right_knee_angle"]["null_on_one_side_only"] == 1


def test_the_command_reads_a_sequence_or_a_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sequence = clip(kick)
    result = PoseMotionResult(
        session_id=None,
        clips=[ClipAnalysis(pose=sequence, motion=analyze_clip(sequence, dominant_foot="right"))],
    )
    (tmp_path / "python.json").write_text(result.model_dump_json(), encoding="utf-8")
    (tmp_path / "android.json").write_text(_android(sequence).model_dump_json(), encoding="utf-8")
    out = tmp_path / "parity.json"
    for reference in ("python.json", "android.json"):
        code = main(
            [
                *("--reference", str(tmp_path / reference)),
                *("--other", str(tmp_path / "android.json")),
                *("--dominant-foot", "right", "--out", str(out)),
            ]
        )
        assert code == 0
        report = json.loads(out.read_text(encoding="utf-8"))
        assert report["joint_offset_in_torso_lengths"]["max"] == 0
    capsys.readouterr()


# --- W14: frames are matched one to one, also when times repeat --------------------------------

REPEATED = [0, 33, 33, 66, 99, 132, 165, 198]


def _differences(report: dict) -> tuple[int, int]:
    """(frames whose status differs, angle values present on one side only)."""
    one_sided = sum(a["null_on_one_side_only"] for a in report["angle_difference_degrees"].values())
    return report["frames_with_different_status"], one_sided


@pytest.mark.parametrize("times", [REPEATED, [0, 33, 33, 33, 33, 66, 99, 99, 132]])
def test_a_sequence_with_repeated_times_matches_itself(times: list[int]) -> None:
    sequence = clip(kick, pts_ms=times)
    report = compare(sequence, _android(sequence), "right")
    assert _differences(report) == (0, 0)
    assert report["joint_offset_in_torso_lengths"]["max"] == 0
    matching = report["matching"]
    assert matching["matched_frames"] == len(times)
    assert matching["unmatched_reference"] == matching["unmatched_other"] == []
    assert matching["ambiguous_timestamps"] == []
    assert matching["duplicate_timestamps_reference"] > 0


def test_frames_without_a_time_are_not_guessed_at() -> None:
    times = [0, 33, None, 99, 132, None, 198, 231]
    bodies = [[landmarks(kick((t or 0) / 1000), 1280, 720)] for t in times]
    sequence = synthetic_sequence(bodies, times)
    report = compare(sequence, _android(sequence), "right")
    assert _differences(report) == (0, 0)
    matching = report["matching"]
    assert matching["missing_timestamps_reference"] == matching["missing_timestamps_other"] == 2
    assert matching["matched_frames"] == 6
    assert matching["unmatched_reference"] == matching["unmatched_other"] == [2, 5]


@pytest.mark.parametrize(
    ("reference", "other"),
    [
        ([0, 33, 33, 66, 99], [0, 33, 66, 99]),  # one side has the repeat
        ([0, 33, 66, 99, 132], [0, 33, 99, 132]),  # one frame missing
        ([0, 33, 66, 99], [0, 33, 50, 66, 99]),  # one frame extra
        ([0, 33, 66, 50, 99], [0, 33, 66, 99]),  # a time that goes back
        ([0, 40, 120, 160, 400], [0, 40, 120, 160, 400]),  # variable rate
    ],
)
def test_matching_reads_the_same_from_both_sides(reference: list[int], other: list[int]) -> None:
    one, two = clip(kick, pts_ms=reference), clip(kick, pts_ms=other)
    forward = compare(one, two, "right")["matching"]
    backward = compare(two, one, "right")["matching"]
    assert forward["matched_frames"] == backward["matched_frames"]
    assert forward["unmatched_reference"] == backward["unmatched_other"]
    assert forward["unmatched_other"] == backward["unmatched_reference"]
    assert forward["ambiguous_timestamps"] == backward["ambiguous_timestamps"]
    matched = forward["matched_frames"]
    assert matched + len(forward["unmatched_reference"]) == len(one.frames)
    assert matched + len(forward["unmatched_other"]) == len(two.frames)


def test_a_repeat_on_one_side_keeps_the_analysed_frame_and_reports_the_extra() -> None:
    one, two = clip(kick, pts_ms=[0, 33, 33, 66, 99]), clip(kick, pts_ms=[0, 33, 66, 99])
    report = compare(one, two, "right")
    assert report["matching"]["unmatched_reference"] == [2]  # the later, refused frame
    assert report["matching"]["unmatched_other"] == []
    assert report["frames_with_different_status"] == 0


def test_frames_of_different_status_are_compared_not_paired_away() -> None:
    sequence = clip(kick)
    data = sequence.model_dump()
    data["frames"][10] = {
        "index": 10,
        "source_pts_ms": data["frames"][10]["source_pts_ms"],
        "pts_ms": data["frames"][10]["pts_ms"],
        "status": "no_pose",
        "poses_detected": 0,
    }
    data["coverage"]["frames_with_one_pose"] -= 1
    data["coverage"]["frames_no_pose"] += 1
    data["coverage"]["pose_ratio"] = round(
        data["coverage"]["frames_with_one_pose"] / data["coverage"]["frames_decoded"], 4
    )
    report = compare(sequence, PoseSequence.model_validate(data), "right")
    assert report["frames_with_different_status"] == 1
    assert report["matching"]["matched_frames"] == len(sequence.frames)


# --- W15: observations are compared over the union of both sides ------------------------------


def _without_swing() -> PoseSequence:
    """The same kick with the right ankle hidden around the strike."""
    return clip(kick, hidden=lambda i: ("right_ankle",) if 30 <= i <= 60 else ())


def test_observations_are_compared_in_both_directions() -> None:
    one, two = clip(kick), _without_swing()
    forward = compare(one, two, "right")["observations"]
    backward = compare(two, one, "right")["observations"]
    assert len(forward["validity_differs"]) == len(backward["validity_differs"])
    assert forward["only_in_reference"] or forward["only_in_other"]
    assert forward["only_in_reference"] == backward["only_in_other"]
    assert forward["only_in_other"] == backward["only_in_reference"]
    for key in ("validity_differs", "reason_differs", "coverage_differs", "incompatible"):
        assert forward[key] == backward[key], key
    assert forward["measured_in_reference_only"] == backward["measured_in_other_only"]
    assert forward["total_differences"] == backward["total_differences"]
    assert forward["value_difference_degrees"] == backward["value_difference_degrees"]


def test_a_missing_observation_is_not_an_unknown_one() -> None:
    sequence = clip(kick)
    result = compare(sequence, _without_swing(), "right")["observations"]
    missing = set(result["only_in_reference"]) | set(result["only_in_other"])
    assert missing.isdisjoint(result["validity_differs"])
    assert result["compared"] == len(result["keys_in_both"]) if "keys_in_both" in result else True


# --- W20: an observation listed twice makes the comparison invalid, never equal ---------------

KNEE = "clip/left_knee_angle"
SIDES = ("reference", "other")


@pytest.fixture(scope="module")
def motion() -> ClipMotion:
    config = PhaseConfig(guess_without_mark=True)
    return analyze_clip(clip(kick), dominant_foot="right", config=config)


def _changed(observation: MetricObservation, **changes: Any) -> MetricObservation:
    return observation.model_copy(update=changes)


def _with(motion: ClipMotion, *more: MetricObservation, first: bool = False) -> ClipMotion:
    """An in-memory motion; the reader refuses a document like it (P14-02)."""
    listed = [*more, *motion.observations] if first else [*motion.observations, *more]
    return motion.model_copy(update={"observations": listed})


def _repeats(result: dict[str, Any]) -> dict[str, list[str]]:
    return {
        f"{kind}_{side}": result[f"{kind}_repeats_in_{side}"]
        for kind in ("identical", "conflicting")
        for side in SIDES
        if result[f"{kind}_repeats_in_{side}"]
    }


CONFLICTS: dict[str, dict[str, Any]] = {
    "value": {"value": 12.0},
    "validity": {"value": None, "validity": "unknown", "uncertainty_reason": "no_frames"},
    "coverage": {"coverage": Coverage(numerator=1, denominator=2, ratio=0.5)},
    "method": {"method": "another_method"},
    "method_version": {"method_version": 9},
    "unit": {"unit": "rad"},
}


@pytest.mark.parametrize("first", [False, True], ids=["after", "before"])
@pytest.mark.parametrize("change", CONFLICTS.values(), ids=CONFLICTS)
def test_two_different_observations_of_one_key_are_never_equal(
    motion: ClipMotion, change: dict[str, Any], first: bool
) -> None:
    doubled = _with(motion, _changed(motion.observations[0], **change), first=first)
    forward = observation_differences(motion, doubled)
    backward = observation_differences(doubled, motion)
    assert _repeats(forward) == {"conflicting_other": [KNEE]}
    assert _repeats(backward) == {"conflicting_reference": [KNEE]}
    for result in (forward, backward):
        assert result["valid"] is False
        assert result["invalid_reason"] == "ambiguous_observations"
        assert result["total_differences"] is None
        assert result["compared"] == len(motion.observations) - 1


def test_an_observation_listed_twice_alike_is_ambiguous_too(motion: ClipMotion) -> None:
    result = observation_differences(motion, _with(motion, motion.observations[0]))
    assert _repeats(result) == {"identical_other": [KNEE]}
    assert result["valid"] is False and result["total_differences"] is None


def test_a_motion_with_a_repeat_does_not_equal_itself(motion: ClipMotion) -> None:
    doubled = _with(motion, _changed(motion.observations[0], value=12.0))
    result = observation_differences(doubled, doubled)
    assert _repeats(result) == {"conflicting_reference": [KNEE], "conflicting_other": [KNEE]}
    assert result["valid"] is False and result["total_differences"] is None


def test_repeats_on_both_sides_are_told_apart(motion: ClipMotion) -> None:
    knee, hip = motion.observations[0], motion.observations[1]
    one = _with(motion, knee, _changed(hip, value=3.0))
    two = _with(motion, hip)
    result = observation_differences(one, two)
    assert _repeats(result) == {
        "identical_reference": [KNEE],
        "conflicting_reference": ["clip/left_hip_angle"],
        "identical_other": ["clip/left_hip_angle"],
    }
    assert result["compared"] == len(motion.observations) - 2


def test_an_ambiguous_key_takes_part_in_no_number(motion: ClipMotion) -> None:
    """The other side lacks it, or says unknown: it is only listed as ambiguous."""
    knee = motion.observations[0]
    doubled = _with(motion, _changed(knee, value=12.0))
    without = motion.model_copy(update={"observations": motion.observations[1:]})
    unknown = _with(without, _changed(knee, **CONFLICTS["validity"]))
    for other in (without, unknown):
        result = observation_differences(doubled, other)
        assert result["only_in_reference"] == result["only_in_other"] == []
        assert result["validity_differs"] == []
        assert result["value_difference_degrees"]["max"] == 0
        assert result["value_difference_degrees"]["count"] <= len(motion.observations) - 1


def test_the_same_metric_of_another_phase_or_statistic_is_no_repeat() -> None:
    marked = analyze_clip(clip(kick), dominant_foot="right", contact_pts_ms=1_700)
    listed = {(o.phase_id, o.metric_id, o.statistic) for o in marked.observations}
    assert len(listed) == len(marked.observations) > 7
    result = observation_differences(marked, marked)
    assert result["valid"] is True and result["invalid_reason"] is None
    assert result["total_differences"] == 0
    assert result["compared"] == len(marked.observations)


def test_missing_against_unknown_is_a_valid_difference(motion: ClipMotion) -> None:
    knee = motion.observations[0]
    without = motion.model_copy(update={"observations": motion.observations[1:]})
    unknown = _with(without, _changed(knee, **CONFLICTS["validity"]))
    missing = observation_differences(without, unknown)
    assert missing["valid"] is True and missing["total_differences"] == 1
    assert missing["only_in_other"] == [KNEE] and missing["validity_differs"] == []
    changed = observation_differences(motion, unknown)
    assert changed["validity_differs"] == changed["measured_in_reference_only"] == [KNEE]


def test_the_order_of_observations_changes_nothing_and_swapping_only_swaps(
    motion: ClipMotion,
) -> None:
    listed = motion.observations
    one = _with(motion, listed[0], _changed(listed[1], value=3.0), _changed(listed[9], value=1.0))
    two = _with(
        motion.model_copy(update={"observations": listed[1:]}), _changed(listed[2], value=5.0)
    )
    other = [_changed(o, value=o.value + 1) if o.value else o for o in two.observations]
    two = two.model_copy(update={"observations": other})
    expected = observation_differences(one, two)
    shuffler = random.Random(20)  # noqa: S311 - a repeatable order, not a secret
    for _ in range(10):
        shuffled = [
            m.model_copy(
                update={"observations": shuffler.sample(m.observations, len(m.observations))}
            )
            for m in (one, two)
        ]
        assert observation_differences(shuffled[0], shuffled[1]) == expected
        backward = observation_differences(shuffled[1], shuffled[0])
        swapped = {
            key.replace("reference", "#").replace("other", "reference").replace("#", "other"): value
            for key, value in backward.items()
        }
        assert swapped == expected


def test_the_command_does_not_report_success_for_an_invalid_comparison(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.tools import pose_parity

    sequence = clip(kick)
    (tmp_path / "pose.json").write_text(sequence.model_dump_json(), encoding="utf-8")
    argv = ["--reference", str(tmp_path / "pose.json"), "--other", str(tmp_path / "pose.json")]
    assert main(argv) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True

    def doubled(pose: PoseSequence, **options: Any) -> ClipMotion:
        measured = analyze_clip(pose, **options)
        return _with(measured, _changed(measured.observations[0], value=12.0))

    monkeypatch.setattr(pose_parity, "analyze_clip", doubled)
    assert main(argv) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["valid"] is False
    assert report["invalid_reason"] == "ambiguous_observations"
    assert report["observations"]["total_differences"] is None


def test_a_landmark_with_a_missing_value_is_not_usable_on_either_side() -> None:
    """Rows with a null and no flag are read (W17): usable_landmarks decides, not the flags."""
    sequence = clip(kick)
    data = sequence.model_dump()
    data["frames"][10]["landmarks"][26] = [None, 0.5, 0.0, 0.99, 0.99]
    report = compare(sequence, PoseSequence.model_validate(data), "right")
    assert report["landmarks_usable_on_one_side_only"] == 1


# --- P14-06, P14-08, P14-09: nothing compared is no agreement, a turn is a turn, bad input is told


def _leaning(degrees: float) -> PoseSequence:
    """A standing person whose shoulders are turned about the hips: 180 is upside down."""
    turn = math.radians(degrees)
    body = standing(0)
    hip_y = body["left_hip"][1]
    for side in ("left", "right"):
        x = body[f"{side}_hip"][0]
        body[f"{side}_shoulder"] = (x + 150 * math.sin(turn), hip_y - 150 * math.cos(turn))
    times = [0, 33, 67]
    return synthetic_sequence([[landmarks(body, 1280, 720)]] * len(times), times)


def test_a_lean_across_the_half_turn_is_a_small_difference() -> None:
    """-179 and 179 degrees are 2 degrees apart; the other way round is 358."""
    report = compare(_leaning(-179), _leaning(179), None)
    lean = report["angle_difference_degrees"]["trunk_lean_image_plane"]
    # Landmarks keep 5 decimals: about 0.01 px here, or 0.005 degrees over a torso of 150 px.
    assert (lean["count"], lean["max"]) == (3, pytest.approx(2, abs=0.01))
    assert report["observations"]["value_difference_degrees"]["max"] == lean["max"]
    # Within a half turn nothing is folded: 0 and 170 are 170 apart.
    wide = compare(_leaning(0), _leaning(170), None)
    lean = wide["angle_difference_degrees"]["trunk_lean_image_plane"]
    assert lean["max"] == pytest.approx(170, abs=0.01)


def _later(sequence: PoseSequence, by: int) -> PoseSequence:
    """The same frames on a source clock that shares no time with the first."""
    data = sequence.model_dump()
    data["start_source_pts_ms"] += by
    for frame in data["frames"]:
        frame["source_pts_ms"] += by
    return PoseSequence.model_validate(data)


def test_two_clips_without_a_common_frame_are_no_agreement(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sequence = clip(kick)
    other = _later(sequence, 1_000_000)
    report = compare(sequence, other, "right")
    assert report["matching"]["matched_frames"] == 0
    assert (report["valid"], report["invalid_reason"]) == (False, "no_matched_frames")

    out = tmp_path / "parity.json"
    (tmp_path / "a.json").write_text(sequence.model_dump_json(), encoding="utf-8")
    (tmp_path / "b.json").write_text(other.model_dump_json(), encoding="utf-8")
    argv = ["--reference", str(tmp_path / "a.json"), "--other", str(tmp_path / "b.json")]
    assert main([*argv, "--out", str(out)]) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["valid"] is False
    capsys.readouterr()


@pytest.mark.parametrize("option", ["--reference", "--other"])
@pytest.mark.parametrize(
    "content",
    [b"[]", b"3", b"null", b"{}", b"not json", b"\xff\xfe", b'{"clips": []}', b"[" * 200_000, None],
    ids=["list", "number", "null", "empty", "text", "bytes", "no-clip", "deep", "missing"],
)
def test_an_input_that_is_no_pose_is_refused_and_no_old_report_stays(
    content: bytes | None, option: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good, bad, out = (tmp_path / name for name in ("good.json", "bad.json", "parity.json"))
    good.write_text(clip(kick).model_dump_json(), encoding="utf-8")
    earlier = {"valid": True, "invalid_reason": None, "observations": {}}
    out.write_text(json.dumps(earlier), encoding="utf-8")
    if content is not None:
        bad.write_bytes(content)
    paths = {"--reference": good, "--other": good, option: bad}
    argv = [text for name, path in paths.items() for text in (name, str(path))]
    assert main([*argv, "--out", str(out)]) == 2
    seen = capsys.readouterr()
    assert not seen.out and seen.err.startswith("refused: ")
    assert not out.exists()


def test_a_report_never_replaces_an_input_or_a_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = tmp_path / "good.json"
    good.write_text(clip(kick).model_dump_json(), encoding="utf-8")
    before = good.read_bytes()
    argv = ["--reference", str(good), "--other", str(good), "--out"]
    for out in (good, tmp_path, tmp_path / "no" / "such" / "parity.json"):
        assert main([*argv, str(out)]) == 2
        assert capsys.readouterr().err.startswith("refused: ")
    assert good.read_bytes() == before


def test_a_file_that_is_no_earlier_report_is_never_replaced(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = tmp_path / "good.json"
    good.write_text(clip(kick).model_dump_json(), encoding="utf-8")
    for name, content in (("clip.mp4", b"\x00video"), ("labels.json", b'{"valid": true}')):
        other = tmp_path / name
        other.write_bytes(content)
        assert main(["--reference", str(good), "--other", str(good), "--out", str(other)]) == 2
        assert "is not a report" in capsys.readouterr().err
        assert other.read_bytes() == content


def test_two_clips_without_anybody_in_them_are_no_agreement() -> None:
    empty = clip(kick, people=lambda _i: 0)
    assert all(frame.landmarks is None for frame in empty.frames)
    for pair in ((empty, empty), (clip(kick), empty)):
        report = compare(*pair, "right")
        assert report["matching"]["matched_frames"] == len(empty.frames)
        assert (report["valid"], report["invalid_reason"]) == (False, "no_landmark_compared")
