"""Version 7 of the subject selection (P18-C1): is there anybody else in this clip at all?

A body that was refused in the chosen person's own place is a doubt, not a person. What follows is
held back until the end of the clip, and given out only up to the first moment at which anybody
else who was seen could have been in his place. Drawn people, numbers only; ``Beside`` is a model
that sees whoever is in the part of the picture it is given, which no real model does."""

import gc
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest
from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import RawLandmark
from app.tools.subject_select import MET, Alone, Body, PictureCut, SelectedSubject, Settled

from tests.unit.test_subject_select import Model, Person, Picture, Shirts, touch

SIZE = (2400, 1280)
HIM = Person(1200, 640, 300)
SHAKEN = replace(HIM, facing=0.03)
"""Refused: 0.015 + 0.3 x 33 ms = 0.0249 body lengths is what a face changes in one picture."""
AFTER = replace(HIM, facing=0.01)
"""0.01 from his face and 0.02 from the refused one, so version 3 cannot say whose it is."""
STEP = 33


class Cuts:
    """The picture test of a world without pictures: it knows at which pictures the video is cut."""

    def __init__(self, at: Sequence[int] = ()) -> None:
        self._at, self._asked = set(at), -1

    def changed(self, image: Any) -> bool:
        self._asked += 1
        return self._asked in self._at


class InFrontOnly(Model):
    """Of several people it reports the first one: what the wide looks do with people who are
    close. The looks beside him have a model of their own."""

    num_poses = 1


def run(
    frames: Sequence[Sequence[Person]],
    *,
    cuts: Sequence[int] = (),
    alone: bool = True,
    model: Model | None = None,
) -> tuple[SelectedSubject, list[int], Settled]:
    """The subject, the pictures with a confirmed pose, and what the end of the clip said."""
    beside = Alone(Model(), Cuts(cuts)) if alone else None
    subject = SelectedSubject(touch(HIM, SIZE), model or Model(), torso=Shirts(), alone=beside)
    given: list[int] = []
    for index, people in enumerate(frames):
        if subject.detect(Picture(tuple(people), SIZE, (0, 0, *SIZE)), index * STEP):
            given.append(index)
    return subject, given, subject.finish()


