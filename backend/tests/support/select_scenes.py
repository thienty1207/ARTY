"""Random scenes for the subject selection: invented people whose identity is known, no pictures.

    uv run --offline python -m tests.support.select_scenes --scenes 900 --first 9000
        [--kinds cross,near,cut] [--against OLDER_SUBJECT_SELECT.py] [--alone] [--out FILE.json]

Written by the independent check P17-QA-4, which found with it that version 4 follows a double who
stands in the chosen person's place. Three kinds: a double walks past (``cross``), two stay close
together (``near``), one is replaced by the other from one picture to the next (``cut``; only an
edited video does that). How often a nose is misplaced and how often somebody is not reported is
invented, so the counts compare versions of the rules and are no error rates.

A version that gives up early is never there when somebody else comes. Two counts allow for that:
the scenes in which a version was still following when the double came, and the scenes in which it
went wrong although the other version, still following at that very moment, never did.

``--alone`` compares version 7 (``now``) with version 3 of the same file (``against``), for P18-C1.
Its looks beside the chosen person see whoever truly stands in them, also somebody whom the other
looks do not report, each time with the chance ``sides``; its picture test notices a cut with the
chance ``--cuts-seen``. Both are invented. Three more kinds: ``step`` (a double comes into his
place, and he stays hidden, leaves or is gone), ``one`` (nobody else at all) and ``back`` (somebody
stands still in the background). In the last two a user who chooses again whenever it stops is
played too. ``walk``, ``lean``, ``gap``, ``alternate`` and ``repeat`` are the scenes of the
independent check P17-QA-7 (``test_subject_select_doubles.py``).
"""

import argparse
import importlib.util
import json
import random
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import RawLandmark
from app.tools import subject_select

from tests.unit import test_subject_select_doubles
from tests.unit.test_subject_select import Person, Picture, Shirts

SIZE = (2400, 1280)
TALL = 300
PLACE = (1200.0, 640.0)
KINDS = ("cross", "near", "cut")
MORE_KINDS = ("step", "one", "back")
AUDIT_KINDS = test_subject_select_doubles.SCENES
LEGS = {INDEX[f"{side}_{joint}"] for side in ("left", "right") for joint in ("knee", "ankle")}
ME, DOUBLE = 1, 2

type Frames = list[tuple[int, list[tuple[int, Person]]]]


@dataclass(frozen=True)
class World:
    """The scene and how badly the model sees it."""

    seed: str
    frames: Frames
    misplaced: float
    trunk_only: bool
    shirts: bool
    again_from_ms: int
    everybody: Frames
    """Who truly is there, also when no look reports him."""
    cuts: frozenset[int]
    """The times at which the video is cut."""
    sides: float
    """The chance that a look beside the chosen one shows somebody who stands there."""


class Model:
    """Identity travels in the visibility, which no rule reads beyond its threshold."""

    model: Any = None
    num_poses = 2

    def __init__(self, world: World) -> None:
        self._world, self._visible = world, dict(world.frames)

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        x, y, width, height = image.region
        rng = random.Random(f"{self._world.seed}/{timestamp_ms}/{width}")  # noqa: S311 - as below
        found: list[list[RawLandmark]] = []
        for who, person in self._visible[timestamp_ms]:
            if not (x <= person.x < x + width and y <= person.y < y + height):
                continue
            aside = 0.0
            if rng.random() < self._world.misplaced:
                aside = rng.choice((-1, 1)) * rng.uniform(0.02, 0.05)
            points = replace(person, facing=person.facing + aside).points()
            one_less = rng.random() < 0.3
            found.append(
                [
                    RawLandmark(
                        (px - x) / width,
                        (py - y) / height,
                        0.0,
                        (0.1 if self._hidden(i, one_less) else 0.9) + who * 0.01,
                        0.9,
                    )
                    for i, (px, py) in sorted(points.items())
                ]
            )
        return found[: self.num_poses]

    def _hidden(self, index: int, one_less: bool) -> bool:
        return (self._world.trunk_only and index in LEGS) or (one_less and index == 31)

    def close(self) -> None:
        pass


class Sides(Model):
    """The looks beside the chosen one: they leave him out, so nobody there is behind him."""

    def __init__(self, world: World) -> None:
        super().__init__(replace(world, frames=world.everybody))

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        rng = random.Random(f"{self._world.seed}/{timestamp_ms}/{image.region[0]}/sides")  # noqa: S311
        return [
            pose for pose in super().detect(image, timestamp_ms) if rng.random() < self._world.sides
        ]


