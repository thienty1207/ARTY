"""The summaries that complete a motion written by hand, so that a reader takes the document.

They restate the series that the test gives, one entry for each metric and scope, and the lowest
visibility in the pose. They are not the engine: its thresholds are not applied, so a single value
is already a median.
"""

from collections.abc import Iterable, Mapping, Sequence
from statistics import median
from typing import Any

from app.modules.motion.domain import METRIC_LANDMARKS, METRICS
from app.modules.pose.landmarks import INDEX

Scope = tuple[str | None, str, int | None, int | None]
"""phase, statistic, start and end."""


def coverage(numerator: int, denominator: int) -> dict[str, Any]:
    ratio = round(numerator / denominator, 4) if denominator else None
    return {"numerator": numerator, "denominator": denominator, "ratio": ratio}


def summaries(
    pose: Mapping[str, Any],
    series: Mapping[str, Sequence[float | None]],
    scopes: Iterable[Scope],
) -> list[dict[str, Any]]:
    """``pose`` is a PoseSequence document; ``series`` holds one value per frame of it, for every
    metric."""
    times = [frame["pts_ms"] for frame in pose["frames"]]
    result: list[dict[str, Any]] = []
    for phase, statistic, start, end in scopes:
        inside = (
            [i for i, t in enumerate(times) if start <= t <= end]
            if start is not None and end is not None
            else []
        )
        for metric, (method, _low, _high) in METRICS.items():
            values = [series[metric][i] for i in inside]
            known = [v for v in values if v is not None]
            # At a mark the one frame counts even without a value.
            used = [i for i in inside if statistic == "at_mark" or series[metric][i] is not None]
            rows = [pose["frames"][i]["landmarks"] or [] for i in used]
            seen = [row[INDEX[name]][3] for row in rows if row for name in METRIC_LANDMARKS[metric]]
            result.append(
                {
                    "metric_id": metric,
                    "clip_id": pose["clip_id"],
                    "phase_id": phase,
                    "statistic": statistic,
                    "value": median(known) if known else None,
                    "unit": "deg",
                    "method": method,
                    "method_version": 1,
                    "start_pts_ms": start,
                    "end_pts_ms": end,
                    "coverage": coverage(len(known), len(inside)),
                    "min_visibility": min((v for v in seen if v is not None), default=None),
                    "validity": "measured" if known else "unknown",
                    "uncertainty_reason": None if known else "landmarks_unusable",
                }
            )
    return result
