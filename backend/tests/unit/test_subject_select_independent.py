"""The promises of the selection prototype (SPEC-003, ADR-031 option 3), tested by QA.

Expected values come from tests/evidence/SPEC-003/subject/prompt16c-selection.md (sections 1-6 and
8), from the truth of the drawn scene (pixels) and from hand arithmetic, never from the output.
The scene, the model and the torso double here are independent of the author's tests.
"""

# ruff: noqa: S311 - seeded random: the same scenes every time, nothing secret

import ast
import builtins
import gc
import importlib.util
import math
import os
import random
import weakref
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.domain import DecoderInfo, ModelRef
from app.modules.pose.extract import DEFAULT_THRESHOLDS, extract_pose, unusable_reason
from app.modules.pose.landmarks import INDEX
from app.modules.pose.model_files import ModelError
from app.modules.pose.ports import DecodedFrame, RawLandmark
from app.tools import subject_select
from app.tools.subject_select import Region, SelectedSubject, Selection
from pydantic import ValidationError

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
needs_numpy = pytest.mark.skipif(not HAS_NUMPY, reason="the marked part: needs numpy")


def seeds(n: int, start: int = 0) -> Any:
    return pytest.mark.parametrize(
        "seed", range(start, start + n), ids=[f"seed{s}" for s in range(start, start + n)]
    )


# ---- the drawn scene -----------------------------------------------------------------------------

# (dx, dy) from the middle of the torso, in standing heights; shoulder-hip 0.288, hip-knee 0.245,
# knee-ankle 0.246 as in Drillis and Contini.
JOINTS = {
    "shoulder": (0.09, -0.144),
    "hip": (0.07, 0.144),
    "knee": (0.08, 0.389),
    "ankle": (0.08, 0.635),
}
ALL = frozenset(INDEX.values())
TORSO_ONLY = frozenset(
    INDEX[f"{side}_{joint}"] for side in ("left", "right") for joint in ("shoulder", "hip")
)


@dataclass(frozen=True)
class Person:
    name: str
    cx: float  # middle of the torso, pixels of the whole picture
    cy: float
    tall: float  # standing height, pixels
    shirt: str = "red"
    seen: frozenset[int] = ALL
    bend: float = 0.0  # moves the left ankle sideways: changes the knee angle
    facing: float = 0.0  # moves the nose sideways, in standing heights: another way of looking

    def pixels(self) -> list[tuple[float, float, float]]:
        points = []
        for name, index in sorted(INDEX.items(), key=lambda item: item[1]):
            side = -1 if name.startswith("left") else 1
            joint = name.split("_", 1)[-1]
            if joint in JOINTS:
                dx, dy = JOINTS[joint]
                dx *= side
            else:  # head, arms, feet: anywhere inside the body's box
                dx, dy = side * 0.001 * (index % 7) * 10, -0.3 + 0.025 * index
            if index == INDEX["left_ankle"]:
                dx += self.bend
            if index == INDEX["nose"]:
                dx += self.facing
            z = 0.001 * index * self.tall
            points.append((self.cx + dx * self.tall, self.cy + dy * self.tall, z))
        return points


