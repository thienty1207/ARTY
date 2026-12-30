"""The clips of the subject selection experiment: is everybody where the truth says, does the user
point where the criteria say, and does the folder the tracker sees say nothing more?

Every expected number is worked out by hand from prompt16c-criteria.json. Two made-up source clips
stand in for the licensed ones. Only what writes or reads a video needs PyAV and NumPy.
"""

import json
import random
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from tests.support import select_clips, select_work
from tests.support.select_clips import (
    CRITERIA,
    PREFIX,
    Frame,
    Job,
    Scene,
    container_command,
    draw_jobs,
    frame_times,
    layout,
    opaque,
    p15_job,
    region,
    render,
    scene_job,
    scenes,
    selection,
    selection_seed,
    truth,
    truth_of,
)
from tests.support.subject_clips import CRITERIA as P15_CRITERIA
from tests.support.subject_clips import Placed, Rect, Reference, plan
from tests.unit.test_select_work import (
    SOURCE_CLIPS,
    Docker,
    clip_name,
    fake_repository,
    files_of,
    link,
    refused,
)
from tests.unit.test_subject_clips import BLUE, RED, near, source_file

RULES: dict[str, Any] = json.loads(CRITERIA.read_text(encoding="utf-8"))
# Version A: the performer has 0.3 x 1280 = 384 px of body and is drawn at half his source,
# 300 x 480 px. The other one's size is relative to the performer's: 384 px of body too, 477 x 443.
KICK = Reference(size=(1080, 1920), height_px=768.0, box=Rect(200, 300, 600, 960))
PUNT = Reference(size=(1280, 720), height_px=563.2, box=Rect(100, 50, 700, 650))
REFERENCES = {"real_single_kick": KICK, "real_punt": PUNT}
COUNTS = {"real_single_kick": 18, "real_punt": 97}
GREY = (118, 118, 118)


def scene(name: str) -> Scene:
    which = "development" if name.startswith("dev-") else "new"
    [found] = [one for one in scenes(RULES, which) if one.name == name]
    return found


def laid(name: str) -> list[Frame]:
    return layout(scene(name), REFERENCES, COUNTS)


def rows(name: str) -> list[dict[str, Any]]:
    return truth_of(laid(name), scene(name).canvas)


def at(name: str, ms: int) -> dict[str, Any]:
    [found] = [row for row in rows(name) if row["time_ms"] == ms]
    return found


def rects(frame: Frame) -> dict[str, Rect]:
    return {p.who: p.rect for p in frame.shown.placed}


def box(left: int, top: int, right: int, bottom: int, size: tuple[int, int] = (1280, 720)) -> Any:
    return {
        "left": left / size[0],
        "top": top / size[1],
        "right": right / size[0],
        "bottom": bottom / size[1],
    }


# ---- the sets ------------------------------------------------------------------------------------


def test_the_two_later_sets_are_the_same_scenes_with_point_and_box_exchanged() -> None:
    def kind(which: str) -> dict[str, tuple[str, bool]]:
        return {
            f"{s.scenario}-{s.version}": (s.select["kind"], "at" in s.select)
            for s in scenes(RULES, which)
        }

    for first, second in (("new", "confirm"), ("development", "development_box")):
        before, after = kind(first), kind(second)
        assert before.keys() == after.keys()
        for name, (was, fixed) in before.items():
            assert (after[name][0] == was) is fixed
    names = [s.name for which in PREFIX for s in scenes(RULES, which)]
    assert len(names) == len(set(names)) == 2 * 148 + 2 * 16
    confirm, new = scenes(RULES, "confirm"), scenes(RULES, "new")
    assert all(a.share != b.share and a.stretch == 1.1 for a, b in zip(confirm, new, strict=True))


def test_the_sets_are_every_scenario_in_every_version_once() -> None:
    new, development = scenes(RULES, "new"), scenes(RULES, "development")
    assert len(new) == len({s.name for s in new}) == 37 * 4
    assert len(development) == 8 * 2
    assert {s.version for s in development} == {"A1", "B1"}
    named = re.findall(r"\b[sp]\d\d\b", RULES["sets"]["development"]["what"])
    assert sorted({s.scenario for s in development}) == sorted(named)
    assert not {s.name for s in new} & {s.name for s in development}


