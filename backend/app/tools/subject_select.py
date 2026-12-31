"""Follow the one person that the user chose, or say nothing (ADR-031, option 3). An experiment.

Nothing in the app uses this, and its limits are not approved. This is version 3; its rules, and
where every limit comes from: tests/evidence/SPEC-003/subject/prompt17-selection.md. It has no
command line on purpose: the batch runner ``tests/support/select_run.py`` gives it clips that the
repository draws. In a container nothing can tell whose clip it has, so a recording of a real person
needs an outer tool that asks first, as ``scripts/predict_clips.py`` does, and a security review
before that.

``SelectedSubject`` stands around a pose model behind the engine's ``PoseEstimator``: it gives the
model a region of the picture, and gives the engine one pose of the chosen person, or none. Reading
the video, its timestamps, angles and phases stay the engine's. It knows the selections, this frame
and the frames before it, nothing else; a frame that it is not sure about has no pose, and an
earlier pose never fills in. Everybody else who is seen is remembered as long as he could still
come into the chosen one's place. When a body can be either of the two, it is over until the user
chooses again: from then on nobody can say who is who.

With ``alone`` it is version 7 (P18-C1, tests/evidence/SPEC-003/subject/prompt18-criteria.json). A
body that was refused in his own place and never seen beside him is then a doubt, not yet a person:
he is followed on, but the poses are held back, and ``finish`` releases them up to the first
picture in which anybody else who was seen in the clip could have been in his place.

What it can never say: that the chosen person is the right one. A wrong choice is followed too.
"""

import importlib
import importlib.metadata as metadata
import math
import time
from bisect import bisect_left, bisect_right
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from statistics import median
from typing import Annotated, Any, Literal, NamedTuple, Protocol, Self

from pydantic import Field, Strict, model_validator

from app.modules.pose.adapters.mediapipe_pose import NUM_POSES, MediaPipePoseEstimator
from app.modules.pose.domain import Contract, Int, ModelRef, SchemaVersion
from app.modules.pose.extract import DEFAULT_THRESHOLDS, unusable_reason
from app.modules.pose.landmarks import INDEX
from app.modules.pose.model_files import ModelError, ModelSpec, check_model_file
from app.modules.pose.ports import PoseEstimator, RawLandmark
from app.tools.performer import MIN_EXTENT, MIN_INSIDE_CORRECT
from app.tools.subject_check import (
    BODY,
    LIMITS,
    Point,
    Readable,
    _move,  # pyright: ignore[reportPrivateUsage]  # one way to measure a body, not two
    _readable,  # pyright: ignore[reportPrivateUsage]
)

START_SCALES = (0.25, 0.5, 1.0)
"""Sides of the squares looked at around a point, as shares of the longer side of the picture; the
last one is the whole picture."""
BOX_MARGIN = 0.5
"""Added on every side of a box, as a share of its longer side: the model wants to see the person
with something around him."""
BOX_SLACK = 0.15
"""Added on every side of a box, as a share of that side, before the landmarks in it are counted:
nobody draws around hands and feet exactly. Version 1 had none, and refused most boxes."""
MAX_MARGIN = 1.0
"""Body lengths in sight around the person at most: always for the region that stays. A moving one
that grew on while he is unseen would show a small body too small for the model."""
CONTEXT = 0.25
"""Body lengths beyond how far he can have got, so that somebody at that limit is seen whole."""
ROUND_MARGIN = 1.25
ROUND_MS = 125
"""Every 125 ms there is a second, wider look, only to notice the others before they reach him:
1.25 body lengths on every side is what somebody running covers in ``LIMITS.max_gap_ms``."""
MIN_TORSO_MATCH = 0.6
"""The least normalised correlation of a patterned or coloured torso with that of the last confirmed
frame. On the 16 development clips of version 2 every body scored below 0.56 or above 0.61."""
PLAIN, PLAIN_DARK = 0.35, 25.0
"""A torso whose colours lie closer than this to one grey (root mean square; as a share of its
brightness, or in steps of 0 to 255 for a dark one) has neither a pattern nor a colour to correlate:
what is left is noise, a fold or an arm."""
MAX_SHADE = 40.0
"""How far the mean red, green or blue (0 to 255) of a plain torso may be from that of a confirmed
frame."""
SHIRTS = 4
"""Confirmed frames whose torso counts: an arm or a fold spoils one of them, seldom all."""
ALIKE = 0.25
"""Somebody else is in another shirt when fewer of his sightings than this pass for the chosen
one's. One is counted for him beforehand, so that his first three sightings alone never tell."""

PLACE_FLOOR = 0.12
"""Body lengths that the middle of a torso moves between two looks at somebody who stands still."""
TOP_SPEED = 2.2
"""Body lengths a second, about 4 m/s: running, or the leap of a kick. ``LIMITS.max_speed`` also has
to allow for a camera that moves, and is far too wide to tell two people apart."""
RIVAL_MARGIN = 1.25
"""Of somebody else the doubt counts: he may have come a quarter further than that."""
ACCELERATION = 5.6
"""Body lengths a second, each second: 1 g for somebody of 1.75 m. Who stood still is not at full
speed at once, so somebody who stands beside him is not taken for him."""
SPEED_MS = (60, 210)
"""Speed is measured over the sightings of the last 210 ms, and over 60 ms at least."""
FACE = (0.015, 0.3)
POSTURE = (0.06, 0.5)
"""How much a body changes, in body lengths: at any speed, and a second. ``FACE``: from the middle
of the ears to the nose. ``POSTURE``: head, trunk, elbows, wrists, knees and ankles on average, so
that the one leg that kicks does not count for much."""
TWICE = 0.05
"""Body lengths, about 9 cm: two trunks this close are one person that the model reports twice."""

