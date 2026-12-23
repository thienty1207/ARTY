"""One clip through a decoder and a pose model into a PoseSequence (F13, F26).

Frames are read one at a time and never kept. Timestamps come from the file (PTS); nothing
assumes a frame rate. A frame without a usable timestamp is counted but not given to the model,
and several people in a frame make it unusable instead of picking one of them.
"""

import math
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.modules.pose.domain import (
    FrameCoverage,
    PoseFrame,
    PoseSequence,
    Role,
    Source,
    Thresholds,
    UnusableReason,
)
from app.modules.pose.ports import (
    AnalysisCancelled,
    FrameSource,
    InputError,
    PoseEstimator,
    RawLandmark,
)

DEFAULT_THRESHOLDS = Thresholds(
    version=1,
    min_visibility=0.5,
    min_presence=0.5,
    edge_margin=0.02,
    source="MediaPipe's default confidence of 0.5; experimental, not validated on ARTY data",
)
MAX_DURATION_MS = 60_000  # ADR-023
MAX_FRAMES = 60 * 240  # a hard stop far above any phone frame rate
_PRECISION = 5


@dataclass(slots=True)
class StageTimes:
    """Wall-clock milliseconds, summed over frames. Measured, never estimated."""

    decode_ms: float = 0.0
    inference_ms: float = 0.0
    conversion_ms: float = 0.0
    inference_each_ms: list[float] = field(default_factory=lambda: [])

    @property
    def first_inference_ms(self) -> float | None:
        return self.inference_each_ms[0] if self.inference_each_ms else None

    @property
    def warm_median_ms(self) -> float | None:
        warm = self.inference_each_ms[1:]
        return statistics.median(warm) if warm else None


def unusable_reason(landmark: RawLandmark, thresholds: Thresholds) -> UnusableReason | None:
    values = (landmark.x, landmark.y, landmark.z, landmark.visibility, landmark.presence)
    if not all(math.isfinite(value) for value in values):
        return "non_finite"
    if landmark.presence < thresholds.min_presence:
        return "low_presence"
    if landmark.visibility < thresholds.min_visibility:
        return "low_visibility"
    low, high = -thresholds.edge_margin, 1 + thresholds.edge_margin
    if not (low <= landmark.x <= high and low <= landmark.y <= high):
        return "out_of_frame"
    return None


def _rows(
    pose: list[RawLandmark], thresholds: Thresholds
) -> tuple[list[list[float | None]], dict[UnusableReason, list[int]]]:
    rows: list[list[float | None]] = []
    unusable: dict[UnusableReason, list[int]] = {}
    for position, landmark in enumerate(pose):
        values = (landmark.x, landmark.y, landmark.z, landmark.visibility, landmark.presence)
        rows.append([round(v, _PRECISION) if math.isfinite(v) else None for v in values])
        reason = unusable_reason(landmark, thresholds)
        if reason is not None:
            unusable.setdefault(reason, []).append(position)
    return rows, unusable


def extract_pose(
    *,
    clip_id: str,
    role: Role,
    source_kind: Source,
    source: FrameSource,
    estimator: PoseEstimator,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    should_cancel: Callable[[], bool] = lambda: False,
    max_duration_ms: int = MAX_DURATION_MS,
) -> tuple[PoseSequence, StageTimes]:
    """Read every frame of ``source``; the caller owns and closes both arguments."""
    times = StageTimes()
    frames: list[PoseFrame] = []
    origin: int | None = None
    previous: int | None = None
    iterator = source.frames()
    while True:
        if should_cancel():
            raise AnalysisCancelled()
        started = time.perf_counter()
        decoded = next(iterator, None)
        times.decode_ms += (time.perf_counter() - started) * 1000
        if decoded is None:
            break
        index = len(frames)
        if index >= MAX_FRAMES:
            raise InputError("too_many_frames", f"more than {MAX_FRAMES} frames")
        raw = decoded.source_pts_ms
        if raw is None:
            frames.append(_skipped(index, None, None, "no_timestamp"))
            continue
        if origin is None:
            origin = raw
        pts = raw - origin
        if pts >= max_duration_ms:  # a frame that starts at the limit already ends past it
            raise InputError("clip_too_long", "frames beyond the 60 second limit")
        if pts < 0 or (previous is not None and pts <= previous):
            frames.append(_skipped(index, raw, None, "bad_timestamp"))
            continue
        previous = pts
        if should_cancel():  # decoding took time: nothing starts after a cancellation
            raise AnalysisCancelled()
        started = time.perf_counter()
        poses = estimator.detect(decoded.image, pts)
        elapsed = (time.perf_counter() - started) * 1000
        times.inference_ms += elapsed
        times.inference_each_ms.append(elapsed)
        if should_cancel():  # a result that arrives after a cancellation is dropped
            raise AnalysisCancelled()
        started = time.perf_counter()
        if len(poses) == 1:
            rows, unusable = _rows(poses[0], thresholds)
            frames.append(
                PoseFrame(
                    index=index,
                    source_pts_ms=raw,
                    pts_ms=pts,
                    status="pose",
                    poses_detected=1,
                    landmarks=rows,
                    unusable=unusable or None,
                )
            )
        else:
            frames.append(
                PoseFrame(
                    index=index,
                    source_pts_ms=raw,
                    pts_ms=pts,
                    status="multiple_people" if poses else "no_pose",
                    poses_detected=len(poses),
                )
            )
        times.conversion_ms += (time.perf_counter() - started) * 1000
    if not frames:
        raise InputError("no_frames", "the video track has no decodable frame")
    width, height = source.display_size
    last = max((f.pts_ms for f in frames if f.pts_ms is not None), default=0)
    sequence = PoseSequence(
        clip_id=clip_id,
        role=role,
        source=source_kind,
        model=estimator.model,
        decoder=source.decoder,
        thresholds=thresholds,
        num_poses=estimator.num_poses,
        display_width=width,
        display_height=height,
        start_source_pts_ms=origin,
        duration_ms=last,
        frames=frames,
        coverage=frame_coverage(frames),
    )
    return sequence, times


def _skipped(index: int, raw: int | None, pts: int | None, status: str) -> PoseFrame:
    return PoseFrame.model_validate(
        {
            "index": index,
            "source_pts_ms": raw,
            "pts_ms": pts,
            "status": status,
            "poses_detected": None,
        }
    )


def frame_coverage(frames: list[PoseFrame]) -> FrameCoverage:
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