def test_like_copies_the_scenario_and_keeps_its_own_group_and_choice() -> None:
    copy, original = scene("q01-A1"), scene("p02-A1")
    assert (copy.group, original.group) == ("selection", "two_people")
    assert (copy.spec["performer"], copy.spec["other"]) == (
        original.spec["performer"],
        original.spec["other"],
    )
    assert copy.select == {"kind": "box", "shift": [0.35, 0.15]}
    assert scene("q02-A2").select == {"kind": "point", "shift": [0.16, 0]}
    assert scene("q05-A2").select == {"kind": "box", "on": "other"}


def test_cut_legs_leave_three_tenths_of_the_picture_below_the_canvas() -> None:
    # Near kick person: 300 x 480. 0.3 of 480 = 144 below the edge, so the top is 720 - 336 = 384;
    # the centre 0.5 x 1280 keeps x = 490. 336 / 480 = 0.7 is visible; 0.15 x 384 = 57.6 px.
    row = rows("s06-A1")[0]
    assert row["people"][0]["rect"] == {"x": 490, "y": 384, "width": 300, "height": 480}
    assert (row["state"], row["visible_share"], row["truncated"]) == ("visible", 0.7, True)
    assert row["uncertainty_px"] == 57.6
    assert row["box"] == {
        "left": pytest.approx(490 / 1280),
        "top": pytest.approx(384 / 720),
        "right": pytest.approx(790 / 1280),
        "bottom": 1.0,
    }
    # Portrait and mirrored: 720 x 1280, x = 360 - 150, top = 1280 - 336.
    portrait = rows("s06-A2")[0]["people"][0]["rect"]
    assert portrait == {"x": 210, "y": 944, "width": 300, "height": 480}


# ---- time ----------------------------------------------------------------------------------------


def test_the_times_are_even_variable_or_have_a_gap() -> None:
    even = frame_times(scene("s01-A1"))
    assert (len(even), even[:4], even[-1]) == (90, [0, 33, 67, 100], 2967)
    uneven = frame_times(scene("s13-A1"))
    assert (len(uneven), uneven[:7], uneven[-1]) == (90, [0, 17, 50, 100, 133, 200, 217], 3533)
    short, long = frame_times(scene("s14-A1")), frame_times(scene("s15-A1"))
    assert (len(short), short[44:46]) == (78, [1467, 1900])
    assert (len(long), long[44:46]) == (63, [1467, 2400])


def test_a_source_frame_belongs_to_the_instant_and_not_to_its_place_in_the_list() -> None:
    # 2067 ms is the 63rd frame of an even clip: 62 of 18 frames forwards and backwards is frame 6.
    # By its place in the list, the 51st, it would be frame 16.
    after_the_gap = laid("s14-A1")[50]
    assert (after_the_gap.ms, after_the_gap.shown.placed[0].frame) == (2067, 6)
    playing, still = laid("p02-A1")[20], laid("p01-A1")[20]
    assert {p.who: p.frame for p in playing.shown.placed} == {"performer": 14, "other": 20}
    assert {p.who: p.frame for p in still.shown.placed} == {"performer": 14, "other": 48}


# ---- places --------------------------------------------------------------------------------------


def test_two_still_people_stand_where_the_criteria_say_and_mirrored_is_a_place() -> None:
    plain = laid("p01-A1")[0]
    assert rects(plain) == {
        "performer": Rect(196, 204, 300, 480),
        "other": Rect(709, 241, 477, 443),
    }
    assert [p.who for p in plain.shown.placed] == ["other", "performer"]  # the lowest first
    mirrored = laid("p01-A2")[0]  # 720 x 1280: x 0.73 and 0.26, lower edge 1216
    assert rects(mirrored) == {
        "performer": Rect(376, 736, 300, 480),
        "other": Rect(-51, 773, 477, 443),
    }
    assert [p.crop for p in mirrored.shown.placed] == [PUNT.box, KICK.box]
    assert [p.who for p in laid("p07-A1")[0].shown.placed] == ["performer", "other"]


def test_the_development_clips_are_smaller_and_moved_to_the_side() -> None:
    # 0.26 x 1280 = 332.8 px of body, 260 x 416 px, middle at (0.5 + 0.04) x 1280.
    assert rects(laid("dev-s01-A1")[0]) == {"performer": Rect(561, 268, 260, 416)}