@dataclass(eq=False)
class Picture:
    """What ``Region.cut`` needs of an array: a shape, two slices and a copy. No pixels."""

    people: tuple[Person, ...]
    full: tuple[int, int]
    left: int = 0
    top: int = 0
    width: int = 0
    height: int = 0
    view: bool = False
    log: list[weakref.ref[Picture]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.width = self.width or self.full[0]
        self.height = self.height or self.full[1]
        self.log.append(weakref.ref(self))

    @property
    def shape(self) -> tuple[int, int, int]:
        return (self.height, self.width, 3)

    def __getitem__(self, key: tuple[slice, slice]) -> Picture:
        rows, columns = key
        assert 0 <= rows.start < rows.stop <= self.height, "a region beyond the picture"
        assert 0 <= columns.start < columns.stop <= self.width, "a region beyond the picture"
        return replace(
            self,
            left=self.left + columns.start,
            top=self.top + rows.start,
            width=columns.stop - columns.start,
            height=rows.stop - rows.start,
            view=True,
        )

    def copy(self) -> Picture:
        return replace(self, view=False)


class Model:
    """Sees whoever has the middle of the torso in what it is given, at most two, the larger first,
    and guesses all 33 landmarks of each, also those outside the crop."""

    num_poses = 2
    model = ModelRef(
        model_id="fake",
        variant="lite",
        version="1",
        sha256="0" * 64,
        runtime="none",
        runtime_version="0",
    )

    def __init__(self, fail_at: int | None = None) -> None:
        self.closed = 0
        self.fail_at = fail_at
        self.shown: list[tuple[int, int, int, int, int]] = []

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        assert not image.view, "the model was given a view into the frame, not a copy"
        if timestamp_ms == self.fail_at:
            raise ModelError("inference_failed", "made up")
        self.shown.append((timestamp_ms, image.left, image.top, image.width, image.height))
        there = [
            p
            for p in image.people
            if image.left <= p.cx < image.left + image.width
            and image.top <= p.cy < image.top + image.height
        ]
        there.sort(key=lambda p: -p.tall)
        return [
            [
                RawLandmark(
                    (x - image.left) / image.width,
                    (y - image.top) / image.height,
                    z / image.width,
                    0.9 if index in p.seen else 0.1,
                    0.9,
                )
                for index, (x, y, z) in enumerate(p.pixels())
            ]
            for p in there[:2]
        ]

    def close(self) -> None:
        self.closed += 1


class Shirts:
    """A torso test that knows the colour of the shirt nearest to the place it is asked about."""

    def __init__(self) -> None:
        self.worn = ""

    @staticmethod
    def _at(image: Picture, body: Any) -> str:
        x, y = body.position
        return min(image.people, key=lambda p: math.hypot(p.cx - x, p.cy - y)).shirt

    def remember(self, image: Picture, body: Any) -> None:
        self.worn = self._at(image, body)

    def same(self, image: Picture, body: Any) -> bool:
        return self._at(image, body) == self.worn


def point(person: Person, size: tuple[int, int], time_ms: int = 0) -> Selection:
    return Selection.model_validate(
        {"time_ms": time_ms, "point": {"x": person.cx / size[0], "y": person.cy / size[1]}}
    )


def play(
    subject: SelectedSubject,
    size: tuple[int, int],
    frames: list[tuple[int, tuple[Person, ...]]],
    log: list[Any] | None = None,
) -> list[list[list[RawLandmark]]]:
    log = [] if log is None else log
    return [subject.detect(Picture(people, size, log=log), ts) for ts, people in frames]


def who(poses: list[list[RawLandmark]], people: tuple[Person, ...], size: tuple[int, int]) -> str:
    """Whom an answer shows, by the truth of the scene: the one whose shoulders it names."""
    assert len(poses) == 1
    mark = poses[0][INDEX["left_shoulder"]]
    x, y = mark.x * size[0], mark.y * size[1]
    i = INDEX["left_shoulder"]
    return min(people, key=lambda p: math.dist((x, y), p.pixels()[i][:2])).name


def bits(steps: list[Any]) -> str:
    return repr(steps)  # repr keeps every digit, and NaN equals NaN


# ---- a. geometry ---------------------------------------------------------------------------------


def _random_region(rng: random.Random, width: int, height: int, kind: int) -> Region:
    w = (1, width, rng.randint(1, width))[kind % 3]
    h = (rng.randint(1, height), 1, height)[kind % 3]
    x = (0, width - w, rng.randint(0, width - w))[rng.randrange(3)]
    y = (0, height - h, rng.randint(0, height - h))[rng.randrange(3)]
    return Region(x, y, w, h)


def _off_the_edge(rng: random.Random, low: float, high: float) -> float:
    """A place in [low, high] in shares of the picture, not on the border itself."""
    return low + (high - low) * rng.uniform(1e-6, 1 - 1e-6)


@seeds(300)
def test_a_landmark_in_the_region_comes_back_and_outside_it_is_unseen(seed: int) -> None:
    rng = random.Random(seed)
    width, height = rng.choice(
        [(1280, 720), (720, 1280), (641, 479), (rng.randint(2, 4000), rng.randint(2, 4000))]
    )
    region = _random_region(rng, width, height, seed)
    for _ in range(40):
        fx, fy = rng.random(), rng.random()  # inside the region
        px, py = region.x + fx * region.width, region.y + fy * region.height
        given = RawLandmark(fx, fy, rng.uniform(-2, 2), rng.random(), rng.random())
        got = region.to_picture(given, (width, height))
        assert got.x == pytest.approx(px / width, abs=1e-12)
        assert got.y == pytest.approx(py / height, abs=1e-12)
        # z is in widths of the picture the model was given: the same pixels in widths of this one
        assert got.z == pytest.approx(given.z * region.width / width, abs=1e-12)
        assert (got.visibility, got.presence) == (given.visibility, given.presence)

        # a point of the picture, anywhere; a point far beyond the picture
        for share_x, share_y in (
            (rng.random(), rng.random()),
            (_off_the_edge(rng, 1.03, 3), rng.random()),
            (rng.random(), _off_the_edge(rng, -3, -0.03)),
        ):
            qx, qy = share_x * width, share_y * height
            guess = RawLandmark(
                (qx - region.x) / region.width, (qy - region.y) / region.height, 0.0, 0.9, 0.9
            )
            got = region.to_picture(guess, (width, height))
            beyond = not (0 <= share_x <= 1 and 0 <= share_y <= 1)
            outside = not (0 <= guess.x <= 1 and 0 <= guess.y <= 1)
            if beyond:  # the engine's own rule: kept, and out of the frame
                assert got.x == pytest.approx(share_x, abs=1e-9)
                assert got.y == pytest.approx(share_y, abs=1e-9)
                assert unusable_reason(got, DEFAULT_THRESHOLDS) == "out_of_frame"
            elif outside:
                assert all(math.isnan(v) for v in (got.x, got.y, got.z, got.visibility))
            else:
                assert (got.x, got.y) == pytest.approx((share_x, share_y), abs=1e-9)


@pytest.mark.parametrize("value", [0.0, 1.0])
def test_a_landmark_on_the_border_of_the_region_is_seen(value: float) -> None:
    got = Region(10, 20, 30, 40).to_picture(RawLandmark(value, value, 0, 0.9, 0.9), (100, 100))
    assert (got.x, got.y) == pytest.approx(((10 + 30 * value) / 100, (20 + 40 * value) / 100))


@pytest.mark.parametrize(
    "edges", [(0, 0, 0, 0), (641, 479, 641, 479), (-9.5, -9.5, 2000, 2000), (640.2, 0, 640.3, 1)]
)
@pytest.mark.parametrize("margin", [0.001, 0.5, 3000.0])
def test_a_region_is_whole_pixels_inside_the_picture(edges: Any, margin: float) -> None:
    r = Region.around(edges, margin, (641, 479))
    assert all(type(v) is int for v in r)
    assert 0 <= r.x < 641 and 0 <= r.y < 479
    assert r.width >= 1 and r.height >= 1
    assert r.x + r.width <= 641 and r.y + r.height <= 479
    left, top, right, bottom = edges
    assert r.x <= max(0, left - margin) and r.y <= max(0, top - margin)
    assert r.x + r.width >= min(641, right + margin)
    assert r.y + r.height >= min(479, bottom + margin)


def _angle(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    u, v = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
    return math.degrees(math.acos((u[0] * v[0] + u[1] * v[1]) / math.hypot(*u) / math.hypot(*v)))


def _knee_and_trunk(points: list[tuple[float, float]]) -> tuple[float, float]:
    at = {name: points[index] for name, index in INDEX.items()}
    knee = _angle(at["left_hip"], at["left_knee"], at["left_ankle"])
    mid = [
        (
            (at[f"left_{j}"][0] + at[f"right_{j}"][0]) / 2,
            (at[f"left_{j}"][1] + at[f"right_{j}"][1]) / 2,
        )
        for j in ("shoulder", "hip")
    ]
    trunk = math.degrees(math.atan2(mid[0][0] - mid[1][0], mid[1][1] - mid[0][1]))
    return knee, trunk


@seeds(60)
def test_followed_poses_are_the_truth_in_the_picture_with_the_same_angles(seed: int) -> None:
    rng = random.Random(seed)
    size = (rng.randint(301, 2000) | 1, rng.randint(301, 2000))
    short = min(size)
    tall = rng.uniform(0.3, 0.9) * short
    # the torso stays in the picture; legs, head and arms may leave it
    low_x, high_x = 0.1 * tall, size[0] - 0.1 * tall
    low_y, high_y = 0.2 * tall, size[1] - 0.2 * tall
    cx = rng.choice([low_x, high_x, rng.uniform(low_x, high_x)])
    cy = rng.choice([low_y, high_y, rng.uniform(low_y, high_y)])
    who_ = Person("chosen", cx, cy, tall)
    frames = []
    for i in range(12):
        who_ = replace(
            who_,
            cx=min(high_x, max(low_x, who_.cx + rng.uniform(-0.1, 0.1) * tall)),
            cy=min(high_y, max(low_y, who_.cy + rng.uniform(-0.1, 0.1) * tall)),
            bend=rng.uniform(-0.2, 0.2),
        )
        frames.append((i * 33, (who_,)))
    selection = point(frames[0][1][0], size)
    model = Model()
    subject = SelectedSubject(selection, model, torso=Shirts())
    answers = play(subject, size, frames)
    followed = 0
    for (_, (truth,)), poses, step in zip(frames, answers, subject.trace, strict=True):
        if not poses:
            continue
        followed += 1
        (pose,) = poses
        truth_px = truth.pixels()
        seen = []
        for index, mark in enumerate(pose):
            px, py, pz = truth_px[index]
            if math.isnan(mark.x):
                assert 0 <= px <= size[0] and 0 <= py <= size[1], "only a place in the picture"
                if step.region:
                    r = step.region
                    assert not (r.x <= px <= r.x + r.width and r.y <= py <= r.y + r.height)
                continue
            assert (mark.x * size[0], mark.y * size[1]) == pytest.approx((px, py), abs=1e-6)
            assert mark.z * size[0] == pytest.approx(pz, abs=1e-6)
            seen.append(index)
        legs = [INDEX[f"{s}_{j}"] for s in ("left", "right") for j in ("shoulder", "hip")]
        legs += [INDEX["left_knee"], INDEX["left_ankle"]]
        if set(legs) <= set(seen):
            got = _knee_and_trunk([(m.x * size[0], m.y * size[1]) for m in pose])
            want = _knee_and_trunk([(x, y) for x, y, _ in truth_px])
            assert got == pytest.approx(want, abs=1e-6)
    assert followed == len(frames), [s.reason for s in subject.trace]
    for _, left, top, width, height in model.shown:  # crops only: nothing resized or padded
        assert left >= 0 and top >= 0 and left + width <= size[0] and top + height <= size[1]
    for step in subject.trace[1:]:
        assert step.region is not None
        assert (step.pts_ms, *step.region) in model.shown


@needs_numpy
@seeds(30)
def test_np_the_crop_is_a_copy_of_exactly_those_pixels(seed: int) -> None:
    import numpy as np

    rng = random.Random(seed)
    width, height = rng.randint(1, 90), rng.randint(1, 90)
    frame = np.frombuffer(rng.randbytes(width * height * 3), np.uint8).reshape(height, width, 3)
    frame = frame.copy()
    before = frame.copy()
    region = _random_region(rng, width, height, seed)
    part = region.cut(frame)
    assert part.shape == (region.height, region.width, 3)
    assert np.array_equal(part, before[region.y :, region.x :][: region.height, : region.width])
    assert part.flags.writeable and part.flags.c_contiguous
    assert not np.shares_memory(part, frame)
    part[:] = 7
    assert np.array_equal(frame, before)


# ---- b. causality --------------------------------------------------------------------------------

SIZE = (1280, 720)


def _walkers(rng: random.Random, count: int, length: int) -> list[tuple[int, tuple[Person, ...]]]:
    people = [
        Person(
            f"p{i}",
            rng.uniform(200, 1080),
            rng.uniform(250, 450),
            rng.uniform(150, 350),
            rng.choice(["red", "blue"]) if i else "red",
        )
        for i in range(count)
    ]
    frames, ts = [], 0
    for i in range(length):
        people = [
            replace(p, cx=p.cx + rng.uniform(-40, 40), cy=p.cy + rng.uniform(-15, 15))
            for p in people
        ]
        there = tuple(p for p in people if i == 0 or rng.random() > 0.2)
        frames.append((ts, there))
        ts += rng.choice([16, 33, 33, 40, 200, 600 if rng.random() < 0.2 else 33])
    return frames


def _run(selection: Selection, frames: Any, mode: str) -> tuple[list[Any], SelectedSubject]:
    subject = SelectedSubject(
        selection,
        Model(),
        fixed=Model() if mode == "C" else None,
        torso=Shirts() if mode == "D" else None,
    )
    answers = play(subject, SIZE, frames)
    return answers, subject


@seeds(150)
def test_what_comes_after_a_frame_never_changes_it(seed: int) -> None:
    rng = random.Random(seed)
    frames = _walkers(rng, 1 + seed % 4, 25)
    mode = ("D", "D", "C")[seed % 3]
    selection = point(frames[0][1][0], SIZE)
    answers, subject = _run(selection, frames, mode)
    cut = rng.randrange(1, len(frames))
    other = _walkers(rng, 1 + rng.randrange(4), len(frames) - cut)
    changed = frames[:cut] + [(ts, o[1]) for (ts, _), o in zip(frames[cut:], other, strict=True)]
    removed = frames[:cut] + frames[cut + 1 :: 2]
    added = [*frames, *((frames[-1][0] + 10 * k, other[0][1]) for k in range(1, 6))]
    for variant in (frames[:cut], changed, removed, added):
        again, follower = _run(selection, variant, mode)
        assert bits(again[:cut]) == bits(answers[:cut])
        assert bits(follower.trace[:cut]) == bits(subject.trace[:cut])


@seeds(20)
def test_two_objects_interleaved_answer_as_alone(seed: int) -> None:
    rng = random.Random(seed)
    scenes = [_walkers(rng, 2, 20), _walkers(rng, 3, 20)]
    selections = [point(s[0][1][0], SIZE) for s in scenes]
    alone = [bits(_run(sel, s, "D")[0]) for sel, s in zip(selections, scenes, strict=True)]
    pair = [SelectedSubject(sel, Model(), torso=Shirts()) for sel in selections]
    together: list[list[Any]] = [[], []]
    for i in range(20):
        for n in rng.sample([0, 1], 2):
            ts, people = scenes[n][i]
            together[n].append(pair[n].detect(Picture(people, SIZE), ts))
    assert [bits(t) for t in together] == alone


def test_no_picture_is_kept_after_its_call() -> None:
    frames = _walkers(random.Random(5), 2, 20)
    subject = SelectedSubject(point(frames[0][1][0], SIZE), Model(), torso=Shirts())
    log: list[Any] = []
    play(subject, SIZE, frames, log)
    gc.collect()
    assert log and all(ref() is None for ref in log)


@needs_numpy
def test_np_the_torso_memory_does_not_point_into_the_frame() -> None:
    import numpy as np
    from app.tools.subject_check import Readable

    rng = np.random.default_rng(1)
    image = rng.integers(0, 256, (400, 400, 3), np.uint8)
    body = Readable(0, (200.0, 200.0), {"hip": 60.0}, 200.0)
    torso = subject_select.TorsoPatch()
    torso.remember(image, body)
    ((pattern, colour, _),) = torso._worn
    kept = pattern.copy(), colour.copy()
    assert not np.shares_memory(pattern, image)
    assert not np.shares_memory(colour, image)
    image[:] = 0
    assert np.array_equal(pattern, kept[0])
    assert np.array_equal(colour, kept[1])


# ---- c. loss and the other person ----------------------------------------------------------------


def _still(ts: int, *people: Person) -> tuple[int, tuple[Person, ...]]:
    return ts, people


ME = Person("me", 400, 360, 300, "red")


def _expected_presence(times: list[int], visible: list[bool]) -> list[bool]:
    """Design 3, loss: over 500 ms without a confirmation and he is lost for good."""
    out, last, lost = [], times[0], False
    for i, (ts, there) in enumerate(zip(times, visible, strict=True)):
        lost = lost or ts - last > 500
        ok = i == 0 or (there and not lost)
        if ok:
            last = ts
        out.append(ok)
    return out


@seeds(200)
def test_a_pose_exactly_when_the_loss_rule_says_so(seed: int) -> None:
    rng = random.Random(seed)
    times = [0]
    for _ in range(30):
        times.append(times[-1] + rng.choice([1, 33, 499, 500, 501, rng.randint(1, 1500), 40, 200]))
    visible = [True] + [rng.random() > 0.5 for _ in times[1:]]
    frames = [_still(t, *((ME,) if v else ())) for t, v in zip(times, visible, strict=True)]
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shirts())
    answers = play(subject, SIZE, frames)
    assert [bool(a) for a in answers] == _expected_presence(times, visible)
    assert [s.state == "following" for s in subject.trace] == [bool(a) for a in answers]
    assert [s.pts_ms for s in subject.trace] == times
    confirmed = 0
    for ts, step in zip(times, subject.trace, strict=True):
        assert (step.state == "lost") == (ts - confirmed > 500 or step.state == "lost")
        if step.state == "following":
            confirmed = ts


@pytest.mark.parametrize(("gap", "there"), [(499, True), (500, True), (501, False)])
def test_the_limit_of_a_loss(gap: int, there: bool) -> None:
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shirts())
    answers = play(subject, SIZE, [_still(0, ME), _still(gap, ME), _still(gap + 33, ME)])
    assert [bool(a) for a in answers] == [True, there, there]


