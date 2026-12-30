"""Compare landmark stabilisers (Prompt 13): tune on one set, judge on another.

    python -m tests.support.stabilization_eval --out report.json [--set NAME=DIR ...]

Parameters are chosen on the synthetic tuning scenarios only; the held-out synthetic scenarios
(other noise, frame rates, speed and foot) and the saved real poses never influence them. Synthetic
truth is the noise-free skeleton; real poses have none, so only the disagreement between pipelines
counts.
"""

import argparse
import json
import sys
import time
import tracemalloc
from collections.abc import Sequence
from dataclasses import asdict
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Side
from app.modules.motion.geometry import np, pixel_points, turn
from app.modules.motion.phases import PhaseConfig, kinematics
from app.modules.motion.stabilize import Stabilizer, stabilize
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

from tests.support.pose_synthetic import kick, standing, walking
from tests.support.reliability_eval import GUESS, _mirrored, _pose, _spread, _times, build

GRID: dict[str, list[Stabilizer]] = {
    "median": [Stabilizer("median", window=w) for w in (3, 5)],
    "hampel": [Stabilizer("hampel", window=5, threshold=k) for k in (2.5, 3.5)],
    "ema": [Stabilizer("ema", tau_ms=t) for t in (20.0, 40.0, 80.0)],
    "one_euro": [
        Stabilizer("one_euro", min_cutoff_hz=c, beta=b) for c in (1.0, 3.0) for b in (0.005, 0.02)
    ],
}


def _noise_scenario(name: str, amplitude: float, seed: int, **extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"name": name, "motion": kick, "times": _times(30), "foot": "right"}
    return base | {"noise": amplitude, "seed": seed} | extra


TUNE = [
    _noise_scenario("tune_noise_3px", 3.0, 1),
    _noise_scenario("tune_noise_8px", 8.0, 2),
    _noise_scenario("tune_walking_8px", 8.0, 3, motion=walking, foot=None),
]
VFR = [t for i, t in enumerate(_times(30)) if i % 3 != 2]
HELD_OUT = [
    _noise_scenario("kick_24fps_5px", 5.0, 11, times=_times(24)),
    _noise_scenario("kick_60fps_5px", 5.0, 12, times=_times(60)),
    _noise_scenario("kick_vfr_5px", 5.0, 13, times=VFR),
    _noise_scenario("faster_kick_12px", 12.0, 14, motion=lambda t: kick(t * 1.3)),
    _noise_scenario("left_footed_12px", 12.0, 15, motion=_mirrored(kick), foot="left"),
    _noise_scenario("one_spike", 0.0, 16, jump={44: 200.0}),
    _noise_scenario("clean", 0.0, 17),
    _noise_scenario("standing_8px", 8.0, 18, motion=standing, foot=None),
]


def _series(motion: ClipMotion) -> dict[str, list[float | None]]:
    return {s.metric_id: s.values for s in motion.series}


def _angle_errors(a: ClipMotion, b: ClipMotion) -> list[float]:
    other = _series(b)
    return [
        abs(turn(x, y))
        for metric, values in _series(a).items()
        for x, y in zip(values, other[metric], strict=True)
        if x is not None and y is not None
    ]


def _jitter(motion: ClipMotion) -> list[float]:
    return [
        abs(turn(v[i], v[i - 1]) + turn(v[i], v[i + 1])) / 2  # type: ignore[arg-type]
        for v in _series(motion).values()
        for i in range(1, len(v) - 1)
        if v[i - 1] is not None and v[i] is not None and v[i + 1] is not None
    ]


def _lag_ms(sequence: PoseSequence, truth: PoseSequence, foot: Side | None) -> float | None:
    """The shift (frames times the median frame interval) that best aligns the kicking ankle;
    null when no foot kicks."""
    if foot is None:
        return None
    mine = pixel_points(sequence)[:, INDEX[f"{foot}_ankle"]]
    true = pixel_points(truth)[:, INDEX[f"{foot}_ankle"]]
    times = [f.pts_ms for f in sequence.frames if f.pts_ms is not None]
    if len(times) < 10:
        return None
    step = float(np.median([b - a for a, b in pairwise(times)]))
    errors: dict[int, float] = {}
    for shift in range(-4, 5):
        a = mine[max(0, shift) : len(mine) + min(0, shift)]
        b = true[max(0, -shift) : len(true) + min(0, -shift)]
        difference = np.linalg.norm(a - b, axis=-1)
        finite = difference[np.isfinite(difference)]
        if finite.size:
            errors[shift] = float(np.sqrt(np.mean(finite**2)))
    return min(errors, key=errors.__getitem__) * step if errors else None


