"""How far phase times and picture angles are from optical markers: kicks and other fast movements.

    uv run --locked --extra worker python -m tests.support.kick_eval DATA GROUP OUT
        --candidate K1 --tests TESTS.json [--earlier OUT.json ...] [--develop OUT.json]
    ... python -m tests.support.kick_eval DATA GROUP OUT --phases
    ... python -m tests.support.kick_eval DATA GROUP OUT --tops ["R1 deepest" ...]

The first form answers every level of tests/evidence/SPEC-003/phases/prompt19-criteria.json for
version 1, version 2 and the engine as it is, and judges it with ``kick_levels``. ``TESTS.json`` is
its ``earlier_tests``. The other two are the runs of Prompt 18.

``DATA`` is the folder with PP<nn>/c3d/trial<n>.c3d of Zenodo 3732988 (CC BY 4.0), ``GROUP`` is
``develop`` or ``kept_back``. All definitions, with their reasons, are in
tests/evidence/SPEC-003/phases/prompt18-kicks-criteria.json. In short: the joints come from the
markers, the reference moments are taken in space at 250 Hz by code that shares nothing with
``app.modules.motion``, and the engine sees what a virtual camera would show, with an invented
trunk. The moment of the strike is the fastest ankle, not a measured contact. The output holds
numbers over the group only.

With ``--tops`` the rules for the top of the backswing are compared on the same films, by the levels
of prompt18-backswing-2-criteria.json. No rule named: version 1 and the engine as it is.
"""

import argparse
import hashlib
import json
import re
import struct
import sys
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from itertools import pairwise, product
from pathlib import Path
from statistics import fmean, median
from typing import Any, cast

import numpy as np
from app.modules.motion import analyze, phases
from app.modules.motion.domain import KickingSide, PhaseInterval
from app.modules.motion.geometry import angle_at, pixel_points
from app.modules.motion.phases import METHOD, METHOD_VERSION, PHASES, PhaseConfig, kinematics
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

from tests.support.kick_levels import KEYS, MARKS, VERSIONS, judge
from tests.support.pose_synthetic import landmarks, sequence
from tests.support.research_data import EVIDENCE, allow, over_people

CRITERIA = EVIDENCE / "phases/prompt18-kicks-criteria.json"
INTEL = 84
MARKERS = tuple(
    ["LASIS", "RASIS", "LPSIS", "RPSIS"]
    + [f"{letter}{spot}" for letter in "LR" for spot in ("LEK", "MEK", "LM", "MM")]
)


class C3dError(ValueError):
    """The file is not a C3D file that this reader reads rightly."""


def _parameters(data: bytes, start: int) -> dict[tuple[str, str], tuple[int, list[int], bytes]]:
    """(group, name) -> kind, dimensions, raw values."""
    if data[start + 3] != INTEL:
        raise C3dError("only files written in Intel order are read")
    end = min(start + data[start + 2] * 512, len(data))
    groups: dict[int, str] = {}
    found: dict[tuple[int, str], tuple[int, list[int], bytes]] = {}
    at = start + 4
    while at + 2 <= end:
        length, group = struct.unpack_from("<bb", data, at)
        if length == 0 or group == 0:
            break
        name = data[at + 2 : at + 2 + abs(length)].decode("latin-1").upper()
        here = at + 2 + abs(length)
        (offset,) = struct.unpack_from("<h", data, here)
        if group < 0:
            groups[-group] = name
        else:
            kind, count = struct.unpack_from("<bB", data, here + 2)
            dims = list(data[here + 4 : here + 4 + count])
            size = abs(kind) * int(np.prod(dims)) if dims else abs(kind)
            found[group, name] = (kind, dims, data[here + 4 + count : here + 4 + count + size])
        if offset == 0:
            break
        at = here + offset
    return {(groups.get(group, ""), name): value for (group, name), value in found.items()}


def read_c3d(data: bytes) -> tuple[float, dict[str, Any]]:
    """Samples a second, and marker name -> (frames, 3) in mm with NaN where the marker is lost."""
    try:
        return _read_c3d(data)
    except (struct.error, IndexError, KeyError) as error:
        raise C3dError("the file ends early or lacks a needed parameter") from error


def _read_c3d(data: bytes) -> tuple[float, dict[str, Any]]:
    if data[1] != 0x50:
        raise C3dError("not a C3D file")
    points, analog, first, last = struct.unpack_from("<4H", data, 2)
    (scale,) = struct.unpack_from("<f", data, 12)
    (block,) = struct.unpack_from("<H", data, 16)
    (rate,) = struct.unpack_from("<f", data, 20)
    if not rate > 0 or not block or last < first:
        raise C3dError("no usable rate, data block or frame count")
    parameters = _parameters(data, (data[0] - 1) * 512)
    if parameters["POINT", "UNITS"][2].decode("latin-1").strip() != "mm":
        raise C3dError("the unit is not mm")
    _, (width, count), text = parameters["POINT", "LABELS"]
    names = [
        text[i * width : (i + 1) * width].decode("latin-1").strip()
        for i in range(min(count, points))
    ]
    kind = np.dtype("<f4" if scale < 0 else "<i2")
    frames = last - first + 1
    shape = (frames, 4 * points + analog)
    start = (block - 1) * 512
    if len(data) < start + shape[0] * shape[1] * kind.itemsize:
        raise C3dError("the file ends before its last frame")
    values = np.frombuffer(data, kind, shape[0] * shape[1], start).reshape(shape)
    rows = values[:, : 4 * points].reshape(frames, points, 4)
    places = rows[:, :, :3].astype(float) * (1.0 if scale < 0 else scale)
    places[(rows[:, :, 3] < 0) | (places == 0).all(axis=2)] = np.nan
    return float(rate), {name: places[:, i] for i, name in enumerate(names)}


# --- the body from its markers, and the reference moments in space ------------------------------

SIDES = ("left", "right")
FILL_S = 0.040  # the longest gap that is filled
HALF = 5  # samples on each side in the local cubic: 44 ms at 250 Hz
TURN_DEG = 15.0  # a knee that comes back by this much began another movement
NEAR_DEG = 5.0
ONSET_S = 1.0
SETTLE_RATIO, SETTLE_S, PEAK_S = 0.3, 0.1, 0.1
RUN_S, RUN_GAP_S = 0.3, 0.5
STANDING_RATIO = 0.5
TRUNK = 0.587  # shoulder to hip, in lengths of thigh and shank together
BREADTH = 0.527  # between the shoulders, in the same unit


@dataclass(frozen=True, slots=True)
class Body:
    rate: float
    joints: dict[str, Any]  # mm, (samples, 3)
    pelvis_up: Any
    pelvis_front: Any
    leg: float  # thigh and shank in mm

    @property
    def torso(self) -> float:
        return TRUNK * self.leg


@dataclass(frozen=True, slots=True)
class Moments:
    """Seconds after the first sample; None is not seen in the recording."""

    side: str
    strike_s: float
    clear: bool
    top_s: float | None
    top_last_s: float | None
    onset_s: float | None
    onset_last_s: float | None
    hips_moving_s: float | None
    settled_s: float | None
    top_speed_share: float | None  # ankle against its hip, of its largest near the strike
    top_last_speed_share: float | None


def _filled(places: Any, longest: int) -> Any:
    known = np.flatnonzero(np.isfinite(places[:, 0]))
    result = places.copy()
    for before, after in pairwise(known):
        if 1 < after - before <= longest + 1:
            part = np.arange(1, after - before)[:, None] / (after - before)
            result[before + 1 : after] = places[before] * (1 - part) + places[after] * part
    return result


def _unit(vectors: Any) -> Any:
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


