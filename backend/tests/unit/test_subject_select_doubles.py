"""A double in the chosen person's place, who wears the same clothes and has the same size: only the
place of the nose tells him apart. Drawn people, numbers only.

The requirement (ADR-031, option 3): a frame that the wrapper is not sure about has no pose. An
independent check (P17-QA-7) wrote these scenes against version 6, which forgave a wrong face for a
moment and then showed the double in seven of the tests; D1 to D4 name the four ways in. That is why
version 3, which forgives nothing, came back. ``SCENES`` are the random scenes of the attacks.
"""

# The generator is seeded on purpose: every scene can be run again.
# ruff: noqa: S311

import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from types import ModuleType
from typing import Any

import pytest
from app.modules.pose.ports import RawLandmark
from app.tools import subject_select

from tests.unit.test_subject_select import ME, Model, Person, Picture, Shirts, follow, touch

# ---- ways in -------------------------------------------------------------------------------------


def double(facing: float) -> Person:
    return replace(ME, x=ME.x + 1, facing=facing)


class TwoLooks(Model):
    """From 330 ms on the wide look and the close one place the same nose differently."""

    wide, near = 0.0, 0.0

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        if timestamp_ms >= 330:
            facing = self.near if image.region[2] < 300 else self.wide
            image = replace(image, people=tuple(replace(p, facing=facing) for p in image.people))
        return super().detect(image, timestamp_ms)


class AfterAGap(TwoLooks):
    wide, near = 0.06, 0.03


class AtOnce(TwoLooks):
    wide, near = 0.03, 0.014


def shown(frames: list[list[Person]], model: type[Model] = Model) -> int:
    """Poses given. He is in the first ten pictures only, so every further one is the double's."""
    pose, _ = follow(frames, touch(ME), torso=Shirts(), model=model)
    return pose.coverage.frames_with_one_pose


# D1: a forgiven double was not remembered, so one closer face within 100 ms was taken for him
def test_a_double_refused_once_is_not_followed_when_his_nose_moves_the_next_picture() -> None:
    assert shown([[ME]] * 10 + [[double(0.030)]] + [[double(0.014)]] * 8) == 10


# D2: after a missing picture no doubt started, and the second look had the wide limit
def test_a_second_look_after_a_missing_picture_is_no_second_chance_for_a_double() -> None:
    assert shown([[ME]] * 10 + [[]] + [[double(0.0)]] * 8, AfterAGap) == 10


# D2: of two looks at one body the one that fitted counted, not the first
def test_the_close_look_does_not_overrule_the_wide_one_for_a_double() -> None:
    assert shown([[ME]] * 10 + [[double(0.0)]] * 8, AtOnce) == 10


# D3: the limit of 100 ms only decided who is remembered, not who may still be followed
def test_a_doubt_older_than_100_ms_lets_nobody_in() -> None:
    gone: list[list[Person]] = [[]] * 11  # 363 ms
    assert shown([[ME]] * 10 + [[double(0.030)]] + gone + [[double(0.014)]] * 3) == 10


# D4: the close look cut the nose off a walking double, and no face to compare was a fit
def test_a_double_who_walks_on_in_his_place_with_another_face_is_not_followed() -> None:
    """Two body lengths a second; the double's nose is 0.09 ahead of where his was, six times
    what one picture allows. The close look is cut around where he was: it ends behind the nose."""
    walk = [replace(ME, x=60 + 25 * i, facing=0.09 if i >= 10 else 0.0) for i in range(20)]
    pose, _ = follow([[who] for who in walk], touch(walk[0]), torso=Shirts(), step_ms=42)
    assert pose.coverage.frames_with_one_pose == 10


# D1: the forgiven double was in no memory, so his return met no rival
def test_a_double_once_refused_is_remembered_when_the_chosen_one_is_back() -> None:
    """The same face all along, 0.030 off. With two people alike in one place it ends when the
    chosen one is back, 66 ms later; version 6 went on and took the double 66 ms after that."""
    other: list[Person] = [double(0.030)]
    frames = [[ME]] * 10 + [other, [], [ME], []] + [other] * 5
    pose, _ = follow(frames, touch(ME), torso=Shirts())
    assert pose.coverage.frames_with_one_pose == 10


