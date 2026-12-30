"""Evaluate the reliability rules against synthetic ground truth and saved pose documents.

    python -m tests.support.reliability_eval --out report.json [--set NAME=DIR ...]

Synthetic scenarios have exact truth: the same motion, noise free and unhidden. Saved pose documents
(``<model>__<clip>.json`` in each ``--set`` folder) have no truth at all, so for them only the
disagreement between two pipelines or models is measured, before and after gating. None of this is
evidence of accuracy on real football.
"""

import argparse
import json
import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from typing import Any

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Side
from app.modules.motion.geometry import turn
from app.modules.motion.phases import PhaseConfig
from app.modules.motion.reliability import ReliabilityRules, assess, gate
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import RawLandmark

from tests.support.pose_synthetic import Body, kick, landmarks, sequence, standing, two_kicks

Key = tuple[str, str | None, str]
# These clips have no contact mark: their phases are guessed, as when the evidence was made.
GUESS = PhaseConfig(guess_without_mark=True)
VARIANTS: dict[str, ReliabilityRules | None] = {
    "baseline": None,  # the engine alone: MIN_COVERAGE 0.5, no minimum count of frames
    "min1": ReliabilityRules(min_usable_frames=1),
    "min3": ReliabilityRules(min_usable_frames=3),
    "min5": ReliabilityRules(min_usable_frames=5),
    "min1_no_probe": ReliabilityRules(min_usable_frames=1, probe_offset_torso=0.0),
    "min3_no_probe": ReliabilityRules(min_usable_frames=3, probe_offset_torso=0.0),
    "min5_no_probe": ReliabilityRules(min_usable_frames=5, probe_offset_torso=0.0),
}
FAR, CLOSE = 10.0, 5.0  # degrees: a kept value this wrong, or a dropped one this close, counts


def _fraction(frame: int, joint: int, axis: int) -> float:
    """A deterministic pseudo-random value in [0, 1) (no RNG state, reproducible anywhere)."""
    value = math.sin(frame * 12.9898 + joint * 78.233 + axis * 37.719) * 43758.5453
    return value - math.floor(value)


def _noisy(
    bodies: list[list[RawLandmark]], amplitude: float, seed: int = 0
) -> list[list[RawLandmark]]:
    """Each landmark of each frame moved by up to ``amplitude`` pixels of a 1280x720 frame; the
    seed picks another, equally reproducible pattern."""
    return [
        [
            RawLandmark(
                p.x + (_fraction(f + 10_000 * seed, j, 0) - 0.5) * 2 * amplitude / 1280,
                p.y + (_fraction(f + 10_000 * seed, j, 1) - 0.5) * 2 * amplitude / 720,
                p.z,
                p.visibility,
                p.presence,
            )
            for j, p in enumerate(body)
        ]
        for f, body in enumerate(bodies)
    ]


def _times(fps: float, seconds: float = 2.6) -> list[int]:
    return [round(i * 1000 / fps) for i in range(int(seconds * fps))]


def _mirrored(motion: Callable[[float], Body]) -> Callable[[float], Body]:
    swap = {"left": "right", "right": "left"}

    def body(t: float) -> Body:
        return {f"{swap[k.split('_')[0]]}_{k.split('_', 1)[1]}": v for k, v in motion(t).items()}

    return body


