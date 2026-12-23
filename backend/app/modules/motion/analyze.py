"""Measurements of one clip from its PoseSequence; never two clips at once (S028 reuses this)."""

import time

from app.modules.motion.domain import ClipMotion, ContactMark, Side
from app.modules.motion.geometry import pixel_points
from app.modules.motion.metrics import metric_arrays, metric_series, observations
from app.modules.motion.phases import PhaseConfig, kicking_side, kinematics, segment
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import InputError


def analyze_clip(
    sequence: PoseSequence,
    *,
    dominant_foot: Side | None,
    contact_pts_ms: int | None = None,
    config: PhaseConfig | None = None,
    timings: dict[str, float] | None = None,
) -> ClipMotion:
    """``timings`` receives the measured wall-clock milliseconds of each step."""
    config = config or PhaseConfig()
    if contact_pts_ms is not None and not 0 <= contact_pts_ms <= sequence.duration_ms:
        raise InputError("contact_mark_outside_clip")
    started = time.perf_counter()
    points = pixel_points(sequence)
    arrays = metric_arrays(points)
    metrics_done = time.perf_counter()
    moves = kinematics(sequence, points, config)
    side = kicking_side(moves, points, dominant_foot, config)
    phases = segment(sequence, side, moves, contact_pts_ms, config)
    segmented = time.perf_counter()
    summaries = observations(sequence, arrays, phases, contact_pts_ms)
    if timings is not None:
        timings["metrics_ms"] = (metrics_done - started + time.perf_counter() - segmented) * 1000
        timings["segmentation_ms"] = (segmented - metrics_done) * 1000
    return ClipMotion(
        clip_id=sequence.clip_id,
        kicking_side=side,
        contact=ContactMark(
            status="unknown" if contact_pts_ms is None else "user_marked", pts_ms=contact_pts_ms
        ),
        series=metric_series(arrays),
        observations=summaries,
        phases=phases,
    )
