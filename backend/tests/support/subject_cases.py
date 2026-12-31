"""Shared cases for the following of one person, version 3 (ADR-033): Python decides here,
and frontend/test/motion/subject_parity_test.dart replays every answer and compares the decisions.

    python -m tests.support.subject_cases OUT.json.gz
    python -m tests.support.subject_cases OUT.json.gz --drawn 40

The first form writes tests/contract/subject_cases.v1.json.gz. The second one only draws scenes with
``select_scenes`` instead, for a larger comparison that is not kept: set ``ARTY_SUBJECT_CASES`` to
that file and run the same Dart test.

Everything is synthetic: painted rectangles and a scripted model. A case says that two programs
decide the same, and nothing about what a model sees in a real picture.

What is recorded is what crosses the bridge (frontend/pigeons/pose_session.dart):

* ``look``: a region [x, y, width, height] and its ``poses``: 33 times x, y, z, visibility and
  presence, in shares of the whole picture. Nothing is judged there: a point guessed outside the
  region is there too, and null stands for "no number".
* ``at``: positions as grids [columns, rows], each read row by row, and ``rgb``: the colour at each
  position, one character for each, whose code less 48 is its place in ``palette``. A comparison of
  the torso is one call with all its 25 places, though Python stops reading at the first that fits.

The decisions are those of ``subject_select`` itself: only its pictures and its model are wrapped.
"""

import argparse
import gzip
import importlib
import json
import math
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from itertools import product
from pathlib import Path
from typing import Any

from app.modules.pose.adapters.fake import FakeFrameSource
from app.modules.pose.extract import extract_pose
from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import DecodedFrame, RawLandmark
from app.tools.subject_select import (
    Region,
    SelectedSubject,
    Selection,
    TorsoPatch,
)

from tests.unit.test_subject_select import Model, NearestToTheMiddle, OneOfTwo, Person

SCHEMA = "arty.subject_cases/1"
WIDE, TALL = (1280, 720), (720, 1280)
HIM = Person(640, 340, 300)
STEP_US = 33_333

DRAWN = {"cross": (105, 110, 116), "near": (108, 115), "back": (108,), "lean": (106, 116)}
"""Scenes of ``drawn`` that are kept, by kind and seed."""

type Colour = tuple[int, int, int]
type People = Sequence[Person]

SHIRTS: dict[str, tuple[Colour, Colour, str]] = {
    "red": ((200, 30, 40), (240, 240, 235), "columns"),
    "blue": ((30, 60, 180), (230, 200, 40), "rows"),
    "white": ((225, 228, 230), (225, 228, 230), "plain"),
    "black": ((25, 24, 28), (25, 24, 28), "plain"),
}
SKIN: Colour = (190, 140, 110)
GROUND: tuple[Colour, Colour] = ((60, 120, 60), (70, 135, 65))


# ---- pictures and their recording ----------------------------------------------------------------


@dataclass
class Log:
    """The calls of the picture that is looked at now."""

    calls: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    grids: list[Any] = field(default_factory=list[Any])
    """Rows, columns and colours that were read since the last ``colours``."""
    palette: dict[Colour, int] = field(default_factory=dict[Colour, int])

    def colours(self) -> None:
        """Everything read since the last time was one call."""
        text: list[str] = []
        for _, _, seen in self.grids:
            for r, g, b in seen.reshape(-1, 3).tolist():
                text.append(chr(48 + self.palette.setdefault((r, g, b), len(self.palette))))
        grids = [[columns, rows] for rows, columns, _ in self.grids]
        self.calls.append({"at": grids, "rgb": "".join(text)})
        self.grids = []


