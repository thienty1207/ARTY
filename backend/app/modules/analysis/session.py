"""Pose and motion for the two clips of a ready manifest, one clip at a time.

Each clip gets its own decoder and model instance, so landmarks, tracking state, identity,
metadata and dominant foot never cross clips. Cancellation (consent withdrawn, user left, clip
replaced) is checked between frames and between clips and discards everything.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.modules.analysis.manifest_input import ManifestClip, VideoManifest, require_ready
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import Side
from app.modules.pose.domain import Role, Source
from app.modules.pose.extract import StageTimes, extract_pose
from app.modules.pose.ports import AnalysisCancelled, FrameSource, InputError, PoseEstimator


@dataclass(frozen=True, slots=True)
class ClipTimes:
    open_ms: float
    model_init_ms: float
    stages: StageTimes
    preprocess_ms: float
    """Part of ``stages.decode_ms``: colour conversion and rotation."""
    metrics_ms: float
    segmentation_ms: float
    total_ms: float


@dataclass(frozen=True, slots=True)
class Adapters:
    open_source: Callable[[Path], FrameSource]
    create_estimator: Callable[[], PoseEstimator]
    source_kind: Source = "python_reference"


def analyze_single_clip(
    *,
    clip_id: str,
    role: Role,
    path: Path,
    dominant_foot: Side | None,
    adapters: Adapters,
    contact_pts_ms: int | None = None,
    should_cancel: Callable[[], bool] = lambda: False,
) -> tuple[ClipAnalysis, ClipTimes]:
    if should_cancel():
        raise AnalysisCancelled()
    started = time.perf_counter()
    source = adapters.open_source(path)
    open_ms = (time.perf_counter() - started) * 1000
    try:
        init_started = time.perf_counter()
        estimator = adapters.create_estimator()
        model_init_ms = (time.perf_counter() - init_started) * 1000
        try:
            sequence, stages = extract_pose(
                clip_id=clip_id,
                role=role,
                source_kind=adapters.source_kind,
                source=source,
                estimator=estimator,
                should_cancel=should_cancel,
            )
        finally:
            estimator.close()
        preprocess_ms = source.preprocess_ms
    finally:
        source.close()
    if should_cancel():
        raise AnalysisCancelled()
    steps: dict[str, float] = {}
    motion = analyze_clip(
        sequence, dominant_foot=dominant_foot, contact_pts_ms=contact_pts_ms, timings=steps
    )
    times = ClipTimes(
        open_ms=open_ms,
        model_init_ms=model_init_ms,
        stages=stages,
        preprocess_ms=preprocess_ms,
        metrics_ms=steps["metrics_ms"],
        segmentation_ms=steps["segmentation_ms"],
        total_ms=(time.perf_counter() - started) * 1000,
    )
    return ClipAnalysis(pose=sequence, motion=motion), times


def _foot_for(manifest: VideoManifest, clip: ManifestClip) -> Side | None:
    """The dominant foot answer belongs to the user; the reference player's foot is unknown."""
    return manifest.dominant_foot if clip.role == "personal" else None


def analyze_session(
    manifest: VideoManifest,
    files: dict[str, Path],
    adapters: Adapters,
    *,
    contacts: dict[str, int] | None = None,
    should_cancel: Callable[[], bool] = lambda: False,
) -> tuple[PoseMotionResult, dict[str, ClipTimes]]:
    """``files`` maps clip_id to its local file for this session only."""
    require_ready(manifest)
    missing = [clip.role for clip in manifest.clips if clip.clip_id not in files]
    if missing:
        raise InputError("clip_file_missing", missing[0])
    clips: list[ClipAnalysis] = []
    times: dict[str, ClipTimes] = {}
    for clip in manifest.clips:
        analysis, clip_times = analyze_single_clip(
            clip_id=clip.clip_id,
            role=clip.role,
            path=files[clip.clip_id],
            dominant_foot=_foot_for(manifest, clip),
            adapters=adapters,
            contact_pts_ms=(contacts or {}).get(clip.clip_id),
            should_cancel=should_cancel,
        )
        clips.append(analysis)
        times[clip.clip_id] = clip_times
    return PoseMotionResult(session_id=manifest.session_id, clips=clips), times