def synthetic_scenarios() -> list[dict[str, Any]]:
    """name, the skeleton motion, frame times and what is done to the noise-free landmarks."""
    preparation = range(32, 44)  # the clean kick at 30 fps: 1067-1433 ms
    swing = range(43, 49)  # 1433-1600 ms
    base: dict[str, Any] = {"motion": kick, "times": _times(30), "foot": "right"}
    vfr = [t for i, t in enumerate(_times(30)) if i % 3 != 2]
    return [
        base | {"name": "clean_30fps"},
        base | {"name": "clean_24fps", "times": _times(24)},
        base | {"name": "clean_25fps", "times": _times(25)},
        base | {"name": "clean_60fps", "times": _times(60)},
        base | {"name": "clean_15fps", "times": _times(15)},
        base | {"name": "clean_10fps", "times": _times(10)},
        base | {"name": "variable_frame_rate", "times": vfr},
        base | {"name": "faster_kick", "motion": lambda t: kick(t * 1.3)},
        base | {"name": "left_footed", "motion": _mirrored(kick), "foot": "left"},
        base | {"name": "noise_3px", "noise": 3.0},
        base | {"name": "noise_8px", "noise": 8.0},
        base | {"name": "noise_20px", "noise": 20.0},
        base | {"name": "one_spike_frame", "jump": {44: 200.0}},
        base | {"name": "two_spikes", "jump": {35: 200.0, 39: 200.0}},
        base | {"name": "arm_hidden_half_the_swing", "hide_arm": set(swing[3:])},
        base | {"name": "two_of_four_swing_frames", "times": _times(15), "hide_arm": {23, 24}},
        base | {"name": "arm_hidden_long_in_preparation", "hide_arm": set(preparation[2:7])},
        base | {"name": "arm_reappears", "hide_arm": set(range(20, 31))},
        base | {"name": "leg_dropout_in_approach", "hide_leg": set(range(5, 15))},
        base | {"name": "second_person_in_swing", "people": {44: 2}},
        base | {"name": "standing", "motion": standing, "foot": None},
        base | {"name": "two_kicks", "motion": two_kicks, "times": _times(30, 4.2)},
    ]


def build(scenario: dict[str, Any], *, clean: bool = False) -> PoseSequence:
    """The scenario's frames; ``clean`` gives the noise-free, unhidden truth at the same times."""
    times: list[int] = scenario["times"]
    bodies: list[list[list[RawLandmark]]] = []
    frames: list[list[RawLandmark]] = []
    for i, t in enumerate(times):
        body = dict(scenario["motion"](t / 1000))
        if not clean and i in scenario.get("jump", {}):
            x, y = body["right_wrist"]
            body["right_wrist"] = (x + scenario["jump"][i], y - scenario["jump"][i])
        hidden: list[str] = []
        if not clean and i in scenario.get("hide_arm", set()):
            hidden += ["right_elbow"]
        if not clean and i in scenario.get("hide_leg", set()):
            hidden += ["right_ankle"]
        frames.append(landmarks(body, 1280, 720, hidden=hidden))
    if not clean and scenario.get("noise"):
        frames = _noisy(frames, scenario["noise"], scenario.get("seed", 0))
    for i, person in enumerate(frames):
        count = 1 if clean else scenario.get("people", {}).get(i, 1)
        bodies.append([person] * count)
    return sequence(bodies, times)


def _values(motion: ClipMotion) -> dict[Key, float]:
    return {
        (o.metric_id, o.phase_id, o.statistic): o.value
        for o in motion.observations
        if o.value is not None
    }


def _spread(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "median": None, "p95": None, "max": None}
    ordered = sorted(values)

    def at(share: float) -> float:
        position = share * (len(ordered) - 1)
        low = int(position)
        high = min(low + 1, len(ordered) - 1)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return {
        "count": len(ordered),
        "median": round(at(0.5), 3),
        "p95": round(at(0.95), 3),
        "max": round(ordered[-1], 3),
    }


def _gated(
    pose: PoseSequence, motion: ClipMotion, rules: ReliabilityRules | None
) -> tuple[ClipMotion, dict[str, int]]:
    if rules is None:
        return motion, {}
    verdicts = assess(pose, motion, rules, GUESS)
    reasons: dict[str, int] = {}
    for verdict in verdicts:
        for reason in verdict.reasons:
            reasons[reason] = reasons.get(reason, 0) + 1
    return gate(motion, verdicts), reasons


