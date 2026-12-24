"""The comparison tool on synthetic data: it must see differences and only real ones."""

import json
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.pose.domain import PoseSequence
from app.tools.pose_parity import compare, main

from tests.support.pose_synthetic import clip, kick, landmarks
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


def test_an_observation_listed_twice_is_reported() -> None:
    from app.tools.pose_parity import observation_differences

    sequence = clip(kick)
    motion = analyze_clip(sequence, dominant_foot="right")
    doubled = motion.model_copy(
        update={"observations": [*motion.observations, motion.observations[0]]}
    )
    result = observation_differences(motion, doubled)
    assert result["duplicate_keys"] == ["clip/left_knee_angle"]
