"""Following the one person that the user chose. The scenes below are arithmetic, not pictures: a
person is a list of points in pixels, and the fake model answers for whatever part of the picture it
is given, as MediaPipe does. Nothing here says how well a real model sees anybody."""

import gc
import math
import weakref
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.adapters.fake import FAKE_MODEL, FakeFrameSource
from app.modules.pose.domain import PoseSequence
from app.modules.pose.extract import extract_pose
from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import AnalysisCancelled, DecodedFrame, RawLandmark
from app.tools import subject_select
from app.tools.subject_check import Readable, check_clip
from app.tools.subject_select import Region, SelectedSubject, Selection

PORTRAIT, LANDSCAPE = (720, 1280), (1280, 720)


@dataclass(frozen=True)
class Person:
    """``x`` and ``y`` are the middle of the torso, ``height`` the standing height, all in pixels.
    The left shank is held level behind the body, so the left knee is bent to 90 degrees."""

    x: float
    y: float
    height: float
    shirt: str = "red"

    def points(self) -> dict[int, tuple[float, float]]:
        h, near = self.height, 0.05 * self.height
        shoulder, hip = self.y - 0.144 * h, self.y + 0.144 * h
        knee, ankle = hip + 0.245 * h, hip + 0.491 * h
        found = {index: (self.x, self.y - 0.3 * h) for index in range(33)}  # the head
        for side, x in (("left", self.x - near), ("right", self.x + near)):
            found[INDEX[f"{side}_shoulder"]] = (x, shoulder)
            found[INDEX[f"{side}_hip"]] = (x, hip)
            found[INDEX[f"{side}_knee"]] = (x, knee)
            found[INDEX[f"{side}_ankle"]] = (x, ankle)
        found[INDEX["left_ankle"]] = (self.x - near - 0.246 * h, knee)
        return found


@dataclass(frozen=True)
class Picture:
    """What the wrapper may do with a picture: ask its size, cut a part out, copy it."""

    people: tuple[Person, ...]
    size: tuple[int, int]
    region: tuple[int, int, int, int]

    @property
    def shape(self) -> tuple[int, int, int]:
        return self.region[3], self.region[2], 3

    def __getitem__(self, cut: tuple[slice, slice]) -> Picture:
        rows, columns = cut
        assert 0 <= rows.start < rows.stop <= self.region[3]
        assert 0 <= columns.start < columns.stop <= self.region[2]
        x, y = self.region[:2]
        width, height = columns.stop - columns.start, rows.stop - rows.start
        return replace(self, region=(x + columns.start, y + rows.start, width, height))

    def copy(self) -> Picture:
        return self


class Model:
    """Finds everybody whose torso is in the picture it is given; guesses what is cut off."""

    model, num_poses = FAKE_MODEL, 2

    def __init__(self) -> None:
        self.seen: list[tuple[int, int, int, int]] = []
        self.closed = 0

    def detect(self, image: Picture, timestamp_ms: int) -> list[list[RawLandmark]]:
        x, y, width, height = image.region
        self.seen.append(image.region)
        return [
            [
                RawLandmark((px - x) / width, (py - y) / height, 0.1, 0.9, 0.9)
                for _, (px, py) in sorted(who.points().items())
            ]
            for who in image.people
            if x <= who.x < x + width and y <= who.y < y + height
        ][: self.num_poses]

    def close(self) -> None:
        self.closed += 1


class Film(FakeFrameSource):
    def __init__(
        self, frames: Sequence[Sequence[Person]], size: tuple[int, int], pts: Sequence[int]
    ) -> None:
        super().__init__(pts, width=size[0], height=size[1])
        self._pictures = [Picture(tuple(people), size, (0, 0, *size)) for people in frames]

    def frames(self) -> Any:
        for frame, picture in zip(super().frames(), self._pictures, strict=True):
            yield DecodedFrame(frame.source_pts_ms, picture)


class Shirts:
    """The pixel test of a world without pixels: whose shirt is where the torso is?"""

    def __init__(self) -> None:
        self.worn: str | None = None

    def _at(self, image: Picture, body: Any) -> str | None:
        x, y = body.position
        near = [p.shirt for p in image.people if math.dist((p.x, p.y), (x, y)) < 1]
        return near[0] if near else None

    def remember(self, image: Picture, body: Any) -> None:
        self.worn = self._at(image, body)

    def same(self, image: Picture, body: Any) -> bool:
        return self._at(image, body) == self.worn


