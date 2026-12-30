"""The clips of the subject selection experiment (ADR-031 option 3), drawn with their truth and
with the choice of a simulated user. The rules are
tests/evidence/SPEC-003/subject/prompt16c-criteria.json, written before any of it; for the sets
``development17`` and ``final17`` also prompt17-criteria.json beside it, which builds on the first.

WORK is a folder on a drive Docker can mount. What the tracker may see and what only the judge may
see never share a folder:

    WORK/open/    videos under names that say nothing, and selections.json. Nothing else.
    WORK/closed/  truth, name -> opaque name, references, the poses of the unchanged sources.

From backend/:

    uv run python -m tests.support.select_clips --set development --work WORK [--limit N]

A clip that is there is not drawn again. On the host this copies code, clips and models into WORK
and runs itself in a container without a network. The layout, the truth and the selection need no
pixels; drawing needs PyAV and NumPy.
"""

import argparse
import hashlib
import json
import math
import os
import random
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import accumulate, cycle, islice, pairwise
from pathlib import Path
from typing import Any

from app.tools.private_data import is_protected

from tests.support import select_work, subject_clips
from tests.support.subject_clips import TRUNK, Clip, Placed, Rect, Reference, Size, ping_pong

CRITERIA_FILE = "prompt16c-criteria.json"
CRITERIA = subject_clips.EVIDENCE / "subject" / CRITERIA_FILE
LATER_FILE = "prompt17-criteria.json"
LATER = subject_clips.EVIDENCE / "subject" / LATER_FILE

FRAMES = 90
RATE = 30
VARIABLE_STEPS = (17, 33, 50, 33, 67)
GAP_AT_MS = 1500
SHUTTER_MS = 1000 / RATE / 2
DARK = 40
VISIBLE_PERCENT = 35
ABSENT_PERCENT = 10
UNCERTAINTY = 0.15
POINT_JITTER = 0.05
BOX_JITTER = 0.1
SHIRT_ENLARGED = 1.2
SHIRT_WIDE = 0.12
"""The least width of a painted shirt, in body lengths."""
SHADING = 0.3
CLEAR_SHARE = 0.9
"""Of the most that the clip ever shows of him: from there the user chooses again, when nothing
overlaps him."""
CHOICES = 3
DEVELOPMENT_SCENARIOS = ("s01", "s03", "s08", "p02", "p04", "p07", "p09", "p13")
DEVELOPMENT_VERSIONS = ("A1", "B1")
FILE_TIME = 1_600_000_000
"""Every video gets the same time: a time would tell which was drawn after which."""

type Seen = Callable[[str, int], list[tuple[float, float]] | None]
"""The 33 points Lite saw on one frame of a source clip, in its pixels; None when it saw nobody."""


class NotDefined(ValueError):
    """The criteria name something that they do not say how to draw or choose."""


@dataclass(frozen=True, slots=True)
class Scene:
    """One scenario in one version."""

    name: str
    scenario: str
    version: str
    group: str
    canvas: Size
    mirrored: bool
    background: str
    performer: str
    other: str
    spec: dict[str, Any]
    share: float
    """Standing height of the performer / longer side of the canvas."""
    select: dict[str, Any]
    rotation: int
    x_shift: float
    stretch: float
    seed: int | None
    clothes: str | tuple[int, int, int] | None = None
    """``own``, a painted colour, or None for a set of the first criteria file."""


@dataclass(frozen=True, slots=True)
class Picture:
    """The scene at one instant."""

    placed: tuple[Placed, ...]
    """The lowest first."""
    object: Rect | None
    offset: tuple[int, int]
    """How far the camera moved the whole scene."""
    flipped: frozenset[str] | None = None
    """Whose picture is drawn left to right; None for a set of the first file, which has no such
    thing and whose truth does not speak of it."""


@dataclass(frozen=True, slots=True)
class Frame:
    ms: int
    shown: Picture
    """What the truth describes."""
    exposed: tuple[Picture, ...]
    """What is drawn and averaged; ``shown`` alone unless blurred."""
    body_px: float
    """The performer's standing height on this frame."""


# ---- layout (no pixels) --------------------------------------------------------------------------


PREFIX = {"new": "", "development": "dev-", "development_box": "devbox-", "confirm": "confirm-"}