@seeds(150)
def test_another_shirt_or_an_impossible_body_never_takes_over(seed: int) -> None:
    rng = random.Random(seed)
    kind = seed % 3
    if kind == 0:  # another shirt: any size and any place, also exactly his
        other = Person(
            "other",
            ME.cx + rng.uniform(-60, 60),
            ME.cy + rng.uniform(-30, 30),
            ME.tall * rng.uniform(0.8, 1.3),
            "blue",
        )
    elif kind == 1:  # the same shirt, seen whole, much larger or much smaller (ln > 0.25 + 4*0.5)
        other = Person("other", ME.cx, ME.cy, ME.tall * rng.choice([10, 12, 0.09]), "red")
    else:  # the same shirt and size, further than 0.25 + 7.2 * 0.5 = 3.85 body lengths
        other = Person("other", ME.cx + 3.9 * 60, ME.cy, 60, "red")
    me = ME if kind != 2 else replace(ME, tall=60)
    frames = [_still(0, me)]
    for i in range(1, 25):
        frames.append(_still(i * 40, *((other,) if i > 3 else (me,))))
    subject = SelectedSubject(point(me, SIZE), Model(), torso=Shirts())
    answers = play(subject, SIZE, frames)
    assert all(who(a, p, SIZE) == "me" for (_, p), a in zip(frames, answers, strict=True) if a)
    assert subject.trace[-1].state == "lost"