@dataclass(frozen=True)
class Shot:
    """A picture as ``subject_select`` uses it, which knows who is in it and what was read."""

    people: tuple[Person, ...]
    paint: Callable[[Any, Any], Any]
    region: tuple[int, int, int, int]
    log: Log

    @property
    def shape(self) -> tuple[int, int, int]:
        return self.region[3], self.region[2], 3

    def __getitem__(self, key: tuple[Any, Any]) -> Any:
        rows, columns = key
        if not hasattr(rows, "tolist"):  # two slices, not two arrays of positions
            top, bottom = rows.start, rows.stop
            left, right = columns.start, columns.stop
            assert 0 <= top < bottom <= self.region[3], "a region beyond the picture"
            assert 0 <= left < right <= self.region[2]
            return replace(self, region=(left, top, right - left, bottom - top))
        found = self.paint(rows, columns)
        self.log.grids.append((rows[:, 0].tolist(), columns.tolist(), found))
        return found

    def copy(self) -> Shot:
        return self


class Torso(TorsoPatch):
    def __init__(self, log: Log) -> None:
        super().__init__()
        self._log = log

    def remember(self, image: Shot, body: Any) -> None:
        super().remember(image, body)
        self._log.colours()

    def same(self, image: Shot, body: Any) -> bool:
        for right, down in product(self.SHIFTS, self.SHIFTS):
            self._patch(image, body, right, down)
        self._log.colours()
        try:
            return super().same(image, body)
        finally:
            self._log.grids = []


class Eyes:
    """A scripted model, and what the native side would have answered for it."""

    def __init__(self, script: Any, size: tuple[int, int], log: Log) -> None:
        self._script, self._size, self._log = script, size, log
        self.model, self.num_poses = script.model, script.num_poses

    def detect(self, image: Shot, timestamp_ms: int) -> list[list[RawLandmark]]:
        poses = self._script.detect(image, timestamp_ms)
        region = Region(*image.region)
        seen = [[self._place(region, point) for point in pose] for pose in poses]
        self._log.calls.append(
            {
                "look": list(region),
                "poses": [[v for point in pose for v in _numbers(point)] for pose in seen],
            }
        )
        return poses

    def _place(self, region: Region, point: RawLandmark) -> RawLandmark:
        """As PoseSession.kt: ``Region.to_picture`` without its judgement."""
        width, height = self._size
        place = RawLandmark(
            (region.x + point.x * region.width) / width,
            (region.y + point.y * region.height) / height,
            point.z * region.width / width,
            point.visibility,
            point.presence,
        )
        judged = region.to_picture(point, self._size)
        assert math.isnan(judged.x) or _numbers(judged) == _numbers(place)
        return place

    def close(self) -> None:
        self._script.close()


def _numbers(point: RawLandmark) -> list[float | None]:
    values = point.x, point.y, point.z, point.visibility, point.presence
    return [value if math.isfinite(value) else None for value in values]


# ---- scenes --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Scene:
    name: str
    frames: Sequence[People]
    choices: Sequence[dict[str, Any]]
    size: tuple[int, int] = WIDE
    times_us: Sequence[int | None] = ()
    """The file's own time of every frame; empty for one every 33.333 ms."""
    model: Callable[[], Any] = Model
    light: Callable[[int], float] = lambda _: 1.0
    sequence: bool = False
    """The PoseSequence is part of the case too."""

    def source_times_us(self) -> list[int | None]:
        return list(self.times_us) or [i * STEP_US for i in range(len(self.frames))]


def milliseconds(us: int) -> int:
    """As ClipTimeline.fromSourceTimes: half a millisecond upwards."""
    return math.floor(us / 1000 + 0.5)


def tap(who: Person, size: tuple[int, int] = WIDE, time_ms: int = 0) -> dict[str, Any]:
    return {"time_ms": time_ms, "point": {"x": who.x / size[0], "y": who.y / size[1]}}


