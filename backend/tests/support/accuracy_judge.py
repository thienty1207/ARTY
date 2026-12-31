"""ARTY's angles against joint centres measured with markers (COMFI, Zenodo 18163808, CC BY 4.0).

    uv run --offline --with "numpy==2.5.5" python -m tests.support.accuracy_judge
        --data DATA --work WORK --out FILE.json [--rows FILE.json] [--partial] [--workers N]

The rules are ``tests/evidence/SPEC-003/accuracy/prompt17-accuracy-criteria.json``, written before
any result. COMFI is excluded since 31/12/2026 (sources.json), so this does not run any more, and
its verdicts and ``published`` are not to be reused: what an independent check found wrong in them
is in tests/evidence/SPEC-003/prompt18-report.md. ``DATA`` is the dataset as unpacked, ``WORK/pose``
what ``accuracy_run`` wrote. Only numbers are read. ``--out`` says nothing about one person
(:func:`published`) and may go into Git. ``--rows`` holds sums and counts for each participant,
movement, camera and model (``cells``, ``moments``, ``walking``, ``windows``), from which
:func:`levels` works. It is data about a person (docs/agents/data-privacy.md) and stays on this
computer.

Definitions, all in degrees unless said otherwise:

- Truth: joint centres in the raw picture (extrinsics, intrinsics, lens distortion), where the joint
  is in front of the camera and inside the picture. Its angles are ``metrics.metric_arrays`` on
  those points. ARTY's values are the series of ``analyze_clip``: none where the engine gives none.
- Error: ARTY - truth, the short way round, by picture index and without a shift in time.
- Body angle: the same three centres in space; for the trunk its angle from the vertical (0 to
  180), which is compared with the size of the lean in the picture.
- A participant's value is over his pictures in one movement (left and right are both pictures of a
  knee or a hip); a result is the mean of the participants, with an interval from drawing them anew.
- Size: the torso (median length in space) as it would look parallel to the picture at the depth of
  the hips, in pixels. Distances are divided by it.
- Tilt: angle between a limb and the picture plane, the larger one of the two limbs of an angle.
"""

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import TRUNK_LEAN, median_direction
from app.modules.motion.geometry import angle_at, midpoint, pixel_points
from app.modules.motion.metrics import METHOD_VERSIONS, metric_arrays
from app.modules.motion.phases import PhaseConfig, kinematics
from app.modules.motion.reliability import RULES_VERSION, assess
from app.modules.pose.domain import PoseFrame, PoseSequence, frame_coverage
from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT
from app.tools.private_data import refuse_agent

from tests.support import research_data
from tests.support.accuracy_run import KINDS, MOVEMENTS
from tests.support.subject_clips import EVIDENCE

SCHEMA = "arty.accuracy/1"
CRITERIA = "accuracy/prompt17-accuracy-criteria.json"
CAMERAS = (0, 2, 4, 6)
WIDTH, HEIGHT = 1280, 720
STEP_MS = 25
SEED, DRAWS = 20261230, 10_000

MAX_ERROR = 10.0
MIN_COVERAGE = 0.8
MAX_LATE_MS, MIN_ON_TIME = 100, 0.9
MIN_SLOW_WALKS = 0.95
WINDOW_MS, MAX_FAR = 1500, 0.05
BEND_DOWN, BEND_BACK = 40.0, 20.0
SEARCH_MS = 500
FLIGHT_MM = 30.0
"""Both big toes this far above where they stand: in the air. Not in the criteria."""
EXCHANGE_DEGREES = 10.0
MAX_SHIFT = 20

SIDES = ("left", "right")
JOINTS = ("shoulder", "hip", "knee", "ankle")
ANGLES = {
    "left_knee_angle": "knee",
    "right_knee_angle": "knee",
    "left_hip_angle": "hip",
    "right_hip_angle": "hip",
    TRUNK_LEAN: "trunk",
}
LIMBS = {
    "knee": (("hip", "knee"), ("knee", "ankle")),
    "hip": (("shoulder", "hip"), ("hip", "knee")),
}
SIZE_EDGES = (0, 75, 100, 150, 200, 300, math.inf)
TILT_EDGES = (0, 15, 30, 45, 60, 90)

READINGS = (
    "Left and right are both pictures of a knee or a hip; one participant's value is over all.",
    "Coverage (A3) is the mean of the participants, like every result; that of all pictures "
    "together stands beside it.",
    "Median and 95th percentile are each participant's, then their mean.",
    "A4 counts moments of squats and of jumps together, once for each camera that shows the knee. "
    "In Jumping a bend is before a jump when both big toes rise 30 mm above their median height "
    "after it and before the next bend; the others (landings) are counted apart.",
    "A6 compares windows on which the truth is there on every picture; those with truth on half "
    "of them or more are counted apart (part_). Its share is over all values together.",
    "Exchange is judged where both legs are seen; it needs both conditions of the criteria.",
)
"""How the criteria were read where they leave a choice."""

Key = tuple[Any, ...]
Table = dict[str, Any]


class Incomplete(Exception):
    """Results of ``accuracy_run`` are missing."""


# ---- the dataset ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Camera:
    fx: float
    fy: float
    cx: float
    cy: float
    lens: tuple[float, ...]
    """k1 k2 p1 p2 k3, as OpenCV orders them."""
    rotation: Any
    translation: Any
    """world = rotation * camera + translation, in metres."""

    def space(self, world: Any) -> Any:
        """World -> camera: x to the right, y down, z away from the camera."""
        return (world - self.translation) @ self.rotation

    def see(self, world: Any) -> tuple[Any, Any]:
        """Pixels (NaN where the picture does not show the point) and the points in camera axes."""
        space = self.space(world)
        k1, k2, p1, p2, k3 = self.lens
        with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
            x, y = space[:, 0] / space[:, 2], space[:, 1] / space[:, 2]
            r2 = x * x + y * y
            radial = 1 + r2 * (k1 + r2 * (k2 + r2 * k3))
            u = self.fx * (x * radial + 2 * p1 * x * y + p2 * (r2 + 2 * x * x)) + self.cx
            v = self.fy * (y * radial + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y) + self.cy
            seen = (space[:, 2] > 0) & (r2 < self._fold())
            seen &= (u >= 0) & (u < WIDTH) & (v >= 0) & (v < HEIGHT)
        return np.where(seen[:, None], np.stack([u, v], axis=1), np.nan), space

    def _fold(self) -> float:
        """r^2 from which the lens formula runs backwards and would show far points inside."""
        k1, k2, _, _, k3 = self.lens
        roots = np.roots([7 * k3, 5 * k2, 3 * k1, 1.0])
        turns = [root.real for root in roots if abs(root.imag) < 1e-9 and root.real > 0]
        return min(turns, default=math.inf)