@pytest.mark.parametrize("mode", ["D", "D0"])
def test_two_bodies_that_both_fit_give_none(mode: str) -> None:
    twin = replace(ME, name="twin", cx=ME.cx + 20)
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shirts() if mode == "D" else None)
    answers = play(subject, SIZE, [_still(0, ME), _still(33, ME, twin)])
    assert answers[1] == []
    assert subject.trace[1].reason == "more_than_one_there"


@pytest.mark.parametrize(
    "selection",
    [
        {"time_ms": 0, "point": {"x": 410 / 1280, "y": 360 / 720}},
        {"time_ms": 0, "box": {"left": 0.2, "top": 0.2, "right": 0.45, "bottom": 0.9}},
    ],
    ids=["point", "box"],
)
def test_two_people_who_both_hold_the_choice_start_nothing(selection: Any) -> None:
    twin = replace(ME, name="twin", cx=ME.cx + 20)
    subject = SelectedSubject(Selection.model_validate(selection), Model(), torso=Shirts())
    answers = play(subject, SIZE, [_still(0, ME, twin), _still(33, ME)])
    assert answers == [[], []]
    assert [(s.state, s.reason) for s in subject.trace] == [
        ("not_started", "more_than_one_there")
    ] * 2


def test_a_wrong_choice_is_followed_and_nothing_claims_that_it_is_right() -> None:
    wrong = Person("wrong", 900, 360, 200, "blue")
    frames = [_still(i * 33, ME, wrong) for i in range(20)]
    subject = SelectedSubject(point(wrong, SIZE), Model(), torso=Shirts())
    answers = play(subject, SIZE, frames)
    assert all(who(a, p, SIZE) == "wrong" for (_, p), a in zip(frames, answers, strict=True))
    for step in subject.trace:  # says that it follows, never that this is the performer
        assert step._fields == ("pts_ms", "state", "reason", "region")
        assert step.state == "following" and step.reason is None


def test_a_much_larger_person_with_hidden_legs_does_not_take_over() -> None:
    """Design 3, rule 1: the size may not change too much. Three times the height in one frame of
    40 ms is ln 3 = 1.10, over the 0.25 + 4 * 0.04 = 0.41 that is allowed."""
    near = Person("near", ME.cx, ME.cy, 3 * ME.tall, "red", seen=TORSO_ONLY)
    frames = [_still(0, ME), _still(40, near)]
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shirts())
    answers = play(subject, SIZE, frames)
    assert answers[1] == [], (subject.trace[1].state, subject.trace[1].reason)


# ---- gaps that the mutation check found ----------------------------------------------------------