def touch(person: Person, size: tuple[int, int] = PORTRAIT, time_ms: int = 0) -> Selection:
    x, y = person.x / size[0], person.y / size[1]
    return Selection.model_validate({"time_ms": time_ms, "point": {"x": x, "y": y}})


def follow(
    frames: Sequence[Sequence[Person]],
    selection: Selection,
    *,
    size: tuple[int, int] = PORTRAIT,
    step_ms: int = 33,
    pts: Sequence[int] | None = None,
    fixed: bool = False,
    torso: Shirts | None = None,
) -> tuple[PoseSequence, SelectedSubject]:
    subject = SelectedSubject(selection, Model(), fixed=Model() if fixed else None, torso=torso)
    times = pts if pts is not None else [i * step_ms for i in range(len(frames))]
    pose, _ = extract_pose(
        clip_id="single",
        role="single",
        source_kind="python_reference",
        source=Film(frames, size, times),
        estimator=subject,
    )
    return pose, subject


def pixels(pose: PoseSequence, frame: int, name: str) -> tuple[float, float]:
    x, y = (pose.frames[frame].landmarks or [])[INDEX[name]][:2]
    assert x is not None and y is not None
    return x * pose.display_width, y * pose.display_height


def reasons(subject: SelectedSubject) -> list[str | None]:
    return [step.reason for step in subject.trace]


ME = Person(360, 640, 300)


# ---- from the region back to the picture ---------------------------------------------------------


@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize(
    ("size", "x", "y"),
    [
        *(
            (PORTRAIT, x, y)
            for x, y in ((360, 640), (60, 640), (660, 640), (360, 125), (360, 1080))
        ),
        *(
            (LANDSCAPE, x, y)
            for x, y in ((640, 360), (60, 360), (1220, 360), (640, 125), (640, 520))
        ),
    ],
)
def test_points_come_back_to_where_they_are_in_the_picture(
    size: tuple[int, int], x: int, y: int, fixed: bool
) -> None:
    who = Person(x, y, 300)
    pose, subject = follow([[who]] * 3, touch(who, size), size=size, fixed=fixed)
    assert [f.status for f in pose.frames] == ["pose"] * 3
    region = subject.trace[1].region
    assert region is not None and region.width * region.height < size[0] * size[1]
    for frame in (0, 1, 2):
        for name in ("left_shoulder", "right_hip", "left_knee", "right_ankle"):
            true = who.points()[INDEX[name]]
            assert pixels(pose, frame, name) == pytest.approx(true, abs=0.02)  # 5 decimals
        hip, knee, ankle = (pixels(pose, frame, f"left_{j}") for j in ("hip", "knee", "ankle"))
        angle = math.degrees(
            math.atan2(hip[1] - knee[1], hip[0] - knee[0])
            - math.atan2(ankle[1] - knee[1], ankle[0] - knee[0])
        )
        assert min(abs(angle), 360 - abs(angle)) == pytest.approx(90, abs=0.05)


def test_a_point_guessed_beyond_the_region_is_missing_and_one_beyond_the_picture_is_not() -> None:
    region = Region(100, 200, 200, 400)  # of 1000 x 1000: x 0.1 to 0.3, y 0.2 to 0.6
    inside = RawLandmark(0.5, 0.5, 0.4, 0.9, 0.8)
    assert region.to_picture(inside, (1000, 1000)) == RawLandmark(0.2, 0.4, 0.08, 0.9, 0.8)
    for x, y in ((-0.01, 0.5), (1.01, 0.5), (0.5, -0.01), (0.5, 1.01)):
        unseen = region.to_picture(RawLandmark(x, y, 0.4, 0.9, 0.8), (1000, 1000))
        assert all(math.isnan(v) for v in (unseen.x, unseen.y, unseen.z, unseen.visibility))
    # Far outside the picture: the engine's own rule, out_of_frame, says why.
    far = region.to_picture(RawLandmark(-1.0, 0.5, 0.4, 0.9, 0.8), (1000, 1000))
    assert far.x == pytest.approx(-0.1)
    # At an edge that the region shares with the picture nothing was cut away.
    corner = Region(0, 0, 200, 400)
    assert corner.to_picture(RawLandmark(-0.05, 0.5, 0, 0.9, 0.8), (1000, 1000)).x == -0.01
    # Beyond the region in one direction, on the margin of the picture in the other: not seen.
    assert math.isnan(corner.to_picture(RawLandmark(-0.05, 1.5, 0, 0.9, 0.8), (1000, 1000)).x)