def evaluate_synthetic() -> dict[str, Any]:
    scenarios: dict[str, Any] = {}
    totals: dict[str, dict[str, Any]] = {
        name: {"kept": 0, "dropped": 0, "errors": [], "false_accept": 0, "false_reject": 0}
        for name in VARIANTS
    }
    for scenario in synthetic_scenarios():
        foot: Side | None = scenario["foot"]
        truth = _values(analyze_clip(build(scenario, clean=True), dominant_foot=foot, config=GUESS))
        pose = build(scenario)
        motion = analyze_clip(pose, dominant_foot=foot, config=GUESS)
        measured = _values(motion)
        entry: dict[str, Any] = {
            "phases_observed": [p.phase_id for p in motion.phases if p.status == "observed"]
        }
        for name, rules in VARIANTS.items():
            gated, reasons = _gated(pose, motion, rules)
            kept = _values(gated)
            errors = [abs(turn(truth[k], v)) for k, v in kept.items() if k in truth]
            total = totals[name]
            total["kept"] += len(kept)
            total["dropped"] += len(measured) - len(kept)
            total["errors"] += errors
            total["false_accept"] += sum(e > FAR for e in errors)
            total["false_reject"] += sum(
                k not in kept and k in truth and abs(turn(truth[k], v)) <= CLOSE
                for k, v in measured.items()
            )
            entry[name] = {
                "kept": len(kept),
                "dropped": len(measured) - len(kept),
                "error_degrees": _spread(errors),
                "reasons": reasons,
            }
        scenarios[scenario["name"]] = entry
    summary = {
        name: {
            "kept": t["kept"],
            "dropped": t["dropped"],
            "dropped_share": round(t["dropped"] / max(1, t["kept"] + t["dropped"]), 4),
            "error_degrees": _spread(t["errors"]),
            f"kept_but_off_by_more_than_{FAR:.0f}": t["false_accept"],
            f"dropped_though_within_{CLOSE:.0f}": t["false_reject"],
        }
        for name, t in totals.items()
    }
    return {"summary": summary, "scenarios": scenarios}


def _pose(path: Path) -> PoseSequence:
    data = json.loads(path.read_bytes())
    if "clips" in data:
        return PoseMotionResult.model_validate(data).clips[0].pose
    return PoseSequence.model_validate(data)


def evaluate_saved(sets: dict[str, Path]) -> dict[str, Any]:
    """Disagreement between pipelines (same model) and between models (same pipeline)."""
    poses: dict[tuple[str, str, str], PoseSequence] = {}
    for name, folder in sets.items():
        for path in sorted(folder.glob("*__*.json")):
            if path.name.endswith(".timings.json"):
                continue
            model, clip = path.stem.split("__", 1)
            poses[name, model, clip] = _pose(path)
    analyses: dict[tuple[str, str, str], ClipMotion] = {}
    for key, pose in poses.items():
        foot: Side | None = "right" if key[2].startswith("real_punt") else None
        analyses[key] = analyze_clip(pose, dominant_foot=foot, config=GUESS)
    pipelines = list(sets)
    models = sorted({model for _, model, _ in poses})
    clips = sorted({clip for _, _, clip in poses})
    comparisons: dict[str, list[tuple[tuple[str, str, str], tuple[str, str, str]]]] = {}
    for a, b in combinations(pipelines, 2):
        comparisons[f"{a}_vs_{b}"] = [
            ((a, m, c), (b, m, c))
            for m in models
            for c in clips
            if (a, m, c) in poses and (b, m, c) in poses
        ]
    if len(models) == 2:
        for name in pipelines:
            comparisons[f"{models[0]}_vs_{models[1]}_{name}"] = [
                ((name, models[0], c), (name, models[1], c))
                for c in clips
                if (name, models[0], c) in poses and (name, models[1], c) in poses
            ]
    report: dict[str, Any] = {}
    for label, pairs in comparisons.items():
        report[label] = {}
        for variant, rules in VARIANTS.items():
            differences: list[float] = []
            both = one = 0
            largest: tuple[float, str] | None = None
            for left, right in pairs:
                a = _values(_gated(poses[left], analyses[left], rules)[0])
                b = _values(_gated(poses[right], analyses[right], rules)[0])
                shared = a.keys() & b.keys()
                both += len(shared)
                one += len(a.keys() ^ b.keys())
                for key in shared:
                    difference = abs(turn(a[key], b[key]))
                    differences.append(difference)
                    name = f"{left[1]}__{left[2]}:{key[1]}/{key[0]}@{key[2]}"
                    if largest is None or difference > largest[0]:
                        largest = (difference, name)
            report[label][variant] = {
                "measured_in_both": both,
                "measured_in_one_only": one,
                "difference_degrees": _spread(differences),
                "largest": None if largest is None else largest[1],
            }
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--set", action="append", default=[], metavar="NAME=DIR")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    sets = {name: Path(folder) for name, _, folder in (s.partition("=") for s in args.set)}
    report: dict[str, Any] = {
        "rules": asdict(ReliabilityRules()),
        "synthetic": evaluate_synthetic(),
    }
    if sets:
        report["saved_poses"] = evaluate_saved(sets)
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["synthetic"]["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