def test_the_torso_is_compared_with_the_last_confirmed_frame_not_the_first() -> None:
    """Design 3, rule 3. A shade that drifts by one step a frame stays the same shirt."""

    class Shade(Shirts):
        def same(self, image: Picture, body: Any) -> bool:
            return abs(int(self._at(image, body)) - int(self.worn)) <= 1

    frames = [_still(i * 40, replace(ME, shirt=str(i))) for i in range(8)]
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shade())
    assert all(play(subject, SIZE, frames)), [s.reason for s in subject.trace]


def test_two_looks_that_find_different_people_start_nothing() -> None:
    """A small person at the touched point; a large one whose body also holds the point. The closest
    crop shows only the small one, the wider ones only the two largest: two people fit."""
    small = Person("small", 640, 500, 100)
    large = Person("large", 640, 260, 600)
    bystander = Person("bystander", 1000, 260, 600)
    subject = SelectedSubject(point(small, SIZE), Model(), torso=Shirts())
    assert play(subject, SIZE, [_still(0, small, large, bystander)]) == [[]]
    assert subject.trace[0][1:3] == ("not_started", "more_than_one_there")


class Scripted(Model):
    """Answers with these places of the picture, in whatever crop it is given."""

    def __init__(self, places: list[tuple[float, float]]) -> None:
        super().__init__()
        self.places = places

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        return [
            [
                RawLandmark(
                    (x - image.left) / image.width, (y - image.top) / image.height, 0, 0.9, 0.9
                )
                for x, y in self.places
            ]
        ]


def _starts_on_a_box(places: list[tuple[float, float]], unusable: int = 0) -> bool:
    """A box of 400 x 500 pixels at (400, 100); the last ``unusable`` landmarks are not seen."""
    box = {"left": 400 / 1280, "right": 800 / 1280, "top": 100 / 720, "bottom": 600 / 720}

    class Partly(Scripted):
        def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
            (pose,) = super().detect(image, timestamp_ms)
            seen = 33 - unusable
            return [pose[:seen] + [replace(m, visibility=0) for m in pose[seen:]]]

    selection = Selection.model_validate({"time_ms": 0, "box": box})
    subject = SelectedSubject(selection, Partly(places), torso=Shirts())
    person = Person("p", 600, 350, 300)
    return bool(play(subject, SIZE, [_still(0, person)])[0])


def _drawn(tall: float) -> list[tuple[float, float]]:
    return [(x, y) for x, y, _ in Person("p", 600, 350 - 0.17 * tall, tall).pixels()]


@pytest.mark.parametrize(("out", "starts"), [(3, True), (4, False)], ids=["27of30", "26of30"])
def test_nine_tenths_of_the_seen_landmarks_must_be_in_the_box(out: int, starts: bool) -> None:
    places = _drawn(350)
    for i in range(out):  # head landmarks, moved beside the widened box [340, 860]
        places[i] = (900, places[i][1])
    assert _starts_on_a_box(places, unusable=3) is starts


@pytest.mark.parametrize(("out", "starts"), [(3, True), (4, False)])
def test_landmarks_that_the_crop_did_not_show_count_against_the_box(out: int, starts: bool) -> None:
    places = _drawn(350)
    for i in range(out):  # x = 1200 is beyond the crop [150, 1050] and inside the picture
        places[i] = (1200, places[i][1])
    assert _starts_on_a_box(places) is starts


@pytest.mark.parametrize(("tall", "starts"), [(267, True), (214, False)])
def test_a_body_much_smaller_than_the_box_is_not_the_one_boxed(tall: int, starts: bool) -> None:
    """The drawn body spans 0.935 of its height: 0.50 and 0.40 of the box's longer side; 0.45."""
    assert _starts_on_a_box(_drawn(tall)) is starts


@needs_numpy
def test_np_a_torso_that_matches_by_half_is_refused() -> None:
    """Mean removed, red (200,30,30) and yellow (200,200,30) correlate at 0.50; the limit is 0.6."""
    torso = subject_select.TorsoPatch()
    torso.remember(_shirt((200, 30, 30)), _torso_body())
    assert not torso.same(_shirt((200, 200, 30)), _torso_body())
    assert torso.same(_shirt((100, 15, 15)), _torso_body())


def test_the_fixed_region_hands_on_whomever_it_sees() -> None:
    """C is A within a region: two people there are two poses, and not "following"."""
    beside = Person("beside", ME.cx + 100, ME.cy, 280)
    subject = SelectedSubject(point(ME, SIZE), Model(), fixed=Model())
    answers = play(subject, SIZE, [_still(0, ME), _still(33, ME, beside)])
    assert len(answers[1]) == 2
    assert subject.trace[1][1:3] == ("unsure", "more_than_one_there")


@pytest.mark.parametrize(("shift", "followed"), [(0.50, True), (0.58, False)])
def test_the_reach_in_one_frame(shift: float, followed: bool) -> None:
    """40 ms: 0.25 + 7.2 * 0.04 = 0.538 body lengths; the crop looks 0.79 far."""
    moved = replace(ME, cx=ME.cx + shift * ME.tall)
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shirts())
    assert bool(play(subject, SIZE, [_still(0, ME), _still(40, moved)])[1]) is followed


# ---- d. what the user says -----------------------------------------------------------------------

POINT = {"x": 0.5, "y": 0.5}
BOX = {"left": 0.1, "top": 0.1, "right": 0.9, "bottom": 0.9}


@pytest.mark.parametrize(
    "given",
    [
        {"time_ms": 0, "point": {"x": 0, "y": 0}},
        {"time_ms": 0, "point": {"x": 1, "y": 1}},
        {"time_ms": 5, "box": {"left": 0, "top": 0, "right": 1, "bottom": 1}},
        {"schema": "arty.subject_selection", "version": 1, "time_ms": 0, "point": POINT},
    ],
)
def test_the_limits_themselves_are_accepted(given: Any) -> None:
    Selection.model_validate(given)