ASIDE_MS = 250
ASIDE = 1.5
"""Version 7 looks left and right of him every 250 ms, 1.5 body lengths far: whoever comes at
``TOP_SPEED`` needs 680 ms for that, so there are two looks at least at everybody who comes."""
ASIDE_LEAST = 0.2
"""Body lengths: a narrower strip at the edge of the picture shows nobody."""
FACES = 5
"""His usual face is the middle one of the last five confirmed: two of them may be misplaced."""
JUMP, STEPS = 0.03, 5
"""Body lengths, about 5 cm, that one step may be longer than his speed in the five steps before or
after it explains. A longer one may have been a change of person."""
CUT_LEAST, CUT_TIMES, CUT_BEFORE = 10.0, 3.0, 8
"""The picture has suddenly changed when the mean difference from the one before (0 to 255) is at
least 10 and at least 3 times the median of the last 8. Chosen, not measured on videos."""


# ---- what the user says --------------------------------------------------------------------------

type Share = Annotated[float, Strict(), Field(ge=0, le=1)]


class PointChoice(Contract):
    x: Share
    y: Share


class BoxChoice(Contract):
    left: Share
    top: Share
    right: Share
    bottom: Share

    @model_validator(mode="after")
    def _has_an_inside(self) -> Self:
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("the box has no inside")
        return self


class Selection(Contract):
    """``arty.subject_selection``: shares of the upright picture at the time of one real frame,
    counted from the first frame of the clip."""

    schema_name: Literal["arty.subject_selection"] = Field("arty.subject_selection", alias="schema")
    version: SchemaVersion = 1
    time_ms: Annotated[Int, Field(ge=0)]
    point: PointChoice | None = None
    box: BoxChoice | None = None

    @model_validator(mode="after")
    def _one_of_two(self) -> Self:
        if (self.point is None) == (self.box is None):
            raise ValueError("a selection is either a point or a box")
        return self


# ---- regions -------------------------------------------------------------------------------------

type Size = tuple[int, int]
type Edges = tuple[float, float, float, float]
"""Left, top, right, bottom in pixels of the picture."""

UNSEEN = RawLandmark(*[math.nan] * 5)


class Region(NamedTuple):
    """Whole pixels of the picture; never beyond it."""

    x: int
    y: int
    width: int
    height: int

    @classmethod
    def around(cls, edges: Edges, margin: float, size: Size) -> Region:
        left, top = (max(0, math.floor(v - margin)) for v in edges[:2])
        right, bottom = (
            min(full, math.ceil(v + margin)) for v, full in zip(edges[2:], size, strict=True)
        )
        return cls(left, top, max(1, right - left), max(1, bottom - top))

    def cut(self, image: Any) -> Any:
        return image[self.y : self.y + self.height, self.x : self.x + self.width].copy()

    def to_picture(self, point: RawLandmark, size: Size) -> RawLandmark:
        """The landmark in shares of the picture. What the model guessed in a part of the picture
        that it was not shown is ``UNSEEN``; beyond the picture the engine's own rule decides."""
        margin = DEFAULT_THRESHOLDS.edge_margin
        in_picture, was_cut = True, False
        mapped: list[float] = []
        for value, start, length, full in zip(
            (point.x, point.y), self[:2], self[2:], size, strict=True
        ):
            place = (start + value * length) / full
            mapped.append(place)
            in_picture = in_picture and -margin <= place <= 1 + margin
            was_cut = was_cut or (value < 0 and start > 0) or (value > 1 and start + length < full)
        if in_picture and was_cut:
            return UNSEEN
        z = point.z * self.width / size[0]
        return RawLandmark(mapped[0], mapped[1], z, point.visibility, point.presence)


# ---- one body ------------------------------------------------------------------------------------


type Shape = Mapping[str, tuple[Point, ...]]
"""Where the parts of a body are, in pixels from its own trunk or head; left and right have no
order, because the model confuses them."""

PAIRS = ("elbow", "wrist", "knee", "ankle")
PARTS_OF_A_POSTURE = 2 + len(PAIRS)  # and the trunk and the head


def _shape(points: Mapping[int, Point], measured: Readable) -> Shape:
    def seen(*names: str) -> list[Point]:
        return [points[INDEX[name]] for name in names if INDEX[name] in points]

    def middle(found: Sequence[Point]) -> Point:
        return sum(x for x, _ in found) / len(found), sum(y for _, y in found) / len(found)

    def from_(origin: Point, *found: Point) -> tuple[Point, ...]:
        return tuple((x - origin[0], y - origin[1]) for x, y in found)

    shoulders = middle(seen("left_shoulder", "right_shoulder"))
    hips = middle(seen("left_hip", "right_hip"))
    shape = {"trunk": from_(hips, shoulders)}
    if nose := seen("nose"):
        shape["head"] = from_(shoulders, *nose)
        if ears := seen("left_ear", "right_ear"):
            shape["face"] = from_(middle(ears), *nose)
    for name in PAIRS:
        if len(pair := seen(f"left_{name}", f"right_{name}")) == 2:
            shape[name] = from_(measured.position, *pair)
    return shape


def _growth(before: Readable, now: Readable) -> float | None:
    """ln of the ratio of the sizes; with one part in common, that one has to do."""
    change = _move(before, now).log_size
    if change is None:
        for part in before.parts.keys() & now.parts.keys():
            change = math.log(now.parts[part] / before.parts[part])
    return change


def _changed(before: Body, now: Body) -> tuple[float, float]:
    """The change of ``FACE`` and of ``POSTURE`` but for the size; what is not seen both times says
    nothing."""
    tall = before.measured.height
    grown = math.exp(_growth(before.measured, now.measured) or 0.0)
    by_part: dict[str, float] = {}
    for name in before.shape.keys() & now.shape.keys():
        a, b = before.shape[name], tuple((x / grown, y / grown) for x, y in now.shape[name])
        by_part[name] = min(
            max(math.dist(p, q) for p, q in zip(a, order, strict=True)) / tall
            for order in (b, b[::-1])
        )
    face = by_part.pop("face", 0.0)
    return face, sum(by_part.values()) / PARTS_OF_A_POSTURE


