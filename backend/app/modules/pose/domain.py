"""PoseSequence v1: the versioned output of pose extraction, shared by the Python reference and the
Android native spike (ADR-010). No video path or other private location is ever part of it.

A document that contradicts itself is refused with a code (contracts README of SPEC-003; the Dart
reader uses the same codes). A document that lacks evidence is read, and
``PoseFrame.usable_landmarks`` keeps what lacks it away from every measurement.
"""

from collections.abc import Mapping
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Strict,
    model_validator,
)

from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT

POSE_SCHEMA_VERSION = 1

Role = Literal["personal", "reference", "single"]
Source = Literal["python_reference", "android_native", "fake"]
FrameStatus = Literal["pose", "no_pose", "multiple_people", "no_timestamp", "bad_timestamp"]
UnusableReason = Literal[
    "non_finite", "low_presence", "low_visibility", "out_of_frame", "upside_down"
]


def _plain_int(value: object) -> object:
    """``Literal`` compares with ``==``, so it would take ``True`` and ``1.0`` for 1."""
    if type(value) is not int:
        raise ValueError("expected an integer")
    return value


def _int64(value: int) -> int:
    """Dart holds 64 bits: both readers refuse a larger number."""
    if not -(2**63) <= value < 2**63:
        raise ValueError("invalid_integer: expected a 64-bit integer")
    return value


def _whole_text(value: str) -> str:
    """Half a surrogate pair is no character: such a text cannot be written as UTF-8. The JSON
    parser refuses it in a file; this refuses it in a document read from an object."""
    if any("\ud800" <= c <= "\udfff" for c in value):
        raise ValueError("invalid_text: expected whole characters")
    return value


# No coercion: an integer is not read from true, "1280" or 1280.0. A float may be a JSON integer.
Int = Annotated[int, Strict(), AfterValidator(_int64)]
Text = Annotated[str, AfterValidator(_whole_text)]
Float = Annotated[float, Strict()]
SchemaVersion = Annotated[Literal[1], BeforeValidator(_plain_int)]
Rotation = Annotated[Literal[0, 90, 180, 270], BeforeValidator(_plain_int)]

_ROUNDING = 5e-6 + 1e-9
"""Rows are written with 5 decimals, but producers compare the thresholds before rounding."""


def hips_above_shoulders(heights: Mapping[int, float]) -> float | None:
    """How far the hips lie above the shoulders, in shares of the picture height; negative below.

    ``heights`` is the y (it grows downwards) of the landmarks without another reason. Each side is
    the mean of the one or two points it has; ``None`` when a side has none.
    """
    sides = [
        [heights[i] for i in (INDEX[f"left_{joint}"], INDEX[f"right_{joint}"]) if i in heights]
        for joint in ("shoulder", "hip")
    ]
    if not all(sides):
        return None
    shoulders, hips = (sum(side) / len(side) for side in sides)
    return shoulders - hips