class Cuts:
    """Asked once for every picture, in order. ``seen`` is the chance that it notices a cut."""

    def __init__(self, world: World, seen: float) -> None:
        self._times = iter([now for now, _ in world.frames])
        self._world, self._seen = world, seen

    def changed(self, image: Any) -> bool:
        now = next(self._times)
        rng = random.Random(f"{self._world.seed}/{now}/cut")  # noqa: S311 - as above
        return now in self._world.cuts and rng.random() < self._seen


def _towards(now: float, goal: float, step: float) -> float:
    return now + max(-step, min(step, goal - now))


def _times(rng: random.Random) -> list[int]:
    least = rng.choice((8, 16, 25, 33))
    steps = [rng.randint(least, rng.choice((least, 40))) for _ in range(400)]
    times, now = [], 0
    for step in steps:
        if now > 3000:
            break
        times.append(now)
        now += step
    return times


def _places(kind: str, rng: random.Random, times: Sequence[int]) -> Any:
    """For every time: where I am, where the double is (None: nowhere), and his face."""
    side, face = rng.choice((-1, 1)), 0.0
    face = rng.choice((0.0, 0.02, 0.025, 0.03, 0.04, 0.06)) * rng.choice((-1, 1))
    turning = rng.choice((0.0, 0.0, 0.02, 0.05, 0.1, 0.3))  # a second, towards mine
    seconds = [0.0, *((b - a) / 1000 for a, b in pairwise(times))]
    if kind == "cross":
        away = side * rng.uniform(0.6, 2.5) * TALL
        speed = rng.choice((0.0, 0.0, 0.3, 1.0, 2.0)) * rng.choice((-1, 1)) * TALL
        his_speed = rng.uniform(0.2, 2.0) * TALL
        leaving = rng.uniform(200, 2500)
        goal = PLACE[0] if rng.random() < 0.6 else PLACE[0] - away
        mine, his = PLACE[0], PLACE[0] + away
        for now, passed in zip(times, seconds, strict=True):
            mine += speed * passed if now > leaving else 0.0
            his = _towards(his, goal, his_speed * passed)
            face = _towards(face, 0.0, turning * passed)
            yield mine, his, face
    elif kind == "near":
        mine, his = PLACE[0], PLACE[0] + side * rng.uniform(0.05, 0.6) * TALL
        sway = rng.choice((0.0, 0.1, 0.4, 1.0)) * TALL
        my_speed = his_speed = 0.0
        for passed in seconds:
            if rng.random() < passed * 3:
                my_speed, his_speed = rng.uniform(-sway, sway), rng.uniform(-sway, sway)
            mine, his = mine + my_speed * passed, his + his_speed * passed
            face = _towards(face, 0.0, turning * passed)
            yield mine, his, face
    else:
        at = rng.uniform(100, 1500)
        back = at + rng.choice((0, 0, 60, 200, 400, 480, 600))
        his = PLACE[0] + rng.uniform(-0.2, 0.2) * TALL
        for now, passed in zip(times, seconds, strict=True):
            face = _towards(face, 0.0, turning * passed) if now > at else face
            yield PLACE[0] if now < at else None, his if now >= back else None, face


def _walk(rng: random.Random, times: Sequence[int]) -> list[float]:
    """How far the chosen one is from where he began: he stands, walks, stops and turns back, and
    in some clips the camera jerks."""
    fastest, jerks = rng.choice((0.0, 0.3, 1.0, 2.0)) * TALL, rng.choice((0.0, 0.0, 0.5))
    place = speed = goal = 0.0
    places: list[float] = []
    for before, now in pairwise([0, *times]):
        passed = (now - before) / 1000
        if rng.random() < passed * 1.5:
            goal = rng.uniform(-fastest, fastest)
        speed = _towards(speed, goal, 5 * TALL * passed)
        if abs(place + speed * passed) > 2.5 * TALL:
            speed = goal = -speed
        place += speed * passed
        if rng.random() < jerks * passed:
            place += rng.choice((-1, 1)) * rng.uniform(0.1, 0.4) * TALL
        places.append(place)
    return places