def _peak_speed(sequence: PoseSequence, side: Side) -> float:
    moves = kinematics(sequence, pixel_points(sequence), PhaseConfig())
    values = moves.ankle_speed[side]
    finite = values[np.isfinite(values)]
    return float(finite.max()) if finite.size else 0.0


def _knee_floor(motion: ClipMotion, side: Side) -> float | None:
    values = [v for v in _series(motion)[f"{side}_knee_angle"] if v is not None]
    return min(values) if values else None


def _phase_shift(mine: ClipMotion, truth: ClipMotion) -> tuple[list[int], int]:
    shifts: list[int] = []
    lost = 0
    observed = {p.phase_id: p for p in mine.phases if p.status == "observed"}
    for phase in truth.phases:
        if phase.status != "observed":
            continue
        other = observed.get(phase.phase_id)
        if other is None:
            lost += 1
            continue
        assert phase.start_pts_ms is not None and other.start_pts_ms is not None
        assert phase.end_pts_ms is not None and other.end_pts_ms is not None
        shifts += [
            abs(other.start_pts_ms - phase.start_pts_ms),
            abs(other.end_pts_ms - phase.end_pts_ms),
        ]
    return shifts, lost


def measure(scenario: dict[str, Any], stabilizer: Stabilizer | None) -> dict[str, Any]:
    foot: Side | None = scenario["foot"]
    truth_pose = build(scenario, clean=True)
    truth = analyze_clip(truth_pose, dominant_foot=foot, config=GUESS)
    noisy = build(scenario)
    started = time.perf_counter()
    pose = noisy if stabilizer is None else stabilize(noisy, stabilizer)
    elapsed = (time.perf_counter() - started) * 1000
    peak = 0
    if stabilizer is not None:  # traced separately: tracing slows Python several times over
        tracemalloc.start()
        stabilize(noisy, stabilizer)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    motion = analyze_clip(pose, dominant_foot=foot, config=GUESS)
    errors = _angle_errors(motion, truth)
    shifts, lost = _phase_shift(motion, truth)
    side: Side = foot or "right"
    truth_peak, truth_knee = _peak_speed(truth_pose, side), _knee_floor(truth, side)
    knee = _knee_floor(motion, side)
    unknown = sum(o.value is None for o in motion.observations)
    return {
        "errors": errors,
        "jitter": _jitter(motion),
        "outliers": sum(e > 10 for e in errors),
        "phase_shifts": shifts,
        "phases_lost": lost,
        "lag_ms": _lag_ms(pose, truth_pose, foot),
        "peak_speed_ratio": None if not truth_peak else _peak_speed(pose, side) / truth_peak,
        "knee_floor_error": None if knee is None or truth_knee is None else abs(knee - truth_knee),
        "unknown_share": unknown / max(1, len(motion.observations)),
        "ms_per_1000_frames": elapsed * 1000 / max(1, len(noisy.frames)) if stabilizer else 0.0,
        "peak_kib": peak / 1024 if stabilizer else 0.0,
    }


def _summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    def mean(key: str) -> float | None:
        values = [r[key] for r in results if r[key] is not None]
        return round(sum(values) / len(values), 3) if values else None

    lags = [abs(r["lag_ms"]) for r in results if r["lag_ms"] is not None]
    return {
        "angle_error_degrees": _spread([e for r in results for e in r["errors"]]),
        "jitter_degrees": _spread([j for r in results for j in r["jitter"]]),
        "frames_off_by_more_than_10": sum(r["outliers"] for r in results),
        "phase_boundary_shift_ms": _spread([float(s) for r in results for s in r["phase_shifts"]]),
        "phases_lost": sum(r["phases_lost"] for r in results),
        "max_lag_ms": max(lags, default=None),
        "peak_speed_ratio_mean": mean("peak_speed_ratio"),
        "knee_floor_error_mean": mean("knee_floor_error"),
        "unknown_share_mean": mean("unknown_share"),
        "ms_per_1000_frames": mean("ms_per_1000_frames"),
        "peak_kib": mean("peak_kib"),
    }