def test_a_foot_that_the_region_cuts_off_has_no_number() -> None:
    tall = Person(360, 640, 300)
    # He runs on in the fixed region of the first frame until his ankles are below it.
    pose, _ = follow([[tall], [replace(tall, y=960)]], touch(tall), fixed=True)
    row = (pose.frames[1].landmarks or [])[INDEX["right_ankle"]]
    assert row == [None] * 5
    assert INDEX["right_ankle"] in (pose.frames[1].unusable or {})["non_finite"]


# ---- how it starts -------------------------------------------------------------------------------


def box(left: float, top: float, right: float, bottom: float) -> Selection:
    edges = {"left": left, "top": top, "right": right, "bottom": bottom}
    return Selection.model_validate({"time_ms": 0, "box": edges})


def test_a_selection_is_one_time_and_either_a_point_or_a_box() -> None:
    point, edges = {"x": 0.5, "y": 0.5}, {"left": 0.1, "top": 0.1, "right": 0.2, "bottom": 0.3}
    for wrong in (
        {"time_ms": 0},
        {"time_ms": 0, "point": point, "box": edges},
        {"time_ms": -1, "point": point},
        {"point": point},
        {"time_ms": 0, "point": {"x": 1.5, "y": 0.5}},
        {"time_ms": 0, "box": {**edges, "right": 0.1}},
        {"time_ms": 0, "point": point, "label": "the performer"},
        {"time_ms": 0, "point": point, "version": 2},
    ):
        with pytest.raises(ValueError, match="Selection"):
            Selection.model_validate(wrong)
    said = Selection.model_validate({"time_ms": 0, "point": point}).model_dump(by_alias=True)
    assert (said["schema"], said["version"]) == ("arty.subject_selection", 1)


SMALL = Person(200, 640, 200)
BEHIND = Person(230, 600, 420, "blue")


@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize(
    ("people", "selection", "reason"),
    [
        ([ME], touch(ME), None),
        ([], touch(ME), "nobody_there"),
        ([ME], touch(Person(120, 200, 300)), "nobody_there"),
        ([SMALL, BEHIND], touch(SMALL), "more_than_one_there"),
        ([SMALL], box(0.2, 0.42, 0.36, 0.62), None),
        ([], box(0.2, 0.42, 0.36, 0.62), "nobody_there"),
        # The box tells the small one from the large one who stands behind and around him.
        ([SMALL, BEHIND], box(0.18, 0.43, 0.36, 0.59), None),
        ([SMALL, replace(SMALL, x=215)], box(0.18, 0.43, 0.36, 0.59), "more_than_one_there"),
    ],
)
def test_it_starts_with_exactly_one_person_or_not_at_all(
    people: list[Person], selection: Selection, reason: str | None, fixed: bool
) -> None:
    pose, subject = follow([people, people], selection, fixed=fixed)
    if reason:
        assert [f.status for f in pose.frames] == ["no_pose"] * 2
        assert reasons(subject) == [reason] * 2
        assert {step.state for step in subject.trace} == {"not_started"}
    else:
        assert pose.frames[0].status == "pose"
        assert subject.trace[0].state == "following"
        assert pixels(pose, 0, "left_hip") == pytest.approx(
            people[0].points()[INDEX["left_hip"]], abs=0.02
        )


