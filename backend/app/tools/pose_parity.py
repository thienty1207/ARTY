"""Compare two pose extractions of the same video with the same motion engine (ADR-010 spike).

    python -m app.tools.pose_parity --reference python.result.json --other android.json \\
        --dominant-foot right --out parity.json

``--reference`` is a PoseMotionResult (its first clip), ``--other`` a PoseSequence, for example
from the Android spike. Differences are measured against the reference, not against ground truth.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Side
from app.modules.motion.geometry import np, pixel_points
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

BODY = tuple(
    f"{side}_{joint}"
    for side in ("left", "right")
    for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
)


def _spread(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "median": None, "p95": None, "max": None}
    array = np.asarray(values, dtype=float)
    return {
        "count": int(array.size),
        "median": round(float(np.median(array)), 4),
        "p95": round(float(np.percentile(array, 95)), 4),
        "max": round(float(array.max()), 4),
    }


def _phases(motion: ClipMotion) -> dict[str, Any]:
    return {
        p.phase_id: [p.start_pts_ms, p.end_pts_ms] if p.status == "observed" else p.reason
        for p in motion.phases
    }


def compare(
    reference: PoseSequence, other: PoseSequence, dominant_foot: Side | None
) -> dict[str, Any]:
    mine = analyze_clip(reference, dominant_foot=dominant_foot)
    theirs = analyze_clip(other, dominant_foot=dominant_foot)
    left, right = pixel_points(reference), pixel_points(other)
    by_time = {f.source_pts_ms: i for i, f in enumerate(other.frames)}
    pairs = [
        (i, by_time[f.source_pts_ms])
        for i, f in enumerate(reference.frames)
        if f.source_pts_ms in by_time
    ]
    torsos = [
        float(np.linalg.norm(left[i, INDEX[f"{s}_shoulder"]] - left[i, INDEX[f"{s}_hip"]]))
        for i, _ in pairs
        for s in ("left", "right")
    ]
    finite = [t for t in torsos if np.isfinite(t)]
    torso = float(np.median(finite)) if finite else None
    offsets: list[float] = []
    disagreeing_status = 0
    for i, j in pairs:
        a, b = reference.frames[i], other.frames[j]
        disagreeing_status += a.status != b.status
        if torso is None or a.landmarks is None or b.landmarks is None:
            continue
        for name in BODY:
            delta = left[i, INDEX[name]] - right[j, INDEX[name]]
            if np.isfinite(delta).all():
                offsets.append(float(np.linalg.norm(delta)) / torso)
    angles: dict[str, Any] = {}
    other_series = {s.metric_id: s.values for s in theirs.series}
    for series in mine.series:
        values = other_series[series.metric_id]
        differences: list[float] = []
        only_one = 0
        for i, j in pairs:
            x, y = series.values[i], values[j]
            if x is None or y is None:
                only_one += (x is None) != (y is None)
            else:
                differences.append(abs(x - y))
        angles[series.metric_id] = {**_spread(differences), "null_on_one_side_only": only_one}
    return {
        "reference": {
            "source": reference.source,
            "runtime": reference.model.runtime,
            "variant": reference.model.variant,
            "frames": len(reference.frames),
            "pose_ratio": reference.coverage.pose_ratio,
            "display": [reference.display_width, reference.display_height],
            "rotation": reference.decoder.rotation_degrees,
            "kicking_side": mine.kicking_side.side,
            "phases": _phases(mine),
        },
        "other": {
            "source": other.source,
            "runtime": other.model.runtime,
            "variant": other.model.variant,
            "frames": len(other.frames),
            "pose_ratio": other.coverage.pose_ratio,
            "display": [other.display_width, other.display_height],
            "rotation": other.decoder.rotation_degrees,
            "kicking_side": theirs.kicking_side.side,
            "phases": _phases(theirs),
        },
        "same_model_file": reference.model.sha256 == other.model.sha256,
        "frames_matched_by_source_pts": len(pairs),
        "all_source_pts_equal": [f.source_pts_ms for f in reference.frames]
        == [f.source_pts_ms for f in other.frames],
        "frames_with_different_status": disagreeing_status,
        "joint_offset_in_torso_lengths": _spread(offsets),
        "angle_difference_degrees": angles,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--other", type=Path, required=True)
    parser.add_argument("--dominant-foot", choices=["left", "right", "unknown"], default="unknown")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    result = PoseMotionResult.model_validate_json(args.reference.read_bytes())
    other = PoseSequence.model_validate_json(args.other.read_bytes())
    foot = None if args.dominant_foot == "unknown" else args.dominant_foot
    report = compare(result.clips[0].pose, other, foot)
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