def test_the_development_clips_are_a_fifth_slower() -> None:
    covered = [f.ms for f in laid("dev-s08-A1") if f.shown.object]
    assert (covered[0], covered[-1], len(covered)) == (1700, 1900, 7)  # 1.68 to 1.92 s
    who = {f.ms: [p.who for p in f.shown.placed] for f in laid("dev-p13-A1")}
    assert (who[1767], who[1800]) == (["performer"], ["other"])


def test_the_camera_shakes_the_whole_scene_by_the_formula() -> None:
    # t = 0: 0.03 x 720 x 0.5 sin(1) / 1.5 = 6.06 and 0.03 x 720 x (1 + 0.5 cos(1)) / 1.5 = 18.29.
    first = laid("s05-A1")[0]
    assert first.shown.offset == (6, 18)
    # His lower edge is at 0.93 x 720: 190 px from the top before the camera moves.
    assert rects(first) == {"performer": Rect(496, 208, 300, 480)}


def test_blur_is_five_places_over_half_a_frame_around_the_time_of_the_truth() -> None:
    # 0.75 of 1280 px in a second: 8 px in a quarter of a frame.
    frame = laid("s04-A1")[12]
    assert frame.ms == 400
    assert rects(frame)["performer"].x == 490
    assert [p.placed[0].rect.x for p in frame.exposed] == [482, 486, 490, 494, 498]
    assert len(laid("s03-A1")[12].exposed) == 1


# ---- truth ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("free", "state"),
    [(100, "visible"), (35, "visible"), (34, "unknown"), (10, "unknown"), (9, "hidden")],
)
def test_the_share_in_sight_decides_the_state(free: int, state: str) -> None:
    body = Placed("performer", "real_punt", 0, PUNT.box, Rect(10, 10, 100, 100))
    bar = Rect(10, 10 + free, 100, 100 - free)
    found = truth([body], bar, (200, 200), 50.0)
    assert (found["state"], found["visible_share"]) == (state, free / 100)
    assert (found["box"] is None) == (state != "visible")
    assert (found["uncertainty_px"] is None) == (state != "visible")


@pytest.mark.parametrize(
    ("inside", "state"),
    [(35, "visible"), (34, "unknown"), (10, "unknown"), (9, "outside"), (0, "outside")],
)
def test_what_the_picture_cuts_off_is_outside(inside: int, state: str) -> None:
    body = Placed("performer", "real_punt", 0, PUNT.box, Rect(inside - 100, 10, 100, 100))
    found = truth([body], None, (200, 200), 50.0)
    assert (found["state"], found["truncated"], found["occluded"]) == (state, True, False)


def test_people_apart_hide_nothing_of_each_other() -> None:
    found = at("p01-A1", 0)
    assert found["state"] == "visible"
    assert found["visible_share"] == 1.0
    assert found["box"] == box(196, 204, 496, 684)
    assert found["uncertainty_px"] == 57.6  # 0.15 x 384
    assert (found["occluded"], found["truncated"], found["overlapped"]) == (False, False, False)


def test_somebody_walking_by_in_front_covers_and_reaches_into_the_box() -> None:
    before, beside = at("p07-A1", 0), at("p07-A1", 800)
    assert (before["occluded"], before["overlapped"]) == (False, False)
    # The other is at x 632..1109, 241..684: 30 x 443 px of the 144000 are under him. The head stays
    # free over the whole width, so the box is as before and he is inside it.
    assert beside["visible_share"] == round((144000 - 30 * 443) / 144000, 6)
    assert beside["box"] == box(362, 204, 662, 684)
    assert (beside["state"], beside["occluded"], beside["overlapped"]) == ("visible", True, True)
    over, gone = at("p07-A1", 1167), at("p07-A1", 1500)
    # 218 columns under him: 0.33 of the box. Then all but the 37 rows above him.
    assert (over["state"], over["visible_share"]) == ("unknown", round(47426 / 144000, 6))
    assert (over["box"], over["overlapped"], over["occluded"]) == (None, None, True)
    assert (gone["state"], gone["visible_share"]) == ("hidden", round(37 / 480, 6))


