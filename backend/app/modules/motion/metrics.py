"""The experimental S003 metrics: per-frame series and summaries per clip and per phase."""

import math
from dataclasses import dataclass
from typing import Any

from app.modules.motion.domain import (
    Coverage,
    MetricObservation,
    MetricSeries,
    PhaseId,
    PhaseInterval,
)
from app.modules.motion.geometry import angle_at, lean_from_vertical, midpoint, np
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

METHOD_VERSION = 1
ANGLE_METHOD = "angle_2d_display_pixels"
LEAN_METHOD = "trunk_lean_image_plane"
MIN_COVERAGE = 0.5
MARK_TOLERANCE_MS = 50


@dataclass(frozen=True, slots=True)
class AngleMetric:
    metric_id: str
    points: tuple[str, str, str]  # a, vertex, c


ANGLES: tuple[AngleMetric, ...] = tuple(
    AngleMetric(f"{side}_{joint}_angle", (f"{side}_{a}", f"{side}_{vertex}", f"{side}_{c}"))
    for side in ("left", "right")
    for joint, a, vertex, c in (
        ("knee", "hip", "knee", "ankle"),
        ("hip", "shoulder", "hip", "knee"),
        ("elbow", "shoulder", "elbow", "wrist"),
    )
)
TRUNK_LEAN = "trunk_lean_image_plane"
TRUNK_LANDMARKS = ("left_shoulder", "right_shoulder", "left_hip", "right_hip")


def landmarks_of(metric_id: str) -> tuple[str, ...]:
    if metric_id == TRUNK_LEAN:
        return TRUNK_LANDMARKS
    return next(metric.points for metric in ANGLES if metric.metric_id == metric_id)


def metric_arrays(points: Any) -> dict[str, Any]:
    """metric_id -> array of degrees (NaN where not measurable), one value per frame."""
    arrays: dict[str, Any] = {}
    for metric in ANGLES:
        a, vertex, c = (points[:, INDEX[name]] for name in metric.points)
        arrays[metric.metric_id] = angle_at(a, vertex, c)
    left_s, right_s, left_h, right_h = (points[:, INDEX[name]] for name in TRUNK_LANDMARKS)
    arrays[TRUNK_LEAN] = lean_from_vertical(midpoint(left_h, right_h), midpoint(left_s, right_s))
    return arrays


def _method(metric_id: str) -> str:
    return LEAN_METHOD if metric_id == TRUNK_LEAN else ANGLE_METHOD


def _number(value: float) -> float | None:
    return round(float(value), 3) if math.isfinite(value) else None


def metric_series(arrays: dict[str, Any]) -> list[MetricSeries]:
    return [
        MetricSeries(
            metric_id=metric_id,
            unit="deg",
            method=_method(metric_id),
            method_version=METHOD_VERSION,
            values=[_number(v) for v in values],
        )
        for metric_id, values in arrays.items()
    ]


def _visibility(sequence: PoseSequence, metric_id: str, frames: list[int]) -> float | None:
    names = landmarks_of(metric_id)
    lowest: float | None = None
    for position in frames:
        rows = sequence.frames[position].landmarks
        if rows is None:
            continue
        for name in names:
            value = rows[INDEX[name]][3]
            if value is not None and (lowest is None or value < lowest):
                lowest = value
    return lowest


def _observation(
    sequence: PoseSequence,
    metric_id: str,
    values: Any,
    scope: list[int],
    phase_id: PhaseId | None,
    bounds: tuple[int | None, int | None],
    refused: str | None,
) -> MetricObservation:
    usable = [i for i in scope if math.isfinite(values[i])]
    total = len(scope)
    ratio = round(len(usable) / total, 4) if total else None
    value = None
    reason = None
    if refused is not None:
        reason = refused
    elif not total:
        reason = "no_frames"
    elif not usable:
        reason = "landmarks_unusable"
    elif ratio is not None and ratio < MIN_COVERAGE:
        reason = "insufficient_coverage"
    else:
        value = _number(float(np.median(values[usable])))
    return MetricObservation(
        metric_id=metric_id,
        clip_id=sequence.clip_id,
        phase_id=phase_id,
        statistic="median",
        value=value,
        unit="deg",
        method=_method(metric_id),
        method_version=METHOD_VERSION,
        start_pts_ms=bounds[0],
        end_pts_ms=bounds[1],
        coverage=Coverage(numerator=len(usable), denominator=total, ratio=ratio),
        min_visibility=None if refused else _visibility(sequence, metric_id, usable),
        validity="measured" if value is not None else "unknown",
        uncertainty_reason=reason,
    )


def observations(
    sequence: PoseSequence,
    arrays: dict[str, Any],
    phases: list[PhaseInterval],
    contact_pts_ms: int | None,
    refused: str | None = None,
) -> list[MetricObservation]:
    """One summary per metric for the clip and for each observed phase; one value at a mark.

    ``refused`` (the clip cannot be read as one person) leaves every value unknown.
    """
    everything = list(range(len(sequence.frames)))
    scopes: list[tuple[PhaseId | None, list[int], tuple[int | None, int | None]]] = [
        (None, everything, (0, sequence.duration_ms))
    ]
    for phase in phases:
        if phase.status != "observed":
            continue
        assert phase.start_pts_ms is not None and phase.end_pts_ms is not None  # noqa: S101
        inside = [
            i
            for i, frame in enumerate(sequence.frames)
            if frame.pts_ms is not None and phase.start_pts_ms <= frame.pts_ms <= phase.end_pts_ms
        ]
        scopes.append((phase.phase_id, inside, (phase.start_pts_ms, phase.end_pts_ms)))
    result = [
        _observation(sequence, metric_id, values, scope, phase_id, bounds, refused)
        for phase_id, scope, bounds in scopes
        for metric_id, values in arrays.items()
    ]
    if contact_pts_ms is not None:
        result.extend(_at_mark(sequence, arrays, contact_pts_ms, refused))
    return result


def _at_mark(
    sequence: PoseSequence, arrays: dict[str, Any], mark: int, refused: str | None
) -> list[MetricObservation]:
    timed = [
        (abs(f.pts_ms - mark), i) for i, f in enumerate(sequence.frames) if f.pts_ms is not None
    ]
    nearest = min(timed)[1] if timed and min(timed)[0] <= MARK_TOLERANCE_MS else None
    result: list[MetricObservation] = []
    for metric_id, values in arrays.items():
        value = None if nearest is None or refused else _number(values[nearest])
        reason = None
        if refused is not None:
            reason = refused
        elif nearest is None:
            reason = "no_frame_near_mark"
        elif value is None:
            reason = "landmarks_unusable"
        at = None if nearest is None else sequence.frames[nearest].pts_ms
        result.append(
            MetricObservation(
                metric_id=metric_id,
                clip_id=sequence.clip_id,
                phase_id=None,
                statistic="at_mark",
                value=value,
                unit="deg",
                method=_method(metric_id),
                method_version=METHOD_VERSION,
                start_pts_ms=at,
                end_pts_ms=at,
                coverage=Coverage(
                    numerator=int(value is not None),
                    denominator=int(nearest is not None),
                    ratio=None if nearest is None else float(value is not None),
                ),
                min_visibility=_visibility(
                    sequence, metric_id, [] if nearest is None or refused else [nearest]
                ),
                validity="measured" if value is not None else "unknown",
                uncertainty_reason=reason,
            )
        )
    return result