def around(who: Person, size: tuple[int, int] = WIDE, more: float = 0.0) -> dict[str, Any]:
    """A box around his landmarks, wider to the right by ``more`` pixels."""
    points = list(who.points().values())
    (left, right), (top, bottom) = (
        (min(p[axis] for p in points), max(p[axis] for p in points)) for axis in (0, 1)
    )
    box = left / size[0], top / size[1], (right + more) / size[0], bottom / size[1]
    return {
        "time_ms": 0,
        "box": dict(zip(("left", "top", "right", "bottom"), box, strict=True)),
    }


class InFrontOnly(Model):
    """Of several people it reports the first one only."""

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        return super().detect(image, timestamp_ms)[:1]


class Twice(Model):
    """Reports the first person twice, the second time a little aside and less complete."""

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        poses = super().detect(image, timestamp_ms)[:1]
        aside = 6 / image.region[2]
        return poses + [
            [
                replace(point, x=point.x + aside, visibility=0.2 if i > 30 else 0.9)
                for i, point in enumerate(pose)
            ]
            for pose in poses
        ]


class Uncertain(Model):
    """Gives no number for a hand, little confidence for one leg, and an elbow far beyond the
    picture."""

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        changes: dict[int, dict[str, float]] = {
            INDEX["left_wrist"]: dict.fromkeys(("x", "y", "z", "visibility", "presence"), math.nan),
            INDEX["right_wrist"]: {"visibility": math.nan},
            INDEX["left_knee"]: {"presence": 0.4},
            INDEX["left_ankle"]: {"visibility": 0.3},
            INDEX["right_elbow"]: {"x": 9.0},
        }
        return [
            [replace(point, **changes.get(i, {})) for i, point in enumerate(pose)]
            for pose in super().detect(image, timestamp_ms)
        ]


def _uneven(count: int) -> list[int]:
    """8 to 40 ms from one to the next, on no round milliseconds."""
    times = [0]
    for i in range(count - 1):
        times.append(times[-1] + 8_341 + (i * 7_919) % 31_013)
    return times


def _moved(who: Person, dx: float, **more: Any) -> Person:
    return replace(who, x=who.x + dx, **more)