@pytest.mark.parametrize(
    ("short", "starts"), [(-0.1, True), (0.0, True), (0.1, True), (0.3, False)]
)
def test_a_box_need_not_be_drawn_exactly(short: float, starts: bool) -> None:
    """``short`` of its size is missing on every side: hands and feet then lie outside. Version 1
    refused such a box, and with it most boxes of its benchmark."""
    xs, ys = zip(*ME.points().values(), strict=True)
    dx, dy = short * (max(xs) - min(xs)), short * (max(ys) - min(ys))
    edges = (min(xs) + dx, min(ys) + dy, max(xs) - dx, max(ys) - dy)
    drawn = box(*(v / full for v, full in zip(edges, PORTRAIT * 2, strict=True)))
    _, subject = follow([[ME]] * 2, drawn)
    assert (subject.trace[0].state == "following") is starts


def test_nothing_is_said_about_the_time_before_the_selection() -> None:
    pose, subject = follow([[ME]] * 4, touch(ME, time_ms=66))
    assert [f.status for f in pose.frames] == ["no_pose", "no_pose", "pose", "pose"]
    assert reasons(subject)[:2] == ["before_selection"] * 2


def test_a_time_without_a_frame_starts_nothing() -> None:
    pose, subject = follow([[ME]] * 4, touch(ME, time_ms=40))
    assert pose.coverage.frames_with_one_pose == 0
    assert reasons(subject)[2:] == ["no_frame_at_that_time"] * 2


# ---- how it follows ------------------------------------------------------------------------------


def walk(count: int, speed: float = 8.0) -> list[Person]:
    return [replace(ME, x=ME.x + speed * i) for i in range(count)]


def test_a_bigger_second_person_never_takes_over() -> None:
    mine = walk(20, 0)
    # A larger one walks across him; from frame 8 to 12 the model sees only the larger one.
    other = [Person(60 + 32 * i, 620, 460, "blue") for i in range(20)]
    frames = [
        [b] if 8 <= i <= 12 else [a, b] for i, (a, b) in enumerate(zip(mine, other, strict=True))
    ]
    pose, subject = follow(frames, touch(ME), torso=Shirts())
    for frame in pose.frames:
        if frame.status == "pose":
            assert pixels(pose, frame.index, "left_hip")[0] == pytest.approx(ME.x - 15, abs=0.02)
    assert [f.status for f in pose.frames][8:13] == ["no_pose"] * 5
    assert pose.frames[19].status == "pose"
    assert subject.trace[10].state == "unsure"


def test_a_person_of_the_same_size_in_his_place_is_told_by_the_torso_only() -> None:
    other = replace(ME, x=ME.x + 40, shirt="blue")
    frames = [[ME], [ME], [other], [other], [ME]]
    pose, subject = follow(frames, touch(ME), torso=Shirts())
    assert [f.status for f in pose.frames] == ["pose", "pose", "no_pose", "no_pose", "pose"]
    assert reasons(subject)[2:4] == ["torso_differs"] * 2
    without, _ = follow(frames, touch(ME))
    assert without.coverage.frames_with_one_pose == 5


@pytest.mark.parametrize("torso", [None, Shirts()])
def test_two_bodies_that_both_fit_give_none(torso: Shirts | None) -> None:
    twin = replace(ME, x=ME.x + 60)
    pose, subject = follow([[ME], [ME, twin], [ME]], touch(ME), torso=torso)
    assert [f.status for f in pose.frames] == ["pose", "no_pose", "pose"]
    assert subject.trace[1].reason == "more_than_one_there"


@pytest.mark.parametrize(
    ("then", "accepted"),
    [
        # 33 ms: 0.25 + 7.2 * 0.033 = 0.4876 body lengths, 146 px of 300
        (replace(ME, x=ME.x + 145), True),
        (replace(ME, x=ME.x + 148), False),
        # ln 1.46 = 0.378 of 0.25 + 4 * 0.033 = 0.382
        (replace(ME, height=300 * 1.46), True),
        (replace(ME, height=300 * 1.48), False),
    ],
)
def test_the_limits_are_those_of_subject_check(then: Person, accepted: bool) -> None:
    pose, subject = follow([[ME], [then]], touch(ME))
    assert (pose.frames[1].status == "pose") is accepted
    assert subject.trace[1].reason == (None if accepted else "another_body")
    # subject_check, on the poses of the whole picture, sees the same limit.
    whole, _ = extract_pose(
        clip_id="single",
        role="single",
        source_kind="python_reference",
        source=Film([[ME], [then]], PORTRAIT, [0, 33]),
        estimator=Model(),
    )
    assert (not check_clip(whole)["jumps"]) is accepted