@pytest.mark.parametrize(
    "given",
    [
        {"time_ms": 0},
        {"time_ms": 0, "point": POINT, "box": BOX},
        {"point": POINT},
        {"time_ms": -1, "point": POINT},
        {"time_ms": 0.5, "point": POINT},
        {"time_ms": 1.0, "point": POINT},
        {"time_ms": True, "point": POINT},
        {"time_ms": "0", "point": POINT},
        {"time_ms": math.nan, "point": POINT},
        {"time_ms": 2**63, "point": POINT},
        {"time_ms": 0, "point": {"x": -1e-9, "y": 0.5}},
        {"time_ms": 0, "point": {"x": 0.5, "y": 1.000001}},
        {"time_ms": 0, "point": {"x": math.nan, "y": 0.5}},
        {"time_ms": 0, "point": {"x": 0.5, "y": math.inf}},
        {"time_ms": 0, "point": {"x": 0.5}},
        {"time_ms": 0, "point": {"x": 0.5, "y": None}},
        {"time_ms": 0, "point": {**POINT, "z": 0}},
        {"time_ms": 0, "point": POINT, "name": "somebody"},
        {"time_ms": 0, "box": {**BOX, "left": 0.9}},
        {"time_ms": 0, "box": {**BOX, "top": 0.95}},
        {"time_ms": 0, "box": {**BOX, "right": 1.01}},
        {"time_ms": 0, "box": {**BOX, "bottom": math.nan}},
        {"time_ms": 0, "box": {**BOX, "left": -0.01}},
        {"time_ms": 0, "version": 2, "point": POINT},
        {"time_ms": 0, "schema": "arty.other", "point": POINT},
    ],
)
def test_a_selection_outside_the_contract_is_refused(given: Any) -> None:
    with pytest.raises(ValidationError):
        Selection.model_validate(given)


@pytest.mark.parametrize(
    "given",
    [
        {"time_ms": 0, "point": {"x": "0.5", "y": 0.5}},
        {"time_ms": 0, "point": {"x": True, "y": False}},
        {"time_ms": 0, "box": {**BOX, "left": "0.1"}},
        {"time_ms": 0, "box": {**BOX, "left": False, "right": True}},
    ],
    ids=["string-point", "bool-point", "string-box", "bool-box"],
)
def test_a_string_or_a_bool_is_not_a_coordinate(given: Any) -> None:
    with pytest.raises(ValidationError):
        Selection.model_validate(given)


@pytest.mark.parametrize("version", [True, 1.0, "1"], ids=["bool", "float", "string"])
def test_the_version_is_the_number_one(version: Any) -> None:
    with pytest.raises(ValidationError):
        Selection.model_validate({"time_ms": 0, "version": version, "point": POINT})


@pytest.mark.parametrize("at", [100, 67, 133])
def test_a_selection_at_a_later_frame(at: int) -> None:
    times = [0, 33, 67, 100, 133, 167]
    subject = SelectedSubject(point(ME, SIZE, at), Model(), torso=Shirts())
    answers = play(subject, SIZE, [_still(t, ME) for t in times])
    assert [bool(a) for a in answers] == [t >= at for t in times]
    assert [s.state for s in subject.trace] == [
        "before_selection" if t < at else "following" for t in times
    ]


@pytest.mark.parametrize("at", [1, 34, 99])
def test_a_selection_between_frames_starts_nothing(at: int) -> None:
    times = [0, 33, 67, 100, 133]
    subject = SelectedSubject(point(ME, SIZE, at), Model(), torso=Shirts())
    answers = play(subject, SIZE, [_still(t, ME) for t in times])
    assert not any(answers)
    for t, step in zip(times, subject.trace, strict=True):
        assert (step.state, step.reason) == (
            ("before_selection", "before_selection")
            if t < at
            else ("not_started", "no_frame_at_that_time")
        )


def test_a_box_not_drawn_exactly_still_starts() -> None:
    """Design 8: 15 % is added on every side of the box before the landmarks are counted."""
    xs = [x for x, _, _ in ME.pixels()]
    ys = [y for _, y, _ in ME.pixels()]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    for shrink, starts in ((0.10, True), (0.30, False)):
        box = {
            "left": (min(xs) + shrink * w) / 1280,
            "right": (max(xs) - shrink * w) / 1280,
            "top": (min(ys) + shrink * h) / 720,
            "bottom": (max(ys) - shrink * h) / 720,
        }
        subject = SelectedSubject(
            Selection.model_validate({"time_ms": 0, "box": box}), Model(), torso=Shirts()
        )
        assert bool(play(subject, SIZE, [_still(0, ME)])[0]) is starts, shrink


# ---- e. errors -----------------------------------------------------------------------------------


@dataclass
class Source:
    frames_: list[tuple[int, tuple[Person, ...]]]
    display_size: tuple[int, int] = SIZE
    decoder: DecoderInfo = field(
        default_factory=lambda: DecoderInfo(
            name="fake",
            version="1",
            codec=None,
            rotation_degrees=0,
            coded_width=1280,
            coded_height=720,
        )
    )

    def frames(self) -> Iterator[DecodedFrame]:
        for ts, people in self.frames_:
            yield DecodedFrame(ts, Picture(people, self.display_size))


def _engine(subject: Any, frames: Any) -> Any:
    sequence, _ = extract_pose(
        clip_id="single",
        role="single",
        source_kind="python_reference",
        source=Source(frames),
        estimator=subject,
    )
    return sequence


@dataclass
class Spoiled(Model):
    """The model's answer after the first frame, changed by ``spoil``."""

    spoil: Any = None

    def __post_init__(self) -> None:
        Model.__init__(self)

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        poses = super().detect(image, timestamp_ms)
        return self.spoil(poses) if timestamp_ms else poses


BAD = {
    "nan": lambda poses: [[RawLandmark(*[math.nan] * 5)] * 33 for _ in poses],
    "inf": lambda poses: [[RawLandmark(math.inf, -math.inf, math.inf, 1, 1)] * 33 for _ in poses],
    "nan_xy": lambda poses: [[replace(m, x=math.nan) for m in p] for p in poses],
    "far": lambda poses: [[replace(m, x=1e308, y=-1e308) for m in p] for p in poses],
    "none_usable": lambda poses: [[replace(m, visibility=0) for m in p] for p in poses],
    "one_point": lambda poses: [
        [replace(m, visibility=0.9 if i == 0 else 0) for i, m in enumerate(p)] for p in poses
    ],
    "one_spot": lambda poses: [[replace(m, x=0.5, y=0.5) for m in p] for p in poses],
}


@pytest.mark.parametrize("name", BAD)
def test_a_bad_answer_of_the_model_gives_no_pose(name: str) -> None:
    subject = SelectedSubject(point(ME, SIZE), Spoiled(spoil=BAD[name]), torso=Shirts())
    sequence = _engine(subject, [_still(i * 200, ME) for i in range(5)])
    assert [f.status for f in sequence.frames] == ["pose"] + ["no_pose"] * 4
    assert all(f.landmarks is None for f in sequence.frames[1:])
    assert [s.state for s in subject.trace] == ["following", "unsure", "unsure", "lost", "lost"]