def _turns(rng: random.Random, times: Sequence[int]) -> list[float]:
    """His face when he looks about: up to 0.2 body lengths a second."""
    fastest = rng.choice((0.0, 0.05, 0.2))
    face = goal = 0.0
    faces: list[float] = []
    for before, now in pairwise([0, *times]):
        if rng.random() < (now - before) / 1000:
            goal = rng.uniform(-0.08, 0.08)
        face = _towards(face, goal, fastest * (now - before) / 1000)
        faces.append(face)
    return faces


def scene_for_doubts(kind: str, seed: int) -> World:
    """The kinds of ``MORE_KINDS``. A misplaced nose in 1 to 20 percent of the looks: invented."""
    rng = random.Random(f"{kind}-{seed}")  # noqa: S311 - scenes, no secrets
    times = _times(rng)
    places, faces = _walk(rng, times), _turns(rng, times)
    missed = rng.choice((0.0, 0.02, 0.1))
    shirt, size = rng.choice(("red", "red", "blue")), rng.choice((1.0, 1.0, 0.95, 0.6)) * TALL
    side = rng.choice((-1, 1))
    away = PLACE[0] + side * rng.uniform(1.0, 3.8) * TALL
    if kind == "step":
        shirt, size = "red", rng.choice((1.0, 1.0, 0.97, 1.03)) * TALL
        places = [0.0] * len(times) if rng.random() < 0.7 else places
    his_face = rng.choice((0.0, 0.015, 0.02, 0.025, 0.03, 0.04)) * rng.choice((-1, 1))
    comes, his_speed = rng.uniform(0, 1800), rng.uniform(0.4, 2.2) * TALL
    begins = PLACE[0] + side * rng.uniform(0.8, 3.0) * TALL
    then = rng.choice(("hidden", "leaves", "gone"))
    hidden = rng.uniform(0.1, 0.35) * TALL
    off = rng.uniform(-0.05, 0.05) * TALL
    everybody: Frames = []
    frames: Frames = []
    his, there, mine_away = begins, False, 0.0
    for index, (now, place) in enumerate(zip(times, places, strict=True)):
        passed = (now - times[index - 1]) / 1000 if index else 0.0
        mine = PLACE[0] + place
        people = [(ME, Person(mine, PLACE[1], TALL, facing=faces[index]))]
        if kind == "back" and index:
            people.append((DOUBLE, Person(away, PLACE[1], size, shirt)))
        if kind == "step":
            if now > comes:
                his = _towards(his, mine + off, his_speed * passed)
            there = there or abs(his - mine - off) < 1
            if there and then == "leaves":
                mine_away -= side * his_speed * passed
            people = [(ME, replace(people[0][1], x=mine + mine_away))]
            if there and then == "gone":  # behind a wall, a tree, or out of the light
                people = []
            if index:
                people.append((DOUBLE, Person(his, PLACE[1], size, shirt, his_face)))
        everybody.append((now, people))
        seen = people
        if len(people) == 2 and abs(people[0][1].x - people[1][1].x) < hidden:
            seen = people[1:] if kind == "step" else people[:1]
        frames.append((now, [one for one in seen if not index or rng.random() >= missed]))
    return World(
        seed=f"{kind}{seed}",
        frames=frames,
        misplaced=rng.choice((0.01, 0.03, 0.1, 0.2)),
        trunk_only=rng.random() < 0.25,
        shirts=rng.random() < 0.8,
        again_from_ms=0,
        everybody=everybody,
        cuts=frozenset(),
        sides=rng.choice((0.5, 0.8, 1.0)),
    )


def _cuts(everybody: Frames) -> frozenset[int]:
    """Where somebody vanishes or appears between two pictures: only an edited video does that."""
    return frozenset(
        now
        for (_, before), (now, after) in pairwise(everybody)
        if {who for who, _ in before} != {who for who, _ in after}
    )


def scene_of_the_check(kind: str, seed: int) -> World:
    """In ``lean`` the double is seen beside him before he comes: that is no cut."""
    frames, misplaced = test_subject_select_doubles.scene(kind, seed)
    return World(
        seed=f"{kind}{seed}",
        frames=frames,
        misplaced=misplaced,
        trunk_only=False,
        shirts=True,
        again_from_ms=0,
        everybody=frames,
        cuts=frozenset() if kind == "lean" else _cuts(frames),
        sides=random.Random(f"{kind}-{seed}-sides").choice((0.5, 0.8, 1.0)),  # noqa: S311
    )


