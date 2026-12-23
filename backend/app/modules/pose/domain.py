"""PoseSequence v1: the versioned output of pose extraction, shared by the Python reference and the
Android native spike (ADR-010). No video path or other private location is ever part of it.
"""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.modules.pose.landmarks import LANDMARK_COUNT

POSE_SCHEMA_VERSION = 1

Role = Literal["personal", "reference", "single"]
Source = Literal["python_reference", "android_native", "fake"]
FrameStatus = Literal["pose", "no_pose", "multiple_people", "no_timestamp", "bad_timestamp"]
UnusableReason = Literal["non_finite", "low_presence", "low_visibility", "out_of_frame"]
Rotation = Literal[0, 90, 180, 270]


class Contract(BaseModel):
    """Strict, immutable and JSON safe: unknown fields, NaN and infinity are refused."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class ModelRef(Contract):
    model_id: str
    variant: str
    version: str
    sha256: str
    runtime: str
    runtime_version: str


class DecoderInfo(Contract):
    name: str
    version: str
    codec: str | None
    rotation_degrees: Rotation
    """Clockwise rotation applied to the decoded frame to show it upright."""
    coded_width: int
    coded_height: int


class Thresholds(Contract):
    version: int
    min_visibility: float
    min_presence: float
    edge_margin: float
    source: str


class PoseFrame(Contract):
    index: int
    """Position in presentation order, from 0."""
    source_pts_ms: int | None
    pts_ms: int | None
    """Time from the first frame, strictly increasing over analysed frames."""
    status: FrameStatus
    poses_detected: int | None
    landmarks: list[list[float | None]] | None = None
    """33 rows of [x, y, z, visibility, presence]; x and y relative to the upright frame."""
    unusable: dict[UnusableReason, list[int]] | None = None
    """Landmarks of ``landmarks`` that must not be measured, by reason. Raw values are kept."""

    @model_validator(mode="after")
    def _landmarks_belong_to_one_pose(self) -> Self:
        if self.status == "pose":
            rows = self.landmarks
            if rows is None or len(rows) != LANDMARK_COUNT or any(len(row) != 5 for row in rows):
                raise ValueError("a pose frame carries 33 landmarks of 5 values")
        elif self.landmarks is not None or self.unusable is not None:
            raise ValueError("only a frame with one pose carries landmarks")
        return self


class FrameCoverage(Contract):
    frames_decoded: int
    frames_analyzed: int
    frames_with_one_pose: int
    frames_no_pose: int
    frames_multiple_people: int
    frames_without_usable_timestamp: int
    sampling: str
    pose_ratio: float | None
    """frames_with_one_pose / frames_decoded; frames without a pose stay in the denominator."""


class PoseSequence(Contract):
    schema_version: Literal[1] = 1
    clip_id: str
    role: Role
    source: Source
    model: ModelRef
    decoder: DecoderInfo
    thresholds: Thresholds
    coordinate_space: Literal["display_normalized"] = "display_normalized"
    landmark_set: Literal["mediapipe_pose_33"] = "mediapipe_pose_33"
    num_poses: int
    display_width: int
    display_height: int
    start_source_pts_ms: int | None
    duration_ms: int
    frames: list[PoseFrame]
    coverage: FrameCoverage