def tune() -> dict[str, tuple[Stabilizer, dict[str, Any]]]:
    """Per method, the grid entry with the lowest p95 angle error on the tuning scenarios; a tie
    goes to the smaller lag."""
    chosen: dict[str, tuple[Stabilizer, dict[str, Any]]] = {}
    for method, candidates in GRID.items():
        scored = []
        for candidate in candidates:
            summary = _summary([measure(s, candidate) for s in TUNE])
            key = (summary["angle_error_degrees"]["p95"], summary["max_lag_ms"] or 0.0)
            scored.append((key, candidate, summary))
        _, best, summary = min(scored, key=lambda item: item[0])
        chosen[method] = (best, summary)
    return chosen


def _real(sets: dict[str, Path], variants: dict[str, Stabilizer | None]) -> dict[str, Any]:
    poses: dict[tuple[str, str, str], PoseSequence] = {}
    for name, folder in sets.items():
        for path in sorted(folder.glob("*__*.json")):
            if not path.name.endswith(".timings.json"):
                model, clip = path.stem.split("__", 1)
                poses[name, model, clip] = _pose(path)
    report: dict[str, Any] = {}
    for label, stabilizer in variants.items():
        analyses: dict[tuple[str, str, str], ClipMotion] = {}
        moved: list[float] = []
        for key, pose in poses.items():
            done = pose if stabilizer is None else stabilize(pose, stabilizer)
            foot: Side | None = "right" if key[2].startswith("real_punt") else None
            analyses[key] = analyze_clip(done, dominant_foot=foot, config=GUESS)
            difference = np.linalg.norm(pixel_points(done) - pixel_points(pose), axis=-1)
            moved += difference[np.isfinite(difference)].tolist()
        pairs: dict[str, list[float]] = {}
        for a, b in combinations(sets, 2):
            for model in ("lite", "full"):
                for clip in sorted({c for _, _, c in poses}):
                    left, right = analyses.get((a, model, clip)), analyses.get((b, model, clip))
                    if left is None or right is None:
                        continue
                    pairs.setdefault(f"{a}_vs_{b}", []).extend(_angle_errors(left, right))
        values: dict[str, list[float]] = {}
        for a, b in combinations(sets, 2):
            for model in ("lite", "full"):
                for clip in sorted({c for _, _, c in poses}):
                    left, right = analyses.get((a, model, clip)), analyses.get((b, model, clip))
                    if left is None or right is None:
                        continue
                    theirs = {
                        (o.metric_id, o.phase_id, o.statistic): o.value for o in right.observations
                    }
                    for o in left.observations:
                        other = theirs.get((o.metric_id, o.phase_id, o.statistic))
                        if o.value is not None and other is not None:
                            values.setdefault(f"{a}_vs_{b}", []).append(abs(turn(o.value, other)))
        report[label] = {
            "frame_angle_difference_degrees": {k: _spread(v) for k, v in pairs.items()},
            "value_difference_degrees": {k: _spread(v) for k, v in values.items()},
            "landmark_moved_px": _spread(moved),
        }
    return report


def evaluate(sets: dict[str, Path] | None = None) -> dict[str, Any]:
    chosen = tune()
    variants: dict[str, Stabilizer | None] = {"baseline": None}
    variants |= {method: stabilizer for method, (stabilizer, _) in chosen.items()}
    held = {name: [measure(s, v) for s in HELD_OUT] for name, v in variants.items()}
    report: dict[str, Any] = {
        "grid": {m: [asdict(s) for s in c] for m, c in GRID.items()},
        "chosen": {
            m: {"parameters": asdict(s), "causal": s.causal, "tune": summary}
            for m, (s, summary) in chosen.items()
        },
        "held_out": {name: _summary(results) for name, results in held.items()},
        "held_out_by_scenario": {
            scenario["name"]: {name: _summary([results[i]]) for name, results in held.items()}
            for i, scenario in enumerate(HELD_OUT)
        },
    }
    if sets:
        report["saved_poses"] = _real(sets, variants)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--set", action="append", default=[], metavar="NAME=DIR")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    sets = {name: Path(folder) for name, _, folder in (s.partition("=") for s in args.set)}
    report = evaluate(sets or None)
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"chosen": {m: c["parameters"] for m, c in report["chosen"].items()}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
