"""Compare two pose extractions of the same video with the same motion engine (ADR-010 spike).

    python -m app.tools.pose_parity --reference python.result.json --other android.json \\
        --dominant-foot right --out parity.json

``--reference`` and ``--other`` are each a PoseSequence (for example from the Android spike) or a
PoseMotionResult, whose first clip is taken. Both are analysed here by the same Python motion
engine, so the Android side only supplies the pose. Differences are measured against the reference,
not against ground truth. Every frame is kept, including those without a pose.

Frames are matched one to one by their source time (W14). Frames that share a time are matched in
order when both sides have as many of them; otherwise the analysed frames and the refused ones are
matched separately, and a group whose counts still differ is left unmatched and listed as
ambiguous. Frames without a time are never matched. Nothing is invented from a frame rate.
Observations are compared over the union of both sides (W15), so swapping the sides only swaps
the two directional lists. An observation is known by its phase, metric and statistic (W20): one
listed twice on either side is ambiguous, takes part in no number and makes the comparison invalid
(``valid`` false with ``invalid_reason``, ``total_differences`` null). Two clips without one matched
frame are not comparable either (P14-06). The command then exits with 1; an input it cannot read is
refused with 2. The report at ``--out`` is removed first, so the file is there only when this run
wrote it.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, MetricObservation, Side
from app.modules.motion.geometry import np, pixel_points
from app.modules.motion.phases import PhaseConfig
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT
from app.modules.pose.ports import InputError
from app.tools.dataset import clear_report
from app.tools.private_data import keep_private, refuse_agent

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


def _apart(x: float, y: float) -> float:
    """Degrees between two angles. The trunk leans within a full turn: -179 and 179 are 2 apart."""
    difference = abs(x - y)
    return min(difference, 360 - difference)


def _phases(motion: ClipMotion) -> dict[str, Any]:
    return {
        p.phase_id: [p.start_pts_ms, p.end_pts_ms] if p.status == "observed" else p.reason
        for p in motion.phases
    }


def _side(sequence: PoseSequence, motion: ClipMotion) -> dict[str, Any]:
    return {
        "source": sequence.source,
        "runtime": sequence.model.runtime,
        "runtime_version": sequence.model.runtime_version,
        "variant": sequence.model.variant,
        "decoder": sequence.decoder.name,
        "frames": len(sequence.frames),
        "frame_status": dict(Counter(f.status for f in sequence.frames)),
        "pose_ratio": sequence.coverage.pose_ratio,
        "sampling": sequence.coverage.sampling,
        "display": [sequence.display_width, sequence.display_height],
        "rotation": sequence.decoder.rotation_degrees,
        "duration_ms": sequence.duration_ms,
        "kicking_side": motion.kicking_side.side,
        "kicking_side_reason": motion.kicking_side.reason,
        "contact": motion.contact.status,
        "phases": _phases(motion),
        "unknown_observations": dict(
            Counter(o.uncertainty_reason for o in motion.observations if o.validity == "unknown")
        ),
    }


def _boundaries(mine: ClipMotion, theirs: ClipMotion) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for a, b in zip(mine.phases, theirs.phases, strict=True):
        start, end = a.start_pts_ms, a.end_pts_ms
        other_start, other_end = b.start_pts_ms, b.end_pts_ms
        if start is None or end is None or other_start is None or other_end is None:
            both = a.status == b.status == "unknown"
            result[a.phase_id] = "unknown_in_both" if both else "observed_in_one_only"
        else:
            result[a.phase_id] = {"start": abs(start - other_start), "end": abs(end - other_end)}
    return result


def _by_key(motion: ClipMotion) -> tuple[dict[str, MetricObservation], list[str], list[str]]:
    """Observations by phase, metric and statistic; the names listed more than once are apart:
    all alike, or not. None of those is picked."""
    listed: dict[str, list[MetricObservation]] = {}
    for o in motion.observations:
        name = f"{o.phase_id or 'clip'}/{o.metric_id}"
        if o.statistic != "median":
            name = f"{name}@{o.statistic}"
        listed.setdefault(name, []).append(o)
    table = {name: same[0] for name, same in listed.items() if len(same) == 1}
    repeated = {name: same for name, same in listed.items() if len(same) > 1}
    alike = sorted(name for name, same in repeated.items() if all(o == same[0] for o in same))
    return table, alike, sorted(set(repeated) - set(alike))


def observation_differences(mine: ClipMotion, theirs: ClipMotion) -> dict[str, Any]:
    """Every observation of either side. A missing one is not an unknown one."""
    a_table, a_alike, a_conflicting = _by_key(mine)
    b_table, b_alike, b_conflicting = _by_key(theirs)
    ambiguous = {*a_alike, *a_conflicting, *b_alike, *b_conflicting}
    a_table = {name: o for name, o in a_table.items() if name not in ambiguous}
    b_table = {name: o for name, o in b_table.items() if name not in ambiguous}
    both = [name for name in a_table if name in b_table]
    only_reference = sorted(set(a_table) - set(b_table))
    only_other = sorted(set(b_table) - set(a_table))
    incompatible: list[str] = []
    validity: list[str] = []
    measured_reference: list[str] = []
    measured_other: list[str] = []
    reasons: list[str] = []
    coverage: list[str] = []
    values: list[float] = []
    changed_values: list[str] = []
    for name in both:
        a, b = a_table[name], b_table[name]
        if (a.unit, a.method, a.method_version) != (b.unit, b.method, b.method_version):
            incompatible.append(name)
            continue
        if (a.coverage.numerator, a.coverage.denominator) != (
            b.coverage.numerator,
            b.coverage.denominator,
        ):
            coverage.append(name)
        if a.validity != b.validity:
            validity.append(name)
            (measured_reference if a.validity == "measured" else measured_other).append(name)
        elif a.value is not None and b.value is not None:
            values.append(_apart(a.value, b.value))
            if a.value != b.value:
                changed_values.append(name)
        elif a.uncertainty_reason != b.uncertainty_reason:
            reasons.append(name)
    different = {*only_reference, *only_other, *incompatible, *validity, *reasons, *coverage}
    return {
        "valid": not ambiguous,
        "invalid_reason": "ambiguous_observations" if ambiguous else None,
        "identical_repeats_in_reference": a_alike,
        "identical_repeats_in_other": b_alike,
        "conflicting_repeats_in_reference": a_conflicting,
        "conflicting_repeats_in_other": b_conflicting,
        "compared": len(both),
        "only_in_reference": only_reference,
        "only_in_other": only_other,
        "incompatible": sorted(incompatible),
        "validity_differs": sorted(validity),
        "measured_in_reference_only": sorted(measured_reference),
        "measured_in_other_only": sorted(measured_other),
        "reason_differs": sorted(reasons),
        "coverage_differs": sorted(coverage),
        "value_difference_degrees": _spread(values),
        "total_differences": None if ambiguous else len(different | set(changed_values)),
    }


def _by_time(sequence: PoseSequence) -> dict[int, list[int]]:
    times: dict[int, list[int]] = {}
    for position, frame in enumerate(sequence.frames):
        if frame.source_pts_ms is not None:
            times.setdefault(frame.source_pts_ms, []).append(position)
    return times


def match_frames(
    reference: PoseSequence, other: PoseSequence
) -> tuple[list[tuple[int, int]], dict[str, Any]]:
    """One-to-one pairs of frame positions, and what could not be paired (see the module)."""
    mine, theirs = _by_time(reference), _by_time(other)
    pairs: list[tuple[int, int]] = []
    ambiguous: list[int] = []
    for time, a in mine.items():
        b = theirs.get(time, [])
        if len(a) == len(b):
            pairs.extend(zip(a, b, strict=True))
            continue
        for analysed in (True, False):
            some = [i for i in a if (reference.frames[i].pts_ms is not None) == analysed]
            others = [j for j in b if (other.frames[j].pts_ms is not None) == analysed]
            if len(some) == len(others):
                pairs.extend(zip(some, others, strict=True))
            elif some and others:
                ambiguous.append(time)
    pairs.sort()
    matched = {i for i, _ in pairs}, {j for _, j in pairs}
    report: dict[str, Any] = {
        "matched_frames": len(pairs),
        "unmatched_reference": [i for i in range(len(reference.frames)) if i not in matched[0]],
        "unmatched_other": [j for j in range(len(other.frames)) if j not in matched[1]],
        "duplicate_timestamps_reference": sum(len(a) > 1 for a in mine.values()),
        "duplicate_timestamps_other": sum(len(b) > 1 for b in theirs.values()),
        "missing_timestamps_reference": sum(f.source_pts_ms is None for f in reference.frames),
        "missing_timestamps_other": sum(f.source_pts_ms is None for f in other.frames),
        "ambiguous_timestamps": sorted(set(ambiguous)),
        "coverage_reference": round(len(pairs) / len(reference.frames), 4)
        if reference.frames
        else None,
        "coverage_other": round(len(pairs) / len(other.frames), 4) if other.frames else None,
    }
    return pairs, report


def compare(
    reference: PoseSequence, other: PoseSequence, dominant_foot: Side | None
) -> dict[str, Any]:
    # The clips have no contact mark. The boundaries are compared all the same, not used.
    config = PhaseConfig(guess_without_mark=True)
    mine = analyze_clip(reference, dominant_foot=dominant_foot, config=config)
    theirs = analyze_clip(other, dominant_foot=dominant_foot, config=config)
    left, right = pixel_points(reference), pixel_points(other)
    pairs, matching = match_frames(reference, other)
    torsos = [
        float(np.linalg.norm(left[i, INDEX[f"{s}_shoulder"]] - left[i, INDEX[f"{s}_hip"]]))
        for i, _ in pairs
        for s in ("left", "right")
    ]
    finite = [t for t in torsos if np.isfinite(t)]
    torso = float(np.median(finite)) if finite else None
    offsets: list[float] = []
    every_offset: list[float] = []
    visibility: list[float] = []
    presence: list[float] = []
    usable_on_one_side = 0
    disagreeing_status = 0
    with_landmarks = 0
    body = {INDEX[name] for name in BODY}
    for i, j in pairs:
        a, b = reference.frames[i], other.frames[j]
        disagreeing_status += a.status != b.status
        if a.landmarks is None or b.landmarks is None:
            continue
        with_landmarks += 1
        usable_on_one_side += len(set(a.usable_landmarks()) ^ set(b.usable_landmarks()))
        for index in range(LANDMARK_COUNT):
            for column, values in ((3, visibility), (4, presence)):
                x, y = a.landmarks[index][column], b.landmarks[index][column]
                if x is not None and y is not None:
                    values.append(abs(x - y))
            delta = left[i, index] - right[j, index]
            if torso is not None and np.isfinite(delta).all():
                distance = float(np.linalg.norm(delta)) / torso
                every_offset.append(distance)
                if index in body:
                    offsets.append(distance)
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
                differences.append(_apart(x, y))
        angles[series.metric_id] = {**_spread(differences), "null_on_one_side_only": only_one}
    observed = observation_differences(mine, theirs)
    invalid_reason = observed["invalid_reason"]
    if invalid_reason is None and not pairs:
        invalid_reason = "no_matched_frames"
    elif invalid_reason is None and not with_landmarks:
        invalid_reason = "no_landmark_compared"
    return {
        "valid": invalid_reason is None,
        "invalid_reason": invalid_reason,
        "reference": _side(reference, mine),
        "other": _side(other, theirs),
        "same_model_file": reference.model.sha256 == other.model.sha256,
        "same_thresholds": reference.thresholds == other.thresholds,
        "same_num_poses": reference.num_poses == other.num_poses,
        "frames_matched_by_source_pts": len(pairs),
        "matching": matching,
        "all_source_pts_equal": [f.source_pts_ms for f in reference.frames]
        == [f.source_pts_ms for f in other.frames],
        "all_relative_pts_equal": [f.pts_ms for f in reference.frames]
        == [f.pts_ms for f in other.frames],
        "frames_with_different_status": disagreeing_status,
        "joint_offset_in_torso_lengths": _spread(offsets),
        "landmark_offset_in_torso_lengths": _spread(every_offset),
        "visibility_difference": _spread(visibility),
        "presence_difference": _spread(presence),
        "landmarks_usable_on_one_side_only": usable_on_one_side,
        "angle_difference_degrees": angles,
        "observations": observed,
        "phase_boundary_difference_ms": _boundaries(mine, theirs),
    }


def _sequence(path: Path) -> PoseSequence:
    """A PoseSequence, or the first clip of a PoseMotionResult."""
    data = json.loads(path.read_bytes())
    if isinstance(data, dict) and "clips" in data:
        return PoseMotionResult.model_validate(data).clips[0].pose
    return PoseSequence.model_validate(data)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--other", type=Path, required=True)
    parser.add_argument("--dominant-foot", choices=["left", "right", "unknown"], default="unknown")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    foot = None if args.dominant_foot == "unknown" else args.dominant_foot
    try:
        made = [args.out] if args.out else []
        refuse_agent([args.reference, args.other, *made])
        keep_private([args.reference, args.other], made)
        clear_report(
            args.out, (args.reference, args.other), {"valid", "invalid_reason", "observations"}
        )
        report = compare(_sequence(args.reference), _sequence(args.other), foot)
        text = json.dumps(report, indent=2)
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    except (ValueError, OSError, RecursionError, InputError) as error:
        # What the system says of a file names its whole path, and with it whose clip it is.
        said = f"file_error ({type(error).__name__})" if isinstance(error, OSError) else error
        print(f"refused: {said}", file=sys.stderr)
        return 2
    print(text)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