def pictures(settled: Settled) -> list[int]:
    return [ms // STEP for ms in settled.released]


def states(subject: SelectedSubject) -> list[str]:
    return [step.state for step in subject.trace]


MISPLACED = [[HIM]] * 5 + [[SHAKEN], [AFTER]] + [[HIM]] * 5


def test_one_misplaced_nose_ends_version_3_and_is_only_a_doubt_when_he_is_alone() -> None:
    before, given, _ = run(MISPLACED, alone=False)
    assert given == [0, 1, 2, 3, 4]
    assert (before.trace[6].state, before.trace[6].reason) == ("lost", MET)

    subject, given, settled = run(MISPLACED)
    assert given == [0, 1, 2, 3, 4], "nothing after the doubt is given out as confirmed"
    assert pictures(settled) == [6, 7, 8, 9, 10, 11]
    assert settled.taken_back == ()
    assert states(subject) == ["following"] * 5 + ["unsure"] + ["following"] * 6


def test_until_the_end_the_caller_is_told_that_it_is_provisional() -> None:
    subject = SelectedSubject(
        touch(HIM, SIZE), Model(), torso=Shirts(), alone=Alone(Model(), Cuts())
    )
    for index, people in enumerate(MISPLACED):
        subject.detect(Picture(tuple(people), SIZE, (0, 0, *SIZE)), index * STEP)
    assert states(subject)[6:] == ["provisional"] * 6


def test_a_released_pose_is_the_measured_one_of_that_picture() -> None:
    walk = [replace(HIM, x=HIM.x + 5 * i, facing={5: 0.03, 6: 0.01}.get(i, 0.0)) for i in range(12)]
    _, _, settled = run([[who] for who in walk])
    for ms, pose in settled.released.items():
        ear: RawLandmark = pose[INDEX["left_ear"]]
        assert ear.x * SIZE[0] == pytest.approx(walk[ms // STEP].x)


def test_from_when_somebody_else_could_have_come_nothing_is_released() -> None:
    """He stands 1.2 body lengths beside him, only the looks beside him show him (at 0 ms), and he
    is gone at the next of them. 1.25 x (0.12 + 2.2 t) = 1.2 at t = 382 ms: picture 12 is the first
    in which he could have been in the chosen one's place."""
    other = replace(HIM, x=HIM.x + 360)
    frames = [[HIM, other]] * 5 + [[SHAKEN], [AFTER]] + [[HIM]] * 11
    subject, given, settled = run(frames, model=InFrontOnly())
    assert given == [0, 1, 2, 3, 4]
    assert pictures(settled) == [6, 7, 8, 9, 10, 11]
    assert [ms // STEP for ms in settled.taken_back] == [12, 13, 14, 15, 16, 17]
    assert {(step.state, step.reason) for step in subject.trace[12:]} == {("lost", MET)}


def test_somebody_who_stays_where_he_is_takes_nothing_away() -> None:
    """Three body lengths away and seen all the time."""
    other = replace(HIM, x=HIM.x + 400)
    frames = [[*people, other] for people in MISPLACED]
    _, _, settled = run(frames, model=InFrontOnly())
    assert pictures(settled) == [6, 7, 8, 9, 10, 11]


def test_somebody_seen_only_afterwards_counts_too() -> None:
    """The double hides behind him, comes to the front, and the chosen one walks away."""
    double = SHAKEN
    leaves = [[double, replace(HIM, x=HIM.x + 15 * i)] for i in range(1, 30)]
    frames = [[HIM]] * 5 + [[double], [replace(double, facing=0.01)]]
    _, given, settled = run([*frames, *leaves], model=InFrontOnly())
    assert given == [0, 1, 2, 3, 4]
    assert settled.released == {}


@pytest.mark.parametrize(("shirt", "released"), [("red", 12), ("blue", 25)])
def test_somebody_in_another_shirt_takes_nothing_away(shirt: str, released: int) -> None:
    """Seen in five looks beside him, the last at 1056 ms, picture 32, and gone after picture 35.
    In the same shirt he could have come 382 ms after that look: from picture 44 on."""
    other = replace(HIM, x=HIM.x + 360, shirt=shirt)
    frames = [[HIM, other]] * 31 + [[SHAKEN, other], [AFTER, other]] + [[HIM, other]] * 3
    _, _, settled = run([*frames, *[[HIM]] * 21], model=InFrontOnly())
    assert len(settled.released) == released


def test_somebody_first_seen_later_takes_everything_back() -> None:
    """He comes from far, but he could as well have been in that place and have left it."""
    far = [replace(HIM, x=HIM.x + 1000 - 20 * i) for i in range(50)]
    frames = [[{5: SHAKEN, 6: AFTER}.get(i, HIM), far[i]] for i in range(50)]
    before, _, _ = run(frames, alone=False, model=InFrontOnly())
    subject, given, settled = run(frames, model=InFrontOnly())
    assert given == [0, 1, 2, 3, 4]
    assert settled.released == {}
    assert subject.trace == before.trace


@pytest.mark.parametrize("cut", [2, 5, 6])
def test_a_cut_before_or_at_the_doubt_ends_it_as_version_3_does(cut: int) -> None:
    before, given, _ = run(MISPLACED, alone=False)
    subject, now, settled = run(MISPLACED, cuts=[cut])
    assert (now, subject.trace) == (given, before.trace)
    assert settled.released == {}


def test_a_cut_later_on_takes_back_what_comes_after_it() -> None:
    _, _, settled = run(MISPLACED, cuts=[9])
    assert pictures(settled) == [6, 7, 8]
    assert [ms // STEP for ms in settled.taken_back] == [9, 10, 11]


def test_a_face_that_stays_the_other_one_is_no_misplaced_nose() -> None:
    """Without a cut that anybody noticed: the double is there and keeps his own face."""
    double = replace(HIM, facing=0.03)
    before, given, _ = run([[HIM]] * 5 + [[double]] * 8, alone=False)
    subject, now, settled = run([[HIM]] * 5 + [[double]] * 8)
    assert (now, subject.trace) == (given, before.trace)
    assert settled.released == {}


def test_the_nose_that_was_let_through_may_have_been_the_misplaced_one() -> None:
    """0.024 off is let through (the limit is 0.0249), and then his true nose is refused for being
    0.026 away from it. What tells is his usual face, not the last one."""
    noses = [0.0] * 5 + [0.024, -0.002] + [0.0] * 6
    before, given, _ = run([[replace(HIM, facing=nose)] for nose in noses], alone=False)
    assert (given, before.trace[7].reason) == ([0, 1, 2, 3, 4, 5], MET)
    _, given, settled = run([[replace(HIM, facing=nose)] for nose in noses])
    assert given == [0, 1, 2, 3, 4, 5]
    assert pictures(settled) == [7, 8, 9, 10, 11, 12]


def test_somebody_who_may_have_changed_places_with_him_before_the_doubt_ends_it() -> None:
    """Half a body length beside him at 0 ms and gone 264 ms later. At 1056 ms he is seen again,
    and the doubt comes at 1089 ms: out of reach at that moment, but in between he was not."""
    near, far = replace(HIM, x=HIM.x + 150), replace(HIM, x=HIM.x + 400)
    frames = [[HIM, near]] + [[HIM]] * 27 + [[HIM, far]] * 5 + [[SHAKEN, far], [AFTER, far]]
    before, _, _ = run([*frames, *[[HIM, far]] * 6], alone=False, model=InFrontOnly())
    subject, _, settled = run([*frames, *[[HIM, far]] * 6], model=InFrontOnly())
    assert settled.released == {}
    assert subject.trace == before.trace


@pytest.mark.parametrize("beside", [0.05, 0.1, 0.2])
def test_a_jump_right_after_the_choice_may_be_somebody_else_so_nothing_is_released(
    beside: float,
) -> None:
    """From the second picture on a double stands where he hides the chosen one. Nobody ever sees
    two people; what shows it is one step of 0.05 body lengths or more by somebody who stands."""
    x = HIM.x + beside * 300
    frames = [[HIM]] + [[replace(who, x=x)] for (who,) in MISPLACED[1:]]
    before, _, _ = run(frames, alone=False)
    subject, _, settled = run(frames)
    assert before.trace[-1].reason == MET
    assert settled.released == {}
    assert subject.trace == before.trace


@pytest.mark.parametrize("first", [0, 1])
def test_somebody_who_starts_to_run_has_not_jumped(first: int) -> None:
    """2 body lengths a second are 0.066 in a picture: every step like the one after it.
    Off only one or two steps before the doubt he may have jumped, and version 3 decides."""
    places = [HIM.x + 0.066 * 300 * max(0, i - first) for i in range(len(MISPLACED))]
    frames = [[replace(who, x=x)] for (who,), x in zip(MISPLACED, places, strict=True)]
    _, _, settled = run(frames)
    assert pictures(settled) == [6, 7, 8, 9, 10, 11]


def test_a_new_choice_settles_what_was_before_it() -> None:
    choices = [touch(HIM, SIZE), touch(HIM, SIZE, time_ms=9 * STEP)]
    subject = SelectedSubject(choices, Model(), torso=Shirts(), alone=Alone(Model(), Cuts()))
    given = [
        index
        for index, people in enumerate(MISPLACED)
        if subject.detect(Picture(tuple(people), SIZE, (0, 0, *SIZE)), index * STEP)
    ]
    assert given == [0, 1, 2, 3, 4, 9, 10, 11]
    assert states(subject)[6:9] == ["following"] * 3
    assert pictures(subject.finish()) == [6, 7, 8]


def test_closing_without_an_end_releases_nothing() -> None:
    subject = SelectedSubject(
        touch(HIM, SIZE), Model(), torso=Shirts(), alone=Alone(Model(), Cuts())
    )
    for index, people in enumerate(MISPLACED):
        subject.detect(Picture(tuple(people), SIZE, (0, 0, *SIZE)), index * STEP)
    subject.close()
    assert subject.finish().released == {}


def test_a_picture_is_cut_when_all_of_it_changes_at_once() -> None:
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(3)
    # Two places with things of 40 pixels in them.
    here, there = (
        np.kron(rng.integers(0, 256, (9, 16, 3)), np.ones((40, 40, 1))).astype("uint8")
        for _ in range(2)
    )
    test = PictureCut()
    assert [test.changed(p) for p in [here, here, here, there, there]] == [0, 0, 0, 1, 0]


def test_a_moving_camera_is_no_cut_and_a_cut_that_keeps_the_place_is_missed() -> None:
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(4)
    wide = np.kron(rng.integers(0, 256, (9, 32, 3)), np.ones((40, 40, 1))).astype("uint8")
    moving = PictureCut()
    assert not any([moving.changed(wide[:, 6 * i : 6 * i + 640]) for i in range(1, 30)][2:])
    place = wide[:, :640]
    person = place.copy()
    person[100:300, 300:340] = 255  # somebody else at once: 3.5 percent of the picture
    still = PictureCut()
    assert not any(still.changed(p) for p in [place, place, person, person])


@pytest.mark.parametrize("alone", [False, True])
def test_no_body_is_kept_for_long_and_none_after_close(alone: bool) -> None:
    def bodies() -> int:
        gc.collect()
        return sum(isinstance(one, Body) for one in gc.get_objects())

    before = bodies()
    subject = SelectedSubject(
        touch(HIM, SIZE),
        Model(),
        torso=Shirts(),
        alone=Alone(Model(), Cuts()) if alone else None,
    )
    seen: list[int] = []
    for index in range(60):
        subject.detect(Picture((HIM,), SIZE, (0, 0, *SIZE)), index * STEP)
        if index in (29, 59):
            seen.append(bodies() - before)
    assert seen[1] <= seen[0] < 10
    subject.close()
    assert bodies() == before