def _face(body: Body) -> Point | None:
    """From the middle of the ears to the nose, in body lengths."""
    if "face" not in body.shape:
        return None
    x, y = body.shape["face"][0]
    return x / body.measured.height, y / body.measured.height


def _same_posture(before: Body, now: Body) -> bool:
    seconds = (now.measured.pts_ms - before.measured.pts_ms) / 1000
    return all(
        change <= at_once + a_second * seconds
        for change, (at_once, a_second) in zip(_changed(before, now), (FACE, POSTURE), strict=True)
    )


@dataclass(frozen=True, slots=True)
class Body:
    pose: list[RawLandmark]
    measured: Readable
    edges: Edges
    """Around the landmarks that may be measured."""
    usable: int
    shape: Shape


def _body(pose: list[RawLandmark], pts_ms: int, size: Size) -> Body | None:
    """None when the shoulders and hips, or every part of the body, cannot be measured."""
    points = {
        index: (landmark.x * size[0], landmark.y * size[1])
        for index, landmark in enumerate(pose)
        if unusable_reason(landmark, DEFAULT_THRESHOLDS) is None
    }
    measured = _readable(pts_ms, {name: points[i] for name, i in BODY if i in points})
    if measured is None:
        return None
    xs, ys = zip(*points.values(), strict=True)
    edges = min(xs), min(ys), max(xs), max(ys)
    return Body(pose, measured, edges, len(points), _shape(points, measured))


def _reach(ms: int) -> tuple[float, float]:
    """How far a body gets (body lengths) and how much its size changes (ln of the ratio)."""
    seconds = ms / 1000
    return (
        LIMITS.jump_floor + LIMITS.max_speed * seconds,
        LIMITS.size_floor + LIMITS.max_size_rate * seconds,
    )


def _same_size(before: Readable, now: Readable) -> bool:
    change = _growth(before, now)
    return change is None or abs(change) <= _reach(now.pts_ms - before.pts_ms)[1]


def _may_be_the_same(before: Readable, now: Readable) -> bool:
    move = _move(before, now)
    return move.distance <= _reach(move.ms)[0] and _same_size(before, now)


@dataclass(slots=True)
class Track:
    """One person, as far as he was seen."""

    body: Body
    seen: list[tuple[int, Point]] = field(default_factory=list[tuple[int, Point]])
    """Time and place, of the last ``SPEED_MS`` only."""
    sightings: int = 0
    in_his_shirt: int = 0
    """Sightings whose torso could be that of the chosen one."""
    elsewhere: bool = False
    """He was seen where the chosen one could not be: these are two people."""

    def see(self, body: Body) -> None:
        now = body.measured.pts_ms
        self.body = body
        self.seen = [(ms, at) for ms, at in self.seen if now - ms <= SPEED_MS[1]]
        self.seen.append((now, body.measured.position))

    def distance(self, body: Body) -> float:
        return _move(self.body.measured, body.measured).distance

    def reaches(self, body: Body) -> bool:
        """In reach of somebody who moves as a person does, and of his size."""
        before, now = self.body.measured, body.measured
        seconds = (now.pts_ms - before.pts_ms) / 1000
        speed = TOP_SPEED
        first_ms, first = self.seen[0]
        if (ms := before.pts_ms - first_ms) >= SPEED_MS[0]:
            was = math.dist(first, before.position) / before.height / ms * 1000
            speed = min(TOP_SPEED, was + ACCELERATION * seconds)
        return self.distance(body) <= PLACE_FLOOR + speed * seconds and _same_size(before, now)

    @property
    def alike(self) -> bool:
        # In another shirt and only ever in his place: that was he, with an arm before the shirt.
        doubt = 1 if self.elsewhere else 0
        return self.in_his_shirt + doubt >= ALIKE * (self.sightings + doubt)

    def goes_on(self, body: Body) -> bool:
        """This is most likely the same person, whatever he wears."""
        return self.reaches(body) and _same_posture(self.body, body)

    def cannot_be_ruled_out(self, body: Body) -> bool:
        """Of somebody else it is the doubt that counts: a quarter further than anybody was
        seen to go, and in any posture if he is known to be another person."""
        before, now = self.body.measured, body.measured
        seconds = (now.pts_ms - before.pts_ms) / 1000
        return (
            self.distance(body) <= RIVAL_MARGIN * (PLACE_FLOOR + TOP_SPEED * seconds)
            and _same_size(before, now)
            and (self.elsewhere or _same_posture(self.body, body))
        )


def _once_each(bodies: Sequence[Body]) -> list[Body]:
    """Without the second pose of a person whom the model reports twice."""
    kept: list[Body] = []
    for body in sorted(bodies, key=lambda body: -body.usable):
        if all(_move(other.measured, body.measured).distance > TWICE for other in kept):
            kept.append(body)
    return kept


def _apart(a: Body, b: Body) -> bool:
    """Two people, not two poses of one."""
    return _move(a.measured, b.measured).distance > LIMITS.jump_floor


def _is_chosen(body: Body, selection: Selection, size: Size) -> bool:
    if selection.point:
        x, y = selection.point.x * size[0], selection.point.y * size[1]
        left, top, right, bottom = body.edges
        return left <= x <= right and top <= y <= bottom
    assert selection.box is not None  # noqa: S101 - Selection holds one of the two
    left, top, right, bottom = _box_edges(selection.box, size)
    x_slack, y_slack = BOX_SLACK * (right - left), BOX_SLACK * (bottom - top)
    inside = sum(
        left - x_slack <= p.x * size[0] <= right + x_slack
        and top - y_slack <= p.y * size[1] <= bottom + y_slack
        for p in body.pose
        if unusable_reason(p, DEFAULT_THRESHOLDS) is None
    )
    unseen = sum(math.isnan(p.x) for p in body.pose)
    long, low, high = max((right - left, 0, 2), (bottom - top, 1, 3))
    extent = (body.edges[high] - body.edges[low]) / long
    return inside >= MIN_INSIDE_CORRECT * (body.usable + unseen) and extent >= MIN_EXTENT


