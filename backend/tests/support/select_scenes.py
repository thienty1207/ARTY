"""Random scenes for the subject selection: invented people whose identity is known, no pictures.

    uv run --offline python -m tests.support.select_scenes --scenes 900 --first 9000
        [--kinds cross,near,cut] [--against OLDER_SUBJECT_SELECT.py] [--out FILE.json]

Written by the independent check P17-QA-4, which found with it that version 4 follows a double who
stands in the chosen person's place. Three kinds: a double walks past (``cross``), two stay close
together (``near``), one is replaced by the other from one picture to the next (``cut``; only an
edited video does that). How often a nose is misplaced and how often somebody is not reported is
invented, so the counts compare versions of the rules and are no error rates.

A version that gives up early is never there when somebody else comes. Two counts allow for that:
the scenes in which a version was still following when the double came, and the scenes in which it
went wrong although the other version, still following at that very moment, never did.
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
from typing import Any

from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import RawLandmark
from app.tools import subject_select

from tests.unit.test_subject_select import Person, Picture, Shirts

SIZE = (2400, 1280)
TALL = 300
PLACE = (1200.0, 640.0)
KINDS = ("cross", "near", "cut")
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


class Model:
    """Identity travels in the visibility, which no rule reads beyond its threshold."""

    model: Any = None
    num_poses = 2

    def __init__(self, world: World) -> None:
        self._world, self._visible = world, dict(world.frames)

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        x, y, width, height = image.region
        rng = random.Random(f"{self._world.seed}/{timestamp_ms}/{width}")  # noqa: S311 - as below
        found = []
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


def scene(kind: str, seed: int) -> World:
    rng = random.Random(f"{kind}-{seed}")  # noqa: S311 - scenes, no secrets
    times = _times(rng)
    size = rng.choice((1.0, 1.0, 1.0, 0.95, 1.05)) * TALL
    shirt = rng.choice(("red", "red", "red", "blue"))
    hidden = rng.uniform(0.02, 0.3) * TALL  # closer than this only the one in front is reported
    front = rng.choice((ME, DOUBLE, DOUBLE, DOUBLE))
    missed = rng.choice((0.05, 0.2, 0.5) if kind == "near" else (0.0, 0.0, 0.05, 0.3))
    frames: Frames = []
    for now, (mine, his, face) in zip(times, _places(kind, rng, times), strict=True):
        people = []
        if mine is not None:
            people.append((ME, Person(mine, PLACE[1], TALL)))
        if his is not None and frames:
            people.append((DOUBLE, Person(his, PLACE[1], size, shirt, face)))
        if len(people) == 2 and abs(mine - his) < hidden:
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


def play(rules: ModuleType, world: World) -> Outcome:
    def tap(now: int, x: float) -> Any:
        point = {"x": x / SIZE[0], "y": PLACE[1] / SIZE[1]}
        return rules.Selection.model_validate({"time_ms": now, "point": point})

    taps = [tap(0, PLACE[0])]
    for now, people in world.frames if world.again_from_ms else ():
        by = dict(people)
        alone = ME in by and (DOUBLE not in by or abs(by[DOUBLE].x - by[ME].x) > 0.6 * TALL)
        if now >= world.again_from_ms and alone:
            taps.append(tap(now, by[ME].x))
            break
    subject = rules.SelectedSubject(taps, Model(world), torso=Shirts() if world.shirts else None)
    count: Counter[int] = Counter()
    there = met = False
    first_wrong: int | None = None
    given_up: set[int] = set()
    for now, people in world.frames:
        if not met and any(who == DOUBLE for who, _ in people):
            met, there = True, subject.trace[-1:] == [] or subject.trace[-1].state != "lost"
        picture = Picture(tuple(person for _, person in people), SIZE, (0, 0, *SIZE))
        for pose in subject.detect(picture, now):
            seen = next(p.visibility for p in pose if p.visibility == p.visibility)
            who = round(seen * 100) % 10
            count[who] += 1
            if who == DOUBLE and first_wrong is None:
                first_wrong = now
        if subject.trace[-1].state == "lost":
            given_up.add(now)
    return Outcome(count[ME], count[DOUBLE], there, first_wrong, frozenset(given_up))


def compare(
    versions: dict[str, ModuleType], first: int, scenes: int, kinds: Sequence[str]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind in kinds:
        worlds = [scene(kind, seed) for seed in range(first, first + scenes)]
        played = {name: [play(rules, w) for w in worlds] for name, rules in versions.items()}
        out[kind] = {}
        for name, seen in played.items():
            there = [one for one in seen if one.there_at_the_swap]
            out[kind][name] = {
                "scenes_with_a_wrong_pose": sum(one.wrong > 0 for one in seen),
                "wrong_poses": sum(one.wrong for one in seen),
                "right_poses": sum(one.right for one in seen),
                "still_following_when_the_double_came": len(there),
                "of_these_with_a_wrong_pose": sum(one.wrong > 0 for one in there),
                "wrong_where_the_other_version_held": {
                    other: sum(map(Outcome.wrong_where_it_held, seen, theirs, strict=False))
                    for other, theirs in played.items()
                    if other != name
                },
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
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    kinds = args.kinds.split(",")
    if not set(kinds) <= set(KINDS):
        parser.error(f"--kinds are of {', '.join(KINDS)}")
    versions = {"now": subject_select}
    if args.against:
        versions["against"] = load(args.against)
    result = {
        "schema": "arty.selection_scenes/1",
        "first_seed": args.first,
        "scenes_of_each_kind": args.scenes,
        "kinds": compare(versions, args.first, args.scenes, kinds),
    }
    text = json.dumps(result, indent=1) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