def scenes(criteria: dict[str, Any], which: str) -> list[Scene]:
    """Set ``new``, or one that is ``new`` with changes: ``development``, ``development_box`` and
    ``confirm``."""
    development = which.startswith("development")
    versions = criteria["sets"]["new"]["versions"]
    changed = criteria["sets"][which] if which != "new" else {}
    changes = changed.get("changes", {})
    other = {"point": "box", "box": "point"} if changed.get("swap_select") else {}
    drawing = {**criteria["drawing"], **{k: changes[k] for k in ("near", "far") if k in changes}}
    by_id = {one["id"]: one for one in criteria["scenarios"]}
    found = []
    for one in criteria["scenarios"]:
        if development and one["id"] not in DEVELOPMENT_SCENARIOS:
            continue
        spec = {**by_id[one["like"]], **one} if "like" in one else one
        for key, version in versions.items():
            if development and key not in DEVELOPMENT_VERSIONS:
                continue
            chosen = {"kind": version["select"], **spec.get("select", {})}
            if "at" not in chosen:
                chosen["kind"] = other.get(chosen["kind"], chosen["kind"])
            found.append(
                Scene(
                    name=f"{PREFIX[which]}{one['id']}-{key}",
                    scenario=one["id"],
                    version=key,
                    group=spec["group"],
                    canvas=(version["canvas"][0], version["canvas"][1]),
                    mirrored=version["mirrored"],
                    background=version["background"],
                    performer=version["performer"],
                    other=version["other"],
                    spec=spec,
                    share=drawing[spec["size"]][version["performer"]],
                    select=chosen,
                    rotation=spec.get("rotation", {}).get(key, 0),
                    x_shift=changes.get("x_shift", 0.0),
                    stretch=changes.get("time_stretch", 1.0),
                    seed=changes.get("seed"),
                )
            )
    return found


LATER_PREFIX = {"development17": "dev17-", "final17": "final17-"}


def later_scenes(criteria: dict[str, Any], later: dict[str, Any], which: str) -> list[Scene]:
    """Set ``development17`` or ``final17`` of ``later``, whose scenarios are those of
    ``criteria`` under new names (``like``) and whose versions say which clothes are worn."""
    changed = later["sets"][which]
    changes, only = changed["changes"], changed.get("only")
    drawing = {**criteria["drawing"], **{k: changes[k] for k in ("near", "far")}}
    by_id = {one["id"]: one for one in criteria["scenarios"]}
    found = []
    for one in later["scenarios"]:
        group = one["group"]
        versions = later["versions"][group]
        if isinstance(versions, str):
            if versions != "The versions of same_clothes.":
                raise NotDefined(f"versions of {group}: {versions!r}")
            versions = later["versions"]["same_clothes"]
        chosen_of = only.get(group) if only else None
        if only and (chosen_of is None or one["id"] not in chosen_of["scenarios"]):
            continue
        spec = {**by_id[one["like"]], **one}
        for key, version in versions.items():
            if chosen_of is not None and key not in chosen_of["versions"]:
                continue
            name = f"{LATER_PREFIX[which]}{one['id']}-{key}"
            worn = version["clothes"]
            clothes: str | tuple[int, int, int]
            if isinstance(worn, list) and len(worn) == 3:
                clothes = (worn[0], worn[1], worn[2])
            elif worn == "own" and version.get("other") in (None, version["performer"]):
                clothes = "own"
            else:
                raise NotDefined(f"clothes {worn!r} of {name}")
            found.append(
                Scene(
                    name=name,
                    scenario=one["id"],
                    version=key,
                    group=group,
                    canvas=(version["canvas"][0], version["canvas"][1]),
                    mirrored=version["mirrored"],
                    background=version["background"],
                    performer=version["performer"],
                    other=version.get("other", ""),
                    spec=spec,
                    share=drawing[spec["size"]][version["performer"]],
                    select={"kind": version["select"], **spec.get("select", {})},
                    rotation=0,
                    x_shift=changes["x_shift"],
                    stretch=changes["time_stretch"],
                    seed=changes["seed"],
                    clothes=clothes,
                )
            )
    return found


def frame_times(scene: Scene) -> list[int]:
    kind = scene.spec.get("times")
    if kind == "variable":
        return [0, *accumulate(islice(cycle(VARIABLE_STEPS), FRAMES - 1))]
    times = [round(i * 1000 / RATE) for i in range(FRAMES)]
    if kind == "gap":
        start = GAP_AT_MS * scene.stretch
        end = start + scene.spec["gap_ms"] * scene.stretch
        return [ms for ms in times if not start <= ms < end]
    if kind is not None:
        raise NotDefined(f"times {kind!r}")
    return times


def position(keyframes: Sequence[Sequence[float]], seconds: float) -> tuple[float, float, float]:
    """Straight lines between [seconds, x, lower edge, size]; the ends hold."""
    if seconds <= keyframes[0][0]:
        return keyframes[0][1], keyframes[0][2], keyframes[0][3]
    for (t0, *before), (t1, *after) in pairwise(keyframes):
        if seconds <= t1:
            part = (seconds - t0) / (t1 - t0)
            x, y, size = (a + (b - a) * part for a, b in zip(before, after, strict=True))
            return x, y, size
    return keyframes[-1][1], keyframes[-1][2], keyframes[-1][3]


def shake_offset(share: float, height: int, seconds: float) -> tuple[int, int]:
    def wave(of: Callable[[float], float]) -> int:
        first = of(2 * math.pi * 3 * seconds)
        second = 0.5 * of(2 * math.pi * 7 * seconds + 1)
        return round(share * height * (first + second) / 1.5)

    return wave(math.sin), wave(math.cos)


