"""Why do the reliability rules keep fewer values of a 60 fps clip than of a 30 fps one, and does
another way of probing depend less on the frame rate? (Prompt 14 E, experiment only.)

    python -m tests.support.fps_eval --criteria CRITERIA.json --out REPORT.json [--set NAME=DIR ...]
        [--pair LITE.json FULL.json]

The criteria, the grids and the tuning/held-out split come from the criteria file, written before
any result; its checksum is recorded. Truth is the continuous motion measured every millisecond by
:func:`continuous_truth`, which does not use the engine. Synthetic skeletons only: nothing here is
evidence of accuracy on real football.
"""

import argparse
import hashlib
import json
import math
import sys
import time
import tracemalloc
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import cache
from itertools import combinations, product
from pathlib import Path
from statistics import median
from typing import Any

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import TRUNK_LEAN, ClipMotion, Side, median_direction
from app.modules.motion.geometry import np, pixel_points, turn
from app.modules.motion.metrics import metric_arrays, observations
from app.modules.motion.phases import (
    PhaseConfig,
    input_problem,
    kicking_side,
    kinematics,
    segment,
)
from app.modules.motion.reliability import (
    _SIGNS,
    Key,
    ReliabilityRules,
    _key,
    _measured_again,
    _nudged,
    assess,
)
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

from tests.support.pose_synthetic import (
    TORSO,
    Body,
    Point,
    kick,
    landmarks,
    sequence,
    side_view,
    smooth,
    standing,
    two_kicks,
    walking,
)
from tests.support.reliability_eval import (
    _fraction,
    _mirrored,
    _pose,
    _spread,
    _values,
    synthetic_scenarios,
)
from tests.support.reliability_eval import build as build_legacy

Motion = Callable[[float], Body]
Shifts = dict[Key, float | None]
Shifter = Callable[[PoseSequence, ClipMotion], Shifts]
# The generated clips have no contact mark, and without one the engine gives no phases.
CONFIG = PhaseConfig(guess_without_mark=True)
RULES = ReliabilityRules()
NO_PROBE = ReliabilityRules(probe_offset_torso=0.0)
SECONDS = 2.6


def kick_b(t: float) -> Body:
    """A second right-footed shot, of other proportions in time and angle than ``kick``."""
    hip_x = 180 + 260 * min(t, 0.9) + 90 * smooth(t, 0.9, 1.5)
    end = 10 * math.sin(2 * math.pi * 1.7 * 0.9)
    stride = 10 * math.sin(2 * math.pi * 1.7 * t) if t < 0.9 else end * (1 - smooth(t, 0.9, 1.0))
    thigh = stride - 25 * smooth(t, 0.9, 1.35) + 105 * smooth(t, 1.35, 1.85)
    knee = 172 - 90 * smooth(t, 0.95, 1.35) + 88 * smooth(t, 1.35, 1.68)
    return side_view(hip_x, (thigh, knee), (0.0, 174.0))


# --- truth: the continuous motion, without the engine ------------------------------------------


@dataclass(frozen=True)
class Truth:
    values: dict[Key, float]
    phases: dict[str, tuple[int, int]]
    peak_speed: float


def _bend(a: Point, b: Point, c: Point) -> float:
    ax, ay, cx, cy = a[0] - b[0], a[1] - b[1], c[0] - b[0], c[1] - b[1]
    return math.degrees(abs(math.atan2(ax * cy - ay * cx, ax * cx + ay * cy)))


def _angles(body: Body) -> dict[str, float]:
    result: dict[str, float] = {}
    for side in ("left", "right"):
        shoulder, elbow, wrist, hip, knee, ankle = (
            body[f"{side}_{joint}"]
            for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
        )
        result[f"{side}_knee_angle"] = _bend(hip, knee, ankle)
        result[f"{side}_hip_angle"] = _bend(shoulder, hip, knee)
        result[f"{side}_elbow_angle"] = _bend(shoulder, elbow, wrist)
    dx = sum(body[f"{s}_shoulder"][0] - body[f"{s}_hip"][0] for s in ("left", "right"))
    dy = sum(body[f"{s}_hip"][1] - body[f"{s}_shoulder"][1] for s in ("left", "right"))
    result[TRUNK_LEAN] = math.degrees(math.atan2(dx, dy))
    return result


@cache
def continuous_truth(motion: Motion, seconds: float, foot: Side | None) -> Truth:
    """Medians and phase boundaries by the definitions of ``kick_leg_speed`` v2, every 1 ms.
    (Prompt 14 used v1, where the swing began at the last instant within 5 degrees of the turn.)
    ``foot`` None: a motion with no kick, or two, in which no phase should be found."""
    count = round(seconds * 1000)
    bodies = [motion(t / 1000) for t in range(count + 1)]
    angles = [_angles(body) for body in bodies]
    phases: dict[str, tuple[int, int]] = {}
    peak_speed = 0.0
    if foot is not None:
        ankle, hip = f"{foot}_ankle", f"{foot}_hip"
        knee = [a[f"{foot}_knee_angle"] for a in angles]
        speed, hips = [0.0], [0.0]
        for a, b in zip(bodies[:-2], bodies[2:], strict=True):  # torso lengths a second
            dx = (b[ankle][0] - b[hip][0]) - (a[ankle][0] - a[hip][0])
            dy = (b[ankle][1] - b[hip][1]) - (a[ankle][1] - a[hip][1])
            speed.append(math.hypot(dx, dy) * 500 / TORSO)
            hips.append(abs(b[hip][0] - a[hip][0]) * 500 / TORSO)
        peak = max(range(len(speed)), key=speed.__getitem__)
        peak_speed = speed[peak]
        before = range(max(0, peak - CONFIG.backswing_window_ms), peak)
        deepest = min(knee[t] for t in before)
        top = max(t for t in before if knee[t] <= deepest + CONFIG.knee_tolerance_deg)
        turn = max(t for t in before if knee[t] <= deepest + 1e-6)
        earlier = range(max(0, top - CONFIG.preparation_window_ms), top + 1)
        straight = max(knee[t] for t in earlier)
        onset = max(t for t in earlier if knee[t] >= straight - CONFIG.knee_tolerance_deg)
        # The last run of hip movement of at least approach_ms that ends shortly before the onset.
        start = None
        first = None
        for t in range(1, onset + 1):
            if t < onset and hips[t] >= CONFIG.approach_hip_speed:
                first = t if first is None else first
                continue
            if first is not None:
                long = t - 1 - first >= CONFIG.approach_ms
                if long and onset - (t - 1) <= CONFIG.approach_gap_ms:
                    start = first
                first = None
        assert start is not None, "every kick here has a run-up"
        slow = CONFIG.settle_ratio * peak_speed
        settle = next(
            t
            for t in range(peak, len(speed))
            if all(v < slow for v in speed[t : t + CONFIG.settle_ms + 1])
        )
        phases = {
            "approach": (start, onset),
            "preparation": (onset, turn),
            "swing": (turn, peak),
            "follow_through": (peak, settle),
        }
    values: dict[Key, float] = {}
    scopes: dict[Any, tuple[int, int]] = {None: (0, count), **phases}
    for phase, (start, end) in scopes.items():
        for metric in angles[0]:
            inside = [a[metric] for a in angles[start : end + 1]]
            middle = median_direction(inside) if metric == TRUNK_LEAN else median(inside)
            if middle is not None:
                values[metric, phase, "median"] = middle
    return Truth(values, phases, peak_speed)


