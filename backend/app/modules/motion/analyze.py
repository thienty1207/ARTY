"""Measurements of one clip from its PoseSequence; never two clips at once (S028 reuses this).

A clip whose frames cannot be read as one person (W11) gets no measurement: its phases,
observations and series are unknown, with the reason; its frame coverage is unchanged.
"""

import time
from collections.abc import Callable

from app.modules.motion.domain import ClipMotion, Side
from app.modules.motion.geometry import np, pixel_points
from app.modules.motion.metrics import metric_arrays, metric_series, observations
from app.modules.motion.phases import (
    PhaseConfig,
    contact_check,
    input_problem,
    kicking_side,
    kinematics,
    segment,
)
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import AnalysisCancelled, InputError


def analyze_clip(
    sequence: PoseSequence,
    *,
    dominant_foot: Side | None,
    contact_pts_ms: int | None = None,
    config: PhaseConfig | None = None,
    timings: dict[str, float] | None = None,
    should_cancel: Callable[[], bool] = lambda: False,
) -> ClipMotion:
    """The values at a mark are the angles of that frame, whether or not it is on a kick: whoever
    uses numbers reads the result of ``reliability.gate``. ``dominant_foot`` is recorded, no more.
    ``timings`` receives the measured wall-clock milliseconds of each step."""

    def step() -> None:
        if should_cancel():
            raise AnalysisCancelled()

    step()
    config = config or PhaseConfig()
    if contact_pts_ms is not None and not 0 <= contact_pts_ms <= sequence.duration_ms:
        raise InputError("contact_mark_outside_clip")
    started = time.perf_counter()
    refused = input_problem(sequence, config)
    points = pixel_points(sequence)
    arrays = metric_arrays(points)
    metrics_done = time.perf_counter()
    step()
    moves = kinematics(sequence, points, config)
    side = kicking_side(moves, points, dominant_foot, config, refused, contact_pts_ms)
    step()
    phases = segment(sequence, side, moves, contact_pts_ms, config, refused)
    segmented = time.perf_counter()
    step()
    summaries = observations(sequence, arrays, phases, contact_pts_ms, refused)
    if refused is not None:  # no value from a clip that cannot be read as one person
        arrays = {name: np.full(len(values), np.nan) for name, values in arrays.items()}
    step()
    if timings is not None:
        timings["metrics_ms"] = (metrics_done - started + time.perf_counter() - segmented) * 1000
        timings["segmentation_ms"] = (segmented - metrics_done) * 1000
    return ClipMotion(
        clip_id=sequence.clip_id,
        kicking_side=side,
        contact=contact_check(side, phases, contact_pts_ms),
        series=metric_series(arrays),
        observations=summaries,
        phases=phases,
    )