def test_a_picture_under_the_performer_does_not_reach_into_his_box() -> None:
    """p11: the two rectangles share 107 columns, and the performer's is the upper one, so nothing
    of the other is visible inside his box."""
    frame = laid("p11-A1")[0]
    assert rects(frame)["performer"].common(rects(frame)["other"]).width == 107
    found = at("p11-A1", 0)
    assert (found["visible_share"], found["occluded"], found["overlapped"]) == (1.0, False, False)


def test_somebody_larger_in_front_cuts_the_box_at_his_edge_and_then_hides_him() -> None:
    coming, there = at("p12-A1", 600), at("p12-A1", 1500)
    # His picture, 549 x 510 px from 536 on, is higher than the performer's: what is left of the
    # performer ends where it begins, and nothing of him is inside that box.
    assert (coming["state"], coming["visible_share"]) == ("visible", round(174 / 300, 6))
    assert coming["box"] == box(362, 204, 536, 684)
    assert (coming["occluded"], coming["overlapped"]) == (True, False)
    assert (there["state"], there["visible_share"]) == ("hidden", 0.0)


def test_who_takes_the_place_of_the_performer_is_not_the_performer() -> None:
    last, first = at("p13-A1", 1467), at("p13-A1", 1500)
    assert (last["state"], [p["who"] for p in last["people"]]) == ("visible", ["performer"])
    assert [p["who"] for p in first["people"]] == ["other"]
    assert (first["state"], first["visible_share"], first["box"]) == ("outside", 0.0, None)
    assert (first["occluded"], first["overlapped"]) == (False, None)


def test_the_object_covers_the_legs_from_its_first_to_its_last_frame() -> None:
    every = rows("s07-A1")
    covered = [i for i, row in enumerate(every) if row["object"]]
    assert covered == list(range(30, 60))  # 1000 to 1967 ms
    for i in (30, 59):
        assert every[i]["object"] == {"x": 490, "y": 468, "width": 300, "height": 216}
        assert (every[i]["state"], every[i]["visible_share"]) == ("visible", 0.55)
        assert every[i]["box"] == box(490, 204, 790, 468)
        assert (every[i]["occluded"], every[i]["overlapped"]) == (True, False)
    for i in (29, 60):
        assert (every[i]["visible_share"], every[i]["occluded"]) == (1.0, False)


def test_an_object_over_all_of_him_hides_him_for_the_time_it_says() -> None:
    every = rows("s08-A1")
    hidden = [i for i, row in enumerate(every) if row["state"] == "hidden"]
    assert hidden == list(range(42, 48))  # 1400 to 1567 ms
    assert every[42]["object"] == {"x": 490, "y": 204, "width": 300, "height": 480}
    assert all(row["state"] == "visible" for i, row in enumerate(every) if i not in hidden)


def test_leaving_goes_from_cut_off_to_not_judged_to_outside() -> None:
    every = rows("s10-A1")
    # 1333 ms: left edge at -95. 1433 ms: at -232. 1467 ms: at -278.
    found = [(every[i]["state"], every[i]["visible_share"]) for i in (40, 43, 44, 89)]
    assert found == [
        ("visible", round(205 / 300, 6)),
        ("unknown", round(68 / 300, 6)),
        ("outside", round(22 / 300, 6)),
        ("outside", 0.0),
    ]
    assert every[40]["box"] == box(0, 204, 205, 684)
    assert (every[40]["truncated"], every[40]["occluded"]) == (True, False)
    mirrored = at("s10-A2", 1333)  # leaves to the right: left edge at 539 of 720
    assert mirrored["visible_share"] == round(181 / 300, 6)
    assert mirrored["box"] == box(539, 736, 720, 1216, (720, 1280))


def test_somebody_who_comes_back_is_visible_again() -> None:
    states = [row["state"] for row in rows("s11-A1")]
    assert states[0] == states[-1] == "visible"
    assert states[47] == "outside"  # 1567 ms, at x = -0.3


