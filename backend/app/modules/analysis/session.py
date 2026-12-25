"""Pose and motion for the two clips of a ready manifest, one clip at a time.

Before any model is loaded, every file is compared with what the manifest says about it (W8), and
the same check runs again on the source that is analysed. Each clip gets its own decoder and model
instance, so landmarks, tracking state, identity, metadata and dominant foot never cross clips.

Cancellation (consent withdrawn, user left, clip replaced) is latched: once seen, nothing is
returned (W9). It is asked before each file is opened, before and after the model loads, around
each decoded frame and inference, between the steps of the motion analysis, between clips and,
last, right before the result is returned. A cancellation after that last check arrives too late:
the caller holds the finished result.
"""

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from app.modules.analysis.file_check import check_file
from app.modules.analysis.manifest_input import ManifestClip, VideoManifest, require_ready
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import Side
from app.modules.pose.domain import Role, Source
from app.modules.pose.extract import StageTimes, extract_pose
from app.modules.pose.ports import (
    AnalysisCancelled,
    FileFacts,
    FrameSource,
    InputError,
    PoseEstimator,
)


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


class Cancellation:
    """A caller's cancellation, latched: a flag that is reset does not revive anything."""

    def __init__(self, should_cancel: Callable[[], bool]) -> None:
        self._should_cancel = should_cancel
        self._seen = False

    def __call__(self) -> bool:
        if not self._seen:
            self._seen = bool(self._should_cancel())
        return self._seen

    def check(self) -> None:
        if self():
            raise AnalysisCancelled()


def analyze_single_clip(
    *,
    clip_id: str,
    role: Role,
    path: Path,
    dominant_foot: Side | None,
    adapters: Adapters,
    contact_pts_ms: int | None = None,
    should_cancel: Callable[[], bool] = lambda: False,
    verify: Callable[[FileFacts | None], None] | None = None,
) -> tuple[ClipAnalysis, ClipTimes]:
    """``verify`` checks the opened file before any model is loaded."""
    cancel = Cancellation(should_cancel)
    cancel.check()
    started = time.perf_counter()
    source = adapters.open_source(path)
    open_ms = (time.perf_counter() - started) * 1000
    try:
        if verify is not None:
            verify(source.facts)
        cancel.check()
        init_started = time.perf_counter()
        estimator = adapters.create_estimator()
        model_init_ms = (time.perf_counter() - init_started) * 1000
        try:
            cancel.check()
            sequence, stages = extract_pose(
                clip_id=clip_id,
                role=role,
                source_kind=adapters.source_kind,
                source=source,
                estimator=estimator,
                should_cancel=cancel,
            )
        finally:
            estimator.close()
        preprocess_ms = source.preprocess_ms
    finally:
        source.close()
    cancel.check()
    steps: dict[str, float] = {}
    motion = analyze_clip(
        sequence,
        dominant_foot=dominant_foot,
        contact_pts_ms=contact_pts_ms,
        timings=steps,
        should_cancel=cancel,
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
    analysis = ClipAnalysis(pose=sequence, motion=motion)
    cancel.check()
    return analysis, times


def _foot_for(manifest: VideoManifest, clip: ManifestClip) -> Side | None:
    """The dominant foot answer belongs to the user; the reference player's foot is unknown."""
    return manifest.dominant_foot if clip.role == "personal" else None


def _same_file(first: Path, second: Path) -> bool:
    try:
        return first == second or os.path.samefile(first, second)
    except OSError:
        return False


def _same_content(first: ManifestClip, second: ManifestClip) -> bool:
    """Every fact that a file check compares is the same for both clips."""
    facts = {
        "size_bytes",
        "duration_ms",
        "container",
        "video_codec",
        "width",
        "height",
        "rotation_degrees",
    }
    return first.metadata.model_dump(include=facts) == second.metadata.model_dump(include=facts)


def _check_mapping(manifest: VideoManifest, files: dict[str, Path]) -> None:
    """Exactly one file per clip; one file for both only when both describe the same video."""
    missing = [clip.role for clip in manifest.clips if clip.clip_id not in files]
    if missing:
        raise InputError("clip_file_missing", missing[0])
    personal, reference = manifest.clips
    if set(files) != {personal.clip_id, reference.clip_id}:
        raise InputError("clip_file_unexpected", "a file for a clip that is not in the manifest")
    if _same_file(files[personal.clip_id], files[reference.clip_id]) and not _same_content(
        personal, reference
    ):
        raise InputError("clip_file_mapping", "one file for two clips that differ")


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
    _check_mapping(manifest, files)
    contacts = contacts or {}
    if set(contacts) - {clip.clip_id for clip in manifest.clips}:
        raise InputError("contact_unknown_clip", "a contact mark for a clip not in the manifest")
    for clip in manifest.clips:  # compared again with the measured duration in analyze_clip
        mark, duration = contacts.get(clip.clip_id), clip.metadata.duration_ms
        if mark is not None and (duration is None or not 0 <= mark <= duration):
            raise InputError("contact_mark_outside_clip", f"the mark of the {clip.role} clip")
    cancel = Cancellation(should_cancel)
    for clip in manifest.clips:  # both files are checked before any model is loaded
        cancel.check()
        source = adapters.open_source(files[clip.clip_id])
        try:
            check_file(clip, source.facts)
        finally:
            source.close()
    clips: list[ClipAnalysis] = []
    times: dict[str, ClipTimes] = {}
    for clip in manifest.clips:
        analysis, clip_times = analyze_single_clip(
            clip_id=clip.clip_id,
            role=clip.role,
            path=files[clip.clip_id],
            dominant_foot=_foot_for(manifest, clip),
            adapters=adapters,
            contact_pts_ms=contacts.get(clip.clip_id),
            should_cancel=cancel,
            verify=partial(check_file, clip),
        )
        clips.append(analysis)
        times[clip.clip_id] = clip_times
    result = PoseMotionResult(session_id=manifest.session_id, clips=clips)
    cancel.check()
    return result, times
