"""The comparison tool on synthetic data: it must see differences and only real ones."""

import json
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.pose.domain import PoseSequence
from app.tools.pose_parity import compare, main

from tests.support.pose_synthetic import clip, kick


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
