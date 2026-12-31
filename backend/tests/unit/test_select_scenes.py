"""The random scenes in which versions of the subject selection are compared."""

from collections import Counter
from dataclasses import replace

import pytest
from app.tools import subject_select

from tests.support import select_scenes
from tests.support.select_scenes import (
    AUDIT_KINDS,
    DOUBLE,
    KINDS,
    ME,
    MORE_KINDS,
    Cuts,
    Model,
    Sides,
    World,
)
from tests.unit.test_subject_select import Shirts


@pytest.mark.parametrize("kind", (*select_scenes.KINDS, "step"))
def test_a_scene_starts_with_the_chosen_person_alone_and_can_be_made_again(kind: str) -> None:
    for seed in range(20):
        world = select_scenes.scene(kind, seed)
        assert world == select_scenes.scene(kind, seed)
        assert [who for who, _ in world.frames[0][1]] == [ME]
        assert any(who == DOUBLE for _, people in world.frames for who, _ in people)


@pytest.mark.parametrize(("kind", "others"), [("one", {ME}), ("back", {ME, DOUBLE})])
def test_nobody_comes_near_in_the_scenes_without_a_double(kind: str, others: set[int]) -> None:
    for seed in range(20):
        world = select_scenes.scene(kind, seed)
        assert world == select_scenes.scene(kind, seed)
        assert {who for _, people in world.everybody for who, _ in people} == others
        assert world.cuts == frozenset()


def followed(world: World, alone: bool) -> tuple[list[object], dict[int, object], bool, bool]:
    """Trace, poses by time, whether anything was doubted, whether anything was released."""
    frames = world.frames
    x, y = dict(frames[0][1])[ME].x, dict(frames[0][1])[ME].y
    point = {"x": x / select_scenes.SIZE[0], "y": y / select_scenes.SIZE[1]}
    subject = subject_select.SelectedSubject(
        [subject_select.Selection.model_validate({"time_ms": 0, "point": point})],
        Model(world),
        torso=Shirts() if world.shirts else None,
        alone=subject_select.Alone(Sides(world), Cuts(world, 1.0)) if alone else None,
    )
    poses: dict[int, object] = {}
    for now, people in frames:
        for pose in subject.detect(select_scenes.picture_of(people), now):
            poses[now] = pose
    doubted = any(step.state == "provisional" for step in subject.trace)
    released = subject.finish().released if alone else {}
    return list(subject.trace), poses | released, doubted, bool(released)


@pytest.mark.parametrize("kind", (*KINDS, *MORE_KINDS, *AUDIT_KINDS))
def test_version_7_is_version_3_unless_it_releases_something(kind: str) -> None:
    """Nobody doubted, or everything taken back: the same trace and the same poses."""
    for seed in range(20):
        world = select_scenes.scene(kind, seed)
        trace, poses, _, _ = followed(world, alone=False)
        trace_7, poses_7, _, released = followed(world, alone=True)
        if not released:
            assert (trace_7, poses_7) == (trace, poses), seed
        assert poses.items() <= poses_7.items(), seed


def test_the_scenes_hold_all_three_outcomes() -> None:
    seen = {followed(select_scenes.scene("back", seed), alone=True)[2:] for seed in range(60)}
    assert seen == {(False, False), (True, False), (True, True)}


def test_what_version_7_costs_at_30_pictures_a_second() -> None:
    """Ten seconds, he stands still, nobody else: two more looks every 250 ms, none otherwise."""
    asked: list[str] = []

    class Counted(Model):
        def detect(self, image: select_scenes.Picture, timestamp_ms: int) -> object:  # pyright: ignore[reportIncompatibleMethodOverride]
            asked.append(type(self).__name__)
            return super().detect(image, timestamp_ms)

    class Beside(Counted): ...

    world = select_scenes.scene("one", 0)
    him = dict(world.frames[0][1])[ME]
    frames = [(round(i * 1000 / 30), [(ME, him)]) for i in range(300)]
    world = replace(world, frames=frames, everybody=frames, misplaced=0.0, shirts=False)
    point = {"x": him.x / select_scenes.SIZE[0], "y": him.y / select_scenes.SIZE[1]}
    counts: list[Counter[str]] = []
    for alone in (False, True):
        asked.clear()
        subject = subject_select.SelectedSubject(
            subject_select.Selection.model_validate({"time_ms": 0, "point": point}),
            Counted(world),  # pyright: ignore[reportArgumentType]
            alone=subject_select.Alone(Beside(world), Cuts(world, 1.0)) if alone else None,  # pyright: ignore[reportArgumentType]
        )
        for now, people in frames:
            subject.detect(select_scenes.picture_of(people), now)
        counts.append(Counter(asked))
    print("model calls in 10 s at 30 pictures a second:", counts)
    assert counts[0]["Counted"] == counts[1]["Counted"]
    assert 0 < counts[1]["Beside"] <= 80


def test_a_look_beside_him_sees_whoever_the_other_looks_do_not_report() -> None:
    world = replace(select_scenes.scene("back", 0), sides=1.0)
    now, people = world.everybody[0]
    world = replace(world, frames=[(now, [])])
    assert Model(world).detect(select_scenes.picture_of(people), now) == []
    assert len(Sides(world).detect(select_scenes.picture_of(people), now)) == len(people)