def test_a_refused_frame_never_shows_an_earlier_pose() -> None:
    frames = [_still(i * 33, *((ME,) if i % 3 else ())) for i in range(1, 12)]
    frames.insert(0, _still(0, ME))
    subject = SelectedSubject(point(ME, SIZE), Model(), torso=Shirts())
    sequence = _engine(subject, frames)
    for frame, (_, people) in zip(sequence.frames, frames, strict=True):
        assert (frame.status == "pose") is bool(people)
        assert (frame.landmarks is None) is (not people)


@pytest.mark.parametrize("fail_at", [0, 66])
@pytest.mark.parametrize("fixed", [False, True])
def test_an_error_of_the_model_reaches_the_caller_and_both_close_once(
    fail_at: int, fixed: bool
) -> None:
    start = Model(fail_at=None if fixed and fail_at else fail_at)
    second = Model(fail_at=fail_at if fixed and fail_at else None) if fixed else None
    subject = SelectedSubject(point(ME, SIZE), start, fixed=second, torso=Shirts())
    with pytest.raises(ModelError, match="inference_failed"):
        _engine(subject, [_still(i * 33, ME) for i in range(5)])
    subject.close()
    assert start.closed == 1
    assert second is None or second.closed == 1


def test_the_second_model_is_closed_when_closing_the_first_fails() -> None:
    class Stuck(Model):
        def close(self) -> None:
            super().close()
            raise RuntimeError("stuck")

    first, second = Stuck(), Model()
    with pytest.raises(RuntimeError, match="stuck"):
        SelectedSubject(point(ME, SIZE), first, fixed=second).close()
    assert (first.closed, second.closed) == (1, 1)


@pytest.mark.parametrize("fails", ["first", "second", "torso", "none"])
@pytest.mark.parametrize("fixed", [True, False])
def test_open_subject_leaves_no_model_open(
    monkeypatch: pytest.MonkeyPatch, fails: str, fixed: bool
) -> None:
    made: list[tuple[str, Model]] = []

    def maker(name: str, error: str) -> Any:
        def make(spec: Any, path: Path) -> Model:
            if fails == error:
                raise ModelError("model_load_failed", error)
            made.append((name, Model()))
            return made[-1][1]

        return make

    def patch() -> Any:
        if fails == "torso":
            raise ImportError("no numpy")
        return Shirts()

    monkeypatch.setattr(subject_select, "ImagePoseEstimator", maker("image", "first"))
    monkeypatch.setattr(subject_select, "MediaPipePoseEstimator", maker("video", "second"))
    monkeypatch.setattr(subject_select, "TorsoPatch", patch)
    broken = fails == "first" or (fails == "second" and fixed) or (fails == "torso" and not fixed)
    opening = lambda: subject_select.open_subject(  # noqa: E731
        point(ME, SIZE), None, Path("x"), fixed=fixed, torso=True
    )
    if broken:
        with pytest.raises((ModelError, ImportError)):
            opening()
        assert all(model.closed == 1 for _, model in made)
        return
    subject = opening()
    assert [name for name, _ in made] == (["image", "video"] if fixed else ["image"])
    assert (subject._torso is None) is fixed
    assert all(model.closed == 0 for _, model in made)
    subject.close()
    assert all(model.closed == 1 for _, model in made)


# ---- the fixed region (C) ------------------------------------------------------------------------


def test_the_fixed_region_stays_and_has_one_body_length_around_him() -> None:
    start, second = Model(), Model()
    subject = SelectedSubject(point(ME, SIZE), start, fixed=second, torso=Shirts())
    moved = replace(ME, cx=ME.cx + 90)
    play(subject, SIZE, [_still(0, ME), _still(33, moved), _still(2000, moved)])
    ((_, *a), (_, *b)) = second.shown
    assert a == b
    left, _, width, _ = a
    xs = [x for x, _, _ in ME.pixels()]
    height_px = 300  # the standing height: every part of the drawn body is in its true share
    assert left == pytest.approx(max(0, min(xs) - height_px), abs=2)
    assert left + width == pytest.approx(min(1280, max(xs) + height_px), abs=2)
    assert [s.state for s in subject.trace] == ["following"] * 3


def test_a_moving_region_never_has_more_than_one_body_length_around_him() -> None:
    me = replace(ME, tall=100, cx=600)
    model = Model()
    subject = SelectedSubject(point(me, SIZE), model, torso=Shirts())
    play(subject, SIZE, [_still(0, me), _still(40, me), _still(540, me)])
    xs = [x for x, _, _ in me.pixels()]
    body = max(xs) - min(xs)
    # Not the wider look round, which only serves to notice the others.
    narrow, wide = (step.region for step in subject.trace[1:])
    assert narrow and wide and model.shown[-1][1:] == tuple(wide)
    # 40 ms: 0.25 + 7.2 * 0.04 + 0.25 = 0.788 body lengths; 500 ms: 4.1, held at 1.0
    assert narrow.width == pytest.approx(body + 2 * 78.8, abs=2)
    assert wide.width == pytest.approx(body + 2 * 100, abs=2)


# ---- the torso test ------------------------------------------------------------------------------


def _shirt(colour: tuple[int, int, int], noise: int = 0, seed: int = 0) -> Any:
    import numpy as np

    image = np.zeros((400, 400, 3), np.int16) + np.array(colour, np.int16)
    if noise:
        image += np.random.default_rng(seed).integers(-noise, noise + 1, image.shape, np.int16)
    return image.clip(0, 255).astype(np.uint8)


def _torso_body(height: float = 200.0) -> Any:
    from app.tools.subject_check import Readable

    return Readable(0, (200.0, 200.0), {"hip": 0.288 * height}, height)


@needs_numpy
@pytest.mark.parametrize(
    "colour",
    [
        (200, 30, 30),
        (30, 30, 200),
        *((grey, grey, grey) for grey in (255, 128, 10)),
    ],
    ids=["red", "blue", "white", "grey", "black"],
)
def test_np_the_very_same_picture_is_the_same_torso(colour: tuple[int, int, int]) -> None:
    torso = subject_select.TorsoPatch()
    image = _shirt(colour)
    torso.remember(image, _torso_body())
    assert torso.same(image, _torso_body())


@needs_numpy
def test_np_another_colour_is_another_torso() -> None:
    torso = subject_select.TorsoPatch()
    torso.remember(_shirt((200, 30, 30), noise=5), _torso_body())
    assert torso.same(_shirt((200, 30, 30), noise=5, seed=1), _torso_body())
    assert not torso.same(_shirt((30, 30, 200), noise=5, seed=2), _torso_body())