def test_lost_for_longer_than_500_ms_stays_lost() -> None:
    def seen(back_at: int) -> list[str]:
        times = [0, 100, 200, back_at, back_at + 100]
        frames = [[ME], [ME], [], [ME], [ME]]
        pose, subject = follow(frames, touch(ME), pts=times)
        assert [s.pts_ms for s in subject.trace] == [f.pts_ms for f in pose.frames] == times
        return [f.status for f in pose.frames]

    assert seen(600) == ["pose", "pose", "no_pose", "pose", "pose"]  # 500 ms after the last one
    assert seen(601) == ["pose", "pose", "no_pose", "no_pose", "no_pose"]
    _, subject = follow([[ME], [], [ME], [ME]], touch(ME), pts=[0, 400, 501, 600])
    assert [s.state for s in subject.trace] == ["following", "unsure", "lost", "lost"]
    assert reasons(subject)[2:] == ["not_seen_for_500_ms"] * 2


def test_his_shirt_is_forgotten_when_he_is_lost_and_when_the_clip_ends() -> None:
    class Shirt:
        def same(self, image: Any, body: Readable) -> bool:
            return True

        def remember(self, image: Any, body: Readable) -> None:
            pass

    def kept(times: Sequence[int], close: bool) -> bool:
        shirt = Shirt()
        there = weakref.ref(shirt)
        subject = SelectedSubject(touch(ME), Model(), torso=shirt)
        del shirt
        frames = [[ME], *([[]] * (len(times) - 1))]
        extract_pose(
            clip_id="single",
            role="single",
            source_kind="python_reference",
            source=Film(frames, PORTRAIT, times),
            estimator=subject,
        )
        if close:
            subject.close()
        gc.collect()
        return there() is not None

    assert kept([0, 100, 500], close=False)
    assert not kept([0, 100, 501], close=False)
    assert not kept([0, 100, 500], close=True)


def test_somebody_beside_him_does_not_keep_him_out_after_one_missed_frame() -> None:
    """The longer he is unseen, the further he can have got: soon everybody near is in reach."""
    beside = replace(ME, x=ME.x + 200, shirt="blue")
    frames = [[ME, beside], [ME, beside], [beside], *[[ME, beside]] * 20]
    pose, _ = follow(frames, touch(ME), torso=Shirts())
    assert [f.status for f in pose.frames].count("pose") == 22
    without, subject = follow(frames, touch(ME))
    assert without.coverage.frames_with_one_pose == 2
    assert subject.trace[-1].state == "lost"


def test_the_region_grows_with_the_time_unseen_and_not_without_end() -> None:
    who = Person(640, 360, 300)
    times = [0, 33, 66, 300, 480]
    _, subject = follow([[who]] + [[]] * 4, touch(who, LANDSCAPE), size=LANDSCAPE, pts=times)
    widths = [step.region.width for step in subject.trace if step.region]
    assert widths[0] < widths[1] < widths[2] == widths[3]
    # He is 104 px wide with the bent leg; at most one body length, 300 px, on each side.
    assert widths[3] == pytest.approx(103.8 + 600, abs=2)


def test_no_pose_is_ever_repeated() -> None:
    frames = [[ME] if i % 3 == 0 else [] for i in range(12)]
    pose, _ = follow(frames, touch(ME))
    assert [f.status for f in pose.frames] == ["pose", "no_pose", "no_pose"] * 4


def crossing() -> list[list[Person]]:
    other = [Person(700 - 30 * i, 650, 330, "blue") for i in range(24)]
    return [[a, b] for a, b in zip(walk(24, 4), other, strict=True)]