def body_of(markers: dict[str, Any], rate: float) -> Body:
    seen = {name: _filled(markers[name], round(FILL_S * rate)) for name in MARKERS}
    front = (seen["LASIS"] + seen["RASIS"]) / 2
    back = (seen["LPSIS"] + seen["RPSIS"]) / 2
    to_right = _unit(seen["RASIS"] - seen["LASIS"])
    up = _unit(np.cross(to_right, front - back))
    ahead = np.cross(up, to_right)
    width = np.nanmedian(np.linalg.norm(seen["RASIS"] - seen["LASIS"], axis=1))
    depth = np.nanmedian(np.linalg.norm(front - back, axis=1))
    hips = front + (-0.24 * depth - 9.9) * ahead + (-0.30 * width - 10.9) * up
    aside = (0.33 * width + 7.3) * to_right
    joints = {"left_hip": hips - aside, "right_hip": hips + aside}
    for side in SIDES:
        letter = side[0].upper()
        joints[f"{side}_knee"] = (seen[f"{letter}LEK"] + seen[f"{letter}MEK"]) / 2
        joints[f"{side}_ankle"] = (seen[f"{letter}LM"] + seen[f"{letter}MM"]) / 2
    legs = [
        np.nanmedian(np.linalg.norm(joints[f"{s}_{a}"] - joints[f"{s}_{b}"], axis=1))
        for s in SIDES
        for a, b in (("hip", "knee"), ("knee", "ankle"))
    ]
    return Body(rate, joints, up, ahead, float(np.sum(legs)) / 2)


def _local_cubic(values: Any, rate: float) -> tuple[Any, Any]:
    """Place and velocity from a cubic through the samples around each one; NaN at the ends."""
    t = np.arange(-HALF, HALF + 1) / rate
    fit = np.linalg.pinv(np.stack([t**0, t, t**2, t**3], axis=1))
    place, velocity = np.full(values.shape, np.nan), np.full(values.shape, np.nan)
    if len(values) > 2 * HALF:
        around = np.lib.stride_tricks.sliding_window_view(values, 2 * HALF + 1, axis=0)
        place[HALF:-HALF], velocity[HALF:-HALF] = around @ fit[0], around @ fit[1]
    return place, velocity


def angle_in_space(a: Any, b: Any, c: Any) -> Any:
    """Degrees at ``b``; 180 is straight."""
    first, second = _unit(a - b), _unit(c - b)
    return np.degrees(
        np.arctan2(
            np.linalg.norm(np.cross(first, second), axis=-1), np.sum(first * second, axis=-1)
        )
    )


def fastest(body: Body, *, against_hip: bool) -> tuple[str, int]:
    """The leg whose ankle is fastest and the sample where it is."""
    peaks = {}
    for side in SIDES:
        path = body.joints[f"{side}_ankle"]
        if against_hip:
            path = path - body.joints[f"{side}_hip"]
        speed = np.linalg.norm(_local_cubic(path, body.rate)[1], axis=1)
        at = int(np.nanargmax(speed))
        peaks[side] = (float(speed[at]), at)
    side = max(SIDES, key=lambda name: peaks[name][0])
    return side, peaks[side][1]


def _turned(angle: Any, start: int, stop: int, sign: int) -> tuple[int, int, bool] | None:
    """Going back from ``start`` to ``stop``: the largest of ``sign * angle``, the last sample
    within 5 degrees of it, and whether the angle came back by 15 degrees before it."""
    values = sign * angle
    best = start
    ended = False
    at = start
    for at in range(start, stop - 1, -1):
        if not np.isfinite(values[at]):
            return None
        if values[at] > values[best]:
            best = at
        if values[at] < values[best] - TURN_DEG:
            ended = True
            break
    near = np.flatnonzero(values[at : start + 1] >= values[best] - NEAR_DEG)
    return best, at + int(near[-1]), ended


def _runs(flags: Any) -> list[tuple[int, int]]:
    """First and last sample of every run of True."""
    edges = np.flatnonzero(np.diff(np.concatenate([[False], flags, [False]]).astype(int)))
    return [(int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2], strict=True)]


def moments(body: Body) -> Moments:
    rate = body.rate
    side, strike = fastest(body, against_hip=False)
    other = "right" if side == "left" else "left"
    place, velocity = {}, {}
    for name, path in body.joints.items():
        place[name], velocity[name] = _local_cubic(path, rate)
    knee = angle_in_space(*(place[f"{side}_{joint}"] for joint in ("hip", "knee", "ankle")))
    own, theirs = (
        float(np.linalg.norm(velocity[f"{name}_ankle"][strike])) for name in (side, other)
    )
    top = _turned(knee, strike, HALF, -1)
    if top is not None and not top[2]:
        top = None
    onset = None
    if top is not None:
        first = max(HALF, top[0] - round(ONSET_S * rate))
        onset = _turned(knee, top[0], first, 1)
        if onset is not None and first == HALF and not onset[2] and onset[0] <= 2 * HALF:
            onset = None  # straightest where the recording begins: it was not seen to turn
    hips_moving = None
    if onset is not None:
        middle = (velocity["left_hip"] + velocity["right_hip"]) / 2
        going = np.linalg.norm(middle[:, :2], axis=1) >= body.torso
        for a, b in _runs(going[: onset[0] + 1]):
            if b - a >= RUN_S * rate and onset[0] - b <= RUN_GAP_S * rate:
                before = a > HALF and np.isfinite(middle[a - 1, 0])
                hips_moving = a / rate if before else None
    relative = np.linalg.norm(velocity[f"{side}_ankle"] - velocity[f"{side}_hip"], axis=1)
    reach = round(PEAK_S * rate)
    largest = float(np.nanmax(relative[max(0, strike - reach) : strike + reach + 1]))
    limit = SETTLE_RATIO * largest
    slow = [a for a, b in _runs(relative[strike:] < limit) if b - a >= SETTLE_S * rate]
    known = np.isfinite(relative[strike : strike + (slow[0] if slow else 0) + 1]).all()
    return Moments(
        side=side,
        strike_s=strike / rate,
        clear=top is not None and theirs < STANDING_RATIO * own,
        top_s=None if top is None else top[0] / rate,
        top_last_s=None if top is None else top[1] / rate,
        onset_s=None if onset is None else onset[0] / rate,
        onset_last_s=None if onset is None else onset[1] / rate,
        hips_moving_s=hips_moving,
        settled_s=(strike + slow[0]) / rate if slow and known else None,
        top_speed_share=None if top is None else round(float(relative[top[0]]) / largest, 6),
        top_last_speed_share=None if top is None else round(float(relative[top[1]]) / largest, 6),
    )


# --- what a virtual camera shows of it, and what the engine says to that -------------------------

WIDTH, HEIGHT = 1920, 1080
FOCAL_PX = 1440.0
AWAY_MM, CAMERA_MM = 8000.0, 1200.0
UP = np.array([0.0, 0.0, 1.0])
VIEWS = {"side": 90.0, "diagonal": 45.0, "front": 0.0}  # degrees from straight ahead
TRUNKS = ("base", "vertical", "with_pelvis", "short", "long")
QUARTERS = 4


@dataclass(frozen=True, slots=True)
class Camera:
    """Upright, standing still, its axis level."""

    place: Any
    ahead: Any

    @classmethod
    def towards(cls, target: Any, zero: Any, view: str, side: str) -> Camera:
        """``zero`` is where the body goes or faces; ``side`` is the leg the camera stands on."""
        way = _unit(np.array([zero[0], zero[1], 0.0]))
        left = np.cross(UP, way)
        angle = np.radians(VIEWS[view])
        out = np.cos(angle) * way + np.sin(angle) * (left if side == "left" else -left)
        place = np.array([target[0], target[1], 0.0]) + AWAY_MM * out + CAMERA_MM * UP
        return cls(place, -out)

    @classmethod
    def for_kick(cls, body: Body, truth: Moments, view: str) -> Camera:
        """Zero is where the kicking ankle goes along the floor at the strike."""
        at = round(truth.strike_s * body.rate)
        way = _local_cubic(body.joints[f"{truth.side}_ankle"], body.rate)[1][at]
        return cls.towards(_hips(body)[at], way, view, truth.side)

    @classmethod
    def for_movement(cls, body: Body, at: int, side: str, view: str) -> Camera:
        """Zero is where the pelvis faces at sample ``at``."""
        return cls.towards(_hips(body)[at], body.pelvis_front[at], view, side)

    def picture(self, places: Any) -> Any:
        """Pixels, NaN for what is less than half a metre in front of the camera."""
        ray = places - self.place
        depth = ray @ self.ahead
        depth = np.where(depth > 500, depth, np.nan)
        across = ray @ np.cross(self.ahead, UP)
        return np.stack(
            [WIDTH / 2 + FOCAL_PX * across / depth, HEIGHT / 2 - FOCAL_PX * ray[:, 2] / depth],
            axis=1,
        )