def scenes() -> list[Scene]:
    walk = [_moved(HIM, 5.3 * i, y=HIM.y + (i % 4) * 0.7) for i in range(28)]
    other = _moved(HIM, 360)
    comes = [_moved(HIM, 420 - 16.7 * i) for i in range(50)]
    in_blue = [replace(who, shirt="blue", facing=0.05) for who in comes]
    small, big = replace(HIM, height=200, x=500), Person(530, 330, 400, "blue")
    shaken, after = replace(HIM, facing=0.03), replace(HIM, facing=0.01)
    first = [tap(HIM)]
    leaving = [_moved(HIM, 31.0 * i) for i in range(24)]
    white, black = replace(HIM, shirt="white"), replace(HIM, shirt="black")
    low = Person(360, 1020, 420)
    return [
        # Without these a changed limit in Dart went unnoticed.
        *(scene for kind, seeds in DRAWN.items() for scene in drawn([kind], seeds)),
        Scene("one_person_walks", [[who] for who in walk], first, sequence=True),
        Scene(
            "uneven_times",
            [[who] for who in walk],
            first,
            times_us=_uneven(28),
        ),
        Scene(
            "times_that_are_missing_or_go_back",
            [[who] for who in walk[:12]],
            first,
            times_us=[
                None,
                70_400,
                103_733,
                137_066,
                137_100,
                None,
                170_399,
                90_000,
                203_732,
                237_065,
                270_500,
                303_731,
            ],
            sequence=True,
        ),
        Scene(
            "another_shirt_passes",
            [[HIM, who] for who in in_blue],
            first,
            model=NearestToTheMiddle,
        ),
        Scene("another_shirt_in_front", [[who, HIM] for who in in_blue], first, model=OneOfTwo),
        Scene("same_shirt_crosses", [[HIM, who] for who in comes], first),
        Scene("same_shirt_covers_him", [[who, HIM] for who in comes], first, model=OneOfTwo),
        Scene(
            "same_shirt_other_face",
            [[HIM, replace(who, facing=0.12)] for who in comes[:30]],
            first,
            model=InFrontOnly,
        ),
        Scene("same_shirt_stands_beside", [[HIM, _moved(HIM, 135)]] * 16, first),
        Scene(
            "leaves_and_returns",
            [[who] for who in [*leaving, *reversed(leaving)]],
            first,
            times_us=[i * 40_000 for i in range(48)],
        ),
        *(
            Scene(
                f"hidden_{ms}_ms",
                [[who] if not 6 <= i < 6 + round(ms / 40) else [] for i, who in enumerate(walk_on)],
                first,
                times_us=[i * 40_000 for i in range(len(walk_on))],
                sequence=ms == 200,
            )
            for ms in (200, 600, 1200)
            for walk_on in [[_moved(HIM, 2.9 * i) for i in range(14 + round(ms / 40))]]
        ),
        Scene(
            "cut_to_another_person",
            [[HIM]] * 14 + [[_moved(HIM, 20, shirt="blue", facing=-0.1)]] * 8,
            first,
        ),
        Scene("very_dark", [[who] for who in walk[:16]], first, light=lambda _: 0.12),
        Scene("very_bright", [[who] for who in walk[:16]], first, light=lambda _: 2.6),
        Scene(
            "the_light_goes_out",
            [[HIM]] * 20,
            first,
            light=lambda i: 1.0 if i < 8 else 0.08,
        ),
        Scene(
            "legs_below_the_edge",
            [[_moved(low, 4.1 * i)] for i in range(16)],
            [tap(low, TALL)],
            size=TALL,
            sequence=True,
        ),
        Scene(
            "at_the_side_edge",
            [[replace(HIM, x=60 - 3.7 * i)] for i in range(16)],
            [tap(replace(HIM, x=60))],
        ),
        Scene("nobody_at_all", [()] * 8, first, sequence=True),
        Scene("nobody_where_he_was_touched", [[other]] * 6, first),
        Scene("two_where_he_was_touched", [[small, big]] * 6, [tap(replace(small, x=515))]),
        Scene(
            "begins_in_the_middle",
            [[who] for who in walk],
            [tap(walk[12], time_ms=milliseconds(12 * STEP_US))],
            sequence=True,
        ),
        Scene(
            "no_frame_at_that_time",
            [[HIM]] * 8,
            [tap(HIM, time_ms=101), tap(HIM, time_ms=milliseconds(5 * STEP_US))],
        ),
        Scene("a_box", [[who, _moved(who, 330)] for who in walk[:14]], [around(HIM)]),
        Scene("a_box_around_two", [[HIM, _moved(HIM, 90)]] * 6, [around(HIM, more=90)]),
        Scene("a_box_too_large", [[HIM]] * 6, [around(HIM, more=600)]),
        *(
            Scene(f"a_box_{more}_wider", [[HIM]] * 2, [around(HIM, more=more)])
            for more in (-20, -15, -10, -5, 100, 200)
        ),
        Scene(
            "chosen_again_after_a_meeting",
            [[HIM, who] for who in comes[:34]] + [[HIM]] * 14,
            [tap(HIM), tap(HIM, time_ms=milliseconds(38 * STEP_US))],
        ),
        Scene("misplaced_nose", [[HIM]] * 5 + [[shaken], [after]] + [[HIM]] * 6, first),
        Scene("reported_twice", [[who] for who in walk[:14]], first, model=Twice),
        Scene("uncertain_landmarks", [[who] for who in walk[:14]], first, model=Uncertain),
        Scene(
            "another_shirt_in_his_place",
            [[HIM]] * 6 + [[replace(HIM, shirt="blue")]] * 4 + [[HIM]] * 4,
            first,
        ),
        Scene(
            "plain_shirts",
            [[white]] * 5 + [[black]] * 3 + [[white]] * 4 + [[HIM]] * 3,
            [tap(white)],
        ),
        Scene(
            "a_plain_double",
            [[white, replace(who, shirt="white")] for who in comes[:34]],
            [tap(white)],
        ),
        Scene(
            "the_camera_jerks",
            [[HIM]] * 6 + [[_moved(HIM, 70)]] * 6 + [[_moved(HIM, 400)]] * 4,
            first,
        ),
        Scene(
            "he_turns_round",
            [
                [replace(HIM, held=-1 if i < 7 else 1, facing=0.06 if i < 7 else -0.06)]
                for i in range(16)
            ],
            first,
        ),
        Scene("he_grows", [[replace(HIM, height=300 + 19.0 * i)] for i in range(12)], first),
    ]