# --- scenarios ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Clip:
    name: str
    motion: Motion
    foot: Side | None
    fps: float
    group: str
    kicks: bool = True
    sampling: str = "constant"
    noise: str = "none"
    noise_px: float = 0.0
    event: str = "none"
    seed: int = 0
    seconds: float = SECONDS


def _scaled(motion: Motion, speed: float) -> Motion:
    return _cached_scale(motion, speed)


@cache
def _cached_scale(motion: Motion, speed: float) -> Motion:
    return lambda t: motion(t * speed)


@cache
def _left(motion: Motion) -> Motion:
    return _mirrored(motion)


def _frame_times(clip: Clip) -> tuple[list[int], list[int]]:
    """When each frame was really taken, and the PTS written for it (ms)."""
    base = [round(i * 1000 / clip.fps) for i in range(int(clip.seconds * clip.fps))]

    def draw(i: int, channel: int = 0) -> float:
        return _fraction(i + 10_000 * clip.seed, 40 + channel, 0)

    step = 1000 / clip.fps
    match clip.sampling:
        case "constant":
            pass
        case "light VFR":  # every interval up to 25% off
            base = [
                round((i + 0.25 * (draw(i) - 0.5)) * step) if i else 0 for i in range(len(base))
            ]
        case "strong VFR":  # runs at the full rate, a half and a quarter of it, by thirds of 0.4 s
            keep = [1, 2, 4]
            base = [t for i, t in enumerate(base) if i % keep[(t // 400) % 3] == 0]
        case "10% frames dropped":
            base = [t for i, t in enumerate(base) if i == 0 or draw(i) >= 0.1]
        case "PTS jitter":  # the clock errs, the frame was taken on time
            written = [
                round(t + (draw(i) - 0.5) * min(10.0, 0.6 * step)) if i else 0
                for i, t in enumerate(base)
            ]
            return base, written
        case "marked duplicate PTS":  # one in twenty repeats the time before it
            written = [base[i - 1] if i % 20 == 7 else t for i, t in enumerate(base)]
            return base, written
        case "200 ms gap":  # in the run-up
            base = [t for t in base if not 400 < t < 600]
        case other:
            raise ValueError(other)
    return base, list(base)


def _offset(clip: Clip, i: int, t: int, joint: int, axis: int) -> float:
    """Noise in pixels: white (each frame its own) or correlated (one signal of time, the same
    at every frame rate: random values every 80 ms, linear in between)."""
    seed = 10_000 * clip.seed
    if clip.noise == "white":
        return (2 * _fraction(i + seed, joint, axis) - 1) * clip.noise_px
    if clip.noise == "correlated":
        shifted = t / 80 + _fraction(seed, joint, axis + 5)
        k = math.floor(shifted)
        low, high = (2 * _fraction(k + n + seed, joint, axis) - 1 for n in (0, 1))
        return (low + (high - low) * (shifted - k)) * clip.noise_px
    return 0.0


ARM = ("right_elbow", "right_wrist")
EXPOSURE_S = 0.02


def build(clip: Clip) -> PoseSequence:
    truth = continuous_truth(clip.motion, clip.seconds, clip.foot if clip.kicks else None)
    taken, written = _frame_times(clip)
    swing = truth.phases.get("swing", (0, 0))
    preparation = truth.phases.get("preparation", (0, 0))
    middle = (swing[0] + swing[1]) // 2
    outliers = {
        "one outlier": [middle],
        "three outliers": [preparation[0] + 80, preparation[0] + 200, middle],
    }.get(clip.event, [])
    hit = {min(range(len(taken)), key=lambda i: abs(taken[i] - t)) for t in outliers}
    crowded = (
        min(range(len(taken)), key=lambda i: abs(taken[i] - middle))
        if clip.event == "second person in the swing"
        else None
    )
    bodies = []
    for i, t in enumerate(taken):
        body = dict(clip.motion(t / 1000))
        if clip.event == "motion blur":
            # The mark lies somewhere on the streak drawn in 20 ms: an error along the movement.
            later = clip.motion(t / 1000 + EXPOSURE_S / 2)
            earlier = clip.motion(t / 1000 - EXPOSURE_S / 2) if t else body
            for j, (name, (x, y)) in enumerate(body.items()):
                u = _fraction(i + 10_000 * clip.seed, j, 3) - 0.5
                body[name] = (
                    x + u * (later[name][0] - earlier[name][0]),
                    y + u * (later[name][1] - earlier[name][1]),
                )
        if i in hit:
            for name in ("right_ankle", "right_wrist"):
                body[name] = (body[name][0] + 120, body[name][1] - 120)
        body = {
            name: (x + _offset(clip, i, t, j, 0), y + _offset(clip, i, t, j, 1))
            for j, (name, (x, y)) in enumerate(body.items())
        }
        hidden: Sequence[str] = ()
        if clip.event == "arm hidden" and middle - 20 <= t <= swing[1] + 60:
            hidden = ARM
        if clip.event == "ankle lost in the approach" and 200 <= t < 500:
            hidden = ("right_ankle",)
        person = landmarks(body, 1280, 720, hidden=hidden)
        bodies.append([person] * (2 if i == crowded else 1))
    return sequence(bodies, written)


def _clip(motion: Motion, speed: float, foot: Side, fps: float, group: str, **extra: Any) -> Clip:
    moved = _scaled(motion, speed)
    if foot == "left":
        moved = _left(moved)
    name = " ".join(
        [motion.__name__, f"x{speed}", foot, f"{fps:g}fps"]
        + [str(extra[k]) for k in ("sampling", "event") if k in extra]
        + ([f"{extra['noise']} {extra['noise_px']:g}px"] if extra.get("noise_px") else [])
    )
    return Clip(name, moved, foot, fps, group, seconds=round(SECONDS / speed, 3), **extra)


def _noise(text: str) -> dict[str, Any]:
    kind, _, rest = text.partition(" ")
    return {"noise": kind, "noise_px": float(rest.removesuffix(" px") or 0)}


def tuning_clips(split: dict[str, Any]) -> list[Clip]:
    seed = split["seed"]
    clips = [
        _clip(kick, 1.0, "right", fps, "tune", seed=seed, **_noise(noise))
        for fps, noise in product(split["fps"], split["noise"])
    ]
    for fps, event in product((30, 60), split["events_at_30_and_60_fps"]):
        kind = "sampling" if "VFR" in event else "event"
        clips.append(_clip(kick, 1.0, "right", fps, "tune", seed=seed, **{kind: event}))
    return clips


def held_out_clips(split: dict[str, Any]) -> list[Clip]:
    same = split["same_motion_every_fps"]
    clips = [
        _clip(motion, speed, foot, fps, "same_motion", seed=same["seed"], **_noise(noise))
        for (motion, speed, foot), fps, noise in product(
            ((kick_b, 1.2, "right"), (kick, 1.5, "left")), same["fps"], same["noise"]
        )
    ]
    part = split["sampling_at_30_and_60_fps"]
    clips += [
        _clip(
            m, s, "right", fps, "sampling", seed=part["seed"], sampling=c, **_noise(part["noise"])
        )
        for (m, s), fps, c in product(((kick, 0.85), (kick_b, 1.2)), (30, 60), part["conditions"])
    ]
    part = split["events_at_30_and_60_fps"]
    others: dict[str, tuple[Motion, Side | None, float]] = {
        "standing": (standing, None, SECONDS),
        "walking": (walking, None, SECONDS),
        "two kicks": (two_kicks, "right", 4.2),
    }
    for fps, event in product((30, 60), part["conditions"]):
        if event in others:
            motion, foot, seconds = others[event]
            clips.append(
                Clip(f"{event} {fps}fps", motion, foot, fps, "events", kicks=False, seconds=seconds)
            )
        elif event.startswith("white"):
            clips.append(
                _clip(kick_b, 1.2, "right", fps, "events", seed=part["seed"], **_noise(event))
            )
        else:
            clips.append(_clip(kick_b, 1.2, "right", fps, "events", seed=part["seed"], event=event))
    return clips


# --- the methods --------------------------------------------------------------------------------


def _prepared(pose: PoseSequence) -> tuple[Any, float | None]:
    points = pixel_points(pose)
    return points, kinematics(pose, points, CONFIG).torso


def _worst(motion: ClipMotion, measured: list[dict[Key, float | None]], quantile: float) -> Shifts:
    """Per value, that quantile of its changes; None when it is a lost value."""
    shifts: Shifts = {}
    for key, value in _values(motion).items():
        found = [m.get(key) for m in measured]
        changes = sorted(math.inf if v is None else abs(turn(value, v)) for v in found)
        change = changes[max(0, math.ceil(quantile * len(changes)) - 1)]
        shifts[key] = None if math.isinf(change) else change
    return shifts


def correlated(points: Any, times: list[int | None], shift: float, pattern: int, knot: int) -> Any:
    """Every landmark moved by a signal of time of at most ``shift`` in x and in y: signs of the
    fixed table every ``knot`` ms, linear in between, each joint and axis with its own start."""
    signs = [1.0 if bit == "1" else -1.0 for bit in _SIGNS]
    moved = points.copy()
    last = 0
    for frame, pts in enumerate(times):
        last = last if pts is None else pts
        for joint in range(points.shape[1]):
            for axis in (0, 1):
                k, rest = divmod(last + (37 * joint + 53 * axis + 29 * pattern) % knot, knot)
                at = k + 31 * joint + 61 * pattern + 11 * axis
                low, high = signs[at % len(signs)], signs[(at + 1) % len(signs)]
                moved[frame, joint, axis] += shift * (low + (high - low) * (rest / knot))
    return moved


def method_a(knot_ms: int, offset_torso: float, patterns: Sequence[int] = range(4)) -> Shifter:
    def shifts(pose: PoseSequence, motion: ClipMotion) -> Shifts:
        points, torso = _prepared(pose)
        times = [f.pts_ms for f in pose.frames]
        again = [
            _measured_again(
                pose, motion, correlated(points, times, offset_torso * torso, p, knot_ms), CONFIG
            )
            for p in patterns
            if torso is not None
        ]
        return _worst(motion, again, 1.0) if again else dict.fromkeys(_values(motion), 0.0)

    return shifts


def independent(
    offset_torso: float = 0.02, patterns: Sequence[int] = range(4), quantile: float = 1.0
) -> Shifter:
    """v0's nudges; with other patterns or a quantile."""

    def shifts(pose: PoseSequence, motion: ClipMotion) -> Shifts:
        points, torso = _prepared(pose)
        again = [
            _measured_again(pose, motion, _nudged(points, offset_torso * torso, p), CONFIG)
            for p in patterns
            if torso is not None
        ]
        return _worst(motion, again, quantile) if again else dict.fromkeys(_values(motion), 0.0)

    return shifts


def method_b(shift_ms: int, offset_torso: float = 0.02) -> Shifter:
    def shifts(pose: PoseSequence, motion: ClipMotion) -> Shifts:
        points, torso = _prepared(pose)
        if torso is None:
            return dict.fromkeys(_values(motion), 0.0)
        refused = input_problem(pose, CONFIG)
        again = []
        for p, (start, end) in enumerate(product((-shift_ms, shift_ms), repeat=2)):
            phases = [
                phase.model_copy(
                    update={
                        "start_pts_ms": max(0, phase.start_pts_ms + start),
                        "end_pts_ms": min(pose.duration_ms, phase.end_pts_ms + end),
                    }
                )
                for phase in motion.phases
                if phase.start_pts_ms is not None and phase.end_pts_ms is not None
            ]
            arrays = metric_arrays(_nudged(points, offset_torso * torso, p))
            found = observations(pose, arrays, phases, motion.contact.pts_ms, refused)
            again.append({_key(o): o.value for o in found})
        return _worst(motion, again, 1.0)

    return shifts


def grid(criteria: dict[str, Any]) -> dict[str, dict[str, Shifter]]:
    g = criteria["grid"]
    a, b, c = g["A_correlated"], g["B_time_window"], g["C_robust"]
    return {
        "A_correlated": {
            f"A knot {k} ms, {o} torso": method_a(k, o)
            for k, o in product(a["knot_ms"], a["offset_torso"])
        },
        "B_time_window": {f"B +-{d} ms": method_b(d) for d in b["shift_ms"]},
        "C_robust": {
            f"C quantile {q} of 8": independent(patterns=range(8), quantile=q)
            for q in c["quantile"]
        },
    }


def kept_keys(pose: PoseSequence, motion: ClipMotion, shifter: Shifter | None) -> set[Key]:
    """The values the rules keep: v0 for None, else v0's other rules with this probe."""
    if shifter is None:
        return {
            (v.metric_id, v.phase_id, v.statistic)
            for v in assess(pose, motion, config=CONFIG)
            if v.reliable
        }
    verdicts = assess(pose, motion, NO_PROBE, CONFIG)
    shifts = shifter(pose, motion)
    kept: set[Key] = set()
    for v in verdicts:
        key: Key = (v.metric_id, v.phase_id, v.statistic)
        shift = shifts[key]
        if v.reliable and shift is not None and shift <= RULES.max_probe_shift_degrees:
            kept.add(key)
    return kept


# --- scoring ------------------------------------------------------------------------------------


@dataclass
class Tally:
    observations: int = 0
    measured: int = 0
    kept: int = 0
    right: int = 0
    right_kept: int = 0
    wrong: int = 0
    wrong_kept: int = 0
    without_truth_kept: int = 0
    phases_true: int = 0
    phases_kept: int = 0
    errors: list[float] = field(default_factory=list)
    boundary_ms: list[float] = field(default_factory=list)
    ms: float = 0.0

    def summary(self) -> dict[str, Any]:
        def share(part: int, whole: int) -> float | None:
            return round(100 * part / whole, 2) if whole else None

        spread = _spread(self.errors)
        mean = round(sum(self.errors) / len(self.errors), 3) if self.errors else None
        return {
            "observations": self.observations,
            "engine_measured": self.measured,
            "kept": self.kept,
            "rejected": self.measured - self.kept,
            "measured_rate_percent": share(self.kept, self.observations),
            "unknown_rate_percent": share(self.observations - self.kept, self.observations),
            "error_degrees": {"mean": mean, **spread},
            "right_measured": self.right,
            "right_rejected": self.right - self.right_kept,
            "right_rejected_percent": share(self.right - self.right_kept, self.right),
            "wrong_measured": self.wrong,
            "wrong_accepted": self.wrong_kept,
            "wrong_accepted_percent_of_kept": share(self.wrong_kept, self.kept),
            "accepted_without_truth": self.without_truth_kept,
            "phase_boundary_error_ms": _spread(self.boundary_ms),
            "true_phases": self.phases_true,
            "true_phases_with_a_kept_value_percent": share(self.phases_kept, self.phases_true),
            "assess_ms": round(self.ms, 1),
        }


def score(clip: Clip, shifters: dict[str, Shifter | None]) -> dict[str, dict[str, Any]]:
    """Per method, what it keeps of one clip, against the continuous truth."""
    truth = continuous_truth(clip.motion, clip.seconds, clip.foot if clip.kicks else None)
    pose = build(clip)
    motion = analyze_clip(pose, dominant_foot=clip.foot, config=CONFIG)
    values = _values(motion)
    errors = {k: abs(turn(truth.values[k], v)) for k, v in values.items() if k in truth.values}
    result: dict[str, dict[str, Any]] = {}
    for name, shifter in shifters.items():
        started = time.perf_counter()
        kept = set(values) if name == "engine" else kept_keys(pose, motion, shifter)
        elapsed = (time.perf_counter() - started) * 1000
        result[name] = {
            "kept": kept,
            "errors": errors,
            "values": values,
            "observations": len(motion.observations),
            "phases": {
                p.phase_id: (p.start_pts_ms, p.end_pts_ms)
                for p in motion.phases
                if p.status == "observed"
            },
            "truth": truth,
            "ms": elapsed,
        }
    return result


def tally(records: Sequence[dict[str, Any]], phase: str | None = None) -> Tally:
    total = Tally()
    for r in records:
        inside = {k for k in r["values"] if phase is None or k[1] == phase}
        kept, errors = r["kept"] & inside, r["errors"]
        right = {k for k in inside if errors.get(k, math.inf) <= 5}
        wrong = {k for k in inside if errors.get(k, math.inf) > 10}
        total.observations += r["observations"] if phase is None else len(inside)
        total.measured += len(inside)
        total.kept += len(kept)
        total.right += len(right)
        total.right_kept += len(right & kept)
        total.wrong += len(wrong)
        total.wrong_kept += len(wrong & kept)
        total.without_truth_kept += sum(k not in errors for k in kept)
        total.errors += [errors[k] for k in kept if k in errors]
        phases = r["truth"].phases
        shown = {k[1] for k in kept if k[1] is not None}
        total.phases_true += len(phases)
        total.phases_kept += len(shown & phases.keys())
        for name in shown & phases.keys():
            total.boundary_ms += [
                float(abs(a - b)) for a, b in zip(r["phases"][name], phases[name], strict=True)
            ]
        total.ms += r["ms"]
    return total


def tune(criteria: dict[str, Any]) -> tuple[dict[str, tuple[str, Shifter]], dict[str, Any]]:
    methods = grid(criteria)
    shifters: dict[str, Shifter | None] = {"engine": None, "v0": None}
    for entries in methods.values():
        shifters |= entries
    scored = [score(clip, shifters) for clip in tuning_clips(criteria["tuning"])]
    table = {name: tally([s[name] for s in scored]).summary() for name in shifters}
    limits, base = criteria["limits"], table["v0"]
    chosen: dict[str, tuple[str, Shifter]] = {}
    for method, entries in methods.items():

        def order(name: str) -> tuple[Any, ...]:
            row = table[name]
            safe = (
                row["wrong_accepted_percent_of_kept"]
                <= base["wrong_accepted_percent_of_kept"]
                + limits["wrong_accepted_rate_increase_points"]
                and row["wrong_accepted"]
                <= limits["wrong_accepted_count_ratio"] * base["wrong_accepted"]
            )
            p95 = row["error_degrees"]["p95"]
            if safe:
                return 0, row["right_rejected_percent"], p95
            return 1, row["wrong_accepted"], p95

        best = min(entries, key=order)
        chosen[method] = (best, entries[best])
    return chosen, table


def by_fps(
    clips: list[Clip], scored: list[dict[str, dict[str, Any]]], name: str
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for fps in sorted({c.fps for c in clips if c.group == "same_motion"}):
        rows = [
            s[name]
            for c, s in zip(clips, scored, strict=True)
            if c.group == "same_motion" and c.fps == fps
        ]
        row = tally(rows)
        full = row.summary()
        # Of the values a perfect method could show (truth: 35 a clip), the share kept and right.
        possible = sum(len(r["truth"].values) for r in rows)
        result[f"{fps:g}"] = {
            "possible": possible,
            "right_kept": row.right_kept,
            "right_kept_percent_of_possible": round(100 * row.right_kept / possible, 2),
            "right_kept_percent_of_right": round(100 * row.right_kept / max(1, row.right), 2),
            "kept": row.kept,
            "wrong_accepted": row.wrong_kept,
            "error_p95": full["error_degrees"]["p95"],
        }
    return result


def judge(
    held: dict[str, dict[str, Any]], legacy: dict[str, Any], limits: dict[str, Any], name: str
) -> dict[str, bool]:
    """Every limit of the criteria file, for one method against v0."""
    new, old = held[name], held["v0"]
    a, b = new["all"], old["all"]
    names = [f"{fps}" for fps in limits["fps_spread_over"]]
    shares = "right_kept_percent_of_right"
    losses = [old["by_fps"][f][shares] - new["by_fps"][f][shares] for f in new["by_fps"]]
    spread_new, spread_old = (
        max(x["by_fps"][f][shares] for f in names) - min(x["by_fps"][f][shares] for f in names)
        for x in (new, old)
    )
    return {
        "wrong_accepted_rate": a["wrong_accepted_percent_of_kept"]
        <= b["wrong_accepted_percent_of_kept"] + limits["wrong_accepted_rate_increase_points"],
        "wrong_accepted_count": a["wrong_accepted"]
        <= limits["wrong_accepted_count_ratio"] * b["wrong_accepted"],
        "p95_error": a["error_degrees"]["p95"]
        <= b["error_degrees"]["p95"] + limits["p95_error_increase_degrees"],
        "right_rejected": a["right_rejected_percent"]
        <= b["right_rejected_percent"] - limits["right_rejected_rate_decrease_points"],
        "fps_spread": spread_new <= limits["fps_spread_ratio"] * spread_old
        and spread_new <= limits["fps_spread_points"],
        "no_fps_loses": max(losses) <= limits["no_fps_loses_right_values_points"],
        "phase_boundary": a["phase_boundary_error_ms"]["p95"]
        <= b["phase_boundary_error_ms"]["p95"] + limits["phase_boundary_p95_increase_ms"],
        "fast_swing": new["fast_swing_right_kept"] >= old["fast_swing_right_kept"],
        "runtime": a["assess_ms"] <= limits["runtime_ratio"] * b["assess_ms"],
        "memory": new["peak_kib"] <= limits["memory_ratio"] * old["peak_kib"],
        "legacy_wrong_accepted": legacy[name]["wrong_accepted"]
        <= limits["legacy_22_scenarios_wrong_accepted_max"],
    }


def _peak_kib(shifter: Shifter | None) -> float:
    pose = build(_clip(kick, 1.0, "right", 60, "memory"))
    motion = analyze_clip(pose, dominant_foot="right", config=CONFIG)
    tracemalloc.start()
    kept_keys(pose, motion, shifter)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return round(peak / 1024, 1)


def evaluate_legacy(shifters: dict[str, Shifter | None]) -> dict[str, Any]:
    """Prompt 13's 22 scenarios with Prompt 13's truth (the clean clip at the same frames)."""
    rows: dict[str, Any] = {
        n: {"kept": 0, "wrong_accepted": 0, "right_rejected": 0, "errors": []} for n in shifters
    }
    kept_by_scenario: dict[str, dict[str, int]] = {n: {} for n in shifters}
    for scenario in synthetic_scenarios():
        foot: Side | None = scenario["foot"]
        truth = _values(
            analyze_clip(build_legacy(scenario, clean=True), dominant_foot=foot, config=CONFIG)
        )
        pose = build_legacy(scenario)
        motion = analyze_clip(pose, dominant_foot=foot, config=CONFIG)
        errors = {k: abs(turn(truth[k], v)) for k, v in _values(motion).items() if k in truth}
        for name, shifter in shifters.items():
            kept = set(_values(motion)) if name == "engine" else kept_keys(pose, motion, shifter)
            row = rows[name]
            row["kept"] += len(kept)
            row["errors"] += [errors[k] for k in kept if k in errors]
            row["wrong_accepted"] += sum(errors.get(k, 0) > 10 for k in kept)
            row["right_rejected"] += sum(e <= 5 and k not in kept for k, e in errors.items())
            kept_by_scenario[name][scenario["name"]] = len(kept)
    return {
        name: {**row, "errors": _spread(row["errors"]), "kept_by_scenario": kept_by_scenario[name]}
        for name, row in rows.items()
    }


def evaluate_saved(sets: dict[str, Path], shifters: dict[str, Shifter | None]) -> dict[str, Any]:
    """The three pairs of saved real poses, each on its own: disagreement only, no truth."""
    poses = {
        (name, *path.stem.split("__", 1)): _pose(path)
        for name, folder in sets.items()
        for path in sorted(folder.glob("*__*.json"))
        if not path.name.endswith(".timings.json")
    }
    clips = sorted({clip for _, _, clip in poses})
    pairs = {
        f"{a}_vs_{b}": [((a, m, c), (b, m, c)) for m in ("full", "lite") for c in clips]
        for a, b in combinations(sets, 2)
    }
    if "python" in sets:
        pairs["lite_vs_full_python"] = [
            (("python", "full", c), ("python", "lite", c)) for c in clips
        ]
    report: dict[str, Any] = {}
    shown: dict[tuple[Any, str], dict[Key, float]] = {}
    for key, pose in poses.items():
        motion = analyze_clip(
            pose, dominant_foot="right" if "punt" in str(key[2]) else None, config=CONFIG
        )
        values = _values(motion)
        for name, shifter in shifters.items():
            kept = set(values) if name == "engine" else kept_keys(pose, motion, shifter)
            shown[key, name] = {k: values[k] for k in kept}
    for label, members in pairs.items():
        report[label] = {}
        for name in shifters:
            differences = [
                abs(turn(shown[left, name][k], shown[right, name][k]))
                for left, right in members
                for k in shown[left, name].keys() & shown[right, name].keys()
            ]
            report[label][name] = {
                "kept_in_both": len(differences),
                "difference_degrees": _spread(differences),
                "more_than_10_degrees": sum(d > 10 for d in differences),
                "within_5_degrees": sum(d <= 5 for d in differences),
            }
    return report


# --- the cause: one factor at a time ------------------------------------------------------------

SETS = [range(4 * n, 4 * n + 4) for n in range(6)]
"""v0's four nudge patterns and five further sets of four, so that one lucky table decides
nothing."""


def _false_speed(pose: PoseSequence, moved: Callable[[Any, float, int], Any]) -> dict[str, float]:
    """RMS change of the raw speeds (torso lengths a second) that the nudges alone cause."""
    points, torso = _prepared(pose)
    assert torso is not None
    clean = kinematics(pose, points, CONFIG)
    ankle: list[float] = []
    hip: list[float] = []
    for pattern in range(8):
        again = kinematics(pose, moved(points, torso, pattern), CONFIG)
        for target, a, b in (
            (ankle, again.ankle_speed["right"], clean.ankle_speed["right"]),
            (hip, again.hip_speed["right"], clean.hip_speed["right"]),
        ):
            difference = a - b
            target += difference[np.isfinite(difference)].tolist()
    return {
        n: round(math.sqrt(sum(d * d for d in v) / len(v)), 3)
        for n, v in (("ankle", ankle), ("hip", hip))
    }


def _probe_row(clip: Clip, make: Callable[[Sequence[int]], Shifter]) -> dict[str, Any]:
    pose = build(clip)
    motion = analyze_clip(pose, dominant_foot=clip.foot, config=CONFIG)
    kept: list[int] = []
    lost: Counter[str] = Counter()
    moved: Counter[str] = Counter()
    for patterns in SETS:
        shifts = make(patterns)(pose, motion)
        kept.append(sum(s is not None and s <= 5 for s in shifts.values()))
        lost.update({str(k[1]) for k, s in shifts.items() if s is None})
        moved.update(str(k[1]) for k, s in shifts.items() if s is not None and s > 5)
    return {
        "frames": len(pose.frames),
        "engine_values": len(_values(motion)),
        "kept_v0_patterns": kept[0],
        "kept_mean_of_6_sets": round(sum(kept) / len(kept), 2),
        "phase_lost_in_sets_of_6": dict(lost),
        "values_moved_mean": {k: round(v / len(SETS), 2) for k, v in moved.items()},
    }


def _partly_nudged(what: str, patterns: Sequence[int], offset: float = 0.02) -> Shifter:
    """Nudge only the landmarks that find the phases, or only those that give the angles."""

    def shifts(pose: PoseSequence, motion: ClipMotion) -> Shifts:
        points, torso = _prepared(pose)
        assert torso is not None
        again = []
        for p in patterns:
            moved = _nudged(points, offset * torso, p)
            finding, measuring = (moved, points) if what == "phases" else (points, moved)
            moves = kinematics(pose, finding, CONFIG)
            side = kicking_side(moves, finding, motion.kicking_side.dominant_foot, CONFIG)
            phases = segment(pose, side, moves, None, CONFIG)
            found = observations(pose, metric_arrays(measuring), phases, None)
            again.append({_key(o): o.value for o in found})
        return _worst(motion, again, 1.0)

    return shifts


def _held(bin_ms: float, patterns: Sequence[int]) -> Shifter:
    """v0's nudges, but one nudge for all frames of ``bin_ms``: a slower clip's nudges."""

    def shifts(pose: PoseSequence, motion: ClipMotion) -> Shifts:
        points, torso = _prepared(pose)
        assert torso is not None
        bins = [int(((f.pts_ms or 0) + 1) // bin_ms) for f in pose.frames]
        again = []
        for p in patterns:
            table = _nudged(np.zeros((max(bins) + 1, *points.shape[1:])), 0.02 * torso, p)
            again.append(_measured_again(pose, motion, points + table[bins], CONFIG))
        return _worst(motion, again, 1.0)

    return shifts


def _run_up(clip: Clip) -> dict[str, Any]:
    """How often v0's nudges push the hip speed of the run-up under the limit that defines the
    approach. A nudge that flips between two frames adds or takes 2 x 0.02 torso per frame, so
    0.04 x fps torso a second: it only gets under the limit of 1 where that is within 1 of the
    true speed."""
    pose = build(clip)
    points, torso = _prepared(pose)
    motion = analyze_clip(pose, dominant_foot=clip.foot, config=CONFIG)
    assert torso is not None
    end = continuous_truth(clip.motion, clip.seconds, clip.foot).phases["approach"][1] - 250

    def speeds(at: Any) -> list[float]:
        moves = kinematics(pose, at, CONFIG)
        hip = moves.hip_speed[clip.foot or "right"]
        return [float(v) for t, v in zip(moves.times, hip, strict=True) if t and 50 < t < end]

    true = speeds(points)
    slow: list[bool] = []
    lost = 0
    for pattern in range(24):
        moved = _nudged(points, 0.02 * torso, pattern)
        slow += [v < CONFIG.approach_hip_speed for v in speeds(moved)]
        again = _measured_again(pose, motion, moved, CONFIG)
        found = {k[1] for k, v in again.items() if v is not None}
        lost += "approach" not in found and "preparation" in found
    speed = sum(true) / len(true)
    return {
        "true_hip_speed": round(speed, 2),
        "false_speed_step": round(0.04 * clip.fps, 2),
        "difference": round(abs(speed - 0.04 * clip.fps), 2),
        "frames_under_limit_percent": round(100 * sum(slow) / len(slow), 1),
        "approach_lost_in_24_patterns": lost,
    }


def cause() -> dict[str, Any]:
    def clean(fps: float, speed: float = 1.0, **extra: Any) -> Clip:
        return _clip(kick, speed, extra.pop("foot", "right"), fps, "cause", **extra)

    def v0(offset: float = 0.02) -> Callable[[Sequence[int]], Shifter]:
        return lambda patterns: independent(offset, patterns)

    def smooth_nudge(knot: int) -> Callable[[Sequence[int]], Shifter]:
        return lambda patterns: method_a(knot, 0.02, patterns)

    all_fps = (10, 15, 24, 25, 30, 50, 60, 120)
    report: dict[str, Any] = {"motion": "kick x1.0 right foot, clean, PTS rounded to 1 ms"}
    report["fps"] = {}
    for fps in all_fps:
        pose = build(clean(fps))
        speed = _false_speed(pose, lambda p, t, n: _nudged(p, 0.02 * t, n))
        moves = kinematics(pose, pixel_points(pose), CONFIG)
        report["fps"][fps] = {
            **_probe_row(clean(fps), v0()),
            "false_speed_rms": speed,
            "peak_ankle_speed_measured": round(float(np.nanmax(moves.ankle_speed["right"])), 2),
        }
    report["amplitude"] = {
        fps: {a: _probe_row(clean(fps), v0(a)) for a in (0.005, 0.01, 0.02, 0.04)}
        for fps in (30, 60, 120)
    }
    report["correlation_time_ms"] = {}
    for fps in (30, 60, 120):
        rows = {0: _probe_row(clean(fps), v0())}
        for knot in (17, 33, 50, 100, 200, 400):
            pose = build(clean(fps))
            times = [f.pts_ms for f in pose.frames]
            speed = _false_speed(
                pose, lambda p, t, n, k=knot, ts=times: correlated(p, ts, 0.02 * t, n, k)
            )
            rows[knot] = {**_probe_row(clean(fps), smooth_nudge(knot)), "false_speed_rms": speed}
        report["correlation_time_ms"][fps] = rows
    report["spacing"] = {
        fps: {
            s: _probe_row(clean(fps, sampling=s, seed=3), v0())
            for s in ("constant", "light VFR", "PTS jitter", "10% frames dropped", "strong VFR")
        }
        for fps in (30, 60)
    }
    report["what_is_nudged"] = {
        fps: {
            what: _probe_row(clean(fps), lambda patterns, w=what: _partly_nudged(w, patterns))
            for what in ("phases", "angles")
        }
        for fps in all_fps
    }
    report["motion_speed"] = {
        fps: {s: _probe_row(clean(fps, s), v0()) for s in (0.85, 1.0, 1.5)} for fps in (30, 60)
    }
    report["foot"] = {
        fps: {f: _probe_row(clean(fps, foot=f), v0()) for f in ("right", "left")}
        for fps in (30, 60)
    }
    report["landmark_noise"] = {
        fps: {
            f"{kind} {px}": _probe_row(clean(fps, noise=kind, noise_px=px, seed=3), v0())
            for kind in ("white", "correlated")
            for px in (3.0, 6.0)
        }
        for fps in (30, 60)
    }
    report["held_nudges"] = {
        f"{fps} fps, one nudge per {ms:g} ms": _probe_row(
            clean(fps), lambda patterns, m=ms: _held(m, patterns)
        )
        for fps, ms in ((60, 1000 / 30), (120, 1000 / 30), (120, 1000 / 60))
    }
    report["run_up_speed"] = {
        s: {fps: _run_up(clean(fps, s)) for fps in (24, 30, 50, 60, 90, 120, 240)}
        for s in (0.7, 0.85, 1.0, 1.2, 1.5)
    }
    report["arm_hidden"] = {
        fps: _probe_row(clean(fps, event="arm hidden"), v0()) for fps in (30, 60)
    }
    return report


# --- the Lite/Full gap in the swing of one real clip (E7) ---------------------------------------


def compare_models(
    first: PoseSequence, second: PoseSequence, foot: Side, shifters: dict[str, Shifter | None]
) -> dict[str, Any]:
    """Two models' knee of the kicking leg in the swing of the same clip. Neither is the truth."""
    metric, joints = f"{foot}_knee_angle", ("hip", "knee", "ankle")
    poses = {"first": first, "second": second}
    points = {n: pixel_points(p) for n, p in poses.items()}
    motions = {n: analyze_clip(p, dominant_foot=foot, config=CONFIG) for n, p in poses.items()}
    knees = {n: metric_arrays(points[n])[metric] for n in poses}
    moves = {n: kinematics(p, points[n], CONFIG) for n, p in poses.items()}
    times = moves["first"].times
    assert times == moves["second"].times, "both read the same frames"
    swings = {}
    for n, m in motions.items():
        phase = next(p for p in m.phases if p.phase_id == "swing")
        assert phase.start_pts_ms is not None and phase.end_pts_ms is not None
        swings[n] = (times.index(phase.start_pts_ms), times.index(phase.end_pts_ms))
    torso = moves["second"].torso
    assert torso is not None

    def number(value: float, digits: int = 2) -> float | None:
        return round(float(value), digits) if np.isfinite(value) else None

    def middle(name: str, start: int, end: int) -> dict[str, Any]:
        """The median of the usable frames; how many there are is said beside it."""
        usable = [float(v) for v in knees[name][start : end + 1] if np.isfinite(v)]
        return {
            "degrees": round(median(usable), 3) if usable else None,
            "usable_frames": len(usable),
            "frames": end - start + 1,
        }

    start, end = min(s[0] for s in swings.values()), max(s[1] for s in swings.values())
    frames = []
    for i in range(start - 3, end + 4):
        row: dict[str, Any] = {"pts_ms": times[i]}
        for n, pose in poses.items():
            why = pose.frames[i].unusable or {}
            row[n] = {
                "knee_degrees": number(knees[n][i]),
                "ankle_speed_torso_per_s": number(moves[n].ankle_speed[foot][i]),
                "unusable": sorted(
                    f"{joint}: {reason}"
                    for joint in joints
                    for reason, rows in why.items()
                    if INDEX[f"{foot}_{joint}"] in rows
                ),
            }
        row["distance_torso"] = {
            j: number(
                np.linalg.norm(
                    points["first"][i, INDEX[f"{foot}_{j}"]]
                    - points["second"][i, INDEX[f"{foot}_{j}"]]
                )
                / torso
            )
            for j in joints
        }
        frames.append(row)
    both = [
        i
        for i in range(start, end + 1)
        if np.isfinite(knees["first"][i]) and np.isfinite(knees["second"][i])
    ]
    judged: dict[str, Any] = {}
    key: Key = (metric, "swing", "median")
    for method, shifter in shifters.items():
        if method != "engine":
            judged[method] = {}
            for n, pose in poses.items():
                # With at least 3 usable frames (v0's default), and without that rule.
                shifts = (shifter or independent())(pose, motions[n])
                shift = shifts.get(key)
                judged[method][n] = {
                    "kept": key in kept_keys(pose, motions[n], shifter),
                    "probe_shift_degrees": None if shift is None else round(shift, 3),
                }
    return {
        "swing_pts_ms": {n: [times[a], times[b]] for n, (a, b) in swings.items()},
        "own_swing": {n: middle(n, *swings[n]) for n in poses},
        "same_frames": {
            f"swing of the {s}": {n: middle(n, *swings[s]) for n in poses} for s in poses
        },
        "difference_at_the_frames_both_measured": [
            {"pts_ms": times[i], "degrees": number(abs(knees["first"][i] - knees["second"][i]))}
            for i in both
        ],
        "boundary_moved_one_frame": {
            f"start {a:+d}, end {b:+d}": {
                n: middle(n, swings[n][0] + a, swings[n][1] + b) for n in poses
            }
            for a, b in ((-1, 0), (1, 0), (0, -1), (0, 1))
        },
        "frames": frames,
        "rules": judged,
    }


def evaluate(
    criteria: dict[str, Any], sets: dict[str, Path], pair: Sequence[Path] | None = None
) -> dict[str, Any]:
    chosen, tuning = tune(criteria)
    shifters: dict[str, Shifter | None] = {"engine": None, "v0": None}
    shifters |= dict(chosen.values())
    clips = held_out_clips(criteria["held_out"])
    scored = [score(clip, shifters) for clip in clips]
    held: dict[str, dict[str, Any]] = {}
    for name, shifter in shifters.items():
        rows = [s[name] for s in scored]
        fast = [r for c, r in zip(clips, rows, strict=True) if c.name.startswith("kick x1.5")]
        held[name] = {
            "all": tally(rows).summary(),
            "by_group": {
                g: tally([r for c, r in zip(clips, rows, strict=True) if c.group == g]).summary()
                for g in ("same_motion", "sampling", "events")
            },
            "by_condition": {
                w: tally(
                    [
                        r
                        for c, r in zip(clips, rows, strict=True)
                        if w in (c.sampling, c.event, c.noise) or c.name.startswith(w)
                    ]
                ).summary()
                for w in dict.fromkeys(
                    x
                    for c in clips
                    for x in (c.sampling, c.event, c.noise, " ".join(c.name.split()[:2]))
                )
            },
            "by_fps": by_fps(clips, scored, name),
            "fast_swing_right_kept": tally(fast, "swing").right_kept,
            "fast_swing_right": tally(fast, "swing").right,
            "peak_kib": 0.0 if name == "engine" else _peak_kib(shifter),
        }
    legacy = evaluate_legacy(shifters)
    return {
        "tuning": tuning,
        "chosen": {m: name for m, (name, _) in chosen.items()},
        "clips": {"tuning": len(tuning_clips(criteria["tuning"])), "held_out": len(clips)},
        "held_out": held,
        "legacy_22_scenarios": legacy,
        "meets": {
            name: judge(held, legacy, criteria["limits"], name) for name, _ in chosen.values()
        },
        "lite_full_swing": (
            compare_models(_pose(pair[0]), _pose(pair[1]), "right", shifters) if pair else "NOT RUN"
        ),
        "saved_real_pairs": evaluate_saved(sets, shifters) if sets else "NOT RUN",
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--criteria", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--set", action="append", default=[], metavar="NAME=DIR")
    parser.add_argument("--pair", type=Path, nargs=2, metavar=("LITE", "FULL"))
    parser.add_argument("--only", choices=["cause", "methods"])
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    raw = args.criteria.read_bytes()
    sets = {name: Path(folder) for name, _, folder in (s.partition("=") for s in args.set)}
    report: dict[str, Any] = {
        "schema": "arty.reliability_experiment/1",
        "criteria_sha256": hashlib.sha256(raw).hexdigest(),
        "status": "experimental, synthetic; not coach validated; the default is unchanged",
    }
    if args.only != "methods":
        report["cause"] = cause()
    if args.only != "cause":
        report["methods"] = evaluate(json.loads(raw), sets, args.pair)
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