def _picture(
    scene: Scene,
    references: dict[str, Reference],
    ms: float,
    indices: dict[str, int],
) -> tuple[Picture, float]:
    spec, (width, height) = scene.spec, scene.canvas
    seconds = ms / 1000
    offset = shake_offset(spec["shake"], height, seconds) if "shake" in spec else (0, 0)
    body = scene.share * max(scene.canvas)
    placed: dict[str, Placed] = {}
    body_px = 0.0
    for who, source in (("performer", scene.performer), ("other", scene.other)):
        if who not in spec:
            continue
        keyframes = [[k[0] * scene.stretch, k[1] + scene.x_shift, k[2], k[3]] for k in spec[who]]
        x, lower, size = position(keyframes, seconds)
        if who == "performer":
            body_px = body * size
        until = spec.get("performer_until")
        start = spec.get("other_from")
        if who == "performer" and until is not None and ms >= until * scene.stretch * 1000:
            continue
        if who == "other" and start is not None and ms < start * scene.stretch * 1000:
            continue
        reference = references[source]
        x = 1 - x if scene.mirrored else x
        scale = body * size / reference.height_px
        rect = subject_clips._at(reference.box, scale, x * width, lower * height)
        rect = Rect(rect.x + offset[0], rect.y + offset[1], rect.width, rect.height)
        cut = spec.get("cut_bottom" if who == "performer" else "other_cut_bottom")
        if cut is not None:
            # Moved down until that share of its box lies below the canvas.
            top = height - (rect.height - round(cut * rect.height))
            rect = Rect(rect.x, top + offset[1], rect.width, rect.height)
        placed[who] = Placed(who, source, indices[who], reference.box, rect)
    on_top = spec.get("on_top", "performer")
    order = sorted(placed, key=lambda who: who == on_top)

    bar = None
    held = spec.get("object")
    during = (
        held and held["start"] * scene.stretch * 1000 <= ms < held["end"] * scene.stretch * 1000
    )
    if during and "performer" in placed:
        rect = placed["performer"].rect
        top = rect.y + round(held["top"] * rect.height)
        bottom = rect.y + round(held["bottom"] * rect.height)
        bar = Rect(rect.x, top, rect.width, bottom - top)
    flipped = None
    if scene.clothes is not None:
        flipped = frozenset({"other"} & placed.keys() if scene.clothes == "own" else ())
    return Picture(tuple(placed[who] for who in order), bar, offset, flipped), body_px


def layout(scene: Scene, references: dict[str, Reference], counts: dict[str, int]) -> list[Frame]:
    """``counts``: how many frames each source clip has."""
    blur = scene.spec.get("blur", 1)
    frames = []
    for ms in frame_times(scene):
        # The scene is a function of time: a source frame belongs to the instant, not to the
        # position in the list, so that a gap or uneven times leave the motion as it was.
        at = round(ms * RATE / 1000)
        indices = {"performer": ping_pong(at, counts[scene.performer])}
        if "other" in scene.spec:
            count = counts[scene.other]
            # In his own clothes the double is half of the shot ahead; a still one already is.
            ahead = count // 2 if scene.clothes == "own" else 0
            playing = scene.spec.get("other_plays")
            indices["other"] = ping_pong(at + ahead, count) if playing else count // 2
        shown, body_px = _picture(scene, references, ms, indices)
        exposed = (shown,)
        if blur > 1:
            exposed = tuple(
                _picture(scene, references, ms + SHUTTER_MS * (k / (blur - 1) - 0.5), indices)[0]
                for k in range(blur)
            )
        frames.append(Frame(ms, shown, exposed, body_px))
    return frames


# ---- truth ---------------------------------------------------------------------------------------


def region(base: Rect, covers: Sequence[Rect]) -> tuple[int, Rect | None]:
    """The area of ``base`` that no cover lies on, and the rectangle around it."""
    if not base.area:
        return 0, None
    right, bottom = base.x + base.width, base.y + base.height
    xs = {base.x, right} | {x for c in covers for x in (c.x, c.x + c.width)}
    ys = {base.y, bottom} | {y for c in covers for y in (c.y, c.y + c.height)}
    area = 0
    free: list[tuple[int, int, int, int]] = []
    for x0, x1 in pairwise(sorted(x for x in xs if base.x <= x <= right)):
        for y0, y1 in pairwise(sorted(y for y in ys if base.y <= y <= bottom)):
            if not any(c.holds(x0, y0) for c in covers):
                area += (x1 - x0) * (y1 - y0)
                free.append((x0, y0, x1, y1))
    if not free:
        return 0, None
    left, top = min(f[0] for f in free), min(f[1] for f in free)
    around = Rect(left, top, max(f[2] for f in free) - left, max(f[3] for f in free) - top)
    return area, around