# ---- painting ------------------------------------------------------------------------------------


def _paint(people: People, light: float) -> Callable[[Any, Any], Any]:
    """The colours at some positions: tiles, and in front of them a trunk and a head for each
    person; the first of them is in front. Only what is asked for is painted."""
    numpy: Any = importlib.import_module("numpy")

    def at(ys: Any, xs: Any) -> Any:
        one, two = (numpy.array(colour) for colour in GROUND)
        pixels = numpy.where(((ys // 40 + xs // 40) % 2 == 0)[..., None], one, two)
        for who in reversed(people):
            for wide, high, (light_, dark, way) in (
                (0.11, (-0.19, 0.19), SHIRTS[who.shirt]),
                (0.05, (-0.36, -0.22), (SKIN, SKIN, "plain")),
            ):
                left, right = (math.floor(who.x + side * wide * who.height) for side in (-1, 1))
                top, bottom = (math.floor(who.y + end * who.height) for end in high)
                along = ys - max(0, top) if way == "rows" else xs - max(0, left)
                stripe = numpy.floor(along / (0.045 * who.height)) % 2 == 0
                cloth = numpy.where(stripe[..., None], numpy.array(light_), numpy.array(dark))
                inside = (left <= xs) & (xs < right) & (top <= ys) & (ys < bottom)
                pixels = numpy.where(inside[..., None], cloth, pixels)
        return numpy.clip(numpy.floor(pixels * light), 0, 255).astype(numpy.uint8)

    return at


# ---- recording -----------------------------------------------------------------------------------


class _Film(FakeFrameSource):
    def __init__(self, scene: Scene, log: Log) -> None:
        times = [us if us is None else milliseconds(us) for us in scene.source_times_us()]
        super().__init__(times, width=scene.size[0], height=scene.size[1])
        self._scene, self._log = scene, log

    def frames(self) -> Iterator[DecodedFrame]:
        scene, whole = self._scene, (0, 0, *self._scene.size)
        for i, (frame, people) in enumerate(zip(super().frames(), scene.frames, strict=True)):
            paint = _paint(people, scene.light(i))
            yield DecodedFrame(frame.source_pts_ms, Shot(tuple(people), paint, whole, self._log))


class _Recording:
    """Around the subject: what it was asked, what it asked, and what it said."""

    def __init__(self, subject: SelectedSubject, log: Log) -> None:
        self._subject, self._log = subject, log
        self.model, self.num_poses = subject.model, subject.num_poses
        self.frames: dict[int, dict[str, Any]] = {}

    def detect(self, image: Shot, timestamp_ms: int) -> list[list[RawLandmark]]:
        self._log.calls = []
        poses = self._subject.detect(image, timestamp_ms)
        assert len(poses) <= 1
        assert not self._log.grids
        self.frames[timestamp_ms] = {
            "pts_ms": timestamp_ms,
            "calls": self._log.calls,
            "step": _step(self._subject.trace[-1]),
            "given": self.found(timestamp_ms, poses[0], self._log.calls) if poses else None,
        }
        return poses

    def found(self, ms: int, pose: list[RawLandmark], calls: Any = None) -> dict[str, Any]:
        """Which answer that pose is, and the landmarks of it that are no longer there."""
        missing = [i for i, point in enumerate(pose) if _numbers(point) == [None] * 5]
        for i, call in enumerate(self.frames[ms]["calls"] if calls is None else calls):
            for j, seen in enumerate(call.get("poses", ())):
                rows = [seen[5 * n : 5 * n + 5] for n in range(33)]
                if all(n in missing or _numbers(point) == rows[n] for n, point in enumerate(pose)):
                    return {"call": i, "pose": j, "missing": missing}
        raise AssertionError("a pose that no look gave")

    def close(self) -> None:
        self._subject.close()


def _step(step: Any) -> list[Any]:
    return [step.state, step.reason, None if step.region is None else list(step.region)]


def record(scene: Scene) -> dict[str, Any]:
    log = Log()
    subject = SelectedSubject(
        [Selection.model_validate(choice) for choice in scene.choices],
        Eyes(scene.model(), scene.size, log),
        torso=Torso(log),
    )
    recording = _Recording(subject, log)
    sequence, _ = extract_pose(
        clip_id="single",
        role="single",
        source_kind="android_native",
        source=_Film(scene, log),
        estimator=recording,
    )
    frames = [
        {"us": us, **({} if frame.pts_ms is None else recording.frames[frame.pts_ms])}
        for us, frame in zip(scene.source_times_us(), sequence.frames, strict=True)
    ]
    case: dict[str, Any] = {
        "name": scene.name,
        "size": list(scene.size),
        "choices": list(scene.choices),
        "palette": ["".join(f"{v:02x}" for v in colour) for colour in log.palette],
        "frames": frames,
    }
    if scene.sequence:
        case["sequence"] = sequence.model_dump(mode="json")
    return case


def drawn(kinds: Sequence[str], seeds: Sequence[int]) -> Iterator[Scene]:
    """The random scenes of ``select_scenes``, painted."""
    from tests.support import select_scenes as worlds

    for kind, seed in product(kinds, seeds):
        world = worlds.scene(kind, seed)
        times = [now for now, _ in world.frames]
        everybody = [[who for _, who in people] for _, people in world.everybody]
        choices = [tap(dict(world.frames[0][1])[worlds.ME], worlds.SIZE)]
        for now, people in world.frames if world.again_from_ms else ():
            by = dict(people)
            if now >= world.again_from_ms and worlds.ME in by:
                choices.append(tap(by[worlds.ME], worlds.SIZE, now))
                break
        yield Scene(
            f"{kind}-{seed}",
            everybody,
            choices,
            size=worlds.SIZE,
            times_us=[now * 1000 for now in times],
            model=lambda world=world: _named(worlds.Model(world)),
            sequence=seed % 5 == 0,
        )


def _named(script: Any) -> Any:
    script.model = Model.model
    return script


def document(of: Sequence[Scene]) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "note": "Synthetic. Written by backend/tests/support/subject_cases.py; do not edit.",
        "cases": [record(scene) for scene in of],
    }


def read(path: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(path.read_bytes()))


def write(path: Path, content: dict[str, Any]) -> None:
    text = json.dumps(content, separators=(",", ":"), allow_nan=False) + "\n"
    path.write_bytes(gzip.compress(text.encode(), mtime=0))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--drawn", type=int, default=0, metavar="SEEDS")
    parser.add_argument("--first", type=int, default=0, metavar="SEED")
    arguments = parser.parse_args(argv)
    if arguments.drawn:
        from tests.support.select_scenes import AUDIT_KINDS, KINDS, MORE_KINDS

        seeds = range(arguments.first, arguments.first + arguments.drawn)
        chosen = list(drawn([*KINDS, *MORE_KINDS, *AUDIT_KINDS], seeds))
    else:
        chosen = scenes()
    content = document(chosen)
    write(arguments.out, content)
    print(f"{len(content['cases'])} cases, {arguments.out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