def _numbers(text: str) -> list[float]:
    return [float(n) for n in re.findall(r"[-+]?\d+\.?\d*(?:[eE][-+]?\d+)?", text)]


def _block(text: str, pattern: str, count: int, path: Path) -> list[float]:
    found = re.search(pattern, text, re.DOTALL)
    values = _numbers(found.group(1)) if found else []
    if len(values) != count:
        raise ValueError(f"{path.name}: expected {count} numbers for {pattern!r}")
    return values


def read_camera(data: Path, person: str, number: int) -> Camera | None:
    folder = data / "cam_params" / person
    inner = folder / f"intrinsics/camera_{number}_intrinsics.yaml"
    outer = folder / f"extrinsics/cam_to_world/camera_{number}/camera_{number}_extrinsics.yaml"
    if not (inner.is_file() and outer.is_file()):
        return None
    text = inner.read_text(encoding="utf-8")
    k = _block(text, r"\bK:.*?data:\s*\[(.*?)\]", 9, inner)
    lens = _block(text, r"\bD:.*?data:\s*\[(.*?)\]", 5, inner)
    text = outer.read_text(encoding="utf-8")
    rotation = _block(text, r"rotation_matrix:(.*?)translation_vector", 9, outer)
    translation = _block(text, r"translation_vector:\s*\[(.*?)\]", 3, outer)
    return Camera(
        k[0], k[4], k[2], k[5], tuple(lens), np.array(rotation).reshape(3, 3), np.array(translation)
    )


def read_joints(path: Path) -> dict[str, Any]:
    """``left_hip`` and so on -> (pictures, 3) metres, z up; NaN where a value is missing."""
    with path.open(encoding="utf-8", newline="") as file:
        header, *lines = csv.reader(file)
    table = np.array([[float(c) if c.strip() else np.nan for c in line] for line in lines])
    column = {name: i for i, name in enumerate(header)}
    names = [f"{side}_{joint}" for side in SIDES for joint in (*JOINTS, "big_toe")]
    joints = {}
    for name in names:
        title = "_".join(word.capitalize() for word in name.split("_"))
        joints[name] = table[:, [column[f"{title}_{axis}[mm]"] for axis in "XYZ"]] / 1000
    return joints


# ---- one clip: the truth -------------------------------------------------------------------------


def _difference(a: Any, b: Any) -> Any:
    """a - b the short way round (``geometry.turn`` for arrays)."""
    return (a - b + 180) % 360 - 180


def body_angles(joints: dict[str, Any]) -> dict[str, Any]:
    angles = {}
    for side in SIDES:
        shoulder, hip, knee, ankle = (joints[f"{side}_{joint}"] for joint in JOINTS)
        angles[f"{side}_knee_angle"] = angle_at(hip, knee, ankle)
        angles[f"{side}_hip_angle"] = angle_at(shoulder, hip, knee)
    hips = midpoint(joints["left_hip"], joints["right_hip"])
    shoulders = midpoint(joints["left_shoulder"], joints["right_shoulder"])
    angles[TRUNK_LEAN] = angle_at(hips + np.array([0.0, 0.0, 1.0]), hips, shoulders)
    return angles


@dataclass(slots=True)
class Truth:
    points: Any
    """(pictures, 33, 2) pixels at the engine's landmarks, NaN where not seen."""
    angles: dict[str, Any]
    size: Any
    tilt: dict[str, Any]


def truth_in_picture(joints: dict[str, Any], camera: Camera) -> Truth:
    count = len(joints["left_hip"])
    points = np.full((count, LANDMARK_COUNT, 2), np.nan)
    space = {}
    for side in SIDES:
        for joint in JOINTS:
            name = f"{side}_{joint}"
            points[:, INDEX[name]], space[name] = camera.see(joints[name])
    for joint in JOINTS:
        space[f"middle_{joint}"] = midpoint(space[f"left_{joint}"], space[f"right_{joint}"])
    torso = np.linalg.norm(space["middle_shoulder"] - space["middle_hip"], axis=1)
    depth = space["middle_hip"][:, 2]
    with np.errstate(invalid="ignore", divide="ignore"):
        focal = math.sqrt(camera.fx * camera.fy)
        size = np.where(depth > 0, focal * np.nanmedian(torso) / depth, np.nan)

    def tilt(side: str, a: str, b: str) -> Any:
        limb = space[f"{side}_{b}"] - space[f"{side}_{a}"]
        return np.degrees(np.arcsin(np.abs(limb[:, 2]) / np.linalg.norm(limb, axis=1)))

    tilts = {
        f"{side}_{angle}_angle": np.maximum(*(tilt(side, a, b) for a, b in limbs))
        for side in SIDES
        for angle, limbs in LIMBS.items()
    }
    tilts[TRUNK_LEAN] = tilt("middle", "hip", "shoulder")
    angles = metric_arrays(points)
    return Truth(points, {metric: angles[metric] for metric in ANGLES}, size, tilts)