def test_the_free_area_is_the_count_of_the_free_pixels() -> None:
    """An oracle: two thousand random covers on a small grid against counting every pixel."""
    dice = random.Random(3)  # noqa: S311 - seeded test cases

    def some() -> Rect:
        return Rect(
            dice.randrange(-3, 9), dice.randrange(-3, 9), dice.randrange(0, 9), dice.randrange(0, 9)
        )

    for _ in range(2000):
        base, covers = some(), [some() for _ in range(dice.randrange(0, 4))]
        free = [
            (x, y)
            for x in range(base.x, base.x + base.width)
            for y in range(base.y, base.y + base.height)
            if not any(c.holds(x, y) for c in covers)
        ]
        area, around = region(base, covers)
        assert area == len(free)
        if not free:
            assert around is None
            continue
        xs, ys = [x for x, _ in free], [y for _, y in free]
        assert around == Rect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)


# ---- the simulated user --------------------------------------------------------------------------


def seen(source: str, _index: int) -> list[tuple[float, float]]:
    """A body in the reference box: around it 0.2..0.8 by 0.1..0.9 of the box, trunk at 0.5, 0.4."""
    crop = REFERENCES[source].box

    def point(x: float, y: float) -> tuple[float, float]:
        return crop.x + x * crop.width, crop.y + y * crop.height

    points = [point(0.5, 0.5)] * 33
    points[0], points[32] = point(0.2, 0.1), point(0.8, 0.9)
    for index, x, y in ((11, 0.4, 0.3), (12, 0.6, 0.3), (23, 0.4, 0.5), (24, 0.6, 0.5)):
        points[index] = point(x, y)
    return points


def chosen(name: str, seed: str | None = None) -> dict[str, Any]:
    one = scene(name)
    first = laid(name)[0]
    return selection(
        seed or selection_seed(one), one.select, first.ms, first.shown.placed, one.canvas,
        REFERENCES, seen,
    )  # fmt: skip


def pixels(found: dict[str, Any], canvas: tuple[int, int] = (1280, 720)) -> list[float]:
    values = found.get("point") or found["box"]
    return [v * canvas[i % 2] for i, v in enumerate(values)]


def within(values: list[float], middle: list[float], by: list[float]) -> bool:
    return all(abs(v - m) <= b + 0.01 for v, m, b in zip(values, middle, by, strict=True))


def test_the_choice_is_reproducible_and_decided_by_the_name() -> None:
    assert selection_seed(scene("s01-A1")) == "s01-A1"
    assert selection_seed(scene("dev-s01-A1")) == "7:dev-s01-A1"
    assert chosen("s01-A1") == chosen("s01-A1")
    assert len({json.dumps(chosen("s01-A1", f"seed {i}")) for i in range(20)}) == 20


def test_a_tap_and_a_box_are_as_inexact_as_the_criteria_allow() -> None:
    # Trunk at (640, 396), body 384 px; the 33 points span 550..730 by 252..636.
    for i in range(200):
        tap = chosen("s01-A1", f"{i}")
        assert set(tap) == {"time_ms", "point"} and tap["time_ms"] == 0
        assert within(pixels(tap), [640, 396], [19.2, 19.2])
    one = scene("s01-A1")
    first = laid("s01-A1")[0].shown.placed
    edges = []
    for i in range(200):
        found = selection(f"{i}", {"kind": "box"}, 0, first, one.canvas, REFERENCES, seen)
        edges.append(pixels(found))
    assert all(within(e, [550, 252, 730, 636], [18, 38.4, 18, 38.4]) for e in edges)
    assert max(e[0] for e in edges) - min(e[0] for e in edges) > 30  # both ways, almost 2 x 18


def test_a_box_off_and_a_tap_off_move_towards_the_other_person() -> None:
    # p02 in A1: the performer's points span 256..436 by 252..636, trunk (346, 396); the other
    # stands to the right and his trunk is lower, so the box moves +63 and +57.6.
    assert within(pixels(chosen("q01-A1")), [319, 309.6, 499, 693.6], [18, 38.4, 18, 38.4])
    assert within(pixels(chosen("q02-A1")), [346 + 0.16 * 384, 396], [19.2, 19.2])
    mirrored = pixels(chosen("q02-A2"), (720, 1280))  # the other stands to the left
    assert within(mirrored, [526 - 0.16 * 384, 928], [19.2, 19.2])