def scene(kind: str, seed: int) -> World:
    if kind in AUDIT_KINDS:
        return scene_of_the_check(kind, seed)
    if kind in MORE_KINDS:
        return scene_for_doubts(kind, seed)
    rng = random.Random(f"{kind}-{seed}")  # noqa: S311 - scenes, no secrets
    times = _times(rng)
    size = rng.choice((1.0, 1.0, 1.0, 0.95, 1.05)) * TALL
    shirt = rng.choice(("red", "red", "red", "blue"))
    hidden = rng.uniform(0.02, 0.3) * TALL  # closer than this only the one in front is reported
    front = rng.choice((ME, DOUBLE, DOUBLE, DOUBLE))
    missed = rng.choice((0.05, 0.2, 0.5) if kind == "near" else (0.0, 0.0, 0.05, 0.3))
    frames: Frames = []
    everybody: Frames = []
    for now, (mine, his, face) in zip(times, _places(kind, rng, times), strict=True):
        people: list[tuple[int, Person]] = []
        if mine is not None:
            people.append((ME, Person(mine, PLACE[1], TALL)))
        if his is not None and frames:
            people.append((DOUBLE, Person(his, PLACE[1], size, shirt, face)))
        everybody.append((now, list(people)))
        if mine is not None and his is not None and abs(mine - his) < hidden and frames:
            people = [one for one in people if one[0] == front]
        people.sort(key=lambda one: one[0] != front)
        if frames:
            people = [one for one in people if rng.random() >= missed]
        frames.append((now, people))
    return World(
        seed=f"{kind}{seed}",
        frames=frames,
        misplaced=rng.choice((0.0, 0.05, 0.15, 0.4)),
        trunk_only=rng.random() < 0.25,
        shirts=rng.random() < 0.6,
        again_from_ms=rng.choice((0, 0, 800)),
        everybody=everybody,
        cuts=_cuts(everybody) if kind == "cut" else frozenset(),
        sides=rng.choice((0.5, 0.8, 1.0)),
    )


@dataclass(frozen=True)
class Outcome:
    right: int
    wrong: int
    there_at_the_swap: bool
    """It had not given up when the double was first seen."""
    first_wrong: int | None
    given_up: frozenset[int]
    """The times at which it followed nobody any more."""

    def wrong_where_it_held(self, other: Outcome) -> bool:
        return self.wrong > 0 and other.wrong == 0 and self.first_wrong not in other.given_up


class Version(NamedTuple):
    rules: ModuleType
    cuts_seen: float | None = None
    """None for version 3; for version 7 the chance that its picture test notices a cut."""

    def subject(self, taps: Sequence[Any], world: World) -> Any:
        given: dict[str, Any] = {"torso": Shirts() if world.shirts else None}
        if self.cuts_seen is not None:
            given["alone"] = self.rules.Alone(Sides(world), Cuts(world, self.cuts_seen))
        return self.rules.SelectedSubject(taps, Model(world), **given)


def whose(pose: Sequence[RawLandmark]) -> int:
    seen = next(p.visibility for p in pose if p.visibility == p.visibility)
    return round(seen * 100) % 10


def picture_of(people: Sequence[tuple[int, Person]]) -> Picture:
    return Picture(tuple(person for _, person in people), SIZE, (0, 0, *SIZE))


def play(version: Version, world: World) -> Outcome:
    rules = version.rules

    def tap(now: int, x: float) -> Any:
        point = {"x": x / SIZE[0], "y": PLACE[1] / SIZE[1]}
        return rules.Selection.model_validate({"time_ms": now, "point": point})

    taps = [tap(0, dict(world.frames[0][1])[ME].x)]
    for now, people in world.frames if world.again_from_ms else ():
        by = dict(people)
        alone = ME in by and (DOUBLE not in by or abs(by[DOUBLE].x - by[ME].x) > 0.6 * TALL)
        if now >= world.again_from_ms and alone:
            taps.append(tap(now, by[ME].x))
            break
    subject = version.subject(taps, world)
    given: dict[int, int] = {}
    there = met = False
    for now, people in world.frames:
        if not met and any(who == DOUBLE for who, _ in people):
            met, there = True, subject.trace[-1:] == [] or subject.trace[-1].state != "lost"
        for pose in subject.detect(picture_of(people), now):
            given[now] = whose(pose)
    if version.cuts_seen is not None:
        given |= {now: whose(pose) for now, pose in subject.finish().released.items()}
    count = Counter(given.values())
    wrong = [now for now, who in given.items() if who == DOUBLE]
    given_up = frozenset(step.pts_ms for step in subject.trace if step.state == "lost")
    return Outcome(count[ME], count[DOUBLE], there, min(wrong, default=None), given_up)