# ---- the random scenes ---------------------------------------------------------------------------

SIZE = (2400, 1280)
TALL = 300
PLACE = (1200.0, 640.0)
ME_ID, DOUBLE_ID = 1, 2
RATES = ("24", "30", "60", "120", "uneven")

type Frames = list[tuple[int, list[tuple[int, Person]]]]


class Noisy:
    """Two poses at most. In a share of the looks a nose is 0.02 to 0.05 body lengths off, drawn
    anew for every picture and every width of region, as in ``tests/support/select_scenes.py``.
    Who it is travels in the visibility, which no rule reads beyond its threshold."""

    model: Any = None
    num_poses = 2

    def __init__(self, seed: str, frames: Frames, misplaced: float) -> None:
        self._seed, self._visible, self._misplaced = seed, dict(frames), misplaced

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        x, y, width, height = image.region
        rng = random.Random(f"{self._seed}/{timestamp_ms}/{width}")
        found: list[list[RawLandmark]] = []
        for who, person in self._visible[timestamp_ms]:
            if not (x <= person.x < x + width and y <= person.y < y + height):
                continue
            aside = 0.0
            if rng.random() < self._misplaced:
                aside = rng.choice((-1, 1)) * rng.uniform(0.02, 0.05)
            points = replace(person, facing=person.facing + aside).points()
            found.append(
                [
                    RawLandmark((px - x) / width, (py - y) / height, 0.0, 0.9 + who * 0.01, 0.9)
                    for _, (px, py) in sorted(points.items())
                ]
            )
        return found[: self.num_poses]

    def close(self) -> None:
        pass


def clock(rate: str, rng: random.Random, length_ms: int = 1600) -> list[int]:
    times: list[int] = []
    now = 0.0
    while now <= length_ms:
        times.append(round(now))
        now += rng.uniform(8, 45) if rate == "uneven" else 1000 / int(rate)
    return times