def bends(angle: Any) -> list[int]:
    """The deepest picture of each bend: at least 40 degrees below the median of the straightest
    tenth, and back by at least 20. After a bend the knee must go down by 20 again for the next."""
    known = np.flatnonzero(np.isfinite(angle))
    if not known.size:
        return []
    straight = np.sort(angle[known])[-max(1, len(known) // 10) :]
    limit = float(np.median(straight)) - BEND_DOWN
    found: list[int] = []
    highest, lowest = float(angle[known[0]]), None
    for i in known.tolist():
        value = float(angle[i])
        if lowest is None:
            highest = max(highest, value)
            if value <= limit and value <= highest - BEND_BACK:
                lowest = i
        elif value < angle[lowest]:
            lowest = i
        elif value >= angle[lowest] + BEND_BACK:
            found.append(lowest)
            highest, lowest = value, None
    return found


@dataclass(frozen=True, slots=True)
class Moment:
    index: int
    metric: str
    """The knee that bends more."""
    kind: str


def moments(joints: dict[str, Any], body: dict[str, Any], movement: str) -> list[Moment]:
    """The deepest knee bend of each squat and before each jump, from the angle of the body."""
    if movement not in ("Jumping", "Squatting"):
        return []
    knees = np.stack([body[f"{side}_knee_angle"] for side in SIDES])
    found = bends(np.min(knees, axis=0))
    toes = np.minimum(*(joints[f"{side}_big_toe"][:, 2] for side in SIDES))
    with np.errstate(invalid="ignore"):
        flying = (toes - np.nanmedian(toes)) * 1000 > FLIGHT_MM
    result = []
    for i, end in zip(found, [*found, len(toes)][1:], strict=True):
        kind = "squat"
        if movement == "Jumping":
            jumps = not flying[i] and flying[i:end].any()
            kind = "before_a_jump" if jumps else "not_before_a_jump"
        result.append(Moment(i, f"{SIDES[int(np.argmin(knees[:, i]))]}_knee_angle", kind))
    return result


def largest_ankle_speed(points: Any) -> float | None:
    """As ``phases.py`` measures it, at 40 pictures a second; None without a torso or a speed."""
    timed: Any = SimpleNamespace(
        frames=[SimpleNamespace(pts_ms=STEP_MS * i) for i in range(len(points))]
    )
    moves = kinematics(timed, points, PhaseConfig())
    speeds = np.concatenate(list(moves.ankle_speed.values()))
    speeds = speeds[np.isfinite(speeds)]
    return float(speeds.max()) if moves.torso is not None and speeds.size else None


# ---- one clip: ARTY ------------------------------------------------------------------------------


@dataclass(slots=True)
class Seen:
    """What ARTY says about one clip, on every picture."""

    values: dict[str, Any]
    points: Any
    times: Any
    sequence: PoseSequence | None


def _times(sequence: PoseSequence | None, count: int) -> Any:
    if sequence is None:
        return np.arange(count) * float(STEP_MS)
    timed = [(i, f.pts_ms) for i, f in enumerate(sequence.frames) if f.pts_ms is not None]
    if not timed:
        return np.arange(count) * float(STEP_MS)
    at, times = zip(*timed, strict=True)
    return np.interp(np.arange(count), at, times)


def look(sequence: PoseSequence | None, count: int) -> Seen:
    if sequence is None:
        nothing = {metric: np.full(count, np.nan) for metric in ANGLES}
        points = np.full((count, LANDMARK_COUNT, 2), np.nan)
        return Seen(nothing, points, _times(None, count), None)
    motion = analyze_clip(sequence, dominant_foot=None)
    series = {s.metric_id: s.values for s in motion.series}
    values = {metric: np.array(series[metric], dtype=float) for metric in ANGLES}
    return Seen(values, pixel_points(sequence), _times(sequence, count), sequence)


def exchanged(truth: Truth, seen: Seen, metric: str) -> tuple[Any, Any]:
    """Pictures on which this can be told, and on which ARTY's leg is the other one: its angle fits
    the other leg better by more than 10 degrees and its points lie nearer to the other leg."""
    count = len(truth.points)
    if metric == TRUNK_LEAN:
        return np.zeros(count, dtype=bool), np.zeros(count, dtype=bool)
    side, angle = metric.split("_")[:2]
    other = "right" if side == "left" else "left"
    legs = JOINTS[1:] if angle == "knee" else JOINTS[1:3]

    def distance(to: str) -> Any:
        ours = seen.points[:, [INDEX[f"{side}_{joint}"] for joint in legs]]
        true = truth.points[:, [INDEX[f"{to}_{joint}"] for joint in legs]]
        return np.linalg.norm(ours - true, axis=-1).mean(axis=1)

    value = seen.values[metric]
    own = np.abs(value - truth.angles[metric])
    across = np.abs(value - truth.angles[f"{other}_{angle}_angle"])
    near, far = distance(side), distance(other)
    judged = np.isfinite(own + across + near + far)
    with np.errstate(invalid="ignore"):
        return judged, judged & (own - across > EXCHANGE_DEGREES) & (far < near)


def best_shift(truth: Truth, seen: Seen) -> tuple[float | None, int | None, float | None]:
    """Mean error of all angles without a shift; the shift (ms, + = ARTY is late) that fits best
    within half a second, and its error. A shift must keep half of the pairs."""
    true = np.stack([truth.angles[metric] for metric in ANGLES])
    ours = np.stack([seen.values[metric] for metric in ANGLES])
    count = true.shape[1]
    tried: dict[int, tuple[float, int]] = {}
    for shift in range(-min(MAX_SHIFT, count - 1), min(MAX_SHIFT, count - 1) + 1):
        a = ours[:, max(shift, 0) : count + min(shift, 0)]
        b = true[:, max(-shift, 0) : count - max(shift, 0)]
        error = np.abs(_difference(a, b))
        error = error[np.isfinite(error)]
        if error.size:
            tried[shift] = float(error.mean()), error.size
    if 0 not in tried:
        return None, None, None
    enough = {s: e for s, (e, n) in tried.items() if 2 * n >= tried[0][1]}
    best = min(enough, key=lambda s: (round(enough[s], 9), abs(s)))
    step = float(np.median(np.diff(seen.times))) if count > 1 else STEP_MS
    return tried[0][0], round(best * step), enough[best]


def windows(sequence: PoseSequence) -> list[tuple[range, PoseSequence]]:
    """Whole windows of 1.5 s. A picture without a time belongs with the one before it."""
    parts: dict[int, list[int]] = defaultdict(list)
    current: int | None = None
    timed = [f.pts_ms for f in sequence.frames if f.pts_ms is not None]
    for i, frame in enumerate(sequence.frames):
        if frame.pts_ms is not None:
            current = frame.pts_ms // WINDOW_MS
        if current is not None:
            parts[current].append(i)
    step = float(np.median(np.diff(timed))) if len(timed) > 1 else 0.0
    result = []
    for number, inside in parts.items():
        if (number + 1) * WINDOW_MS > sequence.duration_ms + step:
            continue  # the clip ends before this window does
        start, start_source = (
            sequence.frames[inside[0]].pts_ms or 0,
            sequence.frames[inside[0]].source_pts_ms,
        )
        frames = [
            PoseFrame(
                index=at,
                source_pts_ms=frame.source_pts_ms,
                pts_ms=None if frame.pts_ms is None else frame.pts_ms - start,
                status=frame.status,
                poses_detected=frame.poses_detected,
                landmarks=frame.landmarks,
                unusable=frame.unusable,
            )
            for at, frame in enumerate(sequence.frames[i] for i in inside)
        ]
        changes = {
            "frames": frames,
            "coverage": frame_coverage(frames),
            "start_source_pts_ms": start_source,
            "duration_ms": max(f.pts_ms for f in frames if f.pts_ms is not None),
        }
        fields = {name: getattr(sequence, name) for name in PoseSequence.model_fields}
        result.append((range(inside[0], inside[-1] + 1), PoseSequence(**(fields | changes))))
    return result


def _middle(metric: str, values: Any) -> float | None:
    known = values[np.isfinite(values)]
    if not known.size:
        return None
    return median_direction(known.tolist()) if metric == TRUNK_LEAN else float(np.median(known))


WINDOW_COUNTS = (
    "kept", "kept_far", "withheld", "withheld_close", "no_value",
    "part_kept", "part_kept_far", "without_truth",
)  # fmt: skip


def judge_windows(sequence: PoseSequence, truth: Truth) -> dict[str, dict[str, int]]:
    """For each angle: its median in a window, as the engine gives it, against the median of the
    true angle. The truth must be there on every picture of the window; windows with truth on at
    least half of them are counted apart (``part_``)."""
    counts = {metric: dict.fromkeys(WINDOW_COUNTS, 0) for metric in ANGLES}
    for inside, window in windows(sequence):
        motion = analyze_clip(window, dominant_foot=None)
        kept = {
            v.metric_id: v.reliable
            for v in assess(window, motion)
            if v.phase_id is None and v.statistic == "median"
        }
        found = {
            o.metric_id: o.value
            for o in motion.observations
            if o.phase_id is None and o.statistic == "median"
        }
        for metric, count in counts.items():
            true = truth.angles[metric][inside.start : inside.stop]
            known = int(np.isfinite(true).sum())
            expected, value = _middle(metric, true), found[metric]
            if expected is None or 2 * known < len(true):
                count["without_truth"] += 1
                continue
            far = value is not None and abs(_difference(value, expected)) > MAX_ERROR
            if known < len(true):
                count["part_kept"] += kept.get(metric, False)
                count["part_kept_far"] += far and kept[metric]
            elif value is None:
                count["no_value"] += 1
            elif kept[metric]:
                count["kept"] += 1
                count["kept_far"] += far
            else:
                count["withheld"] += 1
                count["withheld_close"] += not far
    return counts


MOMENT_COUNTS = (
    "moments", "with_value", "within_100_ms", "late_ms_sum", "off_ms_sum",
    "picture_within_100_ms",
)  # fmt: skip


def judge_moments(found: Sequence[Moment], truth: Truth, seen: Seen) -> dict[str, dict[str, float]]:
    """ARTY's smallest picture angle of the same knee within 500 ms of each true moment. A moment
    counts when the picture shows that knee; one without a value is not on time."""
    result: dict[str, dict[str, float]] = {}
    for moment in found:
        if not np.isfinite(truth.angles[moment.metric][moment.index]):
            continue
        count = result.setdefault(moment.kind, dict.fromkeys(MOMENT_COUNTS, 0.0))
        count["moments"] += 1
        at = seen.times[moment.index]
        near = np.flatnonzero(np.abs(seen.times - at) <= SEARCH_MS)
        ours, true = seen.values[moment.metric][near], truth.angles[moment.metric][near]
        if not np.isfinite(ours).any():
            continue
        when = seen.times[near[np.nanargmin(ours)]]
        off = abs(when - at)
        count["with_value"] += 1
        count["late_ms_sum"] += when - at
        count["off_ms_sum"] += off
        count["within_100_ms"] += off <= MAX_LATE_MS
        true_when = seen.times[near[np.nanargmin(true)]]
        count["picture_within_100_ms"] += abs(when - true_when) <= MAX_LATE_MS
    return result


# ---- one participant in one movement -------------------------------------------------------------


@dataclass(slots=True)
class Part:
    """What a worker hands back: rows for the file, and values by picture that stay in memory."""

    cells: list[Table] = field(default_factory=list)
    points: list[Table] = field(default_factory=list)
    clips: list[Table] = field(default_factory=list)
    moments: list[Table] = field(default_factory=list)
    windows: list[Table] = field(default_factory=list)
    walking: list[Table] = field(default_factory=list)
    left_out: list[Table] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    over_60_s: list[str] = field(default_factory=list)
    models: dict[str, Any] = field(default_factory=dict)
    errors: dict[Key, dict[str, Any]] = field(default_factory=dict)
    """(person, movement, camera, metric) -> arrays over the pictures that have a truth."""


def _load(path: Path, rows: int) -> tuple[Table, PoseSequence | None, str | None]:
    """The result, its pose, and why it cannot be compared."""
    result = json.loads(gzip.decompress(path.read_bytes()))
    if result["pose"] is None:
        failed = result["error"] == "inference_failed"  # the video could be read: a missing value
        return result, None, None if failed else f"cannot be read: {result['error']}"
    sequence = PoseSequence.model_validate(result["pose"])
    if len(sequence.frames) != rows:
        return result, None, f"{len(sequence.frames)} pictures, {rows} rows of truth"
    if (sequence.display_width, sequence.display_height) != (WIDTH, HEIGHT):
        return result, None, "the picture has not the size of the calibration"
    return result, sequence, None


def judge_part(task: tuple[Path, Path, str, str]) -> Part:
    data, work, person, movement = task
    part = Part()
    path = data / "mocap/aligned" / person / movement / "joint_center_positions.csv"
    if not path.is_file():
        name = f"{person}_{movement}"
        part.left_out.append({"clip": name, "model": None, "reason": "no joint centres"})
        return part
    joints = read_joints(path)
    body = body_angles(joints)
    found = moments(joints, body, movement)
    count = len(joints["left_hip"])
    for number in CAMERAS:
        clip = f"{person}_{movement}_{number}"
        camera = read_camera(data, person, number)
        if camera is None:
            reason = "no calibration of this camera"
            part.left_out.append({"clip": clip, "model": None, "reason": reason})
            continue
        truth = truth_in_picture(joints, camera)
        where: Table = {"person": person, "movement": movement, "camera": number}
        shown = {metric: np.isfinite(true) for metric, true in truth.angles.items()}
        if movement == "StraightWalking":
            speed = largest_ankle_speed(truth.points)
            part.walking.append(
                {"person": person, "camera": number, "largest_speed": _round(speed, 4)}
            )
        for metric, true in truth.angles.items():
            size = np.abs(true) if metric == TRUNK_LEAN else true
            part.errors[(person, movement, number, metric)] = {
                "body": _difference(size, body[metric])[shown[metric]],
                "size": truth.size[shown[metric]],
                "tilt": truth.tilt[metric][shown[metric]],
            }
        for kind in KINDS:
            file = work / "pose" / kind / f"{clip}.json.gz"
            if not file.is_file():
                part.missing.append(f"{kind}/{clip}")
                continue
            result, sequence, reason = _load(file, count)
            if reason is not None:
                part.left_out.append({"clip": clip, "model": kind, "reason": reason})
                continue
            if sequence is not None:
                part.models[kind] = sequence.model.model_dump(mode="json")
            if result.get("over_60_s"):
                part.over_60_s.append(f"{kind}/{clip}")
            _judge_clip(part, where | {"model": kind}, truth, look(sequence, count), found, shown)
    return part


def _judge_clip(
    part: Part, where: Table, truth: Truth, seen: Seen, found: Sequence[Moment], shown: Table
) -> None:
    for metric, true in truth.angles.items():
        inside = shown[metric]
        error = _difference(seen.values[metric], true)[inside]
        known = error[np.isfinite(error)]
        judged, wrong = exchanged(truth, seen, metric)
        key = (where["person"], where["movement"], where["camera"], metric)
        part.errors[key][where["model"]] = error
        part.cells.append(
            where
            | {
                "metric": metric,
                "pictures": int(inside.sum()),
                "values": len(known),
                "error_sum": round(float(np.abs(known).sum()), 4),
                "signed_sum": round(float(known.sum()), 4),
                "exchange_judged": int(judged.sum()),
                "exchanged": int(wrong.sum()),
            }
        )
    for joint in JOINTS:
        rows = [INDEX[f"{side}_{joint}"] for side in SIDES]
        off = np.linalg.norm(seen.points[:, rows] - truth.points[:, rows], axis=-1)
        off = off / truth.size[:, None]
        off = off[np.isfinite(off)]
        total = round(float(off.sum()), 5)
        part.points.append(where | {"joint": joint, "points": len(off), "distance_sum": total})
    plain, shift, best = best_shift(truth, seen)
    part.clips.append(
        where
        | {
            "error_no_shift": _round(plain),
            "best_shift_ms": shift,
            "error_best_shift": _round(best),
        }
    )
    for kind, counts in judge_moments(found, truth, seen).items():
        part.moments.append(where | {"kind": kind} | counts)
    if seen.sequence is not None:
        for metric, counts in judge_windows(seen.sequence, truth).items():
            part.windows.append(where | {"metric": metric} | counts)


# ---- participants --------------------------------------------------------------------------------


def _round(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(float(value), digits)


def interval(values: Sequence[float]) -> tuple[float | None, float | None, float | None]:
    """Mean of the participants and its 95 % interval from drawing them anew."""
    if not values:
        return None, None, None
    given = np.array(values, dtype=float)
    draws = np.random.default_rng(SEED).integers(0, len(given), (DRAWS, len(given)))
    low, high = np.percentile(given[draws].mean(axis=1), [2.5, 97.5])
    return float(given.mean()), float(low), float(high)


def _mean(values: Iterable[float]) -> float | None:
    listed = list(values)
    return float(np.mean(listed)) if listed else None


def _table(rows: Sequence[Table]) -> Table:
    columns = list(rows[0]) if rows else []
    return {"columns": columns, "rows": [[row[name] for name in columns] for row in rows]}


def _rows(table: Table) -> list[Table]:
    return [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]


def _by_person(cells: Iterable[Table], *names: str) -> dict[str, dict[str, float]]:
    sums: dict[str, dict[str, float]] = defaultdict(lambda: dict.fromkeys(names, 0))
    for cell in cells:
        for name in names:
            sums[cell["person"]][name] += cell[name]
    return dict(sorted(sums.items()))


def error_of(cells: Iterable[Table]) -> Table:
    """The error, sign and coverage of one angle, movement and model, from the sums."""
    people = _by_person(cells, "pictures", "values", "error_sum", "signed_sum")
    seen = {who: one for who, one in people.items() if one["pictures"]}
    valued = [one for one in seen.values() if one["values"]]
    mean, low, high = interval([one["error_sum"] / one["values"] for one in valued])
    pictures = sum(one["pictures"] for one in seen.values())
    values = sum(one["values"] for one in seen.values())
    return {
        "people": len(valued),
        "people_without_value": len(seen) - len(valued),
        "pictures": pictures,
        "values": values,
        "coverage": _mean(one["values"] / one["pictures"] for one in seen.values()),
        "coverage_of_all_pictures": values / pictures if pictures else None,
        "mean": mean,
        "low": low,
        "high": high,
        "signed_mean": _mean(one["signed_sum"] / one["values"] for one in valued),
    }


def _rounded(row: Table) -> Table:
    return {
        name: _round(value, 4) if isinstance(value, float) else value for name, value in row.items()
    }


# ---- the levels, from the file alone -------------------------------------------------------------


def _verdict(partial: bool, holds: bool | None) -> str:
    if partial:
        return "partial"
    if holds is None:
        return "not evaluated"
    return "holds" if holds else "does not hold"


def _share(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def levels(report: Table) -> Table:
    """Each level for each model, from the sums and counts in ``report`` and nothing else."""
    partial = report["partial"]
    cells, walking = _rows(report["cells"]), _rows(report["walking"])
    every_moment, every_window = _rows(report["moments"]), _rows(report["windows"])
    result: Table = {
        name: {}
        for name in (
            "A1_knee_and_hip", "A2_trunk", "A3_coverage", "A4_time", "A5_walking", "A6_knows",
        )
    }  # fmt: skip
    for model in KINDS:
        errors = {
            (angle, movement): error_of(
                c
                for c in cells
                if c["model"] == model
                and c["movement"] == movement
                and ANGLES[c["metric"]] == angle
            )
            for angle in ("knee", "hip", "trunk")
            for movement in MOVEMENTS
        }

        def level(
            angles: Sequence[str],
            value: str,
            ok: Callable[[float], bool],
            errors: dict[tuple[str, str], Table] = errors,
        ) -> Table:
            items = [
                {"angle": angle, "movement": movement}
                | _rounded(row)
                | {"ok": None if row[value] is None else ok(row[value])}
                for (angle, movement), row in errors.items()
                if angle in angles
            ]
            known = None if any(i["ok"] is None for i in items) else all(i["ok"] for i in items)
            return {"verdict": _verdict(partial, known), "items": items}

        result["A1_knee_and_hip"][model] = level(("knee", "hip"), "high", lambda v: v <= MAX_ERROR)
        result["A2_trunk"][model] = level(("trunk",), "high", lambda v: v <= MAX_ERROR)
        result["A3_coverage"][model] = level(
            ("knee", "hip", "trunk"), "coverage", lambda v: v >= MIN_COVERAGE
        )
        result["A4_time"][model] = _time_level(
            [m for m in every_moment if m["model"] == model], partial
        )
        result["A6_knows"][model] = _knows_level(
            [w for w in every_window if w["model"] == model], partial
        )
    speeds = [w["largest_speed"] for w in walking if w["largest_speed"] is not None]
    limit = PhaseConfig().max_walking_speed
    below = _share(sum(speed < limit for speed in speeds), len(speeds))
    result["A5_walking"]["truth"] = {
        "verdict": _verdict(partial, None if below is None else below >= MIN_SLOW_WALKS),
        "clips": len(speeds),
        "clips_without_speed": len(walking) - len(speeds),
        "limit": limit,
        "share_below": _round(below, 4),
        "largest": max(speeds, default=None),
    }
    return result


def _total(rows: Iterable[Table], names: Sequence[str]) -> dict[str, float]:
    listed = list(rows)
    return {name: sum(row[name] for row in listed) for name in names}


def _time_level(rows: Sequence[Table], partial: bool) -> Table:
    def summary(kinds: Sequence[str]) -> Table:
        total = _total((row for row in rows if row["kind"] in kinds), MOMENT_COUNTS)
        return {
            "moments": total["moments"],
            "with_value": total["with_value"],
            "share_within_100_ms": _share(total["within_100_ms"], total["moments"]),
            "share_within_100_ms_of_true_picture_angle": _share(
                total["picture_within_100_ms"], total["moments"]
            ),
            "mean_late_ms": _share(total["late_ms_sum"], total["with_value"]),
            "mean_off_ms": _share(total["off_ms_sum"], total["with_value"]),
        }

    counted = summary(("squat", "before_a_jump"))
    share = counted["share_within_100_ms"]
    return {
        "verdict": _verdict(partial, None if share is None else share >= MIN_ON_TIME),
        **_rounded(counted),
        "by_kind": {
            kind: _rounded(summary((kind,)))
            for kind in ("squat", "before_a_jump", "not_before_a_jump")
        },
    }


def _knows_level(rows: Sequence[Table], partial: bool) -> Table:
    def summary(chosen: Iterable[Table]) -> Table:
        total = _total(chosen, WINDOW_COUNTS)
        values = total["kept"] + total["withheld"]
        return total | {
            "share_far": _share(total["kept_far"], total["kept"]),
            "share_withheld": _share(total["withheld"], values),
            "share_of_withheld_close": _share(total["withheld_close"], total["withheld"]),
            "part_share_far": _share(total["part_kept_far"], total["part_kept"]),
        }

    whole = summary(rows)
    people = _by_person(rows, "kept", "kept_far")
    mean, low, high = interval([p["kept_far"] / p["kept"] for p in people.values() if p["kept"]])
    share = whole["share_far"]
    return {
        "verdict": _verdict(partial, None if share is None else share <= MAX_FAR),
        **_rounded(whole),
        "share_far_of_participants": _rounded({"mean": mean, "low": low, "high": high}),
        "by": [
            {"angle": angle, "movement": movement}
            | _rounded(
                summary(
                    r for r in rows if ANGLES[r["metric"]] == angle and r["movement"] == movement
                )
            )
            for angle in ("knee", "hip", "trunk")
            for movement in MOVEMENTS
        ],
    }


# ---- the other tables ----------------------------------------------------------------------------

Errors = dict[Key, dict[str, Any]]


def _gather(
    errors: Errors, angle: str, movement: str, cameras: Sequence[int], take: Callable[[Any], Any]
) -> dict[str, Any]:
    """Person -> what ``take`` gives of every clip and side, joined."""
    joined: dict[str, list[Any]] = defaultdict(list)
    for (person, moved, camera, metric), arrays in errors.items():
        if moved == movement and camera in cameras and ANGLES[metric] == angle:
            values = take(arrays)
            if values is not None:
                joined[person].append(values)
    return {person: np.concatenate(found) for person, found in sorted(joined.items())}


def _spread(people: dict[str, Any]) -> Table:
    """Median and 95th percentile of each participant's absolute errors, then their mean."""
    known = [np.abs(e[np.isfinite(e)]) for e in people.values()]
    known = [e for e in known if len(e)]
    return {
        "median": _mean(float(np.median(e)) for e in known),
        "p95": _mean(float(np.percentile(e, 95)) for e in known),
    }


def _views() -> list[tuple[Any, tuple[int, ...]]]:
    return [("all", CAMERAS), *((camera, (camera,)) for camera in CAMERAS)]


def results_table(cells: Sequence[Table], errors: Errors) -> list[Table]:
    table = []
    for model in KINDS:
        for angle in ("knee", "hip", "trunk"):
            for movement in MOVEMENTS:
                for name, cameras in _views():
                    mine = [
                        c
                        for c in cells
                        if c["model"] == model
                        and c["movement"] == movement
                        and c["camera"] in cameras
                        and ANGLES[c["metric"]] == angle
                    ]
                    if not mine:
                        continue
                    people = _gather(errors, angle, movement, cameras, lambda a, m=model: a.get(m))
                    row = {"model": model, "angle": angle, "movement": movement, "camera": name}
                    exchange = _total(mine, ("exchange_judged", "exchanged"))
                    table.append(_rounded(row | error_of(mine) | _spread(people) | exchange))
    return table


def comparison_table(errors: Errors) -> list[Table]:
    """Lite and Full on the pictures where both have a value."""

    def pairs(arrays: dict[str, Any]) -> Any:
        if any(kind not in arrays for kind in KINDS):
            return None
        both = np.abs(np.stack([arrays[kind] for kind in KINDS], axis=1))
        return both[np.isfinite(both).all(axis=1)]

    table = []
    for angle in ("knee", "hip", "trunk"):
        for movement in MOVEMENTS:
            for name, cameras in _views():
                people = _gather(errors, angle, movement, cameras, pairs)
                means = [both.mean(axis=0) for both in people.values() if len(both)]
                if not means:
                    continue
                mean, low, high = interval([float(m[1] - m[0]) for m in means])
                table.append(
                    _rounded(
                        {
                            "angle": angle,
                            "movement": movement,
                            "camera": name,
                            "people": len(means),
                            "pictures": sum(len(both) for both in people.values()),
                            "lite_mean": _mean(m[0] for m in means),
                            "full_mean": _mean(m[1] for m in means),
                            "full_minus_lite": mean,
                            "low": low,
                            "high": high,
                        }
                    )
                )
    return table


def body_table(errors: Errors) -> list[Table]:
    """The true angle in the picture minus the angle of the body; no model is in it."""
    table = []
    for angle in ("knee", "hip", "trunk"):
        for movement in MOVEMENTS:
            for name, cameras in _views():
                people = _gather(errors, angle, movement, cameras, lambda a: a["body"])
                people = {who: d for who, d in people.items() if len(d)}
                if not people:
                    continue
                row = {
                    "angle": angle,
                    "movement": movement,
                    "camera": name,
                    "people": len(people),
                    "pictures": sum(len(d) for d in people.values()),
                    "mean": _mean(float(np.abs(d).mean()) for d in people.values()),
                    "signed_mean": _mean(float(d.mean()) for d in people.values()),
                }
                table.append(_rounded(row | _spread(people)))
    return table


def bin_table(errors: Errors, by: str, edges: Sequence[float]) -> list[Table]:
    table = []
    for model in KINDS:
        for angle in ("knee", "hip", "trunk"):
            for movement in MOVEMENTS:
                people = _gather(
                    errors, angle, movement, CAMERAS,
                    lambda a, m=model: np.stack([a[m], a[by]], axis=1) if m in a else None,
                )  # fmt: skip
                for i, (low, high) in enumerate(pairwise(edges)):
                    last = i == len(edges) - 2
                    inside = {
                        who: v[(v[:, 1] >= low) & ((v[:, 1] < high) | last), 0]
                        for who, v in people.items()
                    }
                    inside = {who: e for who, e in inside.items() if len(e)}
                    known = [np.abs(e[np.isfinite(e)]) for e in inside.values()]
                    known = [e for e in known if len(e)]
                    values = sum(len(e) for e in known)
                    pictures = sum(len(e) for e in inside.values())
                    row = {
                        "model": model,
                        "angle": angle,
                        "movement": movement,
                        "bin": f"{low}+" if math.isinf(high) else f"{low}-{high}",
                        "people": len(known),
                        "pictures": pictures,
                        "values": values,
                        "coverage_of_all_pictures": _share(values, pictures),
                        "mean": _mean(float(e.mean()) for e in known),
                    }
                    table.append(_rounded(row | _spread(inside)))
    return table


def distance_table(points: Sequence[Table]) -> list[Table]:
    table = []
    for model in KINDS:
        for joint in JOINTS:
            for movement in MOVEMENTS:
                for name, cameras in _views():
                    people = _by_person(
                        (
                            p
                            for p in points
                            if (p["model"], p["joint"], p["movement"]) == (model, joint, movement)
                            and p["camera"] in cameras
                        ),
                        "points",
                        "distance_sum",
                    )
                    means = [
                        p["distance_sum"] / p["points"] for p in people.values() if p["points"]
                    ]
                    if not means:
                        continue
                    mean, low, high = interval(means)
                    row = {"model": model, "joint": joint, "movement": movement, "camera": name}
                    row |= {
                        "people": len(means),
                        "points": sum(p["points"] for p in people.values()),
                    }
                    table.append(_rounded(row | {"mean": mean, "low": low, "high": high}))
    return table


def shift_table(clips: Sequence[Table]) -> list[Table]:
    table = []
    for model in KINDS:
        for movement in MOVEMENTS:
            mine = [
                c
                for c in clips
                if c["model"] == model
                and c["movement"] == movement
                and c["best_shift_ms"] is not None
            ]
            if not mine:
                continue
            shifts = [c["best_shift_ms"] for c in mine]
            row = {
                "model": model,
                "movement": movement,
                "clips": len(mine),
                "shift_ms_median": float(np.median(shifts)),
                "shift_ms_p5": float(np.percentile(shifts, 5)),
                "shift_ms_p95": float(np.percentile(shifts, 95)),
                "clips_beyond_100_ms": sum(abs(s) > 100 for s in shifts),
                "error_no_shift": _mean(c["error_no_shift"] for c in mine),
                "error_best_shift": _mean(c["error_best_shift"] for c in mine),
            }
            table.append(_rounded(row))
    return table


# ---- the whole -----------------------------------------------------------------------------------


def judge(data: Path, work: Path, *, partial: bool = False, workers: int | None = None) -> Table:
    people = sorted(p.name for p in (data / "mocap/aligned").iterdir() if p.is_dir())
    tasks = [(data, work, person, movement) for person in people for movement in MOVEMENTS]
    workers = workers or min(12, os.cpu_count() or 1)
    if workers == 1:
        parts = [judge_part(task) for task in tasks]
    else:
        with ProcessPoolExecutor(workers) as pool:
            parts = list(pool.map(judge_part, tasks))
    missing = [name for part in parts for name in part.missing]
    if missing and not partial:
        some = ", ".join(missing[:5])
        raise Incomplete(f"{len(missing)} result(s) of accuracy_run missing: {some}")
    errors: Errors = {}
    models: Table = {}
    for part in parts:
        errors |= part.errors
        models |= part.models
    cells = [cell for part in parts for cell in part.cells]
    points = [row for part in parts for row in part.points]
    clips = [row for part in parts for row in part.clips]
    report: Table = {
        "schema": SCHEMA,
        "source": "https://zenodo.org/records/18163808 (CC BY 4.0)",
        "criteria": f"tests/evidence/SPEC-003/{CRITERIA}",
        "criteria_sha256": _sha256(EVIDENCE / CRITERIA),
        "unit": "deg unless a name says ms, share or torso lengths",
        "partial": partial,
        "methods": {
            **METHOD_VERSIONS,
            "reliability": RULES_VERSION,
            "numpy": np.__version__,
            "bootstrap": f"participants, {DRAWS} draws, seed {SEED}, percentile interval",
        },
        "readings": READINGS,
        "models": dict(sorted(models.items())),
        "people": len(people),
        "clips_compared": {kind: sum(c["model"] == kind for c in clips) for kind in KINDS},
        "missing": missing,
        "left_out": [row for part in parts for row in part.left_out],
        "over_60_s": [name for part in parts for name in part.over_60_s],
        "cells": _table(cells),
        "moments": _table([row for part in parts for row in part.moments]),
        "windows": _table([row for part in parts for row in part.windows]),
        "walking": _table([row for part in parts for row in part.walking]),
    }
    return report | {
        "levels": levels(report),
        "results": _table(results_table(cells, errors)),
        "lite_against_full": _table(comparison_table(errors)),
        "body_difference": _table(body_table(errors)),
        "by_size": _table(bin_table(errors, "size", SIZE_EDGES)),
        "by_tilt": _table(bin_table(errors, "tilt", TILT_EDGES)),
        "distance": _table(distance_table(points)),
        "shift": _table(shift_table(clips)),
        "clips": _table([_rounded(clip) for clip in clips]),
    }


def _sha256(path: Path) -> str:
    """Of the text with LF, so that a checkout with CRLF names the same file."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


PERSONAL = ("cells", "moments", "windows", "walking", "clips")
"""The tables with a row for each participant."""

FEWEST = 5
"""A row about fewer people than this is about one of them, nearly."""


def published(report: Table) -> Table:
    """The report without anything about one participant: no table by participant, no name of a
    clip, and only the number of people in a row that has fewer than ``FEWEST``."""
    reasons = Counter((row["model"] or "both", row["reason"]) for row in report["left_out"])
    out = {key: value for key, value in report.items() if key not in PERSONAL} | {
        "missing": len(report["missing"]),
        "left_out": [
            {"model": model, "reason": reason, "clips": count}
            for (model, reason), count in sorted(reasons.items())
        ],
        "over_60_s": len(report["over_60_s"]),
    }
    for key, table in out.items():
        if isinstance(table, dict) and "people" in table.get("columns", ()):
            at = table["columns"].index("people")
            rows = [
                [*row[: at + 1], *([None] * (len(row) - at - 1))] if 0 < row[at] < FEWEST else row
                for row in table["rows"]
            ]
            out[key] = {"columns": table["columns"], "rows": rows}
    return out


def write(report: Table) -> str:
    """JSON with one row of a table on a line."""

    def lines(value: Any, indent: str) -> str:
        if isinstance(value, dict) and value:
            inner = (
                f"{indent} {json.dumps(k)}: {lines(v, indent + ' ')}" for k, v in value.items()
            )
            return "{\n" + ",\n".join(inner) + f"\n{indent}}}"
        if isinstance(value, list) and value and isinstance(value[0], list | dict):
            return "[\n" + ",\n".join(f"{indent} {json.dumps(v)}" for v in value) + f"\n{indent}]"
        return json.dumps(value, allow_nan=False)

    return lines(report, "") + "\n"


def summary(report: Table) -> str:
    def number(value: float | None, digits: int = 1) -> str:
        return "-" if value is None else f"{value:.{digits}f}"

    out = []
    for name, level in report["levels"].items():
        for model, found in level.items():
            out.append(f"\n{name} [{model}]: {found['verdict']}")
            if name.startswith(("A1", "A2")):
                out += [
                    f"  {i['angle']:5} {i['movement']:15} mean {number(i['mean']):>5}"
                    f"  95 % {number(i['low'])}-{number(i['high'])}  signed"
                    f" {number(i['signed_mean'])}  people {i['people']}"
                    + ("" if i["ok"] else "  <-")
                    for i in found["items"]
                ]
            elif name.startswith("A3"):
                out += [
                    f"  {i['angle']:5} {i['movement']:15} {number(i['coverage'], 3)}"
                    f"  (all pictures {number(i['coverage_of_all_pictures'], 3)},"
                    f" {i['pictures']} pictures)" + ("" if i["ok"] else "  <-")
                    for i in found["items"]
                ]
            elif name.startswith("A4"):
                out += [
                    f"  {kind:17} {one['moments']:.0f} moments, with value {one['with_value']:.0f},"
                    f" within 100 ms {number(one['share_within_100_ms'], 3)},"
                    f" mean {number(one['mean_late_ms'], 0)} ms late"
                    for kind, one in (("level", found), *found["by_kind"].items())
                ]
            elif name.startswith("A5"):
                out.append(
                    f"  {found['clips']} clips, below {found['limit']}:"
                    f" {number(found['share_below'], 3)}, largest {number(found['largest'], 2)}"
                )
            else:
                out.append(
                    f"  kept {found['kept']}, more than 10 off {number(found['share_far'], 3)};"
                    f" withheld {number(found['share_withheld'], 3)}, of these within 10:"
                    f" {number(found['share_of_withheld_close'], 3)}"
                )
    out.append(
        f"\ncompared {report['clips_compared']}, missing {len(report['missing'])},"
        f" left out {len(report['left_out'])}"
    )
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rows", type=Path, help="everything, by participant: not for Git")
    parser.add_argument("--partial", action="store_true", help="allow missing results")
    parser.add_argument("--workers", type=int)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    refuse_agent([args.out])
    research_data.allow("comfi", (args.data, args.work, args.rows))
    try:
        report = judge(args.data, args.work, partial=args.partial, workers=args.workers)
    except Incomplete as error:
        print(error, file=sys.stderr)
        return 1
    if args.rows:
        args.rows.write_text(write(report), encoding="utf-8", newline="\n")
    args.out.write_text(write(published(report)), encoding="utf-8", newline="\n")
    print(summary(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
