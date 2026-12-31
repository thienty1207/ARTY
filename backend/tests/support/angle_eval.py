"""How far ARTY's angles are from the known joints of rendered athletes (prompt18-angles-criteria).

The videos and joint centres are the Synthlete benchmark (Zenodo 25752537, CC BY 4.0; no real person
in it). ``DATA`` holds ``index.csv`` and ``data/<clip>/`` as its archives unpack. From backend/ on
the host (Docker cannot mount every drive, so code and videos are copied into WORK):

    uv run --offline --with "numpy==2.5.5" python -m tests.support.angle_eval run
        --data DATA --work WORK --models MODELS --part develop [--kinds lite,full] [--limit 4]
        [--dry-run]
    uv run --offline --with "numpy==2.5.5" python -m tests.support.angle_eval judge
        --data DATA --work WORK --part develop --out OUT.json [--clips CLIPS.json]

    uv run --offline --with "numpy==2.5.5" python -m tests.support.angle_eval correct
        --data DATA --work WORK --part develop --out OUT.json

``correct`` (amendment P18-B2) fits and compares corrections on develop, each athlete judged by
numbers from the others; with ``--part kept_back`` it only applies the written choice, once.

``run`` starts one container without a network. It sees the videos of the chosen part, the models
and the code, all read only, and WORK/pose; never the joints or the cameras. One result a video:
WORK/pose/<lite|full>/<clip>[@<camera>].json.gz. A result that is there is not made again.
``judge`` compares what is there and names what is missing; without any pose it still says how far
the angle in the picture is from the one in space.

Axes: the joints are x to the athlete's left, y up, z ahead, in metres; the laboratory's cameras are
written for X right, Y ahead, Z up. Every camera must give the published pixels, or it is refused.
"""

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import TRUNK_LEAN, median_direction
from app.modules.motion.geometry import angle_at, midpoint, np, pixel_points
from app.modules.motion.metrics import metric_arrays
from app.modules.motion.reliability import assess
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT

from tests.support.accuracy_run import IMAGE, KINDS, extract

EVIDENCE = Path(
    os.environ.get("ARTY_EVIDENCE", Path(__file__).resolve().parents[3] / "tests/evidence/SPEC-003")
)
CRITERIA = EVIDENCE / "accuracy/prompt18-angles-criteria.json"
SCHEMA = "arty.angle_eval/1"
PARTS = ("develop", "kept_back")
SPORTS = ("running", "squat")
SIDES = ("left", "right")
JOINTS = {"HJC": "hip", "KJC": "knee", "AJC": "ankle", "SJC": "shoulder"}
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
SIGNALS = (
    "visibility", "limb_length", "depth_tilt", "body_size", "turned", "jitter", "legs_apart",
    "farther",
)  # fmt: skip
WRONG = 10.0
"""Degrees. An error above this is a wrong value; exactly this is not."""
FRONT = 20.0
"""Degrees from straight ahead or behind: neither leg is the near one, and no lean ahead is seen."""
PIXELS = 1.0
MAX_SHIFT = 3
LEGS_TOLD = 0.25
SEED, DRAWS = 20261231, 2000
STEP_MS = 100 / 3
LABORATORY = ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0))
"""From the axes of the joints to those of the laboratory's cameras."""

Table = dict[str, Any]
Row = dict[str, Any]


class Mismatch(Exception):
    """A pose that cannot be laid beside this truth picture by picture."""


def criteria() -> dict[str, Any]:
    return json.loads(CRITERIA.read_text(encoding="utf-8"))


# ---- the videos and the two parts ----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Video:
    name: str
    clip: str
    camera: str | None
    """Of the laboratory; the other clips have one camera."""
    sport: str
    fps: float
    pictures: int
    height: float
    fit: str
    athlete: str
    family: str
    """The clip's name without its numbers: random, view, clothes, barbell and so on."""

    def file(self, data: Path) -> Path:
        folder = data / "data" / self.clip
        return folder / (f"videos/{self.camera}.mp4" if self.camera else "video.mp4")


def listed(data: Path) -> list[Video]:
    """Every video of the two sports, by name."""
    found: list[Video] = []
    with (data / "index.csv").open(encoding="utf-8", newline="") as file:
        rows = [row for row in csv.DictReader(file) if row["sport"] in SPORTS]
    for row in rows:
        clip = row["clip"]
        folder = data / "data" / clip
        if not folder.is_dir():
            raise ValueError(f"index.csv names {clip}, which is not in the data")
        cameras: list[str | None] = [None]
        if int(row["videos"]) > 1:
            cameras = [file.stem for file in sorted((folder / "videos").glob("*.mp4"))]
        for camera in cameras:
            video = Video(
                name=f"{clip}@{camera}" if camera else clip,
                clip=clip,
                camera=camera,
                sport=row["sport"],
                fps=float(row["fps"]),
                pictures=int(row["pictures"]),
                height=float(row["height"]),
                fit=row.get("fit") or "",
                athlete="/".join(row[key] for key in ("height", "bmi", "figure")),
                family=re.sub(r"(_more)?_\d+.*$", "", clip),
            )
            found.append(video)
    return sorted(found, key=lambda video: video.name)


def split(videos: Iterable[Video]) -> dict[str, str]:
    """Athlete -> part. The body tells an athlete; the parts take turns through the athletes, in
    the order of sport, kind of clip and the SHA-256 of the body."""
    first: dict[str, tuple[str, str]] = {}
    for video in sorted(videos, key=lambda video: video.name):
        first.setdefault(video.athlete, (video.sport, video.family))

    def place(athlete: str) -> tuple[str, str, str]:
        return (*first[athlete], hashlib.sha256(athlete.encode()).hexdigest())

    return {athlete: PARTS[i % 2] for i, athlete in enumerate(sorted(first, key=place))}


def chosen(data: Path, part: str) -> list[Video]:
    """The videos of a part, which the criteria name and the rule must give as well."""
    videos = listed(data)
    parts = split(videos)
    mine = [video for video in videos if parts[video.athlete] == part]
    if [video.name for video in mine] != criteria()["split"][part]:
        raise ValueError(f"the data does not give the {part} part that the criteria name")
    return mine