@pytest.mark.parametrize("version", ["A1", "A2", "B1", "B2"])
def test_a_choice_on_nobody_is_on_nobody(version: str) -> None:
    for name in (f"q03-{version}", f"q04-{version}"):
        found = chosen(name)
        values = pixels(found, scene(name).canvas)
        kind = "point" if name.startswith("q03") else "box"
        assert found[kind] == scene(name).select["at"]
        for rect in rects(laid(name)[0]).values():
            if kind == "point":
                assert not rect.holds(*values)
            else:
                left, top, right, bottom = (round(v) for v in values)
                assert not rect.common(Rect(left, top, right - left, bottom - top)).area


@pytest.mark.parametrize("version", ["A1", "A2", "B1", "B2"])
def test_every_choice_lies_on_the_person_it_is_meant_for(version: str) -> None:
    for one in scenes(RULES, "new"):
        if one.version != version or one.scenario in ("q01", "q02", "q03", "q04"):
            continue
        people = rects(laid(one.name)[0])
        found = chosen(one.name)
        values = pixels(found, one.canvas)
        middle = values if "point" in found else [sum(values[0::2]) / 2, sum(values[1::2]) / 2]
        wanted = "other" if one.group == "wrong_choice" else "performer"
        assert people[wanted].holds(*middle), one.name
        if wanted == "other":
            assert not people["performer"].holds(*middle), one.name


def test_nobody_there_to_choose_is_an_error_and_not_a_guess() -> None:
    one = scene("s01-A1")
    first = laid("s01-A1")[0].shown.placed
    with pytest.raises(ValueError, match="no other"):
        selection("s", {"kind": "point", "on": "other"}, 0, first, one.canvas, REFERENCES, seen)
    with pytest.raises(ValueError, match="somebody else"):
        selection("s", {"kind": "point", "shift": [0.2, 0]}, 0, first, one.canvas, REFERENCES, seen)
    with pytest.raises(ValueError, match="nobody was seen"):
        selection("s", {"kind": "point"}, 0, first, one.canvas, REFERENCES, lambda *_: None)


# ---- what the tracker may see --------------------------------------------------------------------