def _box_edges(box: BoxChoice, size: Size) -> Edges:
    width, height = size
    return box.left * width, box.top * height, box.right * width, box.bottom * height


def _start_regions(selection: Selection, size: Size) -> list[Region]:
    if selection.box:
        edges = _box_edges(selection.box, size)
        long = max(edges[2] - edges[0], edges[3] - edges[1])
        return [Region.around(edges, BOX_MARGIN * long, size)]
    assert selection.point is not None  # noqa: S101 - Selection holds one of the two
    x, y = selection.point.x * size[0], selection.point.y * size[1]
    return [
        Region(0, 0, *size)
        if scale == 1
        else Region.around((x, y, x, y), scale * max(size) / 2, size)
        for scale in START_SCALES
    ]


# ---- the torso -----------------------------------------------------------------------------------


class TorsoTest(Protocol):
    def remember(self, image: Any, body: Readable) -> None: ...

    def same(self, image: Any, body: Readable) -> bool: ...


class TorsoPatch:
    """The colours between shoulders and hips, compared with those of the last ``SHIRTS`` confirmed
    frames. A shirt with a pattern or a colour is compared by normalised correlation, a plain white,
    grey or black one by its mean colour, and a plain one is never the same as another by
    correlation alone. The patch may lie a little beside the place of the last one, because the
    model's hips and shoulders are not exact."""

    ROWS, COLUMNS = 16, 8
    WIDTH = 0.12  # body lengths
    HEIGHT = 0.288  # body lengths, shoulder to hip
    SHIFTS = (-0.06, -0.03, 0.0, 0.03, 0.06)  # body lengths

    def __init__(self) -> None:
        self._numpy: Any = importlib.import_module("numpy")
        self._worn: tuple[tuple[Any, Any, bool], ...] = ()

    def _patch(self, image: Any, body: Readable, right: float, down: float) -> Any:
        np, (x, y), tall = self._numpy, body.position, body.height
        rows = y + (np.linspace(-0.5, 0.5, self.ROWS) * self.HEIGHT + down) * tall
        columns = x + (np.linspace(-0.5, 0.5, self.COLUMNS) * self.WIDTH + right) * tall
        rows = rows.astype(int).clip(0, image.shape[0] - 1)
        columns = columns.astype(int).clip(0, image.shape[1] - 1)
        return image[rows[:, None], columns].astype(float)

    def _pattern(self, patch: Any) -> Any:
        patch = patch - patch.mean()
        length = self._numpy.linalg.norm(patch)
        return patch / length if length else patch

    def _look(self, image: Any, body: Readable) -> tuple[Any, Any, bool]:
        """The patch, its mean colour, and whether it is plain."""
        patch = self._patch(image, body, 0, 0)
        return (
            patch,
            patch.mean(axis=(0, 1)),
            bool(patch.std() < max(PLAIN_DARK, PLAIN * patch.mean())),
        )

    def remember(self, image: Any, body: Readable) -> None:
        patch, colour, plain = self._look(image, body)
        self._worn = (*self._worn, (self._pattern(patch), colour, plain))[-SHIRTS:]

    def same(self, image: Any, body: Readable) -> bool:
        _, colour, plain = self._look(image, body)
        patterns: list[Any] = []
        for pattern, was, was_plain in self._worn:
            if plain or was_plain:
                if float(abs(colour - was).max()) > MAX_SHADE:
                    continue
                if plain and was_plain:
                    return True
            patterns.append(pattern)
        if not patterns:
            return False
        return any(
            float((pattern * now).sum()) >= MIN_TORSO_MATCH
            for right in self.SHIFTS
            for down in self.SHIFTS
            for now in [self._pattern(self._patch(image, body, right, down))]
            for pattern in patterns
        )


# ---- is there anybody else? ----------------------------------------------------------------------


class Sighting(NamedTuple):
    measured: Readable
    in_his_shirt: bool


def _in_reach(a: Readable, b: Readable) -> bool:
    """Somebody else, seen as one of the two, may have been the other, before or after."""
    before, now = (a, b) if a.pts_ms <= b.pts_ms else (b, a)
    seconds = (now.pts_ms - before.pts_ms) / 1000
    far = RIVAL_MARGIN * (PLACE_FLOOR + TOP_SPEED * seconds)
    return _move(before, now).distance <= far and _same_size(before, now)


def _has_jumped(way: Sequence[Readable]) -> bool:
    steps = [(_move(a, b).distance, (b.pts_ms - a.pts_ms) / 1000) for a, b in pairwise(way)]
    speeds = [distance / seconds for distance, seconds in steps]
    for i, (distance, seconds) in enumerate(steps):
        around = (speeds[max(0, i - STEPS) : i], speeds[i + 1 : i + 1 + STEPS])
        usual = max((median(some) for some in around if some), default=0.0)
        if distance > JUMP + usual * seconds:
            return True
    return False