@dataclass(frozen=True, slots=True)
class Setting:
    fps: int
    quarter: int  # the first picture is this many quarters of a frame after the first sample
    noise: float  # torso lengths of the picture
    trunk: str = "base"


@dataclass(frozen=True, slots=True)
class Film:
    pose: PoseSequence
    start_s: float  # of the first picture, after the first sample
    fps: int


@dataclass(frozen=True, slots=True)
class Seen:
    """What the engine says; seconds after the first sample of the recording."""

    side: str | None
    mark_s: float | None  # None: the moved mark lies outside the clip
    phases: frozenset[str]
    reason: str | None  # of the swing, when there is none
    top_s: float | None
    onset_s: float | None
    hips_moving_s: float | None
    settled_s: float | None


def _hips(body: Body) -> Any:
    return (body.joints["left_hip"] + body.joints["right_hip"]) / 2


def shoulders(body: Body, trunk: str) -> dict[str, Any]:
    """Invented: no marker lies above the pelvis."""
    direction = {
        "vertical": np.broadcast_to(UP, body.pelvis_up.shape),
        "with_pelvis": body.pelvis_up,
    }.get(trunk, _unit(body.pelvis_up + UP))
    length = TRUNK * body.leg * {"short": 0.9, "long": 1.1}.get(trunk, 1.0)
    middle = _hips(body) + length * direction
    to_right = _unit(body.joints["right_hip"] - body.joints["left_hip"])
    half = BREADTH * body.leg / 2 * to_right
    return {"left": middle - half, "right": middle + half}


def _at_times(path: Any, rate: float, times: Any) -> Any:
    """On the straight line between two samples; missing when one of them is."""
    place = times * rate
    before = np.minimum(np.floor(place + 1e-9).astype(int), len(path) - 1)
    after = np.minimum(before + 1, len(path) - 1)
    part = np.clip(place - before, 0, 1)[:, None]
    return np.where(part < 1e-9, path[before], path[before] * (1 - part) + path[after] * part)


def film(body: Body, camera: Camera, setting: Setting, seed: int | list[int]) -> Film:
    start = setting.quarter / QUARTERS / setting.fps
    last = (len(body.pelvis_up) - 1) / body.rate
    count = int(np.floor((last - start) * setting.fps + 1e-9)) + 1
    times = start + np.arange(count) / setting.fps
    paths = dict(body.joints)
    paths |= {f"{side}_shoulder": path for side, path in shoulders(body, setting.trunk).items()}
    pixels = {
        name: camera.picture(_at_times(path, body.rate, times)) for name, path in paths.items()
    }
    spans = [
        np.linalg.norm(pixels[f"{side}_shoulder"] - pixels[f"{side}_hip"], axis=1) for side in SIDES
    ]
    known = np.concatenate(spans)
    known = known[np.isfinite(known)]
    torso = float(np.median(known)) if known.size else 0.0
    random = np.random.default_rng(seed)
    people = []
    for name in sorted(pixels):
        pixels[name] = pixels[name] + random.normal(0, 1, (count, 2)) * setting.noise * torso
    for i in range(count):
        shown = {
            name: (float(path[i, 0]), float(path[i, 1]))
            for name, path in pixels.items()
            if 0 <= path[i, 0] < WIDTH and 0 <= path[i, 1] < HEIGHT
        }
        people.append([landmarks(shown, WIDTH, HEIGHT)])
    pts = [round(i * 1000 / setting.fps) for i in range(count)]
    return Film(sequence(people, pts, width=WIDTH, height=HEIGHT), start, setting.fps)


def ask(
    shot: Film, mark_s: float, foot: str | None, moved: int, config: PhaseConfig | None = None
) -> Seen:
    """The engine's answer with a mark ``moved`` pictures from the one nearest to ``mark_s``."""
    at = round((mark_s - shot.start_s) * shot.fps) + moved
    if not 0 <= at < len(shot.pose.frames):
        return Seen(None, None, frozenset(), "mark_outside_clip", None, None, None, None)
    mark = shot.pose.frames[at].pts_ms
    given: Any = foot
    motion = analyze.analyze_clip(
        shot.pose, dominant_foot=given, contact_pts_ms=mark, config=config
    )
    phases = {phase.phase_id: phase for phase in motion.phases if phase.status == "observed"}
    reasons = {phase.phase_id: phase.reason for phase in motion.phases}

    def second(ms: int | None) -> float | None:
        return None if ms is None else shot.start_s + ms / 1000

    prepared, swing = phases.get("preparation"), phases.get("swing")
    follow, approach = phases.get("follow_through"), phases.get("approach")
    slowed = follow is not None and follow.end_event == "ankle_slowed"
    top = swing.start_pts_ms if swing else prepared.end_pts_ms if prepared else None
    return Seen(
        side=None if motion.kicking_side.reason else motion.kicking_side.side,
        mark_s=second(mark),
        phases=frozenset(phases),
        reason=reasons["swing"],
        top_s=second(top),
        onset_s=second(prepared.start_pts_ms if prepared else None),
        hips_moving_s=second(approach.start_pts_ms if approach else None),
        settled_s=second(follow.end_pts_ms if follow and slowed else None),
    )


# --- the group ----------------------------------------------------------------------------------

DEVELOP = 5
SALT = "arty-kicks-split-1:"
MOVEMENTS = ("run_faster", "run_slower", "turn_180", "cut_90", "jump", "kick")
BASE_NOISE = 0.01
LEAST_FOR_P90 = 5  # values of one person
MOMENTS = {  # reference moment -> the engine's moment
    "hips_moving": ("hips_moving_s", "hips_moving_s"),
    "knee_flexion_onset": ("onset_s", "onset_s"),
    "knee_flexion_onset_as_the_engine_says_it": ("onset_last_s", "onset_s"),
    "max_knee_flexion": ("top_s", "top_s"),
    "max_knee_flexion_as_version_1_said_it": ("top_last_s", "top_s"),
    "ankle_slowed": ("settled_s", "settled_s"),
}


@dataclass(frozen=True, slots=True)
class Grid:
    views: tuple[str, ...] = ("side", "diagonal", "front")
    rates: tuple[int, ...] = (30, 60)
    quarters: tuple[int, ...] = (0, 1, 2, 3)
    noises: tuple[float, ...] = (0.0, 0.01, 0.03)
    offsets: tuple[int, ...] = (-5, -3, -2, -1, 0, 1, 2, 3, 5)
    trunks: tuple[str, ...] = TRUNKS[1:]
    changed: tuple[str, ...] = ()  # names in CHANGED: a question to the engine, not a proposal


CHANGED = {
    "a foot may travel while the knee stays bent (same_place off)": PhaseConfig(same_place=1e6),
    "a bend ends 1 degree after its extreme, not 5": PhaseConfig(knee_tolerance_deg=1.0),
}


Values = dict[tuple[str, ...], list[float | None]]


