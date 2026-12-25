"""The summaries that complete a motion written by hand, so that a reader takes the document.

They restate the series that the test gives, one entry for each metric and scope. They are not the
engine: its thresholds are not applied, so a single value is already a median.
"""

from collections.abc import Iterable, Mapping, Sequence
from statistics import median
from typing import Any

from app.modules.motion.domain import METRICS

Scope = tuple[str | None, str, int | None, int | None]
"""phase, statistic, start and end."""


def coverage(numerator: int, denominator: int) -> dict[str, Any]:
    ratio = round(numerator / denominator, 4) if denominator else None
    return {"numerator": numerator, "denominator": denominator, "ratio": ratio}


def summaries(
    clip_id: str,
    times: Sequence[int],
    series: Mapping[str, Sequence[float | None]],
    scopes: Iterable[Scope],
) -> list[dict[str, Any]]:
    """``series`` holds one value per time; a metric it leaves out has no value."""
    result: list[dict[str, Any]] = []
    for phase, statistic, start, end in scopes:
        inside = (
            [i for i, t in enumerate(times) if start <= t <= end]
            if start is not None and end is not None
            else []
        )
        for metric, (method, _low, _high) in METRICS.items():
            values = [series[metric][i] for i in inside] if metric in series else []
            known = [v for v in values if v is not None]
            result.append(
                {
                    "metric_id": metric,
                    "clip_id": clip_id,
                    "phase_id": phase,
                    "statistic": statistic,
                    "value": median(known) if known else None,
                    "unit": "deg",
                    "method": method,
                    "method_version": 1,
                    "start_pts_ms": start,
                    "end_pts_ms": end,
                    "coverage": coverage(len(known), len(inside)),
                    "min_visibility": 0.9 if known else None,
                    "validity": "measured" if known else "unknown",
                    "uncertainty_reason": None if known else "landmarks_unusable",
                }
            )
    return result