class Company:
    """Everybody else who was seen since the choice, however long ago. Each row is one person as
    far as anybody can tell: a sighting joins the nearest row that reaches it."""

    def __init__(self) -> None:
        self._rows: list[list[Sighting]] = []

    def see(self, seen: Sequence[Sighting]) -> None:
        """The people of one look: no two of them are the same."""
        rows, left = list(self._rows), list(seen)
        while left:
            near = [
                (_move(row[-1].measured, one.measured).distance, i, j)
                for i, row in enumerate(rows)
                for j, one in enumerate(left)
                if _in_reach(row[-1].measured, one.measured)
            ]
            if near:
                _, i, j = min(near)
                rows.pop(i).append(left.pop(j))
            else:
                self._rows.append([left.pop()])

    def could_be(self, him: Readable) -> bool:
        """Somebody could have been there then: he gets there from where he was seen last before,
        and from there to where he was seen next."""
        for row in self._rows:
            if sum(one.in_his_shirt for one in row) + 1 < ALIKE * (len(row) + 1):
                continue
            before = bisect_right(row, him.pts_ms, key=lambda one: one.measured.pts_ms)
            after = bisect_left(row, him.pts_ms, key=lambda one: one.measured.pts_ms)
            nearest = row[max(0, before - 1) : before] + row[after : after + 1]
            if all(_in_reach(one.measured, him) for one in nearest):
                return True
        return False


class CutTest(Protocol):
    def changed(self, image: Any) -> bool:
        """The whole picture is suddenly another one. Asked once for every picture, in order."""
        ...


class PictureCut:
    """Points on a grid, compared with those of the picture before. It misses a cut between two
    pictures of the same place from the same camera (only the person changes), a slow fade, and a
    cut while the camera moves fast. A flash or a jerk counts as a cut, which is the safe side."""

    ROWS, COLUMNS = 36, 64

    def __init__(self) -> None:
        self._numpy: Any = importlib.import_module("numpy")
        self._last: Any = None
        self._differences: list[float] = []

    def changed(self, image: Any) -> bool:
        np = self._numpy
        rows = np.linspace(0, image.shape[0] - 1, self.ROWS).astype(int)
        columns = np.linspace(0, image.shape[1] - 1, self.COLUMNS).astype(int)
        now = image[rows[:, None], columns].astype(float)
        last, self._last = self._last, now
        if last is None:
            return False
        difference = float(abs(now - last).mean())
        usual = median(self._differences) if self._differences else 0.0
        self._differences = [*self._differences, difference][-CUT_BEFORE:]
        return difference >= max(CUT_LEAST, CUT_TIMES * usual)


class Alone(NamedTuple):
    """What version 7 needs besides: ``model`` looks beside him and may be the one that follows
    him; ``cuts`` tells whether somebody can have come without walking in."""

    model: PoseEstimator
    cuts: CutTest


class Held(NamedTuple):
    """A pose that is not given out yet; ``step`` is its place in the trace."""

    step: int
    measured: Readable
    pose: list[RawLandmark]


class Settled(NamedTuple):
    """What the end of the clip says about the provisional pictures, by their time."""

    released: Mapping[int, list[RawLandmark]]
    taken_back: tuple[int, ...]


# ---- following -----------------------------------------------------------------------------------

type State = Literal[
    "before_selection", "not_started", "following", "provisional", "unsure", "lost"
]
NOBODY, SEVERAL = "nobody_there", "more_than_one_there"
LOST = f"not_seen_for_{LIMITS.max_gap_ms}_ms"
MET = "met_somebody_alike"
"""A body was seen that may be the chosen one and may be somebody else who looks like him."""
DOUBT = "is_anybody_else_here"
"""Version 7: a body was refused in his place. The pose is held back until ``finish``."""


class Step(NamedTuple):
    pts_ms: int
    state: State
    reason: str | None
    region: Region | None