def split(names: Sequence[str], *, kept_back: bool = False) -> list[str]:
    """By the hash of the number, so that nobody chose who is in which part."""
    ordered = sorted(names, key=lambda n: hashlib.sha256((SALT + n).encode()).hexdigest())
    return sorted(ordered[DEVELOP:] if kept_back else ordered[:DEVELOP])


def trimmed(markers: dict[str, Any]) -> dict[str, Any]:
    """From the first to the last sample with every needed marker, as the authors do."""
    seen = np.all([np.isfinite(markers[name][:, 0]) for name in MARKERS], axis=0)
    known = np.flatnonzero(seen)
    if known.size < 2:
        raise C3dError("the needed markers are never seen together")
    return {name: markers[name][known[0] : known[-1] + 1] for name in MARKERS}


def read_person(folder: Path) -> dict[int, Body]:
    bodies = {}
    for trial in range(1, 3 * len(MOVEMENTS) + 1):
        path = folder / "c3d" / f"trial{trial}.c3d"
        if path.is_file():
            rate, markers = read_c3d(path.read_bytes())
            bodies[trial] = body_of(trimmed(markers), rate)
    return bodies


def _in_ms(engine: float | None, truth: float | None) -> float | None:
    return None if engine is None or truth is None else (engine - truth) * 1000


def _kick(body: Body, trial: int, grid: Grid, values: Values) -> None:
    truth = moments(body)
    put = values.setdefault
    put(("reference", "kick", "clear"), []).append(float(truth.clear))
    if not truth.clear:
        return
    for name, (moment, _) in MOMENTS.items():
        found = getattr(truth, moment)
        put(("reference", "kick", "seen", name), []).append(float(found is not None))
        put(("reference", "kick", "ms_before_the_strike", name), []).append(
            _in_ms(truth.strike_s, found)
        )
    for name in ("top_speed_share", "top_last_speed_share"):
        put(("reference", "kick", name), []).append(getattr(truth, name))
    looks = [(noise, "base") for noise in grid.noises] + [(BASE_NOISE, t) for t in grid.trunks]
    for view, fps, quarter in product(grid.views, grid.rates, grid.quarters):
        camera = Camera.for_kick(body, truth, view)
        for number, (noise, trunk) in enumerate(looks):
            seed = [trial, list(VIEWS).index(view), fps, quarter, number]
            shot = film(body, camera, Setting(fps, quarter, noise, trunk), seed)
            offsets = grid.offsets if (noise, trunk) == (BASE_NOISE, "base") else (0,)
            for moved in offsets:
                seen = ask(shot, truth.strike_s, truth.side, moved)
                heads = []
                if moved == 0 and trunk == "base":
                    heads.append(("a_mark_at_the_strike", f"{view} {fps} fps noise {noise}"))
                if moved == 0 and noise == BASE_NOISE:
                    heads.append(("a_other_trunks", trunk, f"{view} {fps} fps"))
                if len(offsets) > 1:
                    heads.append(("b_mark_moved", f"{view} {fps} fps", str(moved)))
                for head in heads:
                    _answer(seen, truth, head, values)
            if trunk == "base":
                free = ask(shot, truth.strike_s, None, 0)
                head = ("a_mark_at_the_strike", f"{view} {fps} fps noise {noise}")
                put((*head, "kicking_side_right"), []).append(float(free.side == truth.side))
                put((*head, "kicking_side_wrong"), []).append(
                    float(free.side not in (None, truth.side))
                )
                for name in grid.changed if noise == BASE_NOISE else ():
                    seen = ask(shot, truth.strike_s, truth.side, 0, CHANGED[name])
                    _answer(seen, truth, ("engine_changed", name, f"{view} {fps} fps"), values)
            if trunk == "base" and noise == BASE_NOISE:
                _speeds(shot, ("e_speeds", "kick", f"{view} {fps} fps"), values)
            if trunk == "base" and noise == 0 and fps == max(grid.rates):
                _angles(body, shot, truth, ("d_angles", view), values)


def _answer(seen: Seen, truth: Moments, head: tuple[str, ...], values: Values) -> None:
    put = values.setdefault
    for phase in PHASES:
        put((*head, phase), []).append(float(phase in seen.phases))
    put((*head, "why_no_swing", seen.reason or "swing given"), []).append(1.0)
    for name, (moment, answer) in MOMENTS.items():
        put((*head, "errors_ms", name), []).append(
            _in_ms(getattr(seen, answer), getattr(truth, moment))
        )


def _speeds(shot: Film, head: tuple[str, ...], values: Values) -> None:
    speeds = kinematics(shot.pose, pixel_points(shot.pose), PhaseConfig()).ankle_speed
    known = [float(np.nanmax(v)) for v in speeds.values() if np.isfinite(v).any()]
    peak = max(known) if known else None
    put = values.setdefault
    put((*head, "largest_torsos_a_second"), []).append(peak)
    for limit in (6, 10):
        put((*head, f"share_at_{limit}_or_more"), []).append(
            None if peak is None else float(peak >= limit)
        )


def _angles(body: Body, shot: Film, truth: Moments, head: tuple[str, ...], values: Values) -> None:
    """Picture minus space at the picture nearest to each reference moment."""
    side = truth.side
    points = pixel_points(shot.pose)
    trunk = shoulders(body, "base")[side]
    leg = [body.joints[f"{side}_{joint}"] for joint in ("hip", "knee", "ankle")]
    chains = {"knee": leg, "hip_with_invented_trunk": [trunk, *leg[:2]]}
    names = {
        "knee": ("hip", "knee", "ankle"),
        "hip_with_invented_trunk": ("shoulder", "hip", "knee"),
    }
    at_moments = {
        "knee_flexion_onset": truth.onset_s,
        "max_knee_flexion": truth.top_s,
        "strike": truth.strike_s,
        "ankle_slowed": truth.settled_s,
    }
    for moment, second in at_moments.items():
        if second is None:
            continue
        frame = round((second - shot.start_s) * shot.fps)
        if not 0 <= frame < len(points):
            continue
        times = np.array([shot.start_s + frame / shot.fps])
        for angle, chain in chains.items():
            space = float(angle_in_space(*(_at_times(p, body.rate, times) for p in chain))[0])
            shown = float(angle_at(*(points[frame, INDEX[f"{side}_{n}"]] for n in names[angle])))
            different = shown - space if np.isfinite(shown) and np.isfinite(space) else None
            values.setdefault((*head, angle, moment), []).append(different)


def _movement(body: Body, trial: int, name: str, grid: Grid, values: Values) -> None:
    side, at = fastest(body, against_hip=True)
    put = values.setdefault
    for view, fps, quarter in product(grid.views, grid.rates, grid.quarters):
        camera = Camera.for_movement(body, at, side, view)
        seed = [trial, list(VIEWS).index(view), fps, quarter, 0]
        shot = film(body, camera, Setting(fps, quarter, BASE_NOISE), seed)
        for foot, head in (
            (side, ("c_other_movements", name, f"{view} {fps} fps")),
            (None, ("c_other_movements_no_foot_given", name, f"{view} {fps} fps")),
        ):
            seen = ask(shot, at / body.rate, foot, 0)
            called = bool(seen.phases & {"swing", "follow_through"})
            put((*head, "called_a_kick"), []).append(float(called))
            put((*head, "with_a_swing"), []).append(float("swing" in seen.phases))
            put((*head, "why_no_swing", seen.reason or "swing given"), []).append(1.0)
        _speeds(shot, ("e_speeds", name, f"{view} {fps} fps"), values)