def fake(name: str, made: list[str], fails: bool = False) -> Job:
    def make(out: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        made.append(name)
        out.write_bytes(b"video")
        if fails:
            raise ValueError("cannot be drawn")
        return [{"time_ms": 0, "state": "visible"}], {"time_ms": 0, "point": [0.5, 0.5]}

    return Job(name, make)


def test_the_open_folder_holds_videos_and_choices_under_names_that_say_nothing(
    tmp_path: Path,
) -> None:
    names = [one.name for one in scenes(RULES, "new")][:12]
    made: list[str] = []
    jobs = [fake(name, made) for name in names] + [fake("s06-A1x", made, fails=True)]
    failed = draw_jobs(jobs, tmp_path, "salt", None)
    assert failed == {"s06-A1x": "cannot be drawn"}

    opened = sorted(
        p.relative_to(tmp_path / "open").as_posix() for p in (tmp_path / "open").rglob("*")
    )
    assert opened == sorted(
        ["selections.json", "videos", *(f"videos/{opaque('salt', n)}.mp4" for n in names)]
    )
    text = (tmp_path / "open" / "selections.json").read_text(encoding="utf-8")
    selections = json.loads(text)
    assert list(selections) == sorted(opaque("salt", n) for n in names)
    assert all(re.fullmatch("[0-9a-f]{16}", key) for key in selections)
    assert all(set(value) == {"time_ms", "point"} for value in selections.values())
    assert not re.search(r"[spq]\d\d|[AB][12]", json.dumps(list(selections.values())))
    videos = list((tmp_path / "open" / "videos").iterdir())
    assert len({p.stat().st_mtime for p in videos}) == 1
    # Drawn in the order of the opaque names, which is not the order of the plan.
    assert made == sorted([*names, "s06-A1x"], key=lambda n: opaque("salt", n))
    assert made != [*names, "s06-A1x"]
    closed = json.loads((tmp_path / "closed" / "names.json").read_text(encoding="utf-8"))
    assert closed == {n: opaque("salt", n) for n in [*names, "s06-A1x"]}


def test_a_run_goes_on_where_it_stopped_and_draws_nothing_twice(tmp_path: Path) -> None:
    made: list[str] = []
    jobs = [fake(f"clip {i}", made) for i in range(5)]
    draw_jobs(jobs, tmp_path, "salt", 2)
    assert len(made) == 2
    draw_jobs(jobs, tmp_path, "salt", None)
    assert len(made) == len(set(made)) == 5
    draw_jobs(jobs, tmp_path, "salt", None)
    assert len(made) == 5
    selections = json.loads((tmp_path / "open" / "selections.json").read_text(encoding="utf-8"))
    assert len(selections) == 5


def test_the_container_has_no_network_and_both_folders_apart(tmp_path: Path) -> None:
    import argparse

    args = argparse.Namespace(work=tmp_path, set="development", limit=None, memory="1500m")
    command = container_command(args)
    assert command[command.index("--network") + 1] == "none"
    mounts = [command[i + 1] for i, a in enumerate(command) if a == "-v"]
    assert f"{tmp_path / 'open'}:/out/open" in mounts
    assert f"{tmp_path / 'closed'}:/out/closed" in mounts
    assert not any(m.startswith(f"{tmp_path}:") for m in mounts)


# ---- what is copied for the container ------------------------------------------------------------


def draw_into(work: Path) -> int:
    return select_clips.main(["--set", "new", "--work", str(work)])


def test_the_recorded_clips_are_copied_and_drawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_repository(tmp_path, monkeypatch)
    docker = Docker(monkeypatch)
    work = tmp_path / "work"

    assert draw_into(work) == 0
    assert draw_into(work) == 0  # its own copies are there the second time

    assert len(docker.commands) == 2
    assert files_of(work / "clips") == {clip_name(s): s.encode() for s in SOURCE_CLIPS}


def test_a_source_clip_that_is_not_the_recorded_one_is_not_drawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = fake_repository(tmp_path, monkeypatch)
    other = root / "tests/fixtures/pose/generated" / clip_name("punt")
    other.write_bytes(b"somebody filmed this")
    docker = Docker(monkeypatch)
    work = tmp_path / "work"

    refused(lambda: draw_into(work))

    assert docker.commands == []
    assert not (work / "clips" / other.name).exists()


def test_another_file_under_the_name_of_a_clip_in_work_is_not_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_repository(tmp_path, monkeypatch)
    docker = Docker(monkeypatch)
    work = tmp_path / "work"
    draw_into(work)
    (work / "clips" / clip_name("punt")).write_bytes(b"somebody filmed this")

    refused(lambda: draw_into(work))

    assert len(docker.commands) == 1
    assert (work / "clips" / clip_name("punt")).read_bytes() == b"somebody filmed this"


@pytest.mark.parametrize("folder", ["clips", "models", "open", "closed"])
def test_a_folder_of_work_that_is_a_link_gets_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str
) -> None:
    fake_repository(tmp_path, monkeypatch)
    docker = Docker(monkeypatch)
    work, away = tmp_path / "work", tmp_path / "away"
    select_work.start(work)
    away.mkdir()
    link(work / folder, away)

    refused(lambda: draw_into(work))

    assert docker.commands == []
    assert files_of(away) == {}