def scene(kind: str, seed: int, rate: str | None = None) -> tuple[Frames, float]:
    """The pictures and how often a nose is misplaced. He is followed for 400 ms first."""
    rng = random.Random(f"{kind}-{seed}")
    rate = rate or RATES[seed % len(RATES)]
    times = clock(rate, rng)
    face = rng.uniform(0.016, 0.03) * rng.choice((-1, 1))
    misplaced = rng.choice((0.0, 0.05, 0.15, 0.4))
    off = rng.uniform(-0.04, 0.04) * TALL
    speed = rng.choice((0.0, 0.3, 1.0, 2.0)) * TALL if kind == "walk" else 0.0
    beside = rng.choice((-1, 1)) * rng.uniform(0.1, 0.6) * TALL
    gone_at = rng.uniform(500, 1000)
    gap = rng.choice((1, 1, 2, 3))
    block = rng.choice((1, 1, 2, 3))  # pictures in a row of one of the two
    every = rng.randint(3, 8)
    frames: Frames = []
    missed = 0
    for index, now in enumerate(times):
        mine = PLACE[0] - 300 + speed * now / 1000
        his = mine + off
        me, other = True, False
        if kind in ("walk", "gap"):
            me = now < gone_at
            other = not me
            if kind == "gap" and other and missed < gap:
                other, missed = False, missed + 1
        elif kind == "lean":
            # Beside him, seen; then into his place within 200 ms while he is gone.
            came = min(1.0, max(0.0, (now - gone_at) / 200))
            his = mine + beside * (1 - came) + off * came
            me, other = now < gone_at, now > 0
        elif kind == "alternate":
            me = now < 400 or (now < gone_at and (index // block) % 2 == 0)
            other = not me
        elif kind == "repeat":
            me = now < 400 or (now < gone_at and index % every >= block)
            other = not me
        people: list[tuple[int, Person]] = []
        if me:
            people.append((ME_ID, Person(mine, PLACE[1], TALL)))
        if other:
            people.append((DOUBLE_ID, Person(his, PLACE[1], TALL, facing=face)))
        frames.append((now, people))
    return frames, misplaced


SCENES = ("walk", "lean", "gap", "alternate", "repeat")


def play(
    rules: ModuleType, seed: str, frames: Frames, misplaced: float, again: int | None = None
) -> tuple[Counter[int], list[str]]:
    """Poses by whose they are, and the states. ``again``: a second choice of him at that time."""

    def tap(now: int, person: Person) -> Any:
        point = {"x": person.x / SIZE[0], "y": person.y / SIZE[1]}
        return rules.Selection.model_validate({"time_ms": now, "point": point})

    taps = [tap(now, dict(people)[ME_ID]) for now, people in frames if now in (frames[0][0], again)]
    subject = rules.SelectedSubject(taps, Noisy(seed, frames, misplaced), torso=Shirts())
    count: Counter[int] = Counter()
    for now, people in frames:
        picture = Picture(tuple(person for _, person in people), SIZE, (0, 0, *SIZE))
        for pose in subject.detect(picture, now):
            seen = next(p.visibility for p in pose if p.visibility == p.visibility)
            count[round(seen * 100) % 10] += 1
    return count, [step.state for step in subject.trace]


def _wrong(kind: str, seeds: Sequence[int], misplaced: float | None = None) -> list[int]:
    wrong: list[int] = []
    for seed in seeds:
        frames, noise = scene(kind, seed)
        noise = noise if misplaced is None else misplaced
        if play(subject_select, f"{kind}{seed}", frames, noise)[0][DOUBLE_ID]:
            wrong.append(seed)
    return wrong


@pytest.mark.parametrize(
    "kind",
    [
        "walk",
        "lean",
        "alternate",
        "repeat",
    ],
)
def test_a_double_whose_face_stays_beyond_the_limit_is_never_shown(kind: str) -> None:
    """A face 0.035 to 0.12 off is beyond 0.015 + 0.3 x 45 ms, the longest step here. No nose is
    misplaced, and he is there in the first picture without the chosen one (not in ``gap``)."""
    for seed in range(30):
        frames, _ = scene(kind, seed)
        facing = random.Random(seed).uniform(0.035, 0.12)
        frames = [
            (now, [(w, replace(p, facing=facing) if w == DOUBLE_ID else p) for w, p in people])
            for now, people in frames
        ]
        count, _ = play(subject_select, f"{kind}{seed}", frames, 0.0)
        assert count[DOUBLE_ID] == 0, (kind, seed)
        assert count[ME_ID] > 0, (kind, seed)


def test_the_random_scenes_do_reach_him_and_the_double() -> None:
    """Guard of the property above: with shaken noses the same scenes do find wrong poses."""
    assert _wrong("walk", range(40), 0.4)
    assert _wrong("alternate", range(40), 0.4)


@pytest.mark.parametrize("seed", range(20))
def test_a_new_choice_right_after_a_doubt_keeps_nothing_of_it(seed: int) -> None:
    """From the second choice on: the same states as an object that never saw what came before."""
    rng = random.Random(f"again-{seed}")
    times = clock(RATES[seed % len(RATES)], rng, 1000)
    at = next(i for i, now in enumerate(times) if now >= 400)
    me, shaken = Person(*PLACE, TALL), Person(*PLACE, TALL, facing=rng.uniform(0.035, 0.1))
    frames: Frames = []
    for index, now in enumerate(times):
        doubted = index in (at - 1, at - 2)[: rng.choice((1, 2))]
        person = shaken if doubted else replace(me, facing=rng.uniform(-0.008, 0.008))
        frames.append((now, [(ME_ID, person)]))
    _, both = play(subject_select, f"again{seed}", frames, 0.0, again=times[at])
    _, fresh = play(subject_select, f"again{seed}", frames[at:], 0.0)
    assert both[at - 1] == "unsure"
    assert both[at:] == fresh