class Served(NamedTuple):
    pictures: int
    right: int
    choices: int
    """How often he had to be chosen again to reach the end of the clip."""


def choose_again(version: Version, world: World) -> Served:
    """A user who touches him once more wherever it stopped, at the next picture that shows him."""
    frames, right, choices, start = world.frames, 0, -1, 0
    while start < len(frames):
        now, people = frames[start]
        if ME not in dict(people):
            start += 1
            continue
        choices += 1
        him = dict(people)[ME]
        point = {"x": him.x / SIZE[0], "y": him.y / SIZE[1]}
        tap = version.rules.Selection.model_validate({"time_ms": now, "point": point})
        rest = replace(world, frames=frames[start:])
        subject = version.subject([tap], rest)
        given: dict[int, int] = {}
        for at, seen in rest.frames:
            for pose in subject.detect(picture_of(seen), at):
                given[at] = whose(pose)
            if subject.trace[-1].state in ("lost", "not_started"):
                break
        if version.cuts_seen is not None:
            given |= {at: whose(pose) for at, pose in subject.finish().released.items()}
        right += sum(who == ME for who in given.values())
        ends = [step.state in ("lost", "not_started") for step in subject.trace]
        start += max(1, ends.index(True)) if True in ends else len(frames)
    return Served(len(frames), right, choices)


def compare(
    versions: dict[str, Version], first: int, scenes: int, kinds: Sequence[str]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind in kinds:
        worlds = [scene(kind, seed) for seed in range(first, first + scenes)]
        played = {name: [play(rules, w) for w in worlds] for name, rules in versions.items()}
        out[kind] = {}
        if kind in ("one", "back"):
            out[kind] = {name: _served(version, worlds) for name, version in versions.items()}
        for name, seen in played.items():
            there = [one for one in seen if one.there_at_the_swap]
            out[kind].setdefault(name, {})
            out[kind][name] |= {
                "scenes_with_a_wrong_pose": sum(one.wrong > 0 for one in seen),
                "wrong_poses": sum(one.wrong for one in seen),
                "right_poses": sum(one.right for one in seen),
                "pictures": sum(len(world.frames) for world in worlds),
                "still_following_when_the_double_came": len(there),
                "of_these_with_a_wrong_pose": sum(one.wrong > 0 for one in there),
                "wrong_where_the_other_version_held": {
                    other: sum(map(Outcome.wrong_where_it_held, seen, theirs, strict=False))
                    for other, theirs in played.items()
                    if other != name
                },
            }
    return out


def _served(version: Version, worlds: Sequence[World]) -> dict[str, Any]:
    """Together, and for each share of misplaced noses."""
    out: dict[str, Any] = {}
    served = [(world.misplaced, choose_again(version, world)) for world in worlds]
    for share in (None, *sorted({share for share, _ in served})):
        some = [one for at, one in served if share in (None, at)]
        out["with_choices" if share is None else f"with_choices_noses_{share}"] = {
            "clips": len(some),
            "pictures": sum(one.pictures for one in some),
            "right": sum(one.right for one in some),
            "choices_again": sum(one.choices for one in some),
        }
    return out


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("older_subject_select", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenes", type=int, required=True, help="of each kind")
    parser.add_argument("--first", type=int, required=True, help="the first seed")
    parser.add_argument("--kinds", default=",".join(KINDS))
    parser.add_argument("--against", type=Path, help="subject_select.py of another version")
    parser.add_argument("--alone", action="store_true", help="version 7 against version 3")
    parser.add_argument("--cuts-seen", type=float, default=1.0)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    kinds = args.kinds.split(",")
    if not set(kinds) <= {*KINDS, *MORE_KINDS, *AUDIT_KINDS}:
        parser.error(f"--kinds are of {', '.join((*KINDS, *MORE_KINDS, *AUDIT_KINDS))}")
    versions = {"now": Version(subject_select, args.cuts_seen if args.alone else None)}
    if args.against or args.alone:
        versions["against"] = Version(load(args.against) if args.against else subject_select)
    result = {
        "schema": "arty.selection_scenes/1",
        "first_seed": args.first,
        "scenes_of_each_kind": args.scenes,
        "cuts_seen": args.cuts_seen if args.alone else None,
        "kinds": compare(versions, args.first, args.scenes, kinds),
    }
    text = json.dumps(result, indent=1) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