def truth(
    placed: Sequence[Placed], bar: Rect | None, canvas: Size, body_px: float
) -> dict[str, Any]:
    """What is true of one frame about the performer, from where everything was put."""
    width, height = canvas
    picture = Rect(0, 0, width, height)
    bars = [bar] if bar else []
    at = next((i for i, p in enumerate(placed) if p.who == "performer"), None)
    visible = inside = whole = 0
    around: Rect | None = None
    occluded = truncated = False
    if at is not None:
        rect = placed[at].rect
        within = rect.common(picture)
        visible, around = region(within, [p.rect for p in placed[at + 1 :]] + bars)
        inside, whole = within.area, rect.area
        occluded = visible < inside
        truncated = inside < whole

    if whole and visible * 100 >= VISIBLE_PERCENT * whole:
        state = "visible"
    elif whole and visible * 100 >= ABSENT_PERCENT * whole:
        state = "unknown"
    elif whole and inside * 100 >= ABSENT_PERCENT * whole:
        state = "hidden"
    else:
        state = "outside"

    box = uncertainty = overlapped = None
    if state == "visible" and around is not None:
        box = {
            "left": around.x / width,
            "top": around.y / height,
            "right": (around.x + around.width) / width,
            "bottom": (around.y + around.height) / height,
        }
        uncertainty = round(UNCERTAINTY * body_px, 3)
        overlapped = any(
            region(p.rect.common(around), [q.rect for q in placed[i + 1 :]] + bars)[0] > 0
            for i, p in enumerate(placed)
            if p.who != "performer"
        )
    return {
        "state": state,
        "visible_share": round(visible / whole, 6) if whole else 0.0,
        "box": box,
        "uncertainty_px": uncertainty,
        "occluded": occluded,
        "truncated": truncated,
        "overlapped": overlapped,
    }


def truth_of(frames: Sequence[Frame], canvas: Size) -> list[dict[str, Any]]:
    return [
        {
            "time_ms": f.ms,
            **truth(f.shown.placed, f.shown.object, canvas, f.body_px),
            "people": [
                asdict(p)
                | ({} if f.shown.flipped is None else {"flipped": p.who in f.shown.flipped})
                for p in f.shown.placed
            ],
            "object": asdict(f.shown.object) if f.shown.object else None,
            "offset": list(f.shown.offset),
        }
        for f in frames
    ]


# ---- the simulated user --------------------------------------------------------------------------


def _mapped(placed: Placed, seen: Seen, flipped: bool = False) -> list[tuple[float, ...]]:
    """The points of that source frame where the picture put them on the canvas. They keep their
    numbers when the picture is flipped, so left stays the source's left."""
    points = seen(placed.clip, placed.frame)
    if points is None:
        raise ValueError(f"nobody was seen on frame {placed.frame} of {placed.clip}")
    crop, rect = placed.crop, placed.rect
    mapped = [
        (
            rect.x + (x - crop.x) * rect.width / crop.width,
            rect.y + (y - crop.y) * rect.height / crop.height,
        )
        for x, y in points
    ]
    if flipped:
        return [(2 * rect.x + rect.width - x, y) for x, y in mapped]
    return mapped


def _middle(points: Sequence[tuple[float, ...]]) -> tuple[float, float]:
    x, y = (sum(points[i][axis] for i in TRUNK) / len(TRUNK) for axis in (0, 1))
    return x, y


