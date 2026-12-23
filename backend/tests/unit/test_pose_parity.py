"""The comparison tool on synthetic data: it must see differences and only real ones."""

import pytest

pytest.importorskip("numpy")

from app.modules.pose.domain import PoseSequence
from app.tools.pose_parity import compare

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