class Contract(BaseModel):
    """Immutable and JSON safe: unknown fields, NaN and infinity are refused. The text of an error
    names the place and never quotes the input, which holds landmarks."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, hide_input_in_errors=True
    )


class ModelRef(Contract):
    model_id: Text
    variant: Text
    version: Text
    sha256: Text
    runtime: Text
    runtime_version: Text


class DecoderInfo(Contract):
    name: Text
    version: Text
    codec: Text | None
    rotation_degrees: Rotation
    """Clockwise rotation applied to the decoded frame to show it upright."""
    coded_width: Int
    coded_height: Int


class Thresholds(Contract):
    version: Int
    min_visibility: Float
    min_presence: Float
    edge_margin: Float
    source: Text


class PoseFrame(Contract):
    index: Int
    """Position in presentation order, from 0."""
    source_pts_ms: Int | None
    pts_ms: Int | None
    """Time from the first frame, strictly increasing over analysed frames."""
    status: FrameStatus
    poses_detected: Int | None
    landmarks: list[list[Float | None]] | None = None
    """33 rows of [x, y, z, visibility, presence]; x and y relative to the upright frame."""
    unusable: dict[UnusableReason, list[Int]] | None = None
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

    def usable_landmarks(self) -> list[int]:
        """The landmarks that may be measured: not marked unusable, and no value is missing.

        The only place that decides this; every measurement takes its landmarks from here.
        """
        flagged = {i for indexes in (self.unusable or {}).values() for i in indexes}
        return [
            i for i, row in enumerate(self.landmarks or []) if i not in flagged and None not in row
        ]


class FrameCoverage(Contract):
    frames_decoded: Int
    frames_analyzed: Int
    frames_with_one_pose: Int
    frames_no_pose: Int
    frames_multiple_people: Int
    frames_without_usable_timestamp: Int
    sampling: Text
    pose_ratio: Float | None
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


def _check_landmarks(where: str, frame: PoseFrame, thresholds: Thresholds) -> None:
    """The confidences are possible, and each reason is the one the values give."""
    rows = frame.landmarks or []
    for landmark, row in enumerate(rows):
        if any(value is not None and not 0 <= value <= 1 for value in row[3:]):
            raise ValueError(f"invalid_confidence: {where}, landmark {landmark}")
    flags: dict[int, UnusableReason] = {}
    for reason, indexes in (frame.unusable or {}).items():
        for landmark in indexes:
            if not 0 <= landmark < LANDMARK_COUNT or landmark in flags:
                raise ValueError(f"invalid_unusable: {where}, landmark {landmark}")
            flags[landmark] = reason
    for landmark, row in enumerate(rows):
        if not _reason_fits(flags.get(landmark), row, thresholds):
            raise ValueError(f"unusable_mismatch: {where}, landmark {landmark}")
    _check_upside_down(where, rows, flags)


def _check_upside_down(
    where: str, rows: list[list[float | None]], flags: dict[int, UnusableReason]
) -> None:
    """The flag is on every landmark without another reason, and their hips are above their
    shoulders. A frame without the flag is read: it may be older than the rule (P17-19)."""
    turned = {i: rows[i][1] for i, reason in flags.items() if reason == "upside_down"}
    if not turned:
        return
    for landmark, row in enumerate(rows):
        if landmark not in flags and None not in row:
            raise ValueError(f"unusable_mismatch: {where}, landmark {landmark}")
    above = hips_above_shoulders({i: y for i, y in turned.items() if y is not None})
    # Both heights were rounded. Asked this way round, so that NaN is refused too.
    if above is None or not above >= -2 * _ROUNDING:
        raise ValueError(f"unusable_mismatch: {where}, landmark {min(turned)}")


def _reason_fits(
    flag: UnusableReason | None, row: list[float | None], thresholds: Thresholds
) -> bool:
    """Whether a producer following ``extract.unusable_reason`` could have written ``flag``.
    ``upside_down`` is about the whole pose: here it only means that no other reason is certain."""
    x, y, z, visibility, presence = row
    if x is None or y is None or z is None or visibility is None or presence is None:
        return flag is None or flag == "non_finite"
    margin = thresholds.edge_margin
    beyond_limit: tuple[tuple[UnusableReason, float], ...] = (
        ("low_presence", thresholds.min_presence - presence),
        ("low_visibility", thresholds.min_visibility - visibility),
        ("out_of_frame", max(-x, x - 1, -y, y - 1) - margin),
    )
    for reason, beyond in beyond_limit:
        if flag == reason:
            return beyond >= -_ROUNDING
        if beyond > _ROUNDING:  # this reason comes first and is certain
            return False
    return flag is None or flag == "upside_down"


class PoseSequence(Contract):
    schema_version: SchemaVersion = 1
    clip_id: Text
    role: Role
    source: Source
    model: ModelRef
    decoder: DecoderInfo
    thresholds: Thresholds
    coordinate_space: Literal["display_normalized"] = "display_normalized"
    landmark_set: Literal["mediapipe_pose_33"] = "mediapipe_pose_33"
    num_poses: Int
    """The most people the model was asked for, not the number seen."""
    display_width: Int
    display_height: Int
    start_source_pts_ms: Int | None
    duration_ms: Int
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

    @model_validator(mode="after")
    def _does_not_contradict_itself(self) -> Self:
        """Runs once per document, after the frame loop of an extraction has ended."""
        decoder, thresholds = self.decoder, self.thresholds
        sizes = (
            self.display_width, self.display_height, decoder.coded_width, decoder.coded_height,
        )  # fmt: skip
        if min(sizes) <= 0:
            raise ValueError("invalid_dimensions: widths and heights must be positive")
        if thresholds.edge_margin < 0 or not (
            0 <= thresholds.min_visibility <= 1 and 0 <= thresholds.min_presence <= 1
        ):
            raise ValueError("invalid_thresholds: outside their range")
        if self.num_poses < 1:
            raise ValueError("invalid_num_poses: at least one pose must be asked for")
        if not self.clip_id:
            raise ValueError("invalid_clip_id: empty")
        if self.coverage.sampling != "all_frames":
            raise ValueError("invalid_sampling: v1 analyses all frames")
        start = next((f.source_pts_ms for f in self.frames if f.source_pts_ms is not None), None)
        if self.start_source_pts_ms != start:
            raise ValueError("source_time_mismatch: start_source_pts_ms is not the first time")
        previous: int | None = None
        for frame in self.frames:
            where = f"frame {frame.index}"
            if not _time_fits(frame, start, previous):
                raise ValueError(f"source_time_mismatch: {where}")
            if frame.pts_ms is not None:
                previous = frame.pts_ms
            if not _count_fits(frame, self.num_poses):
                raise ValueError(f"pose_count_mismatch: {where}")
            _check_landmarks(where, frame, thresholds)
        return self


def _time_fits(frame: PoseFrame, start: int | None, previous: int | None) -> bool:
    """``previous`` is the last analysed time before this frame."""
    if frame.source_pts_ms is None or start is None:
        return frame.source_pts_ms is None and frame.status == "no_timestamp"
    elapsed = frame.source_pts_ms - start
    if frame.status == "bad_timestamp":
        return elapsed < 0 or (previous is not None and elapsed <= previous)
    return frame.status != "no_timestamp" and frame.pts_ms == elapsed


def _count_fits(frame: PoseFrame, num_poses: int) -> bool:
    count = frame.poses_detected
    if frame.status == "multiple_people":
        return count is not None and 2 <= count <= num_poses
    return count == {"pose": 1, "no_pose": 0}.get(frame.status)