class SelectedSubject:
    """A ``PoseEstimator`` that answers for the chosen person only.

    ``model`` looks at regions that move, so it must keep nothing from one picture to the next.
    With ``fixed``, a second model looks at one region that stays, and it alone decides whom it
    sees there, as the engine does with a whole picture.

    Several selections, in the order of time: each starts anew at its frame, and nothing of before
    counts any more, neither his shirt nor the others."""

    def __init__(
        self,
        selection: Selection | Sequence[Selection],
        model: PoseEstimator,
        *,
        fixed: PoseEstimator | None = None,
        torso: TorsoTest | None = None,
        alone: Alone | None = None,
    ) -> None:
        self._choices = [selection] if isinstance(selection, Selection) else list(selection)
        times = [choice.time_ms for choice in self._choices]
        if not times or any(a >= b for a, b in pairwise(times)):
            raise ValueError("there must be a choice, and each must be later than the one before")
        if fixed and len(times) > 1:
            raise ValueError("the model of a fixed region remembers: it takes one choice only")
        if fixed and alone:
            raise ValueError("a fixed region has no doubts to settle")
        self._start_model = model
        self._fixed = fixed
        self._unworn = torso  # nothing remembered yet: each choice gets its own copy
        self._torso: TorsoTest | None = None if fixed else torso
        self._him: Track | None = None
        self._others: list[Track] = []
        self._looked_round: int | None = None
        self._fixed_region: Region | None = None
        self._ended: tuple[State, str] | None = None
        self._alone = alone
        self._company = Company()
        self._looks: list[list[Body]] = []
        """What each look at this picture showed."""
        self._looked_aside: int | None = None
        self._faces: list[Point] = []
        self._places: list[Readable] = []
        """Where he was in every confirmed picture since the choice, up to the doubt."""
        self._cuts: list[int] = []
        """Since the choice. After one, version 3 decides: a cut brings somebody without a way."""
        self._doubted: int | None = None
        """The place in the trace of the first picture that is provisional."""
        self._refuted = False
        """The doubt was no misplaced nose after all: nothing after it is released."""
        self._held: list[Held] = []
        self._released: dict[int, list[RawLandmark]] = {}
        self._taken_back: list[int] = []
        self.trace: list[Step] = []
        """While the state is ``provisional`` it is not final: ``finish`` or the next choice makes
        it ``following``, or ``lost`` from the first picture that is taken back."""
        self.stage_ms = {"crop": 0.0, "inference": 0.0, "torso": 0.0}

    @property
    def model(self) -> ModelRef:
        return self._start_model.model

    @property
    def num_poses(self) -> int:
        return self._start_model.num_poses

    def close(self) -> None:
        self._choices = []
        self._end("lost", "closed")
        try:
            self._start_model.close()
        finally:
            if self._fixed:
                self._fixed.close()
            if self._alone and self._alone.model is not self._start_model:
                self._alone.model.close()

    def finish(self) -> Settled:
        """After the last picture and before ``close``: what became of the provisional ones."""
        self._settle()
        return Settled(self._released, tuple(self._taken_back))

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        size = (int(image.shape[1]), int(image.shape[0]))
        self._looks = []
        if not self._alone:
            return self._answer(image, timestamp_ms, size)
        if self._alone.cuts.changed(image):
            self._cuts.append(timestamp_ms)
        poses = self._answer(image, timestamp_ms, size)
        self._look_for_company(self._alone.model, image, timestamp_ms, size)
        if self._doubted is None or not poses:
            return poses
        assert self._him is not None  # noqa: S101 - there is a pose, so he is followed
        self._held.append(Held(len(self.trace) - 1, self._him.body.measured, poses[0]))
        self.trace[-1] = self.trace[-1]._replace(state="provisional", reason=DOUBT)
        return []

    def _answer(self, image: Any, timestamp_ms: int, size: Size) -> list[list[RawLandmark]]:
        choice = None
        while self._choices and self._choices[0].time_ms <= timestamp_ms:
            choice = self._choices.pop(0)
        if choice:
            self._settle()
            unworn = self._unworn
            self._end("not_started", "no_frame_at_that_time")
            if timestamp_ms == choice.time_ms:
                if not self._fixed:
                    self._torso = copy(unworn) if self._choices else unworn
                return self._start(choice, image, timestamp_ms, size)
        if self._ended:
            return self._say(timestamp_ms, *self._ended)
        if self._him is None:
            return self._say(timestamp_ms, "before_selection", "before_selection")
        if self._fixed and self._fixed_region:
            region = self._fixed_region
            poses = self._look(self._fixed, image, region, timestamp_ms, size)
            if len(poses) == 1:
                return self._say(timestamp_ms, "following", None, region, poses)
            return self._say(timestamp_ms, "unsure", SEVERAL if poses else NOBODY, region, poses)
        return self._follow(image, timestamp_ms, size)

    def _end(self, state: State, reason: str) -> None:
        """Nobody is looked for any more: his shirt, his body and the others are forgotten."""
        self._ended = state, reason
        self._fixed_region = None
        if reason == "closed":
            self._held, self._doubted, self._looks = [], None, []
            self._company, self._faces, self._places = Company(), [], []
            self._released, self._taken_back = {}, []
        self._him, self._others, self._torso, self._looked_round = None, [], None, None
        if not self._choices:
            self._unworn = None

    def _settle(self) -> None:
        """Release what was held back up to the first picture that somebody else could be in; from
        there on it ends as version 3 does."""
        if self._doubted is not None:
            first = self._trace_from_doubt_on()
            good = [one for one in self._held if first is None or one.step < first]
            for one in good:
                self._released[one.measured.pts_ms] = one.pose
                self.trace[one.step] = self.trace[one.step]._replace(state="following", reason=None)
            self._taken_back += [one.measured.pts_ms for one in self._held[len(good) :]]
            if first is not None:
                region = self.trace[first].region
                for i in range(first, len(self.trace)):
                    self.trace[i] = Step(self.trace[i].pts_ms, "lost", MET, region)
                    region = None
        self._company, self._looked_aside, self._cuts = Company(), None, []
        self._faces, self._places = [], []
        self._doubted, self._refuted, self._held = None, False, []

    def _trace_from_doubt_on(self) -> int | None:
        """Where in the trace somebody else could first be in his place, if anywhere."""
        swapped = _has_jumped(self._places) or any(map(self._company.could_be, self._places))
        if self._refuted or swapped:
            return self._doubted  # who may have come before the doubt may be the one followed
        cut = next(iter(self._cuts), math.inf)
        for number, one in enumerate(self._held):
            if one.measured.pts_ms >= cut or self._company.could_be(one.measured):
                return one.step if number else self._doubted
        return None

    def _start(self, choice: Selection, image: Any, ts: int, size: Size) -> list[list[RawLandmark]]:
        found: list[Body] = []
        others: list[Body] = []
        several = False
        for region in _start_regions(choice, size):
            poses = self._look(self._start_model, image, region, ts, size)
            bodies = [body for pose in poses if (body := _body(pose, ts, size))]
            self._looks.append(_once_each(bodies))
            chosen = [body for body in bodies if _is_chosen(body, choice, size)]
            several = several or len(chosen) > 1
            found += chosen
            others += [body for body in bodies if body not in chosen]
        if not found:
            self._end("not_started", NOBODY)
            return self._say(ts, "not_started", NOBODY)
        best = max(found, key=lambda body: body.usable)  # the first of equals: the closest look
        if several or not all(_may_be_the_same(best.measured, b.measured) for b in found):
            self._end("not_started", SEVERAL)
            return self._say(ts, "not_started", SEVERAL)
        self._ended = None
        self._cuts = []
        if self._fixed:
            margin = MAX_MARGIN * best.measured.height
            self._fixed_region = Region.around(best.edges, margin, size)
        self._him = Track(best)
        return self._confirm(self._him, image, best, None, _once_each(others))

    def _follow(self, image: Any, ts: int, size: Size) -> list[list[RawLandmark]]:
        assert self._him is not None  # noqa: S101 - detect() calls this after a start only
        him, last = self._him, self._him.body.measured
        if ts - last.pts_ms > LIMITS.max_gap_ms:
            self._end("lost", LOST)
            return self._say(ts, "lost", LOST)
        around = self._look_round(image, ts, size)
        margin = min(MAX_MARGIN, _reach(ts - last.pts_ms)[0] + CONTEXT)
        region = Region.around(him.body.edges, margin * last.height, size)
        bodies = self._bodies(image, region, ts, size)
        # As long as somebody who is not seen could have come here, he counts.
        self._others = [
            other for other in self._others if ts - other.body.measured.pts_ms <= LIMITS.max_gap_ms
        ]
        rivals = [other for other in self._others if other.alike]
        if bodies and not any(him.goes_on(body) for body in bodies):
            # Of two people who are close the model often reports one only: look at his place alone.
            bodies = _once_each([*bodies, *self._close_look(him, image, ts, size)])
        around = [
            body
            for body in around
            if him.distance(body) > LIMITS.jump_floor and all(_apart(body, near) for near in bodies)
        ]
        fits = [body for body in bodies if him.goes_on(body)]
        if not (fits or rivals) and self.trace[-1].state in ("following", "provisional"):
            # From one frame to the next a camera may jerk, if there is nobody to take him for.
            fits = [
                body
                for body in bodies
                if _may_be_the_same(last, body.measured) and _same_posture(him.body, body)
            ]
        if not fits:
            self._remember(image, [*bodies, *around])
            return self._say(ts, "unsure", "another_body" if bodies else NOBODY, region)
        fits = [body for body in fits if self._in_his_shirt(image, body)]
        if len(fits) != 1:
            self._remember(image, [*bodies, *around])
            return self._say(ts, "unsure", SEVERAL if fits else "torso_differs", region)
        found = fits[0]
        rest = [body for body in [*bodies, *around] if body is not found]
        for other in self._others:
            if not other.cannot_be_ruled_out(found):
                continue
            if not other.alike:
                # He wears something else, but it is he who was here a moment ago.
                later = other.body.measured.pts_ms > last.pts_ms
                if other.elsewhere and later and other.goes_on(found):
                    self._remember(image, [*bodies, *around])
                    return self._say(ts, "unsure", "another_body", region)
                continue
            if not any(self._is_there(other, body, found) for body in rest):
                rest += [
                    body
                    for body in self._close_look(other, image, ts, size)
                    if self._is_there(other, body, found)
                ][:1]
            if not any(self._is_there(other, body, found) for body in rest):
                if self._is_a_doubt(other, him, found):
                    if self._doubted is None:
                        self._doubted = len(self.trace)
                    continue
                self._refuted = not other.elsewhere
                self._end("lost", MET)
                return self._say(ts, "lost", MET, region)
        return self._confirm(him, image, found, region, rest)

    def _is_a_doubt(self, other: Track, him: Track, found: Body) -> bool:
        """The other one was only ever seen in his place, and this body has his usual face and his
        posture: so far that was he, misplaced by the model. A double keeps a face of his own."""
        if not self._alone or other.elsewhere or self._company.could_be(found.measured):
            return False
        if self._cuts:
            return False
        face = _face(found)
        if face is None or not self._faces:
            return False
        usual = median(x for x, _ in self._faces), median(y for _, y in self._faces)
        posture = _changed(him.body, found)[1]
        return math.dist(face, usual) <= FACE[0] and posture <= POSTURE[0]

    def _look_for_company(self, model: PoseEstimator, image: Any, ts: int, size: Size) -> None:
        """Remember everybody whom this picture shows beside him, and look left and right of him."""
        if self._him is None:
            return
        him = self._him.body
        for bodies in self._looks:
            self._notice(image, bodies, him, TWICE)
        if self._looked_aside is not None and ts - self._looked_aside < ASIDE_MS:
            return
        self._looked_aside = ts
        tall, (left, top, right, bottom) = him.measured.height, him.edges
        top, bottom = top - CONTEXT * tall, bottom + CONTEXT * tall
        for start, end in ((left - ASIDE * tall, left), (right, right + ASIDE * tall)):
            if min(end, size[0]) - max(start, 0) < ASIDE_LEAST * tall:
                continue
            region = Region.around((start, top, end, bottom), 0, size)
            poses = self._look(model, image, region, ts, size)
            seen = _once_each([body for pose in poses if (body := _body(pose, ts, size))])
            self._notice(image, seen, him, LIMITS.jump_floor)

    def _notice(self, image: Any, bodies: Sequence[Body], him: Body, apart: float) -> None:
        """Of one look: whoever is not he. ``apart`` is for a look that shows him too; without him
        a body has to be where he cannot be."""
        assert self._him is not None  # noqa: S101 - as in _look_for_company()
        near = sorted(bodies, key=self._him.distance)
        if near and him.measured.pts_ms != near[0].measured.pts_ms:
            # He is not confirmed in this picture: the nearest may be he, if he can be there.
            first = near.pop(0)
            if self._him.distance(first) > LIMITS.jump_floor and not self._him.reaches(first):
                near.append(first)
        elif near and self._him.distance(near[0]) > TWICE:
            apart = LIMITS.jump_floor
        others = [body for body in near if self._him.distance(body) > apart]
        self._company.see(
            [Sighting(body.measured, self._in_his_shirt(image, body)) for body in others]
        )

    def _is_there(self, other: Track, body: Body, found: Body) -> bool:
        """The other one is seen beside the chosen one, where that one cannot be."""
        assert self._him is not None  # noqa: S101 - _follow() calls this
        return (
            other.cannot_be_ruled_out(body) and not self._him.reaches(body) and _apart(body, found)
        )

    def _bodies(self, image: Any, region: Region, ts: int, size: Size) -> list[Body]:
        poses = self._look(self._start_model, image, region, ts, size)
        bodies = _once_each([body for pose in poses if (body := _body(pose, ts, size))])
        self._looks.append(bodies)
        return bodies

    def _close_look(self, track: Track, image: Any, ts: int, size: Size) -> list[Body]:
        margin = CONTEXT * track.body.measured.height
        return self._bodies(image, Region.around(track.body.edges, margin, size), ts, size)

    def _look_round(self, image: Any, ts: int, size: Size) -> list[Body]:
        assert self._him is not None  # noqa: S101 - as in _follow()
        if self._looked_round is not None and ts - self._looked_round < ROUND_MS:
            return []
        self._looked_round = ts
        him = self._him.body
        region = Region.around(him.edges, ROUND_MARGIN * him.measured.height, size)
        return self._bodies(image, region, ts, size)

    def _in_his_shirt(self, image: Any, body: Body) -> bool:
        if not self._torso:
            return True
        with self._timed("torso"):
            return self._torso.same(image, body.measured)

    def _remember(self, image: Any, bodies: Sequence[Body]) -> None:
        """These bodies are not confirmed as the chosen one: whose are they?"""
        him, tracks, left = self._him, list(self._others), list(bodies)
        while left:
            near = [
                (track.distance(body), i, j)
                for i, track in enumerate(tracks)
                for j, body in enumerate(left)
                if track.reaches(body)
            ]
            if near:
                _, i, j = min(near)
                track, body = tracks.pop(i), left.pop(j)
            else:
                body = left.pop()
                track = Track(body)
                self._others.append(track)
            track.sightings += 1
            track.in_his_shirt += self._in_his_shirt(image, body)
            if him and him.distance(body) > LIMITS.jump_floor and not him.reaches(body):
                track.elsewhere = True
            track.see(body)

    def _confirm(
        self,
        him: Track,
        image: Any,
        body: Body,
        region: Region | None,
        others: Sequence[Body],
    ) -> list[list[RawLandmark]]:
        him.see(body)
        if face := _face(body):
            self._faces = [*self._faces, face][-FACES:]
        if self._alone and self._doubted is None:
            self._places.append(body.measured)
        if not self._fixed:
            if self._torso:
                with self._timed("torso"):
                    self._torso.remember(image, body.measured)
            self._remember(image, others)
            # Somebody only ever seen in his place, and not beside him now, was a mistake.
            ts = body.measured.pts_ms
            self._others = [
                other
                for other in self._others
                if other.elsewhere or other.body.measured.pts_ms == ts
            ]
        return self._say(body.measured.pts_ms, "following", None, region, [body.pose])

    def _look(
        self, model: PoseEstimator, image: Any, region: Region, ts: int, size: Size
    ) -> list[list[RawLandmark]]:
        with self._timed("crop"):
            part = region.cut(image)
        with self._timed("inference"):
            poses = model.detect(part, ts)
        return [[region.to_picture(point, size) for point in pose] for pose in poses]

    def _say(
        self,
        ts: int,
        state: State,
        reason: str | None,
        region: Region | None = None,
        poses: Sequence[list[RawLandmark]] = (),
    ) -> list[list[RawLandmark]]:
        self.trace.append(Step(ts, state, reason, region))
        return list(poses)

    @contextmanager
    def _timed(self, stage: str) -> Generator[None]:
        started = time.perf_counter()
        yield
        self.stage_ms[stage] += (time.perf_counter() - started) * 1000