def selection(
    seed: str,
    select: dict[str, Any],
    time_ms: int,
    first: Sequence[Placed],
    canvas: Size,
    references: dict[str, Reference],
    seen: Seen,
    flipped: Collection[str] = (),
) -> dict[str, Any]:
    """What the user does on one frame: ``{time_ms, point}`` or ``{time_ms, box}``, in shares of
    the canvas. ``seed`` decides how inexact he is; ``first`` are the pictures of that frame."""
    kind = select["kind"]
    width, height = canvas

    def shares(values: Sequence[float]) -> list[float]:
        sides = (width, height) * (len(values) // 2)
        return [round(min(1.0, max(0.0, v / s)), 6) for v, s in zip(values, sides, strict=True)]

    if "at" in select:
        return {"time_ms": time_ms, kind: list(select["at"])}
    dice = random.Random(seed)  # noqa: S311 - a reproducible simulated user, no secret
    people = {p.who: p for p in first}
    wanted = select.get("on", "performer")
    if wanted not in people:
        raise ValueError(f"no {wanted} on the first frame")
    one = people[wanted]
    points = _mapped(one, seen, wanted in flipped)
    towards = (0.0, 0.0)
    if "shift" in select:
        others = [p for p in first if p.who != wanted]
        if not others:
            raise ValueError("a shift towards somebody else needs somebody else")
        theirs_on = _mapped(others[0], seen, others[0].who in flipped)
        mine, theirs = _middle(points), _middle(theirs_on)
        towards = tuple(
            share * ((b > a) - (b < a))
            for share, a, b in zip(select["shift"], mine, theirs, strict=True)
        )

    if kind == "point":
        body = references[one.clip].height_px * one.rect.height / one.crop.height
        x, y = _middle(points)
        x += dice.uniform(-POINT_JITTER, POINT_JITTER) * body + towards[0] * body
        y += dice.uniform(-POINT_JITTER, POINT_JITTER) * body + towards[1] * body
        return {"time_ms": time_ms, "point": shares([x, y])}
    if kind != "box":
        raise NotDefined(f"selection kind {kind!r}")
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
    wide, high = right - left, bottom - top
    edges = [
        edge + dice.uniform(-BOX_JITTER, BOX_JITTER) * side
        for edge, side in ((left, wide), (top, high), (right, wide), (bottom, high))
    ]
    moves = (towards[0] * wide, towards[1] * high) * 2
    return {"time_ms": time_ms, "box": shares([e + m for e, m in zip(edges, moves, strict=True)])}


def selection_seed(scene: Scene) -> str:
    return scene.name if scene.seed is None else f"{scene.seed}:{scene.name}"


def next_choice(
    rows: Sequence[dict[str, Any]],
    stopped_ms: int,
    name: str,
    chosen: Sequence[dict[str, Any]],
    canvas: Size,
    references: dict[str, Reference],
    seen: Seen,
) -> dict[str, Any] | None:
    """What the user chooses after the tracker stopped at ``stopped_ms``, or None when he does not.
    ``rows`` is the truth of the clip and ``chosen`` his choices so far: he keeps the kind of the
    first and never chooses twice on one frame. Any set can use it: it takes no scene."""
    number = len(chosen) + 1
    if number < 2:
        raise ValueError("a next choice needs a first one")
    if number > CHOICES:
        return None
    kind = "box" if "box" in chosen[0] else "point"
    clear = CLEAR_SHARE * max((row["visible_share"] for row in rows), default=0.0)
    for row in rows:
        if row["time_ms"] < stopped_ms or row["time_ms"] <= chosen[-1]["time_ms"]:
            continue
        if row["visible_share"] < clear or row["overlapped"] is not False:
            continue
        people = [
            Placed(p["who"], p["clip"], p["frame"], Rect(**p["crop"]), Rect(**p["rect"]))
            for p in row["people"]
        ]
        flipped = {p["who"] for p in row["people"] if p.get("flipped")}
        return selection(
            f"{name}:{number}", {"kind": kind}, row["time_ms"], people, canvas,
            references, seen, flipped,
        )  # fmt: skip
    return None


def opaque(salt: str, name: str) -> str:
    return hashlib.sha256(f"{salt}:{name}".encode()).hexdigest()[:16]


# ---- painted clothes -----------------------------------------------------------------------------


def _hull(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """The convex outline, turning one way (monotone chain)."""

    def half(ordered: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
        kept: list[tuple[float, float]] = []
        for x, y in ordered:
            while len(kept) > 1:
                (ax, ay), (bx, by) = kept[-2], kept[-1]
                if (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0:
                    break
                kept.pop()
            kept.append((x, y))
        return kept[:-1]

    ordered = sorted(set(points))
    return half(ordered) + half(ordered[::-1])


def shirt(points: Sequence[Sequence[float]], body_px: float) -> list[tuple[float, float]]:
    """The corners of what is painted, in source pixels: the four trunk points 1.2 times as far
    from their middle, and shoulders and hips each at least 0.12 body lengths apart across the
    trunk (the line from the middle of the hips to the middle of the shoulders). The outline takes
    both, so that widening a slanted pair leaves none of the enlarged points outside."""
    trunk = [(points[i][0], points[i][1]) for i in TRUNK]
    cx, cy = (sum(p[axis] for p in trunk) / len(trunk) for axis in (0, 1))
    large = [(cx + SHIRT_ENLARGED * (x - cx), cy + SHIRT_ENLARGED * (y - cy)) for x, y in trunk]
    left_shoulder, left_hip, right_shoulder, right_hip = large
    ax, ay = (
        (left_shoulder[axis] + right_shoulder[axis] - left_hip[axis] - right_hip[axis]) / 2
        for axis in (0, 1)
    )
    length = math.hypot(ax, ay)
    nx, ny = (-ay / length, ax / length) if length else (1.0, 0.0)
    wide = SHIRT_WIDE * body_px
    found = list(large)
    for a, b in ((left_shoulder, right_shoulder), (left_hip, right_hip)):
        apart = (a[0] - b[0]) * nx + (a[1] - b[1]) * ny
        more = max(0.0, wide - abs(apart)) / 2 * (1 if apart >= 0 else -1)
        found.append((a[0] + more * nx, a[1] + more * ny))
        found.append((b[0] - more * nx, b[1] - more * ny))
    return _hull(found)


def paint(image: Any, corners: Sequence[tuple[float, float]], colour: tuple[int, int, int]) -> Any:
    """A copy of the RGB ``image`` in which the pixels whose middle lies inside the convex
    ``corners`` are ``colour + 0.3 x (grey value - its mean inside)``; grey is Rec. 601 luma."""
    import numpy as np

    height, width = image.shape[:2]
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    x0, x1 = max(0, math.floor(min(xs))), min(width, math.ceil(max(xs)))
    y0, y1 = max(0, math.floor(min(ys))), min(height, math.ceil(max(ys)))
    out = image.copy()
    if len(corners) >= 3 and x0 < x1 and y0 < y1:
        y, x = np.mgrid[y0:y1, x0:x1] + 0.5
        sides = np.stack(
            [
                (bx - ax) * (y - ay) - (by - ay) * (x - ax)
                for (ax, ay), (bx, by) in pairwise([*corners, corners[0]])
            ]
        )
        inside = (sides >= 0).all(axis=0) | (sides <= 0).all(axis=0)
        if inside.any():
            part = out[y0:y1, x0:x1]  # a view: writing to it writes to the copy
            grey = part[inside] @ np.array([0.299, 0.587, 0.114])
            painted = np.array(colour) + SHADING * (grey - grey.mean())[:, None]
            part[inside] = np.clip(painted.round(), 0, 255).astype(np.uint8)
            return out
    raise ValueError("nothing to paint: the trunk is not on the source frame")


# ---- drawing (PyAV, NumPy) -----------------------------------------------------------------------


def render(
    scene: Scene,
    frames: Sequence[Frame],
    files: dict[str, Path],
    out: Path,
    seen: Seen | None = None,
    references: dict[str, Reference] | None = None,
) -> None:
    """Like ``subject_clips.draw``, with a dark object, blur, a moving camera and a stored turn.
    Painted clothes need ``seen`` and ``references``; both people are painted before scaling."""
    import av
    import numpy as np

    width, height = scene.canvas
    canvas = Rect(0, 0, width, height)
    needed = {
        (p.clip, p.frame, p.crop, p.rect.width, p.rect.height)
        for f in frames
        for picture in f.exposed
        for p in picture.placed
    }
    ground: Any = np.full((height, width, 3), subject_clips.GREY, np.uint8)
    pictures: dict[Any, Any] = {}
    names = {key[0] for key in needed}
    if scene.background == "blurred":
        names.add(scene.performer)
    for name in names:
        images, _ = subject_clips.read(files[name])
        if name == scene.performer and scene.background == "blurred":
            ground = subject_clips.blurred(images[0], scene.canvas)
        for key in [key for key in needed if key[0] == name]:
            source = images[key[1]]
            if isinstance(scene.clothes, tuple):
                if seen is None or references is None:
                    raise TypeError("painted clothes need the points of the source")
                points = seen(name, key[1])
                if points is None:
                    raise ValueError(f"nobody was seen on frame {key[1]} of {name}")
                source = paint(source, shirt(points, references[name].height_px), scene.clothes)
            pictures[key] = subject_clips._scaled(source, key[2], (key[3], key[4]))

    def compose(picture: Picture) -> Any:
        dx, dy = picture.offset
        if dx or dy:  # the background moves too; what it uncovers repeats its edge
            image = ground[np.clip(np.arange(height) - dy, 0, height - 1)][
                :, np.clip(np.arange(width) - dx, 0, width - 1)
            ]
        else:
            image = ground.copy()
        for p in picture.placed:
            seen = p.rect.common(canvas)
            if not seen.area:
                continue
            part = pictures[(p.clip, p.frame, p.crop, p.rect.width, p.rect.height)]
            if p.who in (picture.flipped or ()):
                part = part[:, ::-1]
            x, y = seen.x - p.rect.x, seen.y - p.rect.y
            image[seen.y : seen.y + seen.height, seen.x : seen.x + seen.width] = part[
                y : y + seen.height, x : x + seen.width
            ]
        if picture.object:
            bar = picture.object.common(canvas)
            image[bar.y : bar.y + bar.height, bar.x : bar.x + bar.width] = DARK
        return image

    turns = scene.rotation // 90
    ms = Fraction(1, 1000)
    with av.open(str(out), "w", format="mp4") as output:
        stream: Any = output.add_stream("libx264", rate=RATE)
        context = stream.codec_context
        context.width, context.height = (height, width) if turns % 2 else (width, height)
        context.pix_fmt, context.time_base = "yuv420p", ms
        context.options = {"preset": "veryfast", "crf": "18"}
        if scene.rotation:
            stream.set_display_rotation(scene.rotation)  # counter-clockwise, as FFmpeg
        for one in frames:
            if len(one.exposed) == 1:
                image = compose(one.exposed[0])
            else:
                total = np.zeros((height, width, 3), np.float32)
                for picture in one.exposed:
                    total += compose(picture)
                image = (total / len(one.exposed)).round().astype(np.uint8)
            if turns:  # stored turned clockwise; the reader turns it back
                image = np.ascontiguousarray(np.rot90(image, k=-turns))
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = one.ms, ms
            output.mux(stream.encode(frame))
        output.mux(stream.encode(None))


# ---- the run, inside the container ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Job:
    name: str
    make: Callable[[Path], tuple[list[dict[str, Any]], dict[str, Any]]]
    """Draws the video to the path; returns the truth of every frame and the selection."""


def scene_job(
    scene: Scene,
    references: dict[str, Reference],
    counts: dict[str, int],
    files: dict[str, Path],
    seen: Seen,
) -> Job:
    def make(out: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        frames = layout(scene, references, counts)
        first = frames[0].shown.placed
        chosen = selection(
            selection_seed(scene), scene.select, frames[0].ms, first, scene.canvas,
            references, seen, frames[0].shown.flipped or (),
        )  # fmt: skip
        render(scene, frames, files, out, seen, references)
        return truth_of(frames, scene.canvas), chosen

    return Job(scene.name, make)


def p15_job(
    clip: Clip,
    references: dict[str, Reference],
    times: dict[str, list[int]],
    files: dict[str, Path],
    seen: Seen,
    kind: str,
) -> Job:
    """A composed clip of Prompt 15, laid out and drawn by the code of Prompt 15."""

    def make(out: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        others = times.get(clip.bystander or "", [])
        own = times[clip.performer]
        frames = subject_clips.layout(clip, references, own, len(others))
        if frames is None:
            raise ValueError("the size cannot be drawn without enlarging (Prompt 15)")
        if clip.canvas is None:
            raise ValueError("not a drawn clip")
        chosen = selection(
            clip.name, {"kind": kind}, own[0], frames[0], clip.canvas, references, seen
        )
        subject_clips.draw(frames, clip, files, out, own)
        rows = []
        height_px = references[clip.performer].height_px
        scale = next(
            p.rect.height / p.crop.height for f in frames for p in f if p.who == "performer"
        )
        for ms, placed in zip(own, frames, strict=True):
            people = [
                {**asdict(p), "covered": subject_clips.covered(placed, p.who)} for p in placed
            ]
            row = truth(placed, None, clip.canvas, height_px * scale)
            rows.append({"time_ms": ms, **row, "people": people, "object": None, "offset": [0, 0]})
        return rows, chosen

    return Job(clip.name, make)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def p15_jobs(
    old: dict[str, Any],
    references: dict[str, Reference],
    times: dict[str, list[int]],
    files: dict[str, Path],
    seen: Seen,
) -> list[Job]:
    """Point and box in turn, in the order of plan(), over every composed clip of Prompt 15: also
    those that then cannot be drawn, so that a clip's kind does not depend on the others."""
    composed = [clip for clip in subject_clips.plan(old) if clip.group != "unchanged"]
    return [
        p15_job(clip, references, times, files, seen, kind)
        for clip, kind in zip(composed, cycle(("point", "box")), strict=False)
    ]


def draw_jobs(jobs: Sequence[Job], work: Path, salt: str, limit: int | None) -> dict[str, str]:
    """Draws what is not there yet, in the order of the opaque names, which says nothing about the
    order of the plan. Returns the clips that could not be drawn, with the reason."""
    videos, closed = work / "open" / "videos", work / "closed"
    videos.mkdir(parents=True, exist_ok=True)
    closed.mkdir(parents=True, exist_ok=True)
    for stale in videos.glob("*.part.mp4"):
        stale.unlink()
    selections = _read_json(work / "open" / "selections.json")
    names = _read_json(closed / "names.json")
    names.update({job.name: opaque(salt, job.name) for job in jobs})
    subject_clips._write(closed / "names.json", names)
    failed = _read_json(closed / "could_not_draw.json")
    listed = _read_json(closed / select_work.DRAWN)
    drawn = 0
    ordered = sorted(jobs, key=lambda job: opaque(salt, job.name))
    for number, job in enumerate(ordered, 1):
        unseen = opaque(salt, job.name)
        video, its_truth = videos / f"{unseen}.mp4", closed / "truth" / f"{job.name}.json"
        if video.is_file() and its_truth.is_file() and unseen in selections and unseen in listed:
            continue
        if limit is not None and drawn >= limit:
            break
        part = videos / f"{unseen}.part.mp4"
        start = time.perf_counter()
        try:
            rows, chosen = job.make(part)
        except ValueError as error:
            part.unlink(missing_ok=True)
            failed[job.name] = str(error)
            print(f"{number}/{len(ordered)} {unseen} left out", flush=True)
            continue
        subject_clips._write(its_truth, rows)
        listed[unseen] = select_work.sha256_of(part)
        subject_clips._write(closed / select_work.DRAWN, listed)
        selections[unseen] = chosen
        subject_clips._write(
            work / "open" / "selections.json", {k: selections[k] for k in sorted(selections)}
        )
        part.replace(video)
        os.utime(video, (FILE_TIME, FILE_TIME))
        failed.pop(job.name, None)
        drawn += 1
        took = time.perf_counter() - start
        print(f"{number}/{len(ordered)} {unseen} {took:.1f} s", flush=True)
    subject_clips._write(closed / "could_not_draw.json", failed)
    mine = {job.name for job in jobs}
    return {name: why for name, why in failed.items() if name in mine}


def _inside(args: argparse.Namespace) -> int:
    from app.tools.pose_spike import memory_kb, network_reachable

    if network_reachable():
        print("refused: the network is open (docker run --network none)", file=sys.stderr)
        return 2
    work: Path = args.work
    closed = work / "closed"
    closed.mkdir(parents=True, exist_ok=True)
    here = args.criteria.parent
    old_file = here / subject_clips.CRITERIA_FILE
    old = json.loads(old_file.read_text(encoding="utf-8"))
    new = json.loads(args.criteria.read_text(encoding="utf-8"))
    later_file = here / LATER_FILE
    if args.set in LATER_PREFIX:
        later = json.loads(later_file.read_text(encoding="utf-8"))
        asked = {"later_criteria_sha256": subject_clips.sha256_of_text(later_file)}
    else:
        later, asked = {}, {}
    began = time.perf_counter()
    # Before a model is loaded: which criteria these clips belong to.
    subject_clips._log(
        closed,
        event="start",
        set=args.set,
        criteria_sha256=subject_clips.sha256_of_text(args.criteria),
        p15_criteria_sha256=subject_clips.sha256_of_text(old_file),
        **asked,
    )
    files = {name: args.clips / source["file"] for name, source in old["sources"].items()}
    poses = {}
    references: dict[str, Reference] = {}
    for name, path in files.items():
        unchanged = Clip(f"unchanged-{name}", "unchanged", name)
        for variant in ("lite", "full"):
            pose = subject_clips._infer(unchanged, variant, path, args.models, closed)
            if variant == "lite":
                poses[name] = pose
                found = subject_clips.reference_of(pose, old["reference"]["box_margin"])
                if found is not None:
                    references[name] = found
    subject_clips._write(
        closed / "references.json", {name: asdict(r) for name, r in references.items()}
    )

    def seen(source: str, index: int) -> list[tuple[float, float]] | None:
        pose = poses[source]
        rows = pose.frames[index].landmarks
        if rows is None or any(row[0] is None or row[1] is None for row in rows):
            return None
        return [(row[0] * pose.display_width, row[1] * pose.display_height) for row in rows]  # type: ignore[operator]

    times = {name: subject_clips.read(path)[1] for name, path in files.items()}
    if args.set == "p15":
        jobs = p15_jobs(old, references, times, files, seen)
    else:
        counts = {name: len(found) for name, found in times.items()}
        found = later_scenes(new, later, args.set) if later else scenes(new, args.set)
        jobs = [scene_job(s, references, counts, files, seen) for s in found]

    salt_file = closed / "salt.txt"
    if not salt_file.is_file():
        subject_clips._write(salt_file, secrets.token_hex(16))
    failed = draw_jobs(jobs, work, salt_file.read_text(encoding="utf-8"), args.limit)
    for name, why in sorted(failed.items()):
        print(f"could not draw {name}: {why}", flush=True)
    there = len(_read_json(work / "open" / "selections.json"))
    print(f"set {args.set}: {len(jobs)} clips, {len(failed)} left out, {there} in open/ in all")
    subject_clips._log(
        closed,
        event="end",
        set=args.set,
        seconds=round(time.perf_counter() - began, 1),
        peak_rss_kb=memory_kb("VmHWM"),
    )
    return 0


# ---- on the host ---------------------------------------------------------------------------------


def container_command(args: argparse.Namespace) -> list[str]:
    work: Path = args.work
    mounts = [("in", "src", ":ro"), ("clips", "clips", ":ro"), ("models", "models", ":ro")]
    mounts += [("open", "out/open", ""), ("closed", "out/closed", "")]
    command = [
        "docker", "run", "--rm", "--name", select_work.container_name("draw", work),
        "--pull", "never",
        "--network", "none", "--memory", args.memory, "--memory-swap", args.memory,
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        *[a for here, there, mode in mounts for a in ("-v", f"{work / here}:/{there}{mode}")],
        "-w", "/src", "--entrypoint", "python", subject_clips.IMAGE,
        "-m", "tests.support.select_clips", "--inside", "--set", args.set,
        "--criteria", f"/src/{CRITERIA_FILE}", "--clips", "/clips", "--models", "/models",
        "--work", "/out",
    ]  # fmt: skip
    if args.limit is not None:
        command += ["--limit", str(args.limit)]
    return command


def prepare(work: Path) -> None:
    """Copy what the container needs into ``work``: Docker cannot mount every drive."""
    root = subject_clips.ROOT
    code = select_work.clear(work, "in")
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(root / "backend/app", code / "app", ignore=ignore)
    shutil.copytree(root / "backend/tests/support", code / "tests/support", ignore=ignore)
    shutil.copy2(CRITERIA, code / CRITERIA_FILE)
    shutil.copy2(LATER, code / LATER_FILE)
    shutil.copy2(subject_clips.CRITERIA, code / subject_clips.CRITERIA_FILE)
    sources = json.loads(subject_clips.CRITERIA.read_text(encoding="utf-8"))["sources"]
    clips, models = (select_work.own_folder(work, name) for name in ("clips", "models"))
    for name in ("open", "closed"):
        select_work.own_folder(work, name)
    select_work.copy_recorded(
        root / "tests/fixtures/pose/generated",
        [s["file"] for s in sources.values()],
        root / "tests/fixtures/football/dataset.json",
        clips,
    )
    for name in ("pose_landmarker_lite.task", "pose_landmarker_full.task"):
        select_work.copy_own(root / "models/pose" / name, models)  # always: one there may be old


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", choices=(*PREFIX, *LATER_PREFIX, "p15"), required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--limit", type=int, help="draw at most this many more clips")
    parser.add_argument("--memory", default="1500m")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    for name in ("--criteria", "--clips", "--models"):
        parser.add_argument(name, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if is_protected(args.work):
        parser.error("this is for clips that the repository draws, not for a protected folder")
    if args.inside:
        return _inside(args)
    try:
        select_work.start(args.work)
        args.work = args.work.resolve()
        prepare(args.work)
    except select_work.WorkError as error:
        parser.error(str(error))
    command = container_command(args)
    return subprocess.run(command, check=False).returncode  # noqa: S603 - fixed arguments


if __name__ == "__main__":
    sys.exit(main())