@pytest.mark.parametrize("fixed", [True, False])
@pytest.mark.parametrize("cut", [1, 5, 9, 12, 20])
def test_later_frames_never_change_what_was_said_before(cut: int, fixed: bool) -> None:
    frames = crossing()
    futures: list[Callable[[int], list[Person]]] = [
        lambda i: [],
        lambda i: [Person(100, 300, 500, "green")],
        lambda i: frames[-i],
    ]
    pose, subject = follow(frames, touch(ME), fixed=fixed, torso=Shirts())
    for later in futures:
        changed = [f if i < cut else later(i) for i, f in enumerate(frames)]
        other, told = follow(changed, touch(ME), fixed=fixed, torso=Shirts())
        assert other.frames[:cut] == pose.frames[:cut]
        assert told.trace[:cut] == subject.trace[:cut]


def test_the_same_input_twice_gives_the_same_output() -> None:
    first, second = (follow(crossing(), touch(ME), torso=Shirts()) for _ in range(2))
    assert first[0] == second[0] and first[1].trace == second[1].trace


def test_a_wrong_choice_is_followed_like_a_right_one() -> None:
    """The prototype cannot know it: whoever shows a result has to say so."""
    performer, bystander = ME, Person(120, 640, 300, "blue")
    pose, subject = follow([[performer, bystander]] * 5, touch(bystander), torso=Shirts())
    assert pose.coverage.frames_with_one_pose == 5
    assert pixels(pose, 4, "left_hip")[0] == pytest.approx(105, abs=0.02)
    assert {step.state for step in subject.trace} == {"following"}


# ---- the torso of real pixels --------------------------------------------------------------------


def test_the_torso_patch_knows_a_shirt_again_and_not_another_one() -> None:
    np = pytest.importorskip("numpy")

    def scene(x: int, front: tuple[int, int, int], stripe: tuple[int, int, int]) -> Any:
        image = np.full((600, 600, 3), 90, dtype=np.uint8)
        image[250:340, x - 20 : x + 20] = front
        image[285:300, x - 20 : x + 20] = stripe
        return image

    def body(x: float) -> Readable:
        return Readable(0, (x, 295.0), {"hip": 86.4}, 300.0)

    red, white, blue = (200, 30, 30), (240, 240, 240), (30, 30, 200)
    worn = subject_select.TorsoPatch()
    worn.remember(scene(300, red, white), body(300))
    assert worn.same(scene(300, red, white), body(300))
    assert worn.same(scene(360, red, white), body(360))
    assert worn.same(scene(360, red, white), body(366))  # the model is 0.02 body lengths off
    assert worn.same(scene(300, red, white) // 2, body(300))  # a shadow over the whole picture
    assert not worn.same(scene(300, blue, white), body(300))
    assert not worn.same(scene(300, white, red), body(300))
    # Nothing to compare is not a match.
    assert not worn.same(np.zeros((600, 600, 3), dtype=np.uint8), body(300))


# ---- what surrounds it ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixed", [True, False])
def test_a_cancelled_run_stops_and_close_releases_every_model(fixed: bool) -> None:
    start, more = Model(), Model()
    subject = SelectedSubject(touch(ME), start, fixed=more if fixed else None)
    asked = iter([False] * 6 + [True] * 9)
    with pytest.raises(AnalysisCancelled):
        extract_pose(
            clip_id="single",
            role="single",
            source_kind="python_reference",
            source=Film([[ME]] * 30, PORTRAIT, range(0, 990, 33)),
            estimator=subject,
            should_cancel=lambda: next(asked),
        )
    assert len(subject.trace) == 2
    subject.close()
    assert (start.closed, more.closed) == (1, 1 if fixed else 0)


def test_the_timestamps_of_the_file_are_untouched() -> None:
    times = [0, 17, 50, 51, 300]
    pose, subject = follow([[ME]] * 5, touch(ME), pts=times)
    assert [f.pts_ms for f in pose.frames] == [s.pts_ms for s in subject.trace] == times


def test_nothing_in_the_app_uses_it() -> None:
    own = Path(subject_select.__file__)
    app = own.parents[1]
    users = [
        path.relative_to(app).as_posix()
        for path in app.rglob("*.py")
        if path != own and "subject_select" in path.read_text(encoding="utf-8")
    ]
    assert users == []


def test_it_cannot_be_started_from_the_command_line() -> None:
    """In a container it cannot tell whose clip it has (security review of Prompt 16C)."""
    source = Path(subject_select.__file__).read_text(encoding="utf-8")
    assert not [word for word in ("argparse", "__main__", "open(") if word in source]
