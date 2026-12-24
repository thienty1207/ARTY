"""PoseSequence v1: the versioned output of pose extraction, shared by the Python reference and the
Android native spike (ADR-010). No video path or other private location is ever part of it.
"""

from itertools import pairwise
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


ANALYSED: tuple[FrameStatus, ...] = ("pose", "no_pose", "multiple_people")


def frame_coverage(frames: list[PoseFrame]) -> FrameCoverage:
    """The coverage the frames state; a sequence must declare exactly this."""
    one = sum(f.status == "pose" for f in frames)
    none = sum(f.status == "no_pose" for f in frames)
    several = sum(f.status == "multiple_people" for f in frames)
    untimed = sum(f.status in ("no_timestamp", "bad_timestamp") for f in frames)
    return FrameCoverage(
        frames_decoded=len(frames),
        frames_analyzed=one + none + several,
        frames_with_one_pose=one,
        frames_no_pose=none,
        frames_multiple_people=several,
        frames_without_usable_timestamp=untimed,
        sampling="all_frames",
        pose_ratio=round(one / len(frames), 4) if frames else None,
    )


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

    @model_validator(mode="after")
    def _states_what_its_frames_show(self) -> Self:
        """The motion engine reads the coverage and the times, so they follow from the frames."""
        if [f.index for f in self.frames] != list(range(len(self.frames))):
            raise ValueError("frame indexes must count from 0 in order")
        times = [f.pts_ms for f in self.frames if f.status in ANALYSED]
        if any(t is None for t in times):
            raise ValueError("times of analysed frames must start at 0 and increase")
        known = [t for t in times if t is not None]
        if known and (known[0] != 0 or any(b <= a for a, b in pairwise(known))):
            raise ValueError("times of analysed frames must start at 0 and increase")
        if any(f.pts_ms is not None for f in self.frames if f.status not in ANALYSED):
            raise ValueError("a frame without a usable time has no pts_ms")
        counted = frame_coverage(self.frames)
        declared = self.coverage
        counts = (
            "frames_decoded", "frames_analyzed", "frames_with_one_pose", "frames_no_pose",
            "frames_multiple_people", "frames_without_usable_timestamp",
        )  # fmt: skip
        if any(getattr(declared, name) != getattr(counted, name) for name in counts):
            raise ValueError("coverage does not match the frames")
        # Producers may round a tie either way (Android half up, Python half even).
        ratio, exact = declared.pose_ratio, counted.frames_with_one_pose
        if (ratio is None) != (not self.frames) or (
            ratio is not None and abs(ratio - exact / len(self.frames)) > 5e-5 + 1e-9
        ):
            raise ValueError("coverage does not match the frames")
        if self.duration_ms != max(known, default=0):
            raise ValueError("duration_ms must be the last analysed time")
        return self