# ---- MediaPipe, one picture at a time ------------------------------------------------------------


class ImagePoseEstimator:
    """The app's model file and options in IMAGE mode: VIDEO mode remembers where in the picture a
    body was, which means nothing once the region has moved."""

    def __init__(self, spec: ModelSpec, path: Path) -> None:
        check_model_file(path, spec)
        try:
            self._mediapipe: Any = importlib.import_module("mediapipe")
            tasks: Any = importlib.import_module("mediapipe.tasks.python")
            vision: Any = importlib.import_module("mediapipe.tasks.python.vision")
        except ImportError as error:
            raise ModelError("runtime_missing", "install the worker extra") from error
        options = vision.PoseLandmarkerOptions(
            base_options=tasks.BaseOptions(model_asset_path=str(path)),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=NUM_POSES,
            output_segmentation_masks=False,
        )
        try:
            self._landmarker: Any = vision.PoseLandmarker.create_from_options(options)
        except Exception as error:  # as in MediaPipePoseEstimator
            raise ModelError("model_load_failed", type(error).__name__) from error
        self.num_poses = NUM_POSES
        self.model = ModelRef(
            model_id=spec.model_id,
            variant=spec.variant,
            version=spec.version,
            sha256=spec.sha256,
            runtime="mediapipe-tasks-python",
            runtime_version=metadata.version("mediapipe"),
        )

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        mp = self._mediapipe
        try:
            frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)
            result = self._landmarker.detect(frame)
        except (RuntimeError, ValueError) as error:
            raise ModelError("inference_failed", type(error).__name__) from error
        return [[self._point(p) for p in pose] for pose in result.pose_landmarks]

    @staticmethod
    def _point(p: Any) -> RawLandmark:
        return RawLandmark(
            float(p.x), float(p.y), float(p.z), float(p.visibility or 0), float(p.presence or 0)
        )

    def close(self) -> None:
        self._landmarker.close()


def open_subject(
    selection: Selection | Sequence[Selection],
    spec: ModelSpec,
    path: Path,
    *,
    fixed: bool,
    torso: bool,
    alone: bool = False,
) -> SelectedSubject:
    model = ImagePoseEstimator(spec, path)
    try:
        return SelectedSubject(
            selection,
            model,
            fixed=MediaPipePoseEstimator(spec, path) if fixed else None,
            torso=TorsoPatch() if torso and not fixed else None,
            alone=Alone(model, PictureCut()) if alone else None,
        )
    except BaseException:
        model.close()
        raise