def test_the_old_clips_get_point_and_box_in_turn_in_the_order_of_the_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`changes.p15_selection` of the criteria."""
    monkeypatch.setattr(select_clips, "p15_job", lambda clip, *given: (clip.name, given[-1]))
    old = json.loads(P15_CRITERIA.read_text(encoding="utf-8"))
    found = select_clips.p15_jobs(old, {}, {}, {}, seen)
    composed = [clip.name for clip in plan(old) if clip.group != "unchanged"]
    assert [name for name, _ in found] == composed
    assert [kind for _, kind in found] == [("point", "box")[at % 2] for at in range(len(composed))]


# ---- pixels --------------------------------------------------------------------------------------


def shown(path: Path) -> tuple[tuple[int, int], list[int], list[Any]]:
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource

    source = PyAVFrameSource(path)
    try:
        frames = list(source.frames())
    finally:
        source.close()
    times = [f.source_pts_ms for f in frames if f.source_pts_ms is not None]
    return source.display_size, times, [f.image for f in frames]


@pytest.fixture
def files(tmp_path: Path) -> dict[str, Path]:
    pytest.importorskip("av")
    pytest.importorskip("numpy")
    times = [0, 33, 67]
    return {
        "real_single_kick": source_file(
            tmp_path / "kick.mp4", KICK.size, KICK.box, lambda _i: RED, times
        ),
        "real_punt": source_file(
            tmp_path / "punt.mp4", PUNT.size, PUNT.box, lambda _i: BLUE, times
        ),
    }


def small(name: str) -> tuple[Scene, list[Frame]]:
    """On a plain background, so that a colour says who is there; sources of three frames."""
    one = replace(scene(name), background="plain")
    return one, layout(one, REFERENCES, {"real_single_kick": 3, "real_punt": 3})


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_stored_turn_leaves_the_shown_picture_as_it_was(
    tmp_path: Path, files: dict[str, Path], rotation: int
) -> None:
    import av

    one, frames = small("p16-A1")
    one = replace(one, rotation=rotation)
    out = tmp_path / "out.mp4"
    render(one, frames[:3], files, out)
    with av.open(str(out)) as stored:
        first = next(stored.decode(video=0))
        assert (first.width, first.height) == (
            (720, 1280) if rotation in (90, 270) else (1280, 720)
        )
        assert (-first.rotation) % 360 == (-rotation) % 360
    size, times, images = shown(out)
    assert (size, times) == ((1280, 720), [0, 33, 67])
    image = images[0]  # performer 196..496 x 204..684, other 709..1186 x 241..684
    assert near(image[220, 210], RED) and near(image[670, 480], RED)
    assert near(image[250, 720], BLUE) and near(image[670, 1175], BLUE)
    for y, x in ((190, 210), (220, 510), (230, 720), (710, 640), (20, 20), (20, 1260)):
        assert near(image[y, x], GREY), (y, x)


def test_the_object_is_dark_and_lies_over_the_legs(tmp_path: Path, files: dict[str, Path]) -> None:
    one, frames = small("s07-A1")
    out = tmp_path / "out.mp4"
    render(one, frames[29:31], files, out)
    _, times, images = shown(out)
    assert times == [967, 1000]
    assert near(images[0][600, 640], RED)
    assert near(images[1][600, 640], (40, 40, 40))
    assert near(images[1][455, 640], RED) and near(images[1][482, 495], (40, 40, 40))


def test_blur_is_the_mean_of_the_places(tmp_path: Path, files: dict[str, Path]) -> None:
    one, frames = small("s04-A1")
    out = tmp_path / "out.mp4"
    render(one, frames[12:13], files, out)
    image = shown(out)[2][0]
    # At x 490 three of the five places have him (from 482, 486, 490) and two do not.
    mean = tuple(round(0.6 * a + 0.4 * 118) for a in RED)
    assert near(image[440, 490], (mean[0], mean[1], mean[2]))
    assert near(image[440, 470], GREY) and near(image[440, 640], RED)


def test_a_whole_clip_is_drawn_with_its_truth_and_choice(
    tmp_path: Path, files: dict[str, Path]
) -> None:
    one = scene("s13-A1")
    counts = {"real_single_kick": 3, "real_punt": 3}
    job = scene_job(one, REFERENCES, counts, files, seen)
    out = tmp_path / "out.mp4"
    found, choice = job.make(out)
    times = shown(out)[1]
    assert times == [row["time_ms"] for row in found] == frame_times(one)
    assert set(choice) == {"time_ms", "point"}


def test_a_clip_of_prompt_15_is_drawn_by_its_code_with_its_covered_shares(
    tmp_path: Path, files: dict[str, Path]
) -> None:
    old = json.loads(P15_CRITERIA.read_text(encoding="utf-8"))
    [clip] = [
        c
        for c in plan(old)
        if c.name == "beside-real_single_kick-real_punt-landscape-0.18-x1-takeover-right"
    ]
    times = [0, 33, 67, 100]
    of = {"real_single_kick": times, "real_punt": [0, 33, 67]}
    references = {"real_single_kick": KICK, "real_punt": PUNT}
    found, choice = p15_job(clip, references, of, files, seen, "box").make(tmp_path / "out.mp4")
    assert [row["state"] for row in found] == ["visible", "visible", "outside", "outside"]
    assert [[p["who"] for p in row["people"]] for row in found] == [
        ["performer"], ["performer"], ["other"], ["other"],
    ]  # fmt: skip
    assert found[0]["people"][0]["covered"] == 0.0
    assert found[0]["uncertainty_px"] == pytest.approx(0.15 * 0.18 * 1920, abs=0.2)
    assert set(choice) == {"time_ms", "box"}