@needs_numpy
def test_np_the_torso_is_remembered_from_the_last_confirmed_frame_only() -> None:
    """A frame that was refused must not change what is compared with."""

    import numpy as np

    class Frame:
        def __init__(self, people: Any, colour: tuple[int, int, int]) -> None:
            self.picture = Picture(people, (400, 400))
            self.pixels = _shirt(colour)
            self.shape = self.pixels.shape

        def __getitem__(self, key: Any) -> Any:
            if isinstance(key, tuple) and isinstance(key[0], slice):
                return self.picture[key]
            return np.asarray(self.pixels)[key]

    me = Person("me", 200, 200, 200)
    subject = SelectedSubject(point(me, (400, 400)), Model(), torso=subject_select.TorsoPatch())
    colours = [(200, 30, 30), (30, 30, 200), (30, 30, 200), (200, 30, 30)]
    answers = [subject.detect(Frame((me,), c), i * 100) for i, c in enumerate(colours)]
    assert [bool(a) for a in answers] == [True, False, False, True]


# ---- f. independence -----------------------------------------------------------------------------

APP = Path(subject_select.__file__).resolve().parents[1]


def _imports(path: Path) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.setdefault(alias.name, set())
        elif isinstance(node, ast.ImportFrom):
            names = {a.name for a in node.names}
            if node.module in (None, "app.tools") or node.level:
                for name in names:
                    found.setdefault(f"app.tools.{name}", set())
            else:
                found.setdefault(node.module or "", set()).update(names)
    return found


def test_the_module_takes_only_limits_from_the_judging_side() -> None:
    imports = _imports(Path(subject_select.__file__))
    for name in imports:
        assert not name.startswith("tests"), name
        assert "select_" not in name and "dataset" not in name and "label" not in name, name
    assert imports["app.tools.performer"] == {"MIN_EXTENT", "MIN_INSIDE_CORRECT"}
    assert {n for n in imports if n.startswith("app.tools")} == {
        "app.tools.performer",
        "app.tools.subject_check",
    }
    source = Path(subject_select.__file__).read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name | ast.Attribute):
            name = node.id if isinstance(node, ast.Name) else node.attr
            assert name not in {"open", "read_text", "read_bytes", "environ", "getenv", "argv"}


def test_a_clip_is_followed_without_reading_a_file_or_a_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frames = _walkers(random.Random(3), 2, 15)
    subject = SelectedSubject(point(frames[0][1][0], SIZE), Model(), torso=Shirts())

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("read something")

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", refuse)
        patch.setattr(Path, "open", refuse)
        patch.setattr(os, "getenv", refuse)
        answers = play(subject, SIZE, frames)
    assert any(answers)


def test_nothing_of_the_app_outside_tools_uses_it() -> None:
    users = [
        path.relative_to(APP).as_posix()
        for path in APP.rglob("*.py")
        if path.name != "subject_select.py" and "subject_select" in path.read_text(encoding="utf-8")
    ]
    assert [u for u in users if not u.startswith("tools/")] == []


# ---- version 4: a face that changed too fast (prompt17-selection.md, section 6) ------------------

FACE_AT_ONCE, FACE_A_SECOND = 0.015, 0.3  # section 3 of the document: the face, in body lengths
HERE = Person("me", 640, 360, 300)


def _uneven(rng: random.Random, count: int) -> list[int]:
    times = [0]
    for _ in range(count - 1):
        times.append(times[-1] + rng.randint(8, 40))
    return times


@seeds(40)
def test_a_face_that_stays_beyond_the_limit_of_the_first_doubt_never_passes(seed: int) -> None:
    """The limit is that of the first doubted picture, however long it lasts and however often
    nobody is seen in between. A face that changes (noise, a turn) is not what this covers."""
    rng = random.Random(seed)
    times = _uneven(rng, 40)
    limit = FACE_AT_ONCE + FACE_A_SECOND * (times[10] - times[9]) / 1000
    facing = rng.choice((-1, 1)) * (limit + rng.uniform(0.002, 0.08))
    double = replace(HERE, name="double", cx=HERE.cx + 1, facing=facing)
    frames: list[tuple[int, tuple[Person, ...]]] = [(t, (HERE,)) for t in times[:10]]
    frames.append((times[10], (double,)))
    frames += [(t, () if rng.random() < 0.3 else (double,)) for t in times[11:]]
    subject = SelectedSubject(point(HERE, SIZE), Model(), torso=Shirts() if seed % 2 else None)
    answers = play(subject, SIZE, frames)
    assert all(answers[:10])
    assert subject.trace[10].reason == "face_differs"
    assert not any(answers[10:])


@seeds(30)
def test_a_nose_that_jumps_in_one_picture_costs_that_picture_only(seed: int) -> None:
    rng = random.Random(seed)
    times = _uneven(rng, 30)
    k = rng.randint(2, 25)
    limit = FACE_AT_ONCE + FACE_A_SECOND * (times[k] - times[k - 1]) / 1000
    jumped = replace(HERE, facing=rng.choice((-1, 1)) * (limit + rng.uniform(0.002, 0.04)))
    frames = [(t, (jumped if i == k else HERE,)) for i, t in enumerate(times)]
    subject = SelectedSubject(point(HERE, SIZE), Model(), torso=Shirts() if seed % 2 else None)
    answers = play(subject, SIZE, frames)
    assert [i for i, a in enumerate(answers) if not a] == [k]
    assert subject.trace[k].reason == "face_differs"


class SecondLook(Model):
    """From 330 ms on the wide look has the nose beside its place; the close look has it right, and
    misses the arms."""

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        if timestamp_ms >= 330:
            close = image.width < 300  # his box and a quarter of his height on every side
            arms = frozenset(
                INDEX[f"{s}_{j}"] for s in ("left", "right") for j in ("elbow", "wrist")
            )
            image = replace(
                image,
                people=tuple(
                    replace(p, seen=ALL - arms) if close else replace(p, facing=0.05)
                    for p in image.people
                ),
            )
        return super().detect(image, timestamp_ms)


def test_of_two_looks_the_one_that_goes_on_is_kept_though_it_shows_less() -> None:
    subject = SelectedSubject(point(HERE, SIZE), SecondLook())
    answers = play(subject, SIZE, [(33 * i, (HERE,)) for i in range(14)])
    assert all(answers)
    nose = HERE.pixels()[INDEX["nose"]][0]
    for poses in answers[10:]:
        assert poses[0][INDEX["nose"]].x * SIZE[0] == pytest.approx(nose)
        assert poses[0][INDEX["left_elbow"]].visibility < 0.5  # it is the close look