def spread(names: list[str], limit: int | None) -> list[str]:
    if limit is None or limit >= len(names):
        return names
    return [names[i * len(names) // limit] for i in range(limit)]


# ---- the truth -----------------------------------------------------------------------------------


@dataclass(slots=True)
class Truth:
    """One value a picture. A lean is signed as ARTY signs it: + is to the right of the picture."""

    points: Any
    """(pictures, 33, 2) pixels at the engine's landmarks, also outside the picture."""
    angles: dict[str, Any]
    """In the picture; NaN where one of the joints is outside it."""
    everywhere: dict[str, Any]
    space: dict[str, Any]
    """The angle between the same joints in space; the trunk's lean ahead (NaN from front, back)."""
    ahead: Any
    """-1 to 1: how far the athlete's ahead points to the right of the picture."""
    view: Any
    """Degrees around the athlete: 0 from the front, 90 from a side, 180 from behind."""
    near: Any
    """1: the left leg is nearer to the camera; -1: the right one; 0: neither."""
    size: Any
    """Height of the standing athlete at this distance, as a share of the picture's height."""
    height: int


def _camera(data: Path, video: Video, count: int) -> tuple[Any, Any, Any, tuple[int, int]]:
    """K, rotation and position for every picture, in the axes of the joints."""
    folder = data / "data" / video.clip
    if video.camera is None:
        told = json.loads((folder / "camera.json").read_text(encoding="utf-8"))
        rotation, position = np.array(told["rotation"]), np.array(told["position"])
        if len(rotation) != count or len(position) != count:
            raise ValueError(f"{video.name}: the camera is not given for every picture")
        return np.array(told["camera_matrix"]), rotation, position, (told["width"], told["height"])
    told = json.loads((folder / "calibration/cameras.json").read_text(encoding="utf-8"))
    one = next(camera for camera in told["cameras"] if camera["name"] == video.camera)
    if any(np.ravel(one["distortion"])) or one["delay_s"]:
        raise ValueError(f"{video.name}: a camera with a lens error or a delay is not read")
    rotation = np.array(one["R"]) @ np.array(LABORATORY)
    position = -rotation.T @ np.ravel(one["t"])
    width, height = one["size"]
    return (
        np.array(one["K"]),
        np.broadcast_to(rotation, (count, 3, 3)),
        np.broadcast_to(position, (count, 3)),
        (width, height),
    )


def read_truth(data: Path, video: Video) -> Truth:
    with np.load(data / "data" / video.clip / "points.npz", allow_pickle=False) as file:
        names = [str(name) for name in file["names"]]
        joints = file["points_3d"].astype(float)
        pixels = file["points_2d"].astype(float)
        if video.camera is not None:
            pixels = pixels[[str(name) for name in file["cameras"]].index(video.camera)]
    count = len(joints)
    if count != video.pictures or pixels.shape != (count, len(names), 2):
        raise ValueError(f"{video.name}: the joints are not given for every picture")
    k, rotation, position, (width, height) = _camera(data, video, count)
    seen = np.einsum("nij,nkj->nki", rotation, joints - position[:, None])
    drawn = seen @ k.T
    with np.errstate(divide="ignore", invalid="ignore"):
        off = np.abs(drawn[..., :2] / drawn[..., 2:] - pixels)[seen[..., 2] > 0.2]
    if not off.size or not off.max() <= PIXELS:
        raise ValueError(f"{video.name}: the camera does not give the published pixels")

    points = np.full((count, LANDMARK_COUNT, 2), np.nan)
    space: dict[str, Any] = {}
    for at, name in enumerate(names):
        if (joint := JOINTS.get(name[1:])) is not None:
            full = f"{'left' if name[0] == 'L' else 'right'}_{joint}"
            points[:, INDEX[full]] = np.where(seen[:, at, 2:] > 0, pixels[:, at], np.nan)
            space[full] = joints[:, at]
    inside = ((points >= 0) & (points < [width, height])).all(axis=2)
    hips = midpoint(space["left_hip"], space["right_hip"])
    up = midpoint(space["left_shoulder"], space["right_shoulder"]) - hips
    lateral = np.median(space["left_hip"] - space["right_hip"], axis=0)
    if lateral[0] < 0.9 * np.linalg.norm(lateral):
        raise ValueError(f"{video.name}: the athlete does not face along the third axis")

    away = position - hips
    view = np.degrees(np.arctan2(np.abs(away[:, 0]), away[:, 2]))
    ahead = rotation[:, 0, 2]
    from_the_side = (view >= FRONT) & (view <= 180 - FRONT)
    angles_in_space: dict[str, Any] = {}
    for side in SIDES:
        shoulder, hip, knee, ankle = (
            space[f"{side}_{joint}"] for joint in ("shoulder", "hip", "knee", "ankle")
        )
        angles_in_space[f"{side}_knee_angle"] = angle_at(hip, knee, ankle)
        angles_in_space[f"{side}_hip_angle"] = angle_at(shoulder, hip, knee)
    lean = np.degrees(np.arctan2(up[:, 2], up[:, 1]))
    angles_in_space[TRUNK_LEAN] = np.where(from_the_side, np.sign(ahead) * lean, np.nan)
    depth = np.einsum("ni,ni->n", rotation[:, 2], hips - position)
    return Truth(
        points=points,
        angles=metric_arrays(np.where(inside[..., None], points, np.nan)),
        everywhere=metric_arrays(points),
        space=angles_in_space,
        ahead=ahead,
        view=view,
        near=np.where(from_the_side, np.sign(away[:, 0]), 0),
        size=np.where(depth > 0, k[1, 1] * video.height / depth / height, np.nan),
        height=height,
    )


# ---- ARTY's values beside it ---------------------------------------------------------------------


def _difference(a: Any, b: Any) -> Any:
    """a - b the short way round."""
    return (a - b + 180) % 360 - 180


def _middle(metric: str, values: Any) -> float:
    known = values[np.isfinite(values)]
    if not known.size:
        return math.nan
    if metric != TRUNK_LEAN:
        return float(np.median(known))
    found = median_direction(known.tolist())
    return math.nan if found is None else found


def _raw(sequence: PoseSequence) -> Any:
    """(pictures, 33, 4): x, y, z in pixels and visibility; NaN where the engine may not measure."""
    raw = np.full((len(sequence.frames), LANDMARK_COUNT, 4), np.nan)
    for at, frame in enumerate(sequence.frames):
        for landmark in frame.usable_landmarks():
            raw[at, landmark] = (frame.landmarks or [])[landmark][:4]
    return raw * [sequence.display_width, sequence.display_height, sequence.display_width, 1]


def signals(sequence: PoseSequence, values: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Metric -> signal -> one number a picture, from ARTY's own pose and nothing else."""
    raw = _raw(sequence)
    count = len(raw)
    at = {f"{s}_{j}": raw[:, INDEX[f"{s}_{j}"]] for s in SIDES for j in JOINTS.values()}
    for joint in ("hip", "shoulder"):
        at[f"middle_{joint}"] = midpoint(at[f"left_{joint}"], at[f"right_{joint}"])

    def long(a: str, b: str) -> Any:
        return np.linalg.norm(at[a][:, :2] - at[b][:, :2], axis=1)

    def over_clip(numbers: Any, percent: float) -> float:
        known = numbers[np.isfinite(numbers)]
        return float(np.percentile(known, percent)) if known.size else math.nan

    def limb(side: str, a: str, b: str) -> tuple[Any, Any]:
        """Its length beside the longest (95th percentile) of either side, and its slant."""
        sides = SIDES if side != "middle" else ("middle",)
        longest = over_clip(np.concatenate([long(f"{s}_{a}", f"{s}_{b}") for s in sides]), 95)
        length = long(f"{side}_{a}", f"{side}_{b}")
        deep = np.abs(at[f"{side}_{a}"][:, 2] - at[f"{side}_{b}"][:, 2])
        return length / longest, np.degrees(np.arctan2(deep, length))

    torso = long("middle_hip", "middle_shoulder")
    middle_torso = over_clip(torso, 50)
    wide = (long("left_hip", "right_hip") + long("left_shoulder", "right_shoulder")) / 2
    turned = over_clip(wide / torso, 50)
    left_behind = over_clip(at["left_hip"][:, 2] - at["right_hip"][:, 2], 50)
    apart = np.minimum(long("left_knee", "right_knee"), long("left_ankle", "right_ankle")) / torso
    timed = [frame.pts_ms for frame in sequence.frames if frame.pts_ms is not None]
    step = max(1, round(STEP_MS / float(np.median(np.diff(timed))))) if len(timed) > 1 else 1

    result: dict[str, dict[str, Any]] = {}
    nothing = np.full(count, np.nan)
    for metric, angle in ANGLES.items():
        side = metric.split("_")[0] if angle != "trunk" else "middle"
        limbs = LIMBS.get(angle, (("hip", "shoulder"),))
        lengths, slants = zip(*(limb(side, a, b) for a, b in limbs), strict=True)
        used = {f"{side}_{joint}" for pair in limbs for joint in pair}
        if angle == "trunk":
            used = {f"{s}_{joint}" for s in SIDES for joint in ("hip", "shoulder")}
        value, jitter = values[metric], nothing.copy()
        if count > 2 * step:
            back = _difference(value[step:-step], value[: -2 * step])
            on = _difference(value[2 * step :], value[step:-step])
            jitter[step:-step] = np.abs(back - on) / 2
        behind = left_behind if side == "left" else -left_behind
        result[metric] = {
            "visibility": np.min([at[name][:, 3] for name in sorted(used)], axis=0),
            "limb_length": np.min(lengths, axis=0),
            "depth_tilt": np.max(slants, axis=0),
            "body_size": np.full(count, middle_torso / sequence.display_height),
            "turned": np.full(count, turned),
            "jitter": jitter,
            "legs_apart": nothing if angle == "trunk" else apart,
            "farther": nothing
            if angle == "trunk" or math.isnan(behind)
            else np.full(count, float(behind > 0)),
        }
    return result


def exchange(truth: Truth, points: Any) -> tuple[Any, Any]:
    """Pictures on which it can be told which leg is which (all knees and ankles are there, and the
    true legs are apart by a quarter of the trunk), and on which ARTY's legs lie on the other ones:
    less than half as far from them as from their own."""

    def legs(source: Any, side: str) -> Any:
        return source[:, [INDEX[f"{side}_knee"], INDEX[f"{side}_ankle"]]]

    def far(a: Any, b: Any) -> Any:
        return np.linalg.norm(a - b, axis=-1).mean(axis=1)

    left, right = legs(truth.points, "left"), legs(truth.points, "right")
    ours_left, ours_right = legs(points, "left"), legs(points, "right")
    middle = {
        joint: midpoint(*(truth.points[:, INDEX[f"{side}_{joint}"]] for side in SIDES))
        for joint in ("hip", "shoulder")
    }
    torso = np.linalg.norm(middle["hip"] - middle["shoulder"], axis=1)
    own = far(ours_left, left) + far(ours_right, right)
    across = far(ours_left, right) + far(ours_right, left)
    with np.errstate(invalid="ignore"):
        told = np.isfinite(own + across) & (far(left, right) >= LEGS_TOLD * torso)
        return told, told & (across < own / 2)


@dataclass(slots=True)
class Compared:
    frames: Table
    """One row for each angle on each picture."""
    summaries: Table
    """One row for each angle in each whole window of 1.5 s."""
    shift: int | None
    """Pictures by which ARTY is late (+) where the knees fit best."""


def best_shift(truth: Truth, values: dict[str, Any]) -> int | None:
    knees = [metric for metric, angle in ANGLES.items() if angle == "knee"]
    true = np.stack([truth.angles[metric] for metric in knees])
    ours = np.stack([values[metric] for metric in knees])
    count = true.shape[1]
    if count <= 2 * MAX_SHIFT:
        return None
    inner = true[:, MAX_SHIFT : count - MAX_SHIFT]
    shifts = range(-MAX_SHIFT, MAX_SHIFT + 1)
    off = np.stack([np.abs(ours[:, MAX_SHIFT + s : count - MAX_SHIFT + s] - inner) for s in shifts])
    known = np.isfinite(off).all(axis=0)
    if not known.any():
        return None
    means = [round(float(one[known].mean()), 6) for one in off]
    return min(shifts, key=lambda s: (means[s + MAX_SHIFT], abs(s)))


def _check(video: Video, count: int, sequence: PoseSequence) -> None:
    if len(sequence.frames) != count:
        raise Mismatch(f"{len(sequence.frames)} pictures in the pose, {count} in the truth")
    for at, frame in enumerate(sequence.frames):
        if frame.pts_ms is not None and abs(frame.pts_ms - 1000 * at / video.fps) > 500 / video.fps:
            raise Mismatch(f"picture {at} has the time {frame.pts_ms} ms")


@dataclass(slots=True)
class Measured:
    """What ARTY makes of one video, before any truth is beside it."""

    values: dict[str, Any]
    signals: dict[str, dict[str, Any]]
    points: Any
    times: Any
    """Milliseconds; NaN where the picture has no time."""
    in_window: Any
    kept: dict[str, Any]
    parts: list[Row]
    """The engine's median of each angle in each window."""


def measure(video: Video, count: int, sequence: PoseSequence | None) -> Measured:
    """``None``: the engine made no pose of this video, so every value is missing."""
    from tests.support.accuracy_judge import windows

    nothing = np.full(count, np.nan)
    times = nothing
    values = dict.fromkeys(ANGLES, nothing)
    found: dict[str, dict[str, Any]] = {m: {name: nothing for name in SIGNALS} for m in ANGLES}
    points = np.full((count, LANDMARK_COUNT, 2), np.nan)
    in_window = np.full(count, sequence is None)
    kept = {metric: np.zeros(count, dtype=bool) for metric in ANGLES}
    parts: list[Row] = []
    if sequence is not None:
        _check(video, count, sequence)
        motion = analyze_clip(sequence, dominant_foot=None)
        values = {s.metric_id: np.array(s.values, dtype=float) for s in motion.series}
        found = signals(sequence, values)
        points = pixel_points(sequence)
        times = np.array([frame.pts_ms for frame in sequence.frames], dtype=float)
        for inside, window in windows(sequence):
            here = slice(inside.start, inside.stop)
            in_window[here] = True
            motion = analyze_clip(window, dominant_foot=None)
            fine = {
                v.metric_id: v.reliable
                for v in assess(window, motion)
                if v.phase_id is None and v.statistic == "median"
            }
            for one in motion.observations:
                if one.phase_id or one.statistic != "median" or one.metric_id not in ANGLES:
                    continue
                metric = one.metric_id
                kept[metric][here] = fine.get(metric, False)
                parts.append(
                    {
                        "metric": metric,
                        "inside": here,
                        "ours": math.nan if one.value is None else one.value,
                        "kept": fine.get(metric, False),
                    }
                )
    return Measured(values, found, points, times, in_window, kept, parts)


def compare(video: Video, truth: Truth, sequence: PoseSequence | None) -> Compared:
    return beside(video, truth, measure(video, len(truth.points), sequence))


def beside(
    video: Video, truth: Truth, ours: Measured, instead: dict[str, Any] | None = None
) -> Compared:
    """``instead``: corrected angles, used where the engine gives a value."""
    count = len(truth.points)
    found, kept, in_window = ours.signals, ours.kept, ours.in_window
    values = ours.values | {
        metric: np.where(np.isfinite(ours.values[metric]), new, np.nan)
        for metric, new in (instead or {}).items()
    }
    told, exchanged = exchange(truth, ours.points)
    legs = {
        "left": np.where(truth.near == 0, "front_back", np.where(truth.near > 0, "near", "far")),
        "right": np.where(truth.near == 0, "front_back", np.where(truth.near < 0, "near", "far")),
    }

    def ahead(metric: str, error: Any, at: Any) -> Any:
        """A lean's error is counted ahead (+) where ahead is seen."""
        turned = (metric == TRUNK_LEAN) & (truth.near[at] != 0) & (truth.ahead[at] < 0)
        return np.where(turned, -error, error)

    def about(metric: str, at: Any) -> Table:
        n = len(at)
        side = metric.split("_")[0]
        same = {
            "metric": metric, "angle": ANGLES[metric], "sport": video.sport, "video": video.name,
            "athlete": video.athlete, "fit": video.fit,
            "setting": "laboratory" if video.camera else "one_camera",
        }  # fmt: skip
        return {name: np.full(n, text) for name, text in same.items()} | {
            "leg": legs[side][at] if side in legs else np.full(n, "trunk"),
            "view": truth.view[at],
            "size": truth.size[at],
        }

    everything = np.arange(count)
    rows: list[Table] = []
    for metric in ANGLES:
        true, whole = truth.angles[metric], truth.everywhere[metric]
        rows.append(
            about(metric, everything)
            | found[metric]
            | {
                "error": ahead(metric, _difference(values[metric], true), everything),
                "judged": np.isfinite(true),
                "ours": values[metric],
                "true": true,
                "outside_error": np.where(
                    np.isfinite(true), np.nan, _difference(values[metric], whole)
                ),
                "space_error": ahead(
                    metric, _difference(true, truth.space[metric]), everything
                ),
                "in_window": in_window,
                "kept": kept[metric] & np.isfinite(values[metric]),
                "weight": np.full(count, 1 / video.fps),
                "told": told,
                "exchanged": exchanged,
            }
        )  # fmt: skip
    summaries: list[Table] = []
    for part in ours.parts:
        metric, here = part["metric"], part["inside"]
        at = np.array([(here.start + here.stop) // 2])
        true = truth.angles[metric][here]
        enough = 2 * int(np.isfinite(true).sum()) >= len(true)
        middle = _middle(metric, true) if enough else math.nan
        value = part["ours"]
        if instead is not None and metric in instead and math.isfinite(value):
            value = _middle(metric, values[metric][here])
        error = np.array([_difference(value, middle)])
        summaries.append(
            about(metric, at)
            | {
                "error": ahead(metric, error, at),
                "judged": np.array([math.isfinite(middle)]),
                "in_window": np.array([True]),
                "kept": np.array([part["kept"]]),
                "weight": np.array([1.5]),
            }
        )
    return Compared(join(rows), join(summaries), best_shift(truth, values))


def join(tables: Sequence[Table]) -> Table:
    if not tables:
        return {}
    return {name: np.concatenate([table[name] for table in tables]) for name in tables[0]}


def only(table: Table, mask: Any) -> Table:
    return {name: column[mask] for name, column in table.items()}


# ---- the corrections (amendment P18-B2) ----------------------------------------------------------

FORMS = ("corner", "corner_median", "offset")
"""From the simplest on."""
CORNERS = {
    f"{side}_{angle}_angle": tuple(f"{side}_{joint}" for joint in joints)
    for angle, joints in (("knee", ("hip", "knee", "ankle")), ("hip", ("shoulder", "hip", "knee")))
    for side in SIDES
}
"""End, corner, end of each corrected angle."""
OFFSETS = {
    "knee_along": ("knee", "thigh"), "knee_ahead": ("knee", "thigh"),
    "hip_along": ("hip", "thigh"), "hip_ahead": ("hip", "thigh"),
    "shoulder_ahead": ("shoulder", "trunk"),
}  # fmt: skip


def _corner(points: Any, metric: str, c: float) -> Any:
    a, corner, b = (points[:, INDEX[name]] for name in CORNERS[metric])
    return angle_at(a, corner + c * (corner - midpoint(a, b)), b)


def _calm(values: Any, times: Any) -> Any:
    """The median over the pictures within a thirtieth of a second, if half of them have a value."""
    calm = values.copy()
    for at in np.flatnonzero(np.isfinite(values)):
        near = values[np.abs(times - times[at]) <= STEP_MS + 1]
        known = near[np.isfinite(near)]
        if len(known):
            calm[at] = np.median(known) if 2 * len(known) >= len(near) else np.nan
    return calm


def _frame(points: Any) -> tuple[dict[str, tuple[Any, Any]], float, float]:
    """For each side's thigh and trunk the direction along it (down) and ahead of it; the length of
    the leg; and how surely the knees bend to one side (0 to 1)."""

    def joint(name: str) -> Any:
        return points[:, INDEX[name]]

    def longest(a: str, b: str) -> float:
        long = np.concatenate(
            [np.linalg.norm(joint(f"{s}_{a}") - joint(f"{s}_{b}"), axis=1) for s in SIDES]
        )
        known = long[np.isfinite(long)]
        return float(np.percentile(known, 95)) if known.size else math.nan

    turns: list[Any] = []
    for side in SIDES:
        thigh = joint(f"{side}_knee") - joint(f"{side}_hip")
        shank = joint(f"{side}_ankle") - joint(f"{side}_knee")
        turns.append(thigh[:, 0] * shank[:, 1] - thigh[:, 1] * shank[:, 0])
    turn = np.concatenate(turns)
    size = float(np.nansum(np.abs(turn)))
    sure = float(np.nansum(turn)) / size if size else 0.0
    facing = 1.0 if sure >= 0 else -1.0

    frame: dict[str, tuple[Any, Any]] = {}
    for side in SIDES:
        for limb, top, bottom in (("thigh", "hip", "knee"), ("trunk", "shoulder", "hip")):
            along = joint(f"{side}_{bottom}") - joint(f"{side}_{top}")
            with np.errstate(invalid="ignore", divide="ignore"):
                along = along / np.linalg.norm(along, axis=1, keepdims=True)
            frame[f"{side}_{limb}"] = along, facing * np.stack([along[:, 1], -along[:, 0]], 1)
    return frame, longest("hip", "knee") + longest("knee", "ankle"), abs(sure)


def _offset(points: Any, numbers: dict[str, float]) -> Any:
    frame, length, sure = _frame(points)
    moved = points.copy()
    for name, (joint, limb) in OFFSETS.items():
        ahead = name.endswith("_ahead")
        for side in SIDES:
            direction = frame[f"{side}_{limb}"][int(ahead)]
            far = numbers[name] * length * (sure if ahead else 1)
            moved[:, INDEX[f"{side}_{joint}"]] += far * direction
    return moved


def corrected(points: Any, times: Any, form: str, numbers: dict[str, float]) -> dict[str, Any]:
    """The knee and hip angles after a correction, from ARTY's landmarks and their times alone."""
    if form == "offset":
        moved = metric_arrays(_offset(points, numbers))
        return {metric: moved[metric] for metric in CORNERS}
    if form not in FORMS:
        raise ValueError(f"no correction {form}")
    values = {metric: _corner(points, metric, numbers[ANGLES[metric]]) for metric in CORNERS}
    if form == "corner_median":
        values = {metric: _calm(value, times) for metric, value in values.items()}
    return values


# ---- the measures --------------------------------------------------------------------------------


def _short(value: Any, digits: int = 3) -> float | None:
    return round(float(value), digits) if math.isfinite(value) else None


def measures(table: Table) -> Row:
    """Of the judged rows; a row without a value counts only against the coverage.

    Every value weighs the time it stands for. ``_high`` is the upper end of the 95 % interval when
    the athletes, not the pictures, are drawn again.
    """
    table = only(table, table["judged"])
    error, weight = table["error"], table["weight"]
    people, person = np.unique(table["athlete"], return_inverse=True)
    given = np.isfinite(error)
    all_weight, total = float(weight.sum()), float(weight[given].sum())
    row: Row = {
        "judged": len(error),
        "values": int(given.sum()),
        "seconds": round(all_weight, 1),
        "athletes": len(people),
        "coverage": _short(total / all_weight, 4) if all_weight else None,
    }
    names = (
        "bias", "mae", "mae_high", "p95", "over_10", "over_10_high", "worst_athlete_mae",
        "athletes_without_value",
    )  # fmt: skip
    row |= dict.fromkeys(names)
    if not given.any():
        return row
    signed, w, person = error[given], weight[given], person[given]
    size = np.abs(signed)
    order = np.argsort(size, kind="stable")
    run = np.cumsum(w[order])
    row["bias"] = _short((signed * w).sum() / total)
    row["mae"] = _short((size * w).sum() / total)
    row["p95"] = _short(size[order][np.searchsorted(run, 0.95 * run[-1] * (1 - 1e-12))])
    row["over_10"] = _short(w[size > WRONG].sum() / total, 4)
    sums = np.stack(
        [np.bincount(person, x, len(people)) for x in (w, w * size, w * (size > WRONG))]
    )
    some = sums[0] > 0
    row["worst_athlete_mae"] = _short((sums[1][some] / sums[0][some]).max())
    row["athletes_without_value"] = int((~some).sum())
    if len(people) > 1:
        draws = np.random.default_rng(SEED).multinomial(
            len(people), np.full(len(people), 1 / len(people)), DRAWS
        )
        drawn = draws @ sums.T
        drawn = drawn[drawn[:, 0] > 0]
        row["mae_high"] = _short(np.percentile(drawn[:, 1] / drawn[:, 0], 97.5))
        row["over_10_high"] = _short(np.percentile(drawn[:, 2] / drawn[:, 0], 97.5), 4)
    return row


def level(row: Row, levels: dict[str, float]) -> str:
    if row["judged"] < levels["least_judged"] or row["athletes"] < levels["least_athletes"]:
        return "too_little_data"
    if (
        not row["values"]
        or row["coverage"] < levels["least_coverage"]
        or row["mae"] > levels["mae_degrees"]
        or row["p95"] > levels["p95_degrees"]
        or row["over_10"] > levels["over_10_share"]
    ):
        return "not_met"
    sure = (
        row["mae_high"] <= levels["mae_degrees"] and row["over_10_high"] <= levels["over_10_share"]
    )
    return "met" if sure else "met_not_certain"


# ---- the gates -----------------------------------------------------------------------------------


def gates(
    table: Table, grid: dict[str, dict[str, Any]], levels: dict[str, float], most: int = 5
) -> tuple[list[Row], list[Row]]:
    """Every gate of one signal, and the best ones of one or two signals: those within the levels
    that keep the most, or, where there are none, those with the least wrong values among the ones
    that keep enough. An unknown signal keeps nothing."""
    table = only(table, table["judged"])
    size, weight = np.abs(table["error"]), table["weight"]
    given = np.isfinite(size)
    order = np.argsort(np.where(given, size, np.inf), kind="stable")
    ranked, w = np.where(given, size, 0)[order], weight[order]
    total = float(w.sum())
    if not total:
        return [], []

    single: dict[tuple[str, float | None], Any] = {("none", None): given[order]}
    for name, rule in grid.items():
        column = table[name][order]
        if not np.isfinite(column).any():
            continue
        for value in rule["values"]:
            with np.errstate(invalid="ignore"):
                keep = column >= value if rule["keep"] == "at_least" else column <= value
            single[name, value] = keep & given[order]

    def text(name: str, value: float | None) -> str:
        if value is None:
            return name
        return f"{name}{'>=' if grid[name]['keep'] == 'at_least' else '<='}{value:g}"

    def quick(gate: str, keep: Any) -> Row:
        run = np.cumsum(w * keep)
        kept = float(run[-1])
        row = {"gate": gate, "coverage": round(kept / total, 4), "mae": None, "p95": None}
        if not kept:
            return row | {"over_10": None}
        first = int(np.searchsorted(ranked, WRONG, side="right"))
        right = float(run[first - 1]) if first else 0.0
        return row | {
            "mae": _short((w * keep * ranked).sum() / kept),
            "p95": _short(ranked[np.searchsorted(run, 0.95 * kept * (1 - 1e-12))]),
            "over_10": _short(1 - right / kept, 4),
        }

    masks = {text(*key): keep for key, keep in single.items()}
    singles = [quick(gate, keep) for gate, keep in masks.items()]
    rows = list(singles)
    of_two = [key for key in single if key[1] is not None]
    for one, other in combinations(of_two, 2):
        if one[0] == other[0]:
            continue
        both = single[one] & single[other]
        if (both == single[one]).all() or (both == single[other]).all():
            continue  # one of the two does nothing
        gate = f"{text(*one)} and {text(*other)}"
        masks[gate] = both
        rows.append(quick(gate, both))

    enough = [
        row for row in rows
        if row["over_10"] is not None and row["coverage"] >= levels["least_coverage"]
    ]  # fmt: skip
    good = [
        row for row in enough
        if row["mae"] <= levels["mae_degrees"]
        and row["p95"] <= levels["p95_degrees"]
        and row["over_10"] <= levels["over_10_share"]
    ]  # fmt: skip
    best = sorted(good, key=lambda row: (-row["coverage"], row["over_10"]))
    best = best or sorted(enough, key=lambda row: (row["over_10"], -row["coverage"]))
    ranked_table = only(table, order)
    detailed: list[Row] = []
    for row in best[:most]:
        kept = np.where(masks[row["gate"]], ranked_table["error"], np.nan)
        full = measures(ranked_table | {"error": kept})
        detailed.append({"gate": row["gate"]} | full | {"level": level(full, levels)})
    return singles, detailed


# ---- fitting and choosing a correction -----------------------------------------------------------


@dataclass(slots=True)
class Case:
    video: Video
    truth: Truth
    ours: Measured


CORNER_GRID = tuple(round(0.01 * i, 2) for i in range(61))
SURE = 0.6
"""The knees bend clearly to one side; below it the clip is no source for an offset."""
BETTER = 0.02
"""Less than this share of wrong values is no reason to take more than the simplest."""
HARM = 1.0
Numbers = dict[str, float]


def _athletes(cases: Sequence[Case]) -> list[str]:
    return sorted({case.video.athlete for case in cases})


def _fit_corner(cases: Sequence[Case]) -> dict[str | None, Numbers]:
    people = _athletes(cases)
    fits: dict[str | None, Numbers] = {who: {} for who in (None, *people)}
    for angle in ("knee", "hip"):
        total = np.zeros((len(people), len(CORNER_GRID)))
        weight = np.zeros(len(people))
        for case in cases:
            who = people.index(case.video.athlete)
            for metric in (metric for metric in CORNERS if ANGLES[metric] == angle):
                true = case.truth.angles[metric]
                known = np.isfinite(true) & np.isfinite(case.ours.values[metric])
                if not known.any():
                    continue
                points = case.ours.points[known]
                for at, c in enumerate(CORNER_GRID):
                    off = np.abs(_corner(points, metric, c) - true[known])
                    total[who, at] += off.sum() / case.video.fps
                weight[who] += known.sum() / case.video.fps
        mean = total / weight[:, None]
        for who in fits:
            others = [i for i, name in enumerate(people) if name != who and weight[i]]
            fits[who][angle] = CORNER_GRID[int(np.argmin(mean[others].mean(axis=0)))]
    return fits


def _middle_weighed(values: Any, weights: Any) -> float:
    order = np.argsort(values, kind="stable")
    run = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(run, run[-1] / 2)])


def _fit_offset(cases: Sequence[Case]) -> dict[str | None, Numbers]:
    people = _athletes(cases)
    seen: dict[str, dict[str, list[Any]]] = {n: {who: [] for who in people} for n in OFFSETS}
    for case in cases:
        frame, length, sure = _frame(case.ours.points)
        if sure < SURE:
            continue
        for name, (joint, limb) in OFFSETS.items():
            ahead = name.endswith("_ahead")
            for side in SIDES:
                at = INDEX[f"{side}_{joint}"]
                off = case.truth.points[:, at] - case.ours.points[:, at]
                part = (off * frame[f"{side}_{limb}"][int(ahead)]).sum(axis=1)
                part = part / length / (sure if ahead else 1)
                part = part[np.isfinite(part)]
                seen[name][case.video.athlete].append((part, np.full(len(part), case.video.fps)))
    fits: dict[str | None, Numbers] = {who: {} for who in (None, *people)}
    for name, by_person in seen.items():
        ready: dict[str, tuple[Any, Any]] = {}
        for who, parts in by_person.items():
            if parts and sum(len(part) for part, _ in parts):
                weight = np.concatenate([1 / fps for _, fps in parts])
                ready[who] = np.concatenate([p for p, _ in parts]), weight / weight.sum()
        for who in fits:
            others = [found for name_of, found in ready.items() if name_of != who]
            values, weights = (np.concatenate(column) for column in zip(*others, strict=True))
            fits[who][name] = round(_middle_weighed(values, weights), 6)
    return fits


def fitted(cases: Sequence[Case], form: str) -> dict[str | None, Numbers]:
    """Athlete -> the numbers from all the others; ``None`` -> from everybody."""
    return _fit_offset(cases) if form == "offset" else _fit_corner(cases)


Gate = list[list[Any]]
"""[[signal, value], ...]: all of them must hold. Empty: no gate."""


def _passes(table: Table, gate: Gate, grid: dict[str, Any]) -> Any:
    keep = np.ones(len(table["error"]), dtype=bool)
    for name, value in gate:
        with np.errstate(invalid="ignore"):
            column = table[name]
            keep &= column >= value if grid[name]["keep"] == "at_least" else column <= value
    return keep


class Gates:
    """One gate for both sports, on top of what is kept today; ``without`` an athlete is quick."""

    def __init__(self, table: Table, grid: dict[str, Any], levels: dict[str, float]) -> None:
        table = only(table, table["judged"] & table["in_window"])
        self.levels = levels
        self.people, person = np.unique(table["athlete"], return_inverse=True)
        cell = person * 2 + (table["sport"] == SPORTS[1])
        size, weight = np.abs(table["error"]), table["weight"]
        given = np.isfinite(size) & table["kept"]
        size = np.where(given, size, 0)

        def by_cell(numbers: Any) -> Any:
            return np.bincount(cell, numbers, 2 * len(self.people)).reshape(-1, 2)

        self.all = by_cell(weight)
        limits = [[name, value] for name, rule in grid.items() for value in rule["values"]]
        passes = [_passes(table, [limit], grid) & given for limit in limits]
        self.gates: list[Gate] = [[], *([limit] for limit in limits)]
        masks = [given, *passes]
        for a, b in combinations(range(len(limits)), 2):
            if limits[a][0] != limits[b][0]:
                self.gates.append([limits[a], limits[b]])
                masks.append(passes[a] & passes[b])
        columns = (weight, weight * size, weight * (size > WRONG))
        self.sums = np.array([[by_cell(mask * column) for column in columns] for mask in masks])

    def without(self, athlete: str | None) -> Gate:
        others = self.people != athlete
        kept, off, wrong = np.moveaxis(self.sums[:, :, others].sum(axis=2), 1, 0)
        everything = self.all[others].sum(axis=0)
        there = everything > 0
        kept, off, wrong = kept[:, there], off[:, there], wrong[:, there]
        with np.errstate(invalid="ignore", divide="ignore"):
            coverage = (kept / everything[there]).min(axis=1)
            mae, share = (off / kept).max(axis=1), (wrong / kept).max(axis=1)
        enough = coverage >= self.levels["least_coverage"]
        good = (
            enough
            & (mae <= self.levels["mae_degrees"])
            & (share <= self.levels["over_10_share"])
        )  # fmt: skip
        if good.any():
            order = np.lexsort((share, -coverage))
            return self.gates[next(at for at in order if good[at])]
        if not enough.any():
            return []
        order = np.lexsort((-coverage, share))
        return self.gates[next(at for at in order if enough[at])]


def gate_without(
    table: Table, grid: dict[str, Any], levels: dict[str, float], athlete: str | None
) -> Gate:
    return Gates(table, grid, levels).without(athlete)


def choose(options: Sequence[Row]) -> Row:
    """The rule of the amendment. ``options`` starts with no correction and no gate."""

    def beats(new: Row, old: Row) -> bool:
        if new["cells_within"] != old["cells_within"]:
            return new["cells_within"] > old["cells_within"]
        return new["mean_over_10"] <= old["mean_over_10"] - BETTER + 1e-9

    nothing = options[0]
    best: Row | None = None
    for form in FORMS:
        for one in options:
            if one["form"] != form or one["gate"] or one["harm"]:
                continue
            if nothing["mean_over_10"] - one["mean_over_10"] < BETTER - 1e-9:
                continue
            if best is None or beats(one, best):
                best = one
    best = best or nothing
    for one in options:
        if one["form"] == best["form"] and one["gate"] and beats(one, best):
            return one
    return best


def changes(cases: Iterable[tuple[Case, dict[str, Any]]]) -> Table:
    """One row for each leg's knee and hip in a clip: how far the angle goes from its 5th to its
    95th percentile, ours minus true, over the pictures that have both."""
    rows: list[tuple[str, str, str, float, float]] = []
    for case, values in cases:
        for metric in CORNERS:
            ours, true = values[metric], case.truth.angles[metric]
            both = np.isfinite(ours) & np.isfinite(true)
            if both.sum() < 30:
                continue
            goes = [float(np.ptp(np.percentile(one[both], [5, 95]))) for one in (ours, true)]
            video = case.video
            turned = float(case.ours.signals[metric]["turned"][0])  # one value for the whole clip
            rows.append((video.sport, video.athlete, ANGLES[metric], goes[0] - goes[1], turned))
    if not rows:
        return {}
    names = ("sport", "athlete", "angle", "error", "turned")
    table = {
        name: np.array(column) for name, column in zip(names, zip(*rows, strict=True), strict=True)
    }
    return table | {"weight": np.ones(len(rows)), "judged": np.ones(len(rows), dtype=bool)}


# ---- the report ----------------------------------------------------------------------------------


def bin_names(values: Any, edges: Sequence[float]) -> Any:
    """``80-100``: from 80 up to, not with, 100. The last one takes its end as well."""
    names = np.array([f"{a:g}-{b:g}" for a, b in pairwise(edges)] + [""])
    at = np.searchsorted(edges, values, side="right") - 1
    at = np.where(values == edges[-1], len(names) - 2, at)
    return names[np.where((at < 0) | (at > len(names) - 2) | ~np.isfinite(values), -1, at)]


def _with_bins(table: Table, bins: dict[str, Any]) -> Table:
    view = bin_names(table["view"], bins["view_degrees"])
    return table | {
        "all": np.full(len(view), "all"),
        "view_bin": view,
        "size_bin": bin_names(table["size"], bins["size_share_of_picture"]),
        "view_leg": np.char.add(np.char.add(view, " "), table["leg"]),
    }


CUTS = {
    "all": "all", "view": "view_bin", "leg": "leg", "view_leg": "view_leg", "size": "size_bin",
    "setting": "setting", "fit": "fit",
}  # fmt: skip


def _rows(table: Table, levels: dict[str, float], cuts: Sequence[str]) -> list[Row]:
    """The measures by sport and angle, over ``cuts``, for what is given and what is kept today."""
    result: list[Row] = []
    for values_of in ("given", "kept_today"):
        if values_of == "given":
            these = table
        else:
            these = table | {
                "judged": table["judged"] & table["in_window"],
                "error": np.where(table["kept"], table["error"], np.nan),
            }
        for sport in SPORTS:
            in_sport = these["sport"] == sport
            wanted = [("angle", angle, cut) for angle in ("knee", "hip", "trunk") for cut in cuts]
            wanted += [("metric", m, "all") for m, a in ANGLES.items() if a != "trunk"]
            for column, angle, cut in wanted:
                here = only(these, in_sport & (these[column] == angle))
                for name in np.unique(here[CUTS[cut]]):
                    row = measures(only(here, here[CUTS[cut]] == name))
                    if row["judged"]:
                        about = {"values_of": values_of, "sport": sport, "angle": angle}
                        about |= {"by": cut, "bin": str(name)}
                        result.append(about | row | {"level": level(row, levels)})
    return result


def _space(table: Table) -> list[Row]:
    """The angle in the picture minus the one in space: what a perfect model would leave."""
    result: list[Row] = []
    known = table | {"error": table["space_error"], "judged": np.isfinite(table["space_error"])}
    for sport in SPORTS:
        for angle in ("knee", "hip", "trunk"):
            here = only(known, (known["sport"] == sport) & (known["angle"] == angle))
            for view in ("all", *np.unique(here["view_bin"])):
                row = measures(here if view == "all" else only(here, here["view_bin"] == view))
                if row["judged"]:
                    result.append({"sport": sport, "angle": angle, "view": str(view)} | row)
    return result


def _exchanges(table: Table) -> list[Row]:
    result: list[Row] = []
    knees = only(table, (table["angle"] == "knee") & table["judged"])
    for sport in SPORTS:
        here = only(knees, knees["sport"] == sport)
        if not len(here["judged"]):
            continue
        for view in ("all", *np.unique(here["view_bin"])):
            cell = here if view == "all" else only(here, here["view_bin"] == view)
            told = float(cell["weight"][cell["told"]].sum())
            wrong = np.abs(cell["error"]) > WRONG
            wrong_told = float(cell["weight"][wrong & cell["told"]].sum())
            both = float(cell["weight"][wrong & cell["exchanged"]].sum())
            swapped = float(cell["weight"][cell["exchanged"]].sum())
            result.append(
                {
                    "sport": sport,
                    "view": str(view),
                    "seconds_told": round(told / 2, 1),  # two knees a picture
                    "share_told": _short(told / cell["weight"].sum(), 4),
                    "exchanged": _short(swapped / told, 4) if told else None,
                    "of_wrong_knees_exchanged": _short(both / wrong_told, 4)
                    if wrong_told
                    else None,
                }
            )  # fmt: skip
    return result


def _outside(table: Table) -> list[Row]:
    result: list[Row] = []
    for sport in SPORTS:
        for angle in ("knee", "hip", "trunk"):
            here = only(table, (table["sport"] == sport) & (table["angle"] == angle))
            off = np.abs(here["outside_error"])
            given = np.isfinite(off)
            result.append(
                {
                    "sport": sport,
                    "angle": angle,
                    "without_truth": int((~here["judged"]).sum()),
                    "values": int(given.sum()),
                    "over_10": _short((off[given] > WRONG).mean(), 4) if given.any() else None,
                }
            )
    return result


def _by_clip(table: Table, shifts: dict[str, int | None], kind: str) -> list[Row]:
    result: list[Row] = []
    for name in np.unique(table["video"]):
        here = only(table, table["video"] == name)
        row: Row = {"model": kind, "video": str(name), "shift": shifts[str(name)]}
        row["view"] = _short(np.median(here["view"]), 1)
        for metric in ANGLES:
            found = measures(only(here, here["metric"] == metric))
            row[metric] = {key: found[key] for key in ("coverage", "bias", "mae", "over_10")}
        result.append(row)
    return result


def judge(
    data: Path, work: Path, part: str, kinds: Sequence[str]
) -> tuple[dict[str, Any], list[Row]]:
    told = criteria()
    levels, bins = told["levels"], told["bins"]
    videos = chosen(data, part)
    truths = {video.name: read_truth(data, video) for video in videos}
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "part": part,
        "criteria_sha256": hashlib.sha256(CRITERIA.read_bytes()).hexdigest(),
        "source": "synthlete",
        "videos": len(videos),
        "athletes": len({video.athlete for video in videos}),
        "complete": True,
        "missing": {},
        "problems": {},
        "without_pose": {},
    }
    blank = join([compare(video, truths[video.name], None).frames for video in videos])
    report["space"] = _space(_with_bins(blank, bins))
    lists = ("frames", "summaries", "exchanged", "outside_the_picture", "shifts")
    report |= {name: [] for name in lists}
    if part == "develop":
        report |= {"gates": [], "best_gates": []}
    clips: list[Row] = []
    for kind in kinds:
        missing: list[str] = []
        problems: dict[str, str] = {}
        without: dict[str, str] = {}
        shifts: dict[str, int | None] = {}
        frames: list[Table] = []
        summaries: list[Table] = []
        for video in videos:
            file = work / "pose" / kind / f"{video.name}.json.gz"
            if not file.is_file():
                missing.append(video.name)
                continue
            result = json.loads(gzip.decompress(file.read_bytes()))
            pose = result["pose"]
            if pose is None:
                without[video.name] = result["error"]
            try:
                sequence = None if pose is None else PoseSequence.model_validate(pose)
                found = compare(video, truths[video.name], sequence)
            except Mismatch as error:
                problems[video.name] = str(error)
                continue
            frames.append(found.frames)
            if found.summaries:
                summaries.append(found.summaries)
            shifts[video.name] = found.shift
        for name, content in (
            ("missing", missing), ("problems", problems), ("without_pose", without)
        ):  # fmt: skip
            if content:
                report[name][kind] = content
        if missing or problems:
            report["complete"] = False
        if not frames:
            continue
        table = _with_bins(join(frames), bins)
        model = {"model": kind}
        report["frames"] += [model | row for row in _rows(table, levels, tuple(CUTS))]
        if summaries:
            short = _with_bins(join(summaries), bins)
            cuts = ("all", "view", "leg")
            report["summaries"] += [model | row for row in _rows(short, levels, cuts)]
        report["exchanged"] += [model | row for row in _exchanges(table)]
        report["outside_the_picture"] += [model | row for row in _outside(table)]
        rate = {video.name: f"{video.sport} {video.fps:g} fps" for video in videos}
        counted = Counter((rate[name], shift) for name, shift in shifts.items())
        report["shifts"] += [
            model | {"videos_of": of, "pictures_late": shift, "videos": n}
            for (of, shift), n in sorted(counted.items(), key=str)
        ]
        clips += _by_clip(table, shifts, kind)
        if part == "develop":
            for sport in (*SPORTS, "both"):
                for angle in ("knee", "hip", "trunk"):
                    mask = table["angle"] == angle
                    if sport != "both":
                        mask = mask & (table["sport"] == sport)
                    about = model | {"sport": sport, "angle": angle}
                    singles, best = gates(only(table, mask), told["gates"], levels)
                    report["gates"] += [about | row for row in singles]
                    report["best_gates"] += [about | row for row in best]
    return report, clips


# ---- the report on the corrections ---------------------------------------------------------------


def load(data: Path, work: Path, part: str, kind: str) -> list[Case]:
    cases: list[Case] = []
    for video in chosen(data, part):
        file = work / "pose" / kind / f"{video.name}.json.gz"
        if not file.is_file():
            raise SystemExit(f"{kind}: no pose of {video.name}; nothing is judged on a part of it")
        pose = json.loads(gzip.decompress(file.read_bytes()))["pose"]
        sequence = None if pose is None else PoseSequence.model_validate(pose)
        truth = read_truth(data, video)
        cases.append(Case(video, truth, measure(video, len(truth.points), sequence)))
    return cases


FEW = (
    "coverage", "bias", "mae", "mae_high", "p95", "over_10", "over_10_high", "values", "athletes",
    "worst_athlete_mae",
)  # fmt: skip


def _short_row(table: Table, levels: dict[str, float]) -> Row:
    row = measures(table)
    return {name: row[name] for name in FEW} | {"level": level(row, levels)}


def _kept(table: Table, keep: Any) -> Table:
    """What reliability.py keeps today and ``keep`` too; the rest is a missing value."""
    table = only(table, table["in_window"])
    keep = keep[table.pop("row")] if "row" in table else True
    return table | {"error": np.where(table["kept"] & keep, table["error"], np.nan)}


def _cells(table: Table, levels: dict[str, float], angles: Sequence[str]) -> list[Row]:
    return [
        {"sport": sport, "angle": angle}
        | _short_row(only(table, (table["sport"] == sport) & (table["angle"] == angle)), levels)
        for sport in SPORTS
        for angle in angles
    ]


def _told_view(table: Table, edges: Sequence[float]) -> Any:
    names = np.array(["side", "slightly_turned", "half_turned", "front_or_back", "not_told"])
    known = np.isfinite(table["turned"])
    at = np.searchsorted(edges, np.where(known, table["turned"], 0), side="right") - 1
    return names[np.where(known, np.clip(at, 0, 3), 4)]


def without_front(table: Table, edges: Sequence[float]) -> Table:
    """From the front or back a leg bends towards the camera and its angle jumps."""
    return only(table, ~np.isin(_told_view(table, edges), ("front_or_back", "not_told")))


def _conditions(
    table: Table, levels: dict[str, float], edges: Sequence[float], angles: Sequence[str]
) -> list[Row]:
    """Where the levels hold, by what the app itself can tell."""
    view = _told_view(table, edges)
    leg = np.where(table["farther"] == 1, "far", np.where(table["farther"] == 0, "near", "both"))
    leg = np.where(view == "front_or_back", "both", leg)
    rows: list[Row] = []
    for sport in SPORTS:
        for angle in angles:
            here = (table["sport"] == sport) & (table["angle"] == angle)
            for a, b in sorted(set(zip(view[here].tolist(), leg[here].tolist(), strict=True))):
                cell = _short_row(only(table, here & (view == a) & (leg == b)), levels)
                for bound in ("mae_high", "over_10_high", "worst_athlete_mae"):
                    del cell[bound]  # ``level`` has used them
                rows.append({"sport": sport, "angle": angle, "view_told": a, "leg_told": b} | cell)
    return rows


def _harms(before: Table, after: Table) -> list[Row]:
    """Where a bias is small or absent: the error without and with the correction."""
    bent = 180 - before["true"]
    front = (before["view"] < FRONT) | (before["view"] > 180 - FRONT)
    places = [
        (f"{sport} {angle} below 20", (before["sport"] == sport) & (bent < 20), angle)
        for sport in SPORTS
        for angle in ("knee", "hip")
    ]
    places += [(f"{angle} from the front or back", front, angle) for angle in ("knee", "hip")]
    rows: list[Row] = []
    for name, mask, angle in places:
        mask = mask & (before["angle"] == angle)
        old, new = (measures(only(table, mask)) for table in (before, after))
        rows.append(
            {"where": name, "values": old["values"], "athletes": old["athletes"]}
            | {"before_mae": old["mae"], "after_mae": new["mae"]}
            | {"before_bias": old["bias"], "after_bias": new["bias"]}
        )
    return rows


def places(cases: Sequence[Case]) -> list[Row]:
    """Where each landmark lies from the true joint: medians in per cent of the body's height, along
    the thigh (+ towards the knee) and ahead of it; seen from 40 to 140 degrees."""
    columns: dict[str, list[Any]] = {}
    for case in cases:
        truth, ours = case.truth, case.ours.points
        size = truth.size * truth.height
        for side in SIDES:
            thigh = truth.points[:, INDEX[f"{side}_knee"]] - truth.points[:, INDEX[f"{side}_hip"]]
            along = thigh / np.linalg.norm(thigh, axis=1, keepdims=True)
            ahead = np.sign(truth.ahead)[:, None] * np.stack([along[:, 1], -along[:, 0]], 1)
            near = truth.near if side == "left" else -truth.near
            row = {
                "sport": np.full(len(size), case.video.sport),
                "leg": np.where(near > 0, "near", "far"),
                "view": truth.view,
                "bent": 180 - truth.angles[f"{side}_knee_angle"],
                "error": case.ours.values[f"{side}_knee_angle"]
                - truth.angles[f"{side}_knee_angle"],
            }
            for joint in ("hip", "knee", "ankle"):
                at = INDEX[f"{side}_{joint}"]
                off = 100 * (ours[:, at] - truth.points[:, at]) / size[:, None]
                row[f"{joint}_along"] = (off * along).sum(axis=1)
                row[f"{joint}_ahead"] = (off * ahead).sum(axis=1)
            for name, column in row.items():
                columns.setdefault(name, []).append(column)
    table = {name: np.concatenate(column) for name, column in columns.items()}
    table = only(
        table, (table["view"] >= 40) & (table["view"] <= 140) & np.isfinite(table["error"])
    )
    table["bend"] = bin_names(np.minimum(table["bent"], 139), (0, 20, 40, 60, 80, 100, 140))
    rows: list[Row] = []
    for sport in SPORTS:
        for by in ("leg", "bend"):
            for name in np.unique(table[by][table["sport"] == sport]):
                here = only(table, (table["sport"] == sport) & (table[by] == name))
                numbers = {
                    key: _short(np.median(here[key]), 1)
                    for key in here
                    if key == "error" or key.endswith(("_along", "_ahead"))
                }
                rows.append({"sport": sport, by: str(name), "pictures": len(here["bent"])})
                rows[-1] |= numbers
    return rows


def _tables(
    cases: Sequence[Case], form: str | None, fits: dict[str | None, Numbers], held_out: bool
) -> tuple[Table, Table, Table]:
    """Pictures, windows and changes with a correction; ``held_out``: each athlete's numbers come
    from the others."""
    frames: list[Table] = []
    summaries: list[Table] = []
    goes: list[tuple[Case, dict[str, Any]]] = []
    for case in cases:
        new = None
        if form is not None:
            numbers = fits[case.video.athlete if held_out else None]
            new = corrected(case.ours.points, case.ours.times, form, numbers)
        found = beside(case.video, case.truth, case.ours, new)
        frames.append(found.frames)
        if found.summaries:
            summaries.append(found.summaries)
        count = len(case.truth.points)
        at = {metric: slice(i * count, (i + 1) * count) for i, metric in enumerate(ANGLES)}
        goes.append((case, {metric: found.frames["ours"][at[metric]] for metric in CORNERS}))
    return join(frames), join(summaries), changes(goes)


def _keep(table: Table, gates_of: dict[str, dict[str, Gate]], grid: dict[str, Any]) -> Any:
    """``gates_of[angle][athlete]``; an angle without an entry has no gate."""
    keep = np.ones(len(table["error"]), dtype=bool)
    for angle, by_person in gates_of.items():
        for who, gate in by_person.items():
            here = np.flatnonzero((table["angle"] == angle) & (table["athlete"] == who))
            keep[here] = _passes(only(table, here), gate, grid)
    return keep


def _variant(
    tables: tuple[Table, Table, Table], gates_of: dict[str, dict[str, Gate]], told: dict[str, Any]
) -> Row:
    """A gate drops single pictures, so with one there is nothing new on windows and changes."""
    levels, edges = told["levels"], told["amendments"][0]["turned_bins"]
    frames, summaries, goes = tables
    keep = _keep(frames, gates_of, told["gates"])
    kept = _kept(frames | {"row": np.arange(len(frames["error"]))}, keep)
    row: Row = {"gate": bool(gates_of), "frames": _cells(kept, levels, ("knee", "hip", "trunk"))}
    if not gates_of:
        row["summaries"] = _cells(_kept(summaries, None), levels, ("knee", "hip", "trunk"))
        row["change"] = _cells(goes, levels, ("knee", "hip"))
        row["change_without_front"] = _cells(without_front(goes, edges), levels, ("knee", "hip"))
    row["conditions"] = _conditions(kept, levels, edges, ("knee", "hip"))
    return row


def _within(cells: Iterable[Row]) -> int:
    return sum(cell["level"] in ("met", "met_not_certain") for cell in cells)


def correct_develop(data: Path, work: Path, kinds: Sequence[str]) -> dict[str, Any]:
    """Every candidate with and without a gate, each athlete judged by numbers from the others."""
    told = criteria()
    levels, grid = told["levels"], told["gates"]
    models: dict[str, Any] = {}
    options: dict[tuple[str | None, bool], Row] = {
        (form, gate): {"form": form, "gate": gate, "cells_within": 0, "over": [], "harm": []}
        for form in (None, *FORMS)
        for gate in (False, True)
    }
    for kind in kinds:
        cases = load(data, work, "develop", kind)
        about: Row = {"places": places(cases), "variants": [], "numbers": {}, "gates": {}}
        models[kind] = about
        before = _tables(cases, None, {}, held_out=True)
        for form in (None, *FORMS):
            tables = before
            if form is not None:
                fits = fitted(cases, form)
                apart = [numbers for who, numbers in fits.items() if who is not None]
                about["numbers"][form] = {
                    name: {
                        "all": value,
                        "least": min(one[name] for one in apart),
                        "most": max(one[name] for one in apart),
                    }
                    for name, value in fits[None].items()
                }
                tables = _tables(cases, form, fits, held_out=True)
            harms = _harms(before[0], tables[0]) if form else []
            bad = [
                row["where"]
                for row in harms
                if row["values"] and row["after_mae"] > row["before_mae"] + HARM
            ]
            finders = {
                angle: Gates(only(tables[0], tables[0]["angle"] == angle), grid, levels)
                for angle in ("knee", "hip")
            }
            about["gates"][form or "none"] = {a: one.without(None) for a, one in finders.items()}
            for gate in (False, True):
                gates_of = {
                    angle: {who: one.without(who) for who in _athletes(cases)}
                    for angle, one in finders.items()
                }
                row = _variant(tables, gates_of if gate else {}, told)
                about["variants"].append({"form": form} | row | ({} if gate else {"harm": harms}))
                cells = [cell for cell in row["frames"] if cell["angle"] != "trunk"]
                option = options[form, gate]
                option["cells_within"] += _within(cells)
                option["over"] += [cell["over_10"] for cell in cells]
                option["harm"] += [f"{kind}: {where}" for where in bad]
    rows: list[Row] = []
    for option in options.values():
        over = option.pop("over")
        rows.append(option | {"mean_over_10": round(sum(over) / len(over), 4)})
    best = choose(rows)
    for about in models.values():  # by condition only what the choice changes
        for row in about["variants"]:
            if (row["form"], row["gate"]) != (None, False) and row["form"] != best["form"]:
                del row["conditions"]
    choice: dict[str, Any] = {
        "form": best["form"],
        "numbers": {
            kind: {name: one["all"] for name, one in about["numbers"].get(best["form"], {}).items()}
            for kind, about in models.items()
        },
        "gates": {
            kind: about["gates"][best["form"] or "none"] if best["gate"] else {}
            for kind, about in models.items()
        },
    }
    return {"judged": "leave one athlete out", "options": rows, "choice": choice, "models": models}


def correct_kept_back(data: Path, work: Path, kinds: Sequence[str]) -> dict[str, Any]:
    """The written choice beside today's values. Nothing is fitted or chosen here."""
    told = criteria()
    choice = told["amendments"][0]["choice"]
    if choice is None:
        raise SystemExit("the criteria name no choice yet: kept_back stays closed")
    if set(kinds) != set(KINDS):
        raise SystemExit("kept_back is judged once, so with every model")
    models: dict[str, Any] = {}
    for kind in kinds:
        cases = load(data, work, "kept_back", kind)
        before = _tables(cases, None, {}, held_out=False)
        after = _tables(cases, choice["form"], {None: choice["numbers"][kind]}, held_out=False)
        people = _athletes(cases)
        gates_of: dict[str, dict[str, Gate]] = {
            angle: {who: gate for who in people} for angle, gate in choice["gates"][kind].items()
        }
        models[kind] = {
            "variants": [
                {"form": form}
                | _variant(tables, gate, told)
                | ({"harm": _harms(before[0], tables[0])} if form and not gate else {})
                for form, gate, tables in (
                    (None, {}, before),
                    (choice["form"], {}, after),
                    *([(choice["form"], gates_of, after)] if gates_of else []),
                )
            ]
        }
    return {"judged": "once, with the choice of the criteria", "choice": choice, "models": models}


def show_corrections(report: dict[str, Any]) -> str:
    out = [str(option) for option in report.get("options", ())]
    out.append(f"choice {json.dumps(report['choice'])}")
    for kind, about in report["models"].items():
        for form, numbers in about.get("numbers", {}).items():
            out.append(f"{kind} {form} {json.dumps(numbers)}")
        for variant in about["variants"]:
            name = f"{kind} {variant['form'] or 'today'}{' + gate' if variant['gate'] else ''}"
            for table in ("frames", "summaries", "change", "change_without_front"):
                out += [
                    f"{name} | {table} {cell['sport']} {cell['angle']} "
                    + " ".join(f"{key}={cell[key]}" for key in FEW[:7])
                    + f" {cell['level']}"
                    for cell in variant.get(table, ())
                ]
    return "\n".join(out)


def show(report: dict[str, Any]) -> str:
    """The rows that decide, for the console."""

    def line(row: Row, *names: str) -> str:
        numbers = " ".join(
            f"{name}={row[name]}"
            for name in ("coverage", "bias", "mae", "p95", "over_10", "over_10_high", "athletes")
            if name in row
        )
        return " ".join([*(str(row[name]) for name in names), numbers, row.get("level", "")])

    out = [
        f"{report['part']}: {report['videos']} videos, {report['athletes']} athletes, "
        f"{'complete' if report['complete'] else 'NOT COMPLETE: no level is decided'}"
    ]
    for name in ("missing", "problems", "without_pose"):
        out += [f"{name} {kind}: {len(content)}" for kind, content in report[name].items()]
    out.append("\npicture minus space (a perfect model)")
    out += [line(row, "sport", "angle", "view") for row in report["space"]]
    for name in ("frames", "summaries"):
        out.append(f"\n{name}")
        out += [
            line(row, "model", "values_of", "sport", "angle", "by", "bin")
            for row in report[name]
            if row["by"] == "all" or (name == "frames" and row["by"] == "view_leg")
        ]
    out.append("\nexchanged legs")
    out += [str(row) for row in report["exchanged"] if row["view"] == "all"]
    out.append("\npictures late")
    out += [str(row) for row in report["shifts"]]
    if "gates" in report:
        out.append("\nbest gates")
        out += [line(row, "model", "sport", "angle", "gate") for row in report["best_gates"]]
    return "\n".join(out)


# ---- the poses -----------------------------------------------------------------------------------


def run_inside(names: list[str], kinds: Sequence[str]) -> int:
    """In the container: /videos, /models and /pose are all there is."""
    from app.modules.pose.model_files import resolve_model
    from app.tools.pose_spike import network_reachable

    if network_reachable():
        raise SystemExit("MediaPipe reports usage: run this with --network none")
    files = {kind: resolve_model(kind, Path("/models")) for kind in kinds}
    started, pictures = time.monotonic(), 0
    for number, name in enumerate(names):
        for kind, (spec, model) in files.items():
            target = Path("/pose") / kind / f"{name}.json.gz"
            if target.is_file():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            result = extract(Path("/videos") / f"{name}.mp4", spec, model)
            unfinished = target.with_suffix(".part")
            unfinished.write_bytes(gzip.compress(json.dumps(result).encode(), 6, mtime=0))
            unfinished.replace(target)
            pictures += len(result["pose"]["frames"]) if result["pose"] else 0
        spent = time.monotonic() - started
        each = f", {1000 * spent / pictures:.0f} ms a picture and model" if pictures else ""
        print(f"{number + 1}/{len(names)}, {spent:.0f} s{each}", flush=True)
    return 0


def run_container(args: argparse.Namespace, videos: list[Video]) -> int:
    work, models = args.work.resolve(), args.models.resolve()
    by_name = {video.name: video for video in videos}
    names = spread(list(by_name), args.limit)
    pictures = sum(by_name[name].pictures for name in names)
    stage, code = work / f"videos-{args.part}", work / f"code-{args.part}"
    command = [
        "docker", "run", "--rm", "--name", f"arty-angles-{args.part.replace('_', '-')}",
        "--pull", "never", "--network", "none",
        "--memory", args.memory, "--memory-swap", args.memory,
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--cpus", "4", "--pids-limit", "256", "--user", _user(),
        "--tmpfs", "/tmp:size=64m", "-e", "MPLCONFIGDIR=/tmp",  # noqa: S108 - in the container
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-v", f"{stage}:/videos:ro", "-v", f"{code}:/src:ro", "-v", f"{models}:/models:ro",
        "-v", f"{work / 'pose'}:/pose",
        "-w", "/src", "--entrypoint", "python", IMAGE, "-m", "tests.support.angle_eval",
        "inside", "--kinds", args.kinds,
    ]  # fmt: skip
    there = sum(
        (work / "pose" / kind / f"{name}.json.gz").is_file()
        for name in names
        for kind in args.kinds.split(",")
    )
    print(f"{len(names)} videos, {pictures} pictures, {args.kinds}; {there} results are there")
    if args.dry_run:
        print(subprocess.list2cmdline(command))
        return 0
    (work / "pose").mkdir(parents=True, exist_ok=True)
    stage.mkdir(exist_ok=True)
    for name in names:
        source, copy = by_name[name].file(args.data), stage / f"{name}.mp4"
        if not copy.is_file() or copy.stat().st_size != source.stat().st_size:
            shutil.copyfile(source, copy)
    if code.exists():
        shutil.rmtree(code)
    backend = Path(__file__).resolve().parents[2]
    shutil.copytree(backend / "app", code / "app", ignore=shutil.ignore_patterns("__pycache__"))
    support = code / "tests" / "support"
    support.mkdir(parents=True)
    for file in ("accuracy_run.py", "angle_eval.py"):
        shutil.copyfile(backend / "tests" / "support" / file, support / file)
    (code / "names.json").write_text(json.dumps(names), encoding="utf-8")
    return subprocess.run(command, check=False).returncode  # noqa: S603 - fixed arguments


def _user() -> str:
    from tests.support import accuracy_run

    return accuracy_run._user()  # pyright: ignore[reportPrivateUsage]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("step", choices=("run", "judge", "correct", "inside"))
    parser.add_argument("--data", type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--part", choices=PARTS)
    parser.add_argument("--kinds", default="lite,full")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--memory", default="2g")
    parser.add_argument("--dry-run", action="store_true", help="print the command, start nothing")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--clips", type=Path, help="also write the numbers of each video here")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    kinds = args.kinds.split(",")
    if not set(kinds) <= set(KINDS):
        parser.error(f"--kinds are of {', '.join(KINDS)}")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit is at least 1")
    if args.step == "inside":
        return run_inside(json.loads(Path("/src/names.json").read_text(encoding="utf-8")), kinds)
    if None in (args.data, args.work, args.part):
        parser.error("--data, --work and --part are needed")
    from tests.support import research_data  # not in the container

    research_data.source("synthlete")
    if research_data.in_a_checkout(args.work):
        parser.error("--work must lie outside every Git checkout")
    if args.step == "run":
        if args.models is None:
            parser.error("--models is needed")
        return run_container(args, chosen(args.data, args.part))
    if args.out is None:
        parser.error("--out is needed")
    if args.step == "correct":
        whole: dict[str, Any] = {
            "schema": "arty.angle_corrections/1",
            "source": "synthlete: rendered athletes, not real people",
            "error": "ARTY's angle minus the angle of the true joints in the same picture, degrees",
            "shares": "coverage and over_10 are shares from 0 to 1; null: nothing to measure",
            "places": "medians, degrees and % of the body's height; along: from hip to knee",
        }
        if args.out.is_file():
            whole |= json.loads(args.out.read_text(encoding="utf-8"))
        if args.part == "kept_back" and whole.get("kept_back"):
            parser.error("kept_back has been judged; it is judged once")
        find = correct_develop if args.part == "develop" else correct_kept_back
        found = find(args.data, args.work, kinds)
        digest = hashlib.sha256(CRITERIA.read_bytes()).hexdigest()
        whole[args.part] = {"criteria_sha256": digest} | found
        args.out.write_text(json.dumps(whole, separators=(",", ":")) + "\n", encoding="utf-8")
        print(show_corrections(found))
        return 0
    report, clips = judge(args.data, args.work, args.part, kinds)
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if args.clips is not None:
        args.clips.write_text(json.dumps(clips, indent=1) + "\n", encoding="utf-8")
    print(show(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