def one_person(bodies: dict[int, Body], grid: Grid) -> Values:
    """Everything about one person. It stays in memory."""
    values: Values = {}
    for trial, body in sorted(bodies.items()):
        name = MOVEMENTS[(trial - 1) // 3]
        if name == "kick":
            _kick(body, trial, grid, values)
        else:
            _movement(body, trial, name, grid, values)
    return values


def _known(values: Sequence[float | None]) -> list[float]:
    return [v for v in values if v is not None and np.isfinite(v)]


def _spread(people: Sequence[Sequence[float | None]]) -> dict[str, Any]:
    """Of signed differences: each person's own median, size and P90, then the group's."""
    known = [_known(one) for one in people]
    return {
        "median": over_people([median(one) if one else None for one in known], 1),
        "median_abs": over_people([median(map(abs, one)) if one else None for one in known], 1),
        "p90_abs_within_a_person": over_people(
            [
                float(np.percentile(np.abs(one), 90)) if len(one) >= LEAST_FOR_P90 else None
                for one in known
            ],
            1,
        ),
        "share_given": over_people(
            [len(k) / len(p) if p else None for k, p in zip(known, people, strict=True)]
        ),
    }


def over_the_group(people: Sequence[Values]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in sorted({key for one in people for key in one}):
        each = [one.get(key, []) for one in people]
        if "why_no_swing" in key:
            totals = [sum(len(v) for k, v in one.items() if k[:-1] == key[:-1]) for one in people]
            row: Any = over_people(
                [len(v) / n if n else None for v, n in zip(each, totals, strict=True)]
            )["mean"]
        elif "errors_ms" in key or key[0] == "d_angles" or "ms_before_the_strike" in key:
            row = _spread(each)
        elif key[-1] == "largest_torsos_a_second":
            row = over_people([median(k) if (k := _known(v)) else None for v in each], 2)
        else:
            row = over_people([fmean(k) if (k := _known(v)) else None for v in each])
        node = result
        for part in key[:-1]:
            node = node.setdefault(part, {})
        node[key[-1]] = row
    return result


def measure(
    people: Sequence[dict[int, Body]], grid: Grid | None = None, workers: int = 1
) -> dict[str, Any]:
    grids = [grid or Grid()] * len(people)
    if workers == 1:
        return over_the_group([one_person(*job) for job in zip(people, grids, strict=True)])
    with ProcessPoolExecutor(workers) as pool:
        return over_the_group(list(pool.map(one_person, people, grids)))


def verdicts(result: dict[str, Any]) -> dict[str, dict[str, bool | None]]:
    """The levels of the criteria file, case by case; None where fewer than 5 people count."""

    def least(row: dict[str, Any], limit: float) -> bool | None:
        return None if row["mean"] is None else row["mean"] >= limit

    def most(value: float | None, limit: float) -> bool | None:
        return None if value is None else value <= limit

    def boundary(row: dict[str, Any]) -> bool | None:
        size, p90 = row["median_abs"]["median"], row["p90_abs_within_a_person"]["median"]
        if None in (size, p90):
            return None
        return size <= 67 and p90 <= 100

    found: dict[str, dict[str, bool | None]] = {}
    for case, row in result["a_mark_at_the_strike"].items():
        found.setdefault("phases_found", {})[case] = least(row["swing"], 0.8)
        found.setdefault("kicking_side", {})[case] = least(row["kicking_side_right"], 0.95)
        for name, error in row["errors_ms"].items():
            found.setdefault("boundary", {})[f"{case}: {name}"] = boundary(error)
    for case, offsets in result["b_mark_moved"].items():
        still = offsets["0"]["swing"]["mean"]
        for moved, row in offsets.items():
            if moved == "0":
                continue
            share, top = row["swing"]["mean"], boundary(row["errors_ms"]["max_knee_flexion"])
            met = None if None in (still, share) else round(still - share, 6) <= 0.1
            found.setdefault("mark_tolerance", {})[f"{case}: {moved}"] = met and top
    for movement, cases in result["c_other_movements"].items():
        for case, row in cases.items():
            found.setdefault("not_a_kick", {})[f"{movement}: {case}"] = most(
                row["called_a_kick"]["mean"], 0.1
            )
    for view, angles in result["d_angles"].items():
        for angle, at_moments in angles.items():
            for moment, row in at_moments.items():
                found.setdefault("angle", {})[f"{view}: {angle}: {moment}"] = most(
                    row["median_abs"]["median"], 10
                )
    for movement, cases in result["e_speeds"].items():
        for case, row in cases.items():
            share = row["share_at_10_or_more"]
            if movement != "kick":
                found.setdefault("speeds_others_stay_below_10", {})[f"{movement}: {case}"] = most(
                    share["mean"], 0.1
                )
            elif case.startswith("side"):
                found.setdefault("speeds_kicks_reach_10", {})[case] = least(share, 0.95)
    return found


# --- which rule finds the top of the backswing ---------------------------------------------------

BACKSWING_CRITERIA = CRITERIA.with_name("prompt18-backswing-2-criteria.json")
HARM_MS = 100.0
NEAR_MARKS = (-2, -1, 0, 1, 2)


@dataclass(frozen=True, slots=True)
class TopRule:
    """What differs between the rules that were tried; the defaults are kick_leg_speed 1."""

    wait_ms: int = 0  # a foot that travels while the knee stays bent counts from here on back
    plateau_deg: float = 5.0  # and for as long as the knee stays this near its deepest bend
    deepest_before_burst: bool = False  # ask the deepest frame, not the last near it
    report_deepest: bool = False


VERSION_1 = "version 1"
ENGINE = "engine"  # app.modules.motion as it is
TOP_RULES = {
    VERSION_1: TopRule(),
    "A100": TopRule(wait_ms=100),
    "A67": TopRule(wait_ms=67),
    "K1": TopRule(plateau_deg=1.0),
    "R1 last": TopRule(wait_ms=100, deepest_before_burst=True),
    "R1 deepest": TopRule(wait_ms=100, deepest_before_burst=True, report_deepest=True),
}


def _travels_while_bent(
    rule: TopRule, times: list[int | None], knee: Any, foot: Any, top: int, config: PhaseConfig
) -> bool:
    top_ms = times[top] or 0
    smallest = float("inf")
    for i in range(top, -1, -1):
        t = times[i]
        if t is None or not np.isfinite(knee[i]):
            continue
        smallest = min(smallest, float(knee[i]))
        if knee[i] > smallest + rule.plateau_deg:
            return False
        moved = np.linalg.norm(foot[i] - foot[top])
        if (rule.wait_ms == 0 or top_ms - t > rule.wait_ms) and moved > config.same_place:
            return True
    return False


def marked_strike(
    rule: TopRule,
    times: list[int | None],
    speed: Any,
    knee: Any,
    foot: Any,
    mark_ms: int,
    config: PhaseConfig,
) -> tuple[int, int | None] | None:
    """``phases._marked_strike`` as it was in version 1, with the parts that were tried."""
    last = phases._last_turn(times, knee, mark_ms, config, highest=False)
    exact = replace(config, knee_tolerance_deg=phases._SAME_DEG)
    deepest = phases._last_turn(times, knee, mark_ms, exact, highest=False)
    since = mark_ms - config.max_mark_offset_ms
    if last is not None:
        since = max(since, times[last] or 0)
    window = phases._window(times, since, mark_ms + config.burst_gap_ms)
    near = [i for i in window if np.isfinite(speed[i])]
    if not near:
        return None
    quickest = max(near, key=lambda i: speed[i])
    if speed[quickest] < config.max_walking_speed:
        return None
    bursts = phases._bursts(
        times, speed, config.strong_ratio * speed[quickest], config.burst_gap_ms
    )
    burst = next(burst for burst in bursts if quickest in burst)
    peak = max(burst, key=lambda i: speed[i])
    peak_ms = times[peak] or 0
    if abs(mark_ms - peak_ms) > config.max_mark_offset_ms:
        return None
    top = None
    if last is not None and deepest is not None:
        refused = (
            knee[last] > config.max_backswing_knee_deg
            or (deepest if rule.deepest_before_burst else last) >= burst[0]
            or peak_ms - (times[last] or 0) > config.backswing_window_ms
            or _travels_while_bent(rule, times, knee, foot, last, config)
            or phases._goes_back(times, foot, last, peak, mark_ms, config)
        )
        top = None if refused else last
    if top is None and phases._still_bending(times, knee, peak, len(times), config):
        return None
    if top is not None:
        asked = {last, deepest} if rule.deepest_before_burst else {last}
        if not all(phases._seen_to_turn(times, knee, i, config) for i in asked if i is not None):
            top = None
    return peak, top


@contextmanager
def top_rule(name: str) -> Iterator[None]:
    """The engine with one of ``TOP_RULES`` in place of its own; ``ENGINE`` leaves it alone. The
    engine reports the deepest frame of the bend it is given, most of these rules the last."""
    own = phases._marked_strike, phases._bent_most
    if name != ENGINE:
        rule = TOP_RULES[name]
        phases._marked_strike = partial(marked_strike, rule)
        if not rule.report_deepest:
            phases._bent_most = lambda times, knee_angles, last, config: last
    try:
        yield
    finally:
        phases._marked_strike, phases._bent_most = own


def _tops_of_a_kick(
    body: Body, trial: int, rules: Sequence[str], grid: Grid, values: Values
) -> None:
    truth = moments(body)
    if not truth.clear:
        return
    put = values.setdefault
    for view, fps, quarter in product(grid.views, grid.rates, grid.quarters):
        camera = Camera.for_kick(body, truth, view)
        seed = [trial, list(VIEWS).index(view), fps, quarter, 0]
        shot = film(body, camera, Setting(fps, quarter, BASE_NOISE), seed)
        case = f"{view} {fps} fps"
        for rule, moved in product(rules, NEAR_MARKS):
            with top_rule(rule):
                seen = ask(shot, truth.strike_s, truth.side, moved)
            given = "swing" in seen.phases
            error = _in_ms(seen.top_s, truth.top_s) if given else None
            if error is not None:
                for where in ("all", case):
                    put((rule, "harm", where), []).append(float(abs(error) > HARM_MS))
            if moved:
                continue
            put((rule, "swing", case), []).append(float(given))
            put((rule, "follow_through", case), []).append(float("follow_through" in seen.phases))
            put((rule, "why_no_swing", case, seen.reason or "swing given"), []).append(1.0)
            put((rule, "errors_ms", case), []).append(error)
            if view != "front":
                put((rule, "errors_ms", "side and diagonal"), []).append(error)


def _tops_of_a_movement(
    body: Body, trial: int, name: str, rules: Sequence[str], grid: Grid, values: Values
) -> None:
    side, at = fastest(body, against_hip=True)
    put = values.setdefault
    for view, fps, quarter in product(grid.views, grid.rates, grid.quarters):
        seed = [trial, list(VIEWS).index(view), fps, quarter, 0]
        camera = Camera.for_movement(body, at, side, view)
        shot = film(body, camera, Setting(fps, quarter, BASE_NOISE), seed)
        for rule, foot in product(rules, (side, None)):
            with top_rule(rule):
                seen = ask(shot, at / body.rate, foot, 0)
            head = (rule, f"others_{'' if foot else 'no_'}foot_given", f"{name} {view} {fps} fps")
            called = bool(seen.phases & {"swing", "follow_through"})
            put((*head, "called_a_kick"), []).append(float(called))
            put((*head, "with_a_swing"), []).append(float("swing" in seen.phases))


def tops_of_one_person(bodies: dict[int, Body], rules: Sequence[str], grid: Grid) -> Values:
    values: Values = {}
    for trial, body in sorted(bodies.items()):
        name = MOVEMENTS[(trial - 1) // 3]
        if name == "kick":
            _tops_of_a_kick(body, trial, rules, grid, values)
        else:
            _tops_of_a_movement(body, trial, name, rules, grid, values)
    return values


def _above(rule: dict[str, Any], old: dict[str, Any], what: str, share: str) -> float | None:
    """The most by which one movement, view and rate is above version 1, in points."""
    more = [
        100 * (row[share]["mean"] - old[what][case][share]["mean"])
        for case, row in rule.get(what, {}).items()
        if row[share]["mean"] is not None and old[what][case][share]["mean"] is not None
    ]
    return round(max(more), 1) if more else None


def backswing_levels(rule: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """L1 to L5 of the criteria; None where fewer than 5 people count."""
    swing = {case: row["mean"] for case, row in rule["swing"].items()}
    before = {case: row["mean"] for case, row in old["swing"].items()}
    sides = [share for case, share in swing.items() if case.startswith("side")]
    others = [(s, before[case]) for case, s in swing.items() if not case.startswith("side")]
    errors = [row["median_abs"]["median"] for row in rule["errors_ms"].values()]
    known = [error for error in errors if error is not None]
    harm = rule.get("harm", {}).get("all", {}).get("mean")
    above = _above(rule, old, "others_no_foot_given", "called_a_kick")
    return {
        "L1": None if None in sides else min(sides) >= 0.8,
        "L2": None if any(None in pair for pair in others) else all(s >= b for s, b in others),
        "L3": max(known) <= 33 if known else None,
        "L4": None if harm is None else harm <= 0.05,
        "L5": None if above is None else above <= 5,
        "points_above_version_1": {
            f"{what}: {share}": _above(rule, old, what, share)
            for what in ("others_no_foot_given", "others_foot_given")
            for share in ("called_a_kick", "with_a_swing")
        },
    }


def compare_tops(
    people: Sequence[dict[int, Body]], rules: Sequence[str], grid: Grid, workers: int = 1
) -> dict[str, Any]:
    ask_all = partial(tops_of_one_person, rules=tuple(rules), grid=grid)
    if workers == 1:
        each = [ask_all(person) for person in people]
    else:
        with ProcessPoolExecutor(workers) as pool:
            each = list(pool.map(ask_all, people))
    result = over_the_group(each)
    for rule in rules:
        result[rule]["levels"] = backswing_levels(result[rule], result[VERSION_1])
    return result


def may_run(group: str, before: dict[str, Any], now: dict[str, Any]) -> None:
    """The kept-back people come once, after the others, with the same code and criteria."""
    if group not in ("develop", "kept_back"):
        raise SystemExit("GROUP is develop or kept_back")
    if "kept_back" in before:
        raise SystemExit("the kept-back people were run: nothing is run after that")
    if group == "develop":
        return
    if "develop" not in before:
        raise SystemExit("the group to develop on comes first")
    for name in now:
        if before["develop"][name] != now[name]:
            raise SystemExit(f"{name} is not the one of the group to develop on")


def as_text(document: dict[str, Any]) -> str:
    """One line for every row of numbers."""
    text = json.dumps(document, indent=1)
    return re.sub(r"\{[^{}]*\}", lambda m: " ".join(m.group().split()), text) + "\n"


def main_backswing(folder: Path, group: str, out: Path, rules: Sequence[str]) -> None:
    """Version 1 and the named rules (none named: the engine as it is) on the same films."""
    source = allow("kicks", [folder])
    document = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"groups": {}}
    now = {
        "criteria_sha256": hashlib.sha256(BACKSWING_CRITERIA.read_bytes()).hexdigest(),
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "phases_sha256": hashlib.sha256(Path(phases.__file__).read_bytes()).hexdigest(),
    }
    may_run(group, document["groups"], now)
    names = [path.name for path in folder.iterdir() if (path / "c3d").is_dir()]
    people = [read_person(folder / name) for name in split(names, kept_back=group == "kept_back")]
    result = compare_tops(people, (VERSION_1, *(rules or [ENGINE])), Grid(), workers=len(people))
    document = {
        "schema": "arty.backswing/2",
        "source": f"{source['page']} ({source['license']})",
        "criteria": f"tests/evidence/SPEC-003/phases/{BACKSWING_CRITERIA.name}",
        "engine": f"{METHOD} {METHOD_VERSION}",
        "rows": "mean and median over people of one number a person",
        "groups": document["groups"],
    }
    document["groups"][group] = {**now, "people": len(people), "results": result}
    out.write_text(as_text(document), encoding="utf-8", newline="\n")


# --- every level of the register -----------------------------------------------------------------

REGISTER = CRITERIA.with_name("prompt19-criteria.json")
VERSION_2 = "version 2"  # the app in Prompt 18
CANDIDATE = "candidate"  # app.modules.motion as it is
FEET = ("none", "same", "other")
ELSEWHERE_S = 0.5
MOST_WORKERS = 4


def _may_be_kicking(
    moves: phases.Kinematics, side: Any, contact_pts_ms: int | None, config: PhaseConfig
) -> bool:
    """Versions 1 and 2: fast enough anywhere in the clip; in an unclear clip, near the mark."""
    speed = moves.ankle_speed[side]
    peak = phases._peak(speed)
    if contact_pts_ms is None or phases._clip_peak(moves) >= config.min_peak_speed:
        return peak >= config.min_peak_speed
    if peak < config.max_walking_speed:
        return False
    peak_ms = moves.times[int(np.nanargmax(speed))]
    return peak_ms is not None and abs(contact_pts_ms - peak_ms) <= config.max_mark_offset_ms


def _old_kicking_side(
    moves: phases.Kinematics,
    points: Any,
    dominant_foot: Any,
    config: PhaseConfig,
    refused: str | None = None,
    contact_pts_ms: int | None = None,
) -> KickingSide:
    """Versions 1 and 2: the dominant foot is the leg, and without one the leg that is clearly
    faster in the whole clip."""
    side, reason = dominant_foot, refused
    source: Any = "user_dominant_foot" if dominant_foot else None
    image_side = None
    if refused is None:
        peaks = {name: phases._peak(speed) for name, speed in moves.ankle_speed.items()}
        if side is not None:
            other = phases._other(side)
            kicking = _may_be_kicking(moves, other, contact_pts_ms, config)
            if kicking and peaks[other] >= config.side_ratio * peaks[side]:
                reason = "other_leg_moves_faster"
        else:
            faster = "left" if peaks["left"] > peaks["right"] else "right"
            if not _may_be_kicking(moves, faster, contact_pts_ms, config):
                reason = phases._no_kick(moves, config)
            elif peaks[faster] < config.side_ratio * min(peaks.values()):
                reason = "kicking_side_ambiguous"
            else:
                side, source = faster, "motion_inference"
        if side is not None:
            image_side = phases._image_side(points, side, moves.torso, config)
    return KickingSide(
        dominant_foot=dominant_foot, side=side, source=source, image_side=image_side, reason=reason
    )


def _old_segment(
    pose: PoseSequence,
    side: KickingSide,
    moves: phases.Kinematics,
    contact_pts_ms: int | None,
    config: PhaseConfig,
    refused: str | None = None,
) -> list[PhaseInterval]:
    """Versions 1 and 2 asked here too whether the leg may be kicking; the phase rules after that
    are the engine's. They come first because the leg's coverage is asked before its speed."""
    found = phases.segment(pose, side, moves, contact_pts_ms, config, refused)
    told = {phase.reason for phase in found}
    if refused is not None or moves.torso is None or side.side is None:
        return found
    if side.reason is not None:
        return phases._all_unknown(pose.clip_id, side.reason)
    joints = [moves.points[:, INDEX[f"{side.side}_{name}"], 0] for name in ("hip", "knee", "ankle")]
    seen = np.isfinite(joints).all(axis=0).sum()
    if seen < config.min_leg_ratio * len(pose.frames):
        return found
    if not _may_be_kicking(moves, side.side, contact_pts_ms, config):
        return phases._all_unknown(pose.clip_id, phases._no_kick(moves, config))
    settled = len(told) == 1 and told <= {"multiple_actions", "unclear_kick_motion"}
    if contact_pts_ms is None and not config.guess_without_mark and not settled:
        return phases._all_unknown(pose.clip_id, "contact_not_marked")
    return found


@contextmanager
def as_version(version: str) -> Iterator[None]:
    """The engine as version 1 or 2 of the method; ``CANDIDATE`` leaves it alone."""
    if version == CANDIDATE:
        yield
        return
    own = analyze.kicking_side, analyze.segment
    analyze.kicking_side, analyze.segment = _old_kicking_side, _old_segment
    try:
        with top_rule({VERSION_1: VERSION_1, VERSION_2: ENGINE}[version]):
            yield
    finally:
        analyze.kicking_side, analyze.segment = own


def fast_before(body: Body, strike_s: float) -> float | None:
    """Seconds: the fastest moment of an ankle at least ``ELSEWHERE_S`` before the strike (W37)."""
    until = int(np.floor((strike_s - ELSEWHERE_S) * body.rate + 1e-9)) + 1
    if until < 2:
        return None
    best: tuple[float, int] | None = None
    for side in SIDES:
        path = body.joints[f"{side}_ankle"] - body.joints[f"{side}_hip"]
        speed = np.linalg.norm(_local_cubic(path, body.rate)[1], axis=1)[:until]
        if np.isfinite(speed).any():
            at = int(np.nanargmax(speed))
            best = max(best or (0.0, 0), (float(speed[at]), at))
    return None if best is None else best[1] / body.rate


def _feet(side: str) -> dict[str, str | None]:
    return {"none": None, "same": side, "other": "left" if side == "right" else "right"}


def _films(body: Body, camera: Any, trial: int, grid: Grid) -> Iterator[tuple[str, int, Film]]:
    for view, fps, quarter in product(grid.views, grid.rates, grid.quarters):
        seed = [trial, list(VIEWS).index(view), fps, quarter, 0]
        yield view, fps, film(body, camera(view), Setting(fps, quarter, BASE_NOISE), seed)


def _kick_levels(body: Body, trial: int, grid: Grid, values: Values) -> None:
    truth = moments(body)
    if not truth.clear:
        return
    elsewhere = fast_before(body, truth.strike_s)
    put = values.setdefault
    for view, fps, shot in _films(body, partial(Camera.for_kick, body, truth), trial, grid):
        for version, (foot, given) in product(VERSIONS, _feet(truth.side).items()):
            if elsewhere is not None:
                with as_version(version):
                    seen = ask(shot, elsewhere, given, 0)
                called = bool(seen.phases & {"swing", "follow_through"})
                head = (version, "mark_elsewhere", view, fps, foot)
                put((*head, "called_a_kick"), []).append(float(called))
            for mark in MARKS:
                with as_version(version):
                    seen = ask(shot, truth.strike_s, given, mark)
                swing = "swing" in seen.phases
                error = _in_ms(seen.top_s, truth.top_s) if swing else None
                far = None if error is None else float(abs(error) > HARM_MS)
                put((version, "kicks_pooled", foot, "turn_far"), []).append(far)
                head = (version, "kicks", view, fps, foot, mark)
                wrong = seen.side not in (None, truth.side)
                put((*head, "side_wrong"), []).append(float(wrong))
                if mark:
                    continue
                put((*head, "side_right"), []).append(float(seen.side == truth.side))
                put((*head, "side_unknown"), []).append(float(seen.side is None))
                neither = not seen.phases & {"swing", "follow_through"}
                put((*head, "neither"), []).append(float(neither))
                size = None if error is None else abs(error)
                put((*head, "error_ms"), []).append(size)
                for phase in PHASES:
                    put((*head, phase), []).append(float(phase in seen.phases))
                put((*head, "why_no_swing", seen.reason or ""), []).append(1.0)


def _movement_levels(body: Body, trial: int, name: str, grid: Grid, values: Values) -> None:
    side, at = fastest(body, against_hip=True)
    put = values.setdefault
    for view, fps, shot in _films(body, partial(Camera.for_movement, body, at, side), trial, grid):
        for version, (foot, given) in product(VERSIONS, _feet(side).items()):
            with as_version(version):
                seen = ask(shot, at / body.rate, given, 0)
            head = (version, "other_movements", name, view, fps, foot)
            called = bool(seen.phases & {"swing", "follow_through"})
            put((*head, "called_a_kick"), []).append(float(called))
            put((*head, "with_a_swing"), []).append(float("swing" in seen.phases))
            put((*head, "why_no_swing", seen.reason or ""), []).append(1.0)


def levels_of_one_person(bodies: dict[int, Body], grid: Grid) -> Values:
    """It stays in memory."""
    values: Values = {}
    for trial, body in sorted(bodies.items()):
        name = MOVEMENTS[(trial - 1) // 3]
        if name == "kick":
            _kick_levels(body, trial, grid, values)
        else:
            _movement_levels(body, trial, name, grid, values)
    return values


def level_rows(people: Sequence[Values]) -> dict[str, list[dict[str, Any]]]:
    """The numbers over the group, in the shape that ``kick_levels.judge`` reads."""
    rows: dict[tuple[Any, ...], dict[str, Any]] = {}
    for key in dict.fromkeys(key for one in people for key in one):
        where = key[1]
        size = 2 + len(KEYS[where])
        case, (quantity, *reason) = key[2:size], key[size:]
        row = rows.setdefault(
            key[:size], {"set": where, **dict(zip(KEYS[where], case, strict=True)), "clips": 0}
        )
        each = [one.get(key, []) for one in people]
        if quantity == "why_no_swing":
            totals = [
                sum(len(v) for k, v in one.items() if k[: size + 1] == key[:-1]) for one in people
            ]
            share = over_people(
                [len(v) / n if n else None for v, n in zip(each, totals, strict=True)], 6
            )
            why = row.setdefault(quantity, {})
            if reason != [""]:  # with a swing there is nothing to explain
                why[reason[0]] = share["mean"]
            continue
        row["clips"] = max(row["clips"], sum(len(v) for v in each))
        whole = median if quantity == "error_ms" else fmean
        row[quantity] = over_people([whole(k) if (k := _known(v)) else None for v in each], 6)
    return {v: [row for key, row in rows.items() if key[0] == v] for v in VERSIONS}


def measure_levels(
    people: Sequence[dict[int, Body]], grid: Grid | None = None, workers: int = 1
) -> dict[str, list[dict[str, Any]]]:
    grids = [grid or Grid()] * len(people)
    if workers == 1:
        return level_rows([levels_of_one_person(*job) for job in zip(people, grids, strict=True)])
    with ProcessPoolExecutor(workers) as pool:
        return level_rows(list(pool.map(levels_of_one_person, people, grids)))


def in_short(document: dict[str, Any]) -> dict[str, Any]:
    """An earlier candidate: each level with its worst value and how many cases missed it."""
    levels = {}
    for name, level in document["report"]["levels"].items():
        missed = [case for case in level["cases"] if case.get("verdict") == "fail"]
        levels[name] = {
            "verdict": level["verdict"],
            "cases": len(level["cases"]),
            "failed": len(missed),
            "failed_values": [round(case["value"], 4) for case in missed if "value" in case],
        }
    return {
        "phases_sha256": document["phases_sha256"],
        "verdict": document["report"]["verdict"],
        "failed_levels": document["report"]["failed_levels"],
        "levels": levels,
    }


def compact(value: Any, depth: int = 0) -> str:
    """JSON with what fits on a line on one line."""
    text = json.dumps(value)
    if len(text) <= 700 or not isinstance(value, dict | list):
        return text
    pad, end = " " * (depth + 1), " " * depth
    if isinstance(value, dict):
        items = cast("dict[str, Any]", value).items()
        inside = [f"{pad}{json.dumps(k)}: {compact(v, depth + 1)}" for k, v in items]
        return "{\n" + ",\n".join(inside) + f"\n{end}}}"
    inside = [pad + compact(v, depth + 1) for v in cast("list[Any]", value)]
    return "[\n" + ",\n".join(inside) + f"\n{end}]"


def main_levels(argv: Sequence[str]) -> None:
    parser = argparse.ArgumentParser(prog="kick_eval")
    parser.add_argument("data", type=Path)
    parser.add_argument("group", choices=("develop", "kept_back"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--tests", type=Path, required=True)
    parser.add_argument("--earlier", type=Path, nargs="*", default=[])
    parser.add_argument("--develop", type=Path)
    args = parser.parse_args(argv)
    source = allow("kicks", [args.data])
    if args.out.exists():
        raise SystemExit(f"{args.out.name} is there: a run is never written over")
    register = json.loads(REGISTER.read_text(encoding="utf-8"))
    demanded = {name: register[name] for name in ("people", "foot", "cases", "register")}
    now = {
        "register_sha256": hashlib.sha256(json.dumps(demanded).encode()).hexdigest(),
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "phases_sha256": hashlib.sha256(Path(phases.__file__).read_bytes()).hexdigest(),
    }
    first = args.develop and json.loads(args.develop.read_text(encoding="utf-8"))
    may_run(args.group, {"develop": first} if first else {}, now)
    names = [path.name for path in args.data.iterdir() if (path / "c3d").is_dir()]
    back = args.group == "kept_back"
    people = [read_person(args.data / name) for name in split(names, kept_back=back)]
    results: dict[str, Any] = measure_levels(people, workers=min(MOST_WORKERS, len(people)))
    results["earlier_tests"] = json.loads(args.tests.read_text(encoding="utf-8"))
    report = judge(register, results)
    document = {
        "schema": "arty.kick_levels/1",
        "source": f"{source['page']} ({source['license']})",
        "register": f"tests/evidence/SPEC-003/phases/{REGISTER.name}",
        "engine": f"{METHOD} {METHOD_VERSION}",
        "candidate": args.candidate,
        "group": args.group,
        "what_this_is": "a check on people seen before, not an independent test"
        if back
        else "the people on whom the candidates were chosen",
        "people": len(people),
        "kicks": sum(trial >= 16 for one in people for trial in one),
        "other_movements": sum(trial < 16 for one in people for trial in one),
        **now,
        "earlier_candidates": {
            (one := json.loads(path.read_text(encoding="utf-8")))["candidate"]: in_short(one)
            for path in args.earlier
        },
        "report": report,
        "results": results,
    }
    args.out.write_text(compact(document) + "\n", encoding="utf-8", newline="\n")
    print(f"{report['verdict']}; not passed: {', '.join(report['failed_levels']) or 'none'}")


def main() -> None:
    if sys.argv[4:5] not in (["--tops"], ["--phases"]):
        return main_levels(sys.argv[1:])
    folder, group, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    if sys.argv[4:5] == ["--tops"]:
        return main_backswing(folder, group, out, sys.argv[5:])
    source = allow("kicks", [folder])
    document = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"groups": {}}
    now = {
        "criteria_sha256": hashlib.sha256(CRITERIA.read_bytes()).hexdigest(),
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    may_run(group, document["groups"], now)
    names = [path.name for path in folder.iterdir() if (path / "c3d").is_dir()]
    people = [read_person(folder / name) for name in split(names, kept_back=group == "kept_back")]
    grid = Grid(changed=tuple(CHANGED)) if group == "develop" else Grid()
    result = measure(people, grid, workers=len(people))
    document = {
        "schema": "arty.kicks/1",
        "source": f"{source['page']} ({source['license']})",
        "criteria": "tests/evidence/SPEC-003/phases/prompt18-kicks-criteria.json",
        "engine": f"{METHOD} {METHOD_VERSION}",
        "rows": "mean and median over people of one number a person; a P90 is within a person",
        "groups": document["groups"],
    }
    document["groups"][group] = {
        **now,
        "people": len(people),
        "kicks": sum(trial >= 16 for one in people for trial in one),
        "other_movements": sum(trial < 16 for one in people for trial in one),
        "levels_met": verdicts(result),
        "results": result,
    }
    out.write_text(as_text(document), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
