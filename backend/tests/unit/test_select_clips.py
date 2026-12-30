"""The clips of the subject selection experiment: is everybody where the truth says, does the user
point where the criteria say, and does the folder the tracker sees say nothing more?

Every expected number is worked out by hand from prompt16c-criteria.json, and for the sets
``development17`` and ``final17`` from prompt17-criteria.json. Two made-up source clips
stand in for the licensed ones. Only what writes or reads a video needs PyAV and NumPy.
"""

import hashlib
import json
import math
import random
import re
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from tests.support import select_clips, select_work, subject_clips
from tests.support.select_clips import (
    CRITERIA,
    LATER,
    LATER_PREFIX,
    PREFIX,
    Frame,
    Job,
    Scene,
    container_command,
    draw_jobs,
    frame_times,
    later_scenes,
    layout,
    next_choice,
    opaque,
    p15_job,
    paint,
    region,
    render,
    scene_job,
    scenes,
    selection,
    selection_seed,
    shirt,
    truth,
    truth_of,
)
from tests.support.subject_clips import CRITERIA as P15_CRITERIA
from tests.support.subject_clips import Placed, Rect, Reference, ping_pong, plan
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


# ---- the sets of prompt17-criteria.json ----------------------------------------------------------

LATER_RULES: dict[str, Any] = json.loads(LATER.read_text(encoding="utf-8"))
NEW_SETS = ("development17", "final17")


def later(name: str) -> Scene:
    which = "development17" if name.startswith("dev17-") else "final17"
    [found] = [one for one in later_scenes(RULES, LATER_RULES, which) if one.name == name]
    return found


def later_laid(name: str, counts: dict[str, int] = COUNTS) -> list[Frame]:
    return layout(later(name), REFERENCES, counts)


def test_the_new_sets_are_22_and_104_clips_under_these_names() -> None:
    def names(prefix: str, scenarios: str, versions: str) -> set[str]:
        return {f"{prefix}-{s}-{v}" for s in scenarios.split() for v in versions.split()}

    development = later_scenes(RULES, LATER_RULES, "development17")
    assert len(development) == 22
    assert {s.name for s in development} == (
        names("dev17", "t02 t04 t05 t06 t09 t12", "W1 W4")
        | names("dev17", "c01 c04", "white_A grey_B black_A")
        | names("dev17", "u01 u03", "W1 W4")
    )
    final = later_scenes(RULES, LATER_RULES, "final17")
    same = " ".join(f"t{i:02}" for i in range(1, 13))
    assert len(final) == 104
    assert {s.name for s in final} == (
        names("final17", same, "W1 W2 W3 W4")
        | names("final17", "c01 c02 c03 c04 c05",
                "white_A grey_A black_A white_B grey_B black_B own_A own_B")
        | names("final17", "u01 u02 u03 u04", "W1 W2 W3 W4")
    )  # fmt: skip
    groups = [s.group for s in final]
    assert [groups.count(g) for g in ("same_clothes", "plain_clothes", "trunk_only")] == [
        48, 40, 16,
    ]  # fmt: skip
    old = {s.name for which in PREFIX for s in scenes(RULES, which)}
    assert not old & {s.name for s in (*development, *final)}
    assert set(LATER_PREFIX) == set(NEW_SETS)


def test_a_new_clip_takes_its_scenario_version_and_changes_from_the_two_files() -> None:
    one = later("final17-t02-W2")  # p02 at near, the performer is the kick
    assert (one.scenario, one.version, one.group) == ("t02", "W2", "same_clothes")
    assert (one.performer, one.other) == ("real_single_kick", "real_punt")
    assert (one.canvas, one.mirrored, one.background) == ((720, 1280), True, "plain")
    assert (one.share, one.x_shift, one.stretch, one.seed) == (0.29, -0.02, 1.05, 29)
    assert one.select == {"kind": "box"} and one.clothes == (235, 235, 235)
    assert one.spec["performer"] == [[0, 0.27, 0.95, 1]] and one.spec["other_plays"] is True
    assert selection_seed(one) == "29:final17-t02-W2"

    far = later("dev17-u03-W4")  # p07, near, both cut in half, the performer is the punt
    assert (far.share, far.x_shift, far.stretch, far.seed) == (0.19, 0.04, 1.2, 17)
    assert (far.spec["cut_bottom"], far.spec["other_cut_bottom"]) == (0.5, 0.5)
    assert later("final17-t03-W3").share == 0.132  # p05, far

    alone = later("final17-c02-own_B")  # s03
    assert (alone.clothes, "other" in alone.spec, alone.select) == ("own", False, {"kind": "point"})
    assert alone.name == "final17-c02-own_B" and alone.performer == "real_punt"


@pytest.mark.parametrize("key", ["versions", "clothes"])
def test_a_new_clip_that_the_file_does_not_say_how_to_draw_is_an_error(key: str) -> None:
    broken = json.loads(json.dumps(LATER_RULES))
    if key == "versions":
        broken["versions"]["trunk_only"] = "Some others."
    else:  # own clothes are those of the same person of the same shot
        broken["versions"]["same_clothes"]["W1"]["other"] = "real_punt"
    with pytest.raises(select_clips.NotDefined):
        later_scenes(RULES, broken, "final17")


@pytest.mark.parametrize(
    ("name", "half"), [("final17-t02-W1", 9), ("final17-t02-W3", 48), ("dev17-t02-W1", 9)]
)
def test_in_own_clothes_the_other_is_flipped_and_half_the_source_ahead(
    name: str, half: int
) -> None:
    one = later(name)
    frames = later_laid(name)
    count = COUNTS[one.performer]
    assert count // 2 == half
    for frame, row in zip(frames, truth_of(frames, one.canvas), strict=True):
        at = round(frame.ms * 30 / 1000)
        of = {p["who"]: (p["frame"], p["flipped"]) for p in row["people"]}
        assert of == {
            "performer": (ping_pong(at, count), False),
            "other": (ping_pong(at + half, count), True),
        }
        assert all(picture.flipped == {"other"} for picture in (frame.shown, *frame.exposed))


def test_a_still_double_stays_on_one_frame_and_is_flipped_too() -> None:
    frames = later_laid("final17-t01-W1")  # p01: the other does not play
    one = later("final17-t01-W1")
    for row in truth_of(frames, one.canvas):
        [other] = [p for p in row["people"] if p["who"] == "other"]
        assert (other["frame"], other["flipped"]) == (9, True)


@pytest.mark.parametrize("name", ["final17-t02-W2", "final17-t02-W4", "final17-c01-own_A"])
def test_painted_clothes_and_plain_clips_flip_and_delay_nobody(name: str) -> None:
    one = later(name)
    frames = later_laid(name)
    for frame, row in zip(frames, truth_of(frames, one.canvas), strict=True):
        at = round(frame.ms * 30 / 1000)
        for person in row["people"]:
            assert person["flipped"] is False
            assert person["frame"] == ping_pong(at, COUNTS[person["clip"]])


def test_only_the_truth_of_the_new_sets_says_who_is_flipped() -> None:
    assert all("flipped" not in p for row in rows("p02-A1") for p in row["people"])


def test_in_a_trunk_only_clip_half_of_either_picture_is_below_the_canvas() -> None:
    for name in ("final17-u01-W1", "final17-u04-W2"):  # p02 near; p08, the other twice as large
        height = later(name).canvas[1]
        for frame in later_laid(name):
            placed = rects(frame)
            assert set(placed) == {"performer", "other"}
            for who, rect in placed.items():
                assert rect.y + rect.height - height == round(0.5 * rect.height), (name, who)


# ---- painted clothes -----------------------------------------------------------------------------


def body(left: float, right: float, top: float = 100, bottom: float = 200) -> list[Any]:
    """33 points with an upright trunk: shoulders at ``top``, hips at ``bottom``."""
    points = [(0.0, 0.0)] * 33
    points[11], points[12] = (left, top), (right, top)
    points[23], points[24] = (left, bottom), (right, bottom)
    return points


def corners(found: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return sorted((round(x, 6), round(y, 6)) for x, y in found)


def test_the_trunk_is_drawn_a_fifth_larger_around_its_middle() -> None:
    # Middle (150, 150), half sides 40 and 50, times 1.2: 48 and 60.
    assert corners(shirt(body(110, 190), 300)) == [(102, 90), (102, 210), (198, 90), (198, 210)]


@pytest.mark.parametrize("sides", [(149, 151), (151, 149), (150, 150)])
def test_a_trunk_seen_from_the_side_is_still_0_12_body_lengths_wide(
    sides: tuple[float, float],
) -> None:
    # 0.12 x 500 = 60 wide, around the middle 150.
    assert corners(shirt(body(*sides), 500)) == [(120, 90), (120, 210), (180, 90), (180, 210)]


def test_the_width_is_across_the_trunk_and_not_across_the_picture() -> None:
    # The same trunk lying down: it is the height on the canvas that is widened.
    points = [(y, x) for x, y in body(149, 151)]
    assert corners(shirt(points, 500)) == [(90, 120), (90, 180), (210, 120), (210, 180)]


def inside(corner: list[tuple[float, float]], x: float, y: float, slack: float = 1e-6) -> bool:
    crosses = [
        (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        for (ax, ay), (bx, by) in zip(corner, corner[1:] + corner[:1], strict=True)
    ]
    return all(c >= -slack for c in crosses) or all(c <= slack for c in crosses)


def test_every_shirt_is_convex_covers_the_trunk_and_is_wide_enough() -> None:
    dice = random.Random(5)  # noqa: S311 - reproducible bodies
    for _ in range(500):
        points = [(dice.uniform(0, 400), dice.uniform(0, 400)) for _ in range(33)]
        if dice.random() < 0.5:  # side-on: left and right nearly on one place
            points[12] = (points[11][0] + dice.uniform(-2, 2), points[11][1])
            points[24] = (points[23][0] + dice.uniform(-2, 2), points[23][1])
        length = dice.uniform(50, 900)
        found = shirt(points, length)
        turns = {
            math.copysign(1, (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))
            for a, b, c in zip(found, found[1:] + found[:1], found[2:] + found[:2], strict=True)
        }
        assert len(turns) == 1
        assert all(inside(found, *points[i]) for i in (11, 12, 23, 24))
        axis = [(points[11][i] + points[12][i] - points[23][i] - points[24][i]) / 2 for i in (0, 1)]
        high = math.hypot(*axis)
        across = [x * -axis[1] / high + y * axis[0] / high for x, y in found]
        assert max(across) - min(across) >= 0.12 * length - 1e-6


@pytest.mark.parametrize("colour", [(235, 235, 235), (128, 128, 128), (30, 30, 30), (250, 5, 90)])
def test_paint_changes_only_the_inside_and_keeps_three_tenths_of_the_shading(
    colour: tuple[int, int, int],
) -> None:
    np = pytest.importorskip("numpy")
    dice = np.random.default_rng(3)
    image = dice.integers(0, 256, (240, 300, 3), dtype=np.uint8)
    kept = image.copy()
    found = shirt(body(110, 190), 300)  # x 102..198, y 90..210
    painted = paint(image, found, colour)
    assert np.array_equal(image, kept), "the source picture is not written on"
    mask = np.zeros(image.shape[:2], bool)
    mask[90:210, 102:198] = True  # the pixels whose middle lies inside
    assert np.array_equal(painted[~mask], image[~mask])
    grey = image @ np.array([0.299, 0.587, 0.114])
    shade = 0.3 * (grey[mask] - grey[mask].mean())
    wanted = np.clip(np.round(np.array(colour) + shade[:, None]), 0, 255)
    assert np.abs(painted[mask].astype(float) - wanted).max() <= 1
    if colour == (235, 235, 235):
        inner = painted[mask].astype(int)
        assert inner.mean() > 215 and (inner.max(axis=1) - inner.min(axis=1)).max() <= 1


def test_paint_follows_a_slanted_outline_and_not_the_rectangle_around_it() -> None:
    np = pytest.importorskip("numpy")
    image = np.full((100, 100, 3), 77, np.uint8)
    # Wide shoulders, narrow hips: the left side runs from (10, 10) to (40, 90).
    outline = [(10.0, 10.0), (90.0, 10.0), (60.0, 90.0), (40.0, 90.0)]
    painted = paint(image, outline, (200, 100, 50))
    for y, x in ((11, 12), (50, 50), (88, 50), (50, 27), (50, 73)):
        assert painted[y, x].tolist() == [200, 100, 50], (y, x)
    for y, x in ((88, 12), (88, 87), (50, 23), (50, 76), (9, 50), (91, 50)):
        assert painted[y, x].tolist() == [77, 77, 77], (y, x)


def test_a_trunk_outside_the_picture_is_an_error_and_not_an_unpainted_clip() -> None:
    np = pytest.importorskip("numpy")
    image = np.zeros((50, 50, 3), np.uint8)
    with pytest.raises(ValueError, match="paint"):
        paint(image, shirt(body(110, 190), 300), (235, 235, 235))


YELLOW = (220, 220, 40)


def test_the_flipped_double_is_flipped_on_the_canvas(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    pytest.importorskip("av")
    half = np.zeros((KICK.box.height, KICK.box.width, 3), np.uint8)
    half[:, : KICK.box.width // 2], half[:, KICK.box.width // 2 :] = RED, YELLOW
    path = source_file(tmp_path / "k.mp4", KICK.size, KICK.box, lambda _i: half, [0, 33, 67])
    one = replace(later("final17-t02-W1"), background="plain")
    frames = layout(one, REFERENCES, {"real_single_kick": 3})
    render(one, frames[:1], {"real_single_kick": path}, tmp_path / "out.mp4")
    image = shown(tmp_path / "out.mp4")[2][0]
    for who, left, right in (("performer", RED, YELLOW), ("other", YELLOW, RED)):
        rect = rects(frames[0])[who]
        y = rect.y + rect.height // 2
        assert near(image[y, rect.x + rect.width // 4], left), who
        assert near(image[y, rect.x + 3 * rect.width // 4], right), who


def test_the_job_paints_both_people_and_leaves_the_rest_of_them(
    tmp_path: Path, files: dict[str, Path]
) -> None:
    one = replace(later("final17-t02-W2"), background="plain")
    job = scene_job(one, REFERENCES, {"real_single_kick": 3, "real_punt": 3}, files, seen)
    found, _ = job.make(tmp_path / "out.mp4")
    image = shown(tmp_path / "out.mp4")[2][0]
    for person, colour in zip(sorted(found[0]["people"], key=lambda p: p["who"]), (BLUE, RED),
                              strict=True):  # fmt: skip
        assert person["flipped"] is False
        rect = person["rect"]

        def pixel(x: float, y: float, rect: dict[str, int] = rect) -> Any:
            column = rect["x"] + round(x * rect["width"])
            return image[rect["y"] + round(y * rect["height"]), column]

        chest = pixel(0.5, 0.4).astype(int)  # ``seen``: trunk 0.4..0.6 by 0.3..0.5 of the box
        # The shirt has one grey value inside, so there is no shading: 235, and no colour.
        assert near(chest, (235, 235, 235)), person["who"]
        for x, y in ((0.5, 0.15), (0.5, 0.75), (0.25, 0.4), (0.75, 0.4)):  # head, legs, arms
            assert near(pixel(x, y), colour), (person["who"], x, y)


# ---- choosing again ------------------------------------------------------------------------------


def row(ms: int, share: float = 1.0, overlapped: bool | None = False) -> dict[str, Any]:
    rect = Rect(300, 100, 350, 480)
    person = Placed("performer", "real_single_kick", 0, KICK.box, rect)
    return {
        "time_ms": ms,
        "state": "visible" if share >= 0.35 else "hidden",
        "visible_share": share,
        "overlapped": overlapped if share >= 0.35 else None,
        "people": [asdict(person)],
    }


FIRST = {"time_ms": 0, "point": [0.5, 0.5]}


def again(
    found: list[dict[str, Any]],
    stopped: int,
    number: int = 2,
    first: dict[str, Any] = FIRST,
    name: str = "a clip",
) -> dict[str, Any] | None:
    chosen = [{**first, "time_ms": -1}] * (number - 1)
    return next_choice(found, stopped, name, chosen, (1280, 720), REFERENCES, seen)


def test_he_chooses_on_the_first_clear_frame_at_or_after_the_stop() -> None:
    found = [
        row(0), row(33, 0.89), row(67, 1.0, True), row(100, 0.2),
        row(133, 0.9), row(167),
    ]  # fmt: skip
    for stopped, chosen_at in ((0, 0), (1, 133), (33, 133), (133, 133), (134, 167), (167, 167)):
        choice = again(found, stopped)
        assert choice is not None and choice["time_ms"] == chosen_at, stopped


def test_without_a_clear_frame_he_does_not_choose() -> None:
    found = [row(0), row(33, 0.89), row(67, 1.0, True), row(100, 0.2)]
    assert again(found, 1) is None
    assert again(found, 101) is None
    assert again([], 0) is None


def test_clear_is_measured_by_the_most_that_the_clip_shows_of_him() -> None:
    """With the legs cut off no frame shows more than half of him, and he can still choose."""
    found = [row(0, 0.5), row(33, 0.44), row(67, 0.46, True), row(100, 0.46)]
    choice = again(found, 1)
    assert choice is not None and choice["time_ms"] == 100


def test_nobody_chooses_twice_on_one_frame() -> None:
    found = [row(0), row(33), row(67)]
    chosen = [{"time_ms": 0, "point": [0.5, 0.5]}]
    for at in (33, 67):
        choice = next_choice(found, 0, "a clip", chosen, (1280, 720), REFERENCES, seen)
        assert choice is not None and choice["time_ms"] == at
        chosen.append(choice)
    assert next_choice(found, 0, "a clip", chosen[:1] * 2, (1280, 720), REFERENCES, seen)
    assert next_choice(found, 67, "a clip", chosen[-1:], (1280, 720), REFERENCES, seen) is None


def test_there_are_at_most_three_choices() -> None:
    found = [row(0)]
    assert again(found, 0, 2) is not None and again(found, 0, 3) is not None
    assert again(found, 0, 4) is None
    with pytest.raises(ValueError, match="choice"):
        again(found, 0, 1)


def test_the_choice_is_seeded_by_the_name_and_its_number() -> None:
    found = [row(0)]
    assert again(found, 0, 2) == again(found, 0, 2)
    assert again(found, 0, 2) != again(found, 0, 3)
    assert again(found, 0, 2) != again(found, 0, 2, name="another clip")


@pytest.mark.parametrize("name", ["p02-A1", "p02-A2", "final17-t02-W2", "final17-t02-W4"])
def test_the_next_choice_is_of_the_first_kind_and_not_the_first_one_again(name: str) -> None:
    one = later(name) if name.startswith("final17") else scene(name)
    frames = layout(one, REFERENCES, COUNTS)
    found = truth_of(frames, one.canvas)
    first = selection(
        selection_seed(one), one.select, 0, frames[0].shown.placed, one.canvas, REFERENCES, seen
    )
    second = next_choice(found, 0, one.name, [first], one.canvas, REFERENCES, seen)
    assert second is not None and set(second) == set(first)
    assert second["time_ms"] == found[1]["time_ms"]
    # Drawn like the first one: within the same bounds around the same person.
    values, wanted = second.get("point") or second["box"], first.get("point") or first["box"]
    assert within(values, wanted, [0.2] * len(values))


def test_the_next_choice_is_the_one_a_plain_search_finds() -> None:
    dice = random.Random(11)  # noqa: S311 - reproducible cases
    for _ in range(300):
        found = [
            row(ms, dice.choice((1.0, 0.95, 0.9, 0.89, 0.5, 0.0)), dice.random() < 0.3)
            for ms in range(0, 33 * dice.randrange(1, 8), 33)
        ]
        stopped = dice.randrange(0, 250)
        most = 0.9 * max((r["visible_share"] for r in found), default=0)
        clear = [
            r["time_ms"]
            for r in found
            if r["time_ms"] >= stopped and r["visible_share"] >= most and r["overlapped"] is False
        ]
        choice = again(found, stopped)
        assert (choice and choice["time_ms"]) == (min(clear) if clear else None)


# ---- the sets that were drawn before stay as they were -------------------------------------------


def digest(content: Any) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:16]


@pytest.mark.parametrize(
    ("which", "was"),
    [
        ("new", "19fa322726fcce9f"),
        ("development", "174907cebdb1d669"),
        ("development_box", "80b08b6b4ea614d0"),
        ("confirm", "9806e7d862761d2e"),
    ],
)
def test_the_scenes_layout_truth_and_choices_of_an_old_set_stay_as_they_were(
    which: str, was: str
) -> None:
    """``was`` was taken from the code of commit 63be3bd, before the new sets were written."""
    content = []
    for one in scenes(RULES, which):
        frames = layout(one, REFERENCES, COUNTS)
        said = [
            one.name, one.scenario, one.version, one.group, list(one.canvas), one.mirrored,
            one.background, one.performer, one.other, one.spec, one.share, one.select,
            one.rotation, one.x_shift, one.stretch, one.seed,
        ]  # fmt: skip
        laid_out = [
            [
                f.ms,
                round(f.body_px, 6),
                [
                    [
                        [asdict(p) for p in picture.placed],
                        asdict(picture.object) if picture.object else None,
                        list(picture.offset),
                    ]
                    for picture in (f.shown, *f.exposed)
                ],
            ]
            for f in frames
        ]
        choice = selection(
            selection_seed(one), one.select, frames[0].ms, frames[0].shown.placed, one.canvas,
            REFERENCES, seen,
        )  # fmt: skip
        content.append([said, laid_out, truth_of(frames, one.canvas), choice])
    assert digest(content) == was


def test_the_truth_and_choices_of_the_clips_of_prompt_15_stay_as_they_were(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """As above, over every composed clip of Prompt 15; nothing is drawn."""
    monkeypatch.setattr(subject_clips, "draw", lambda *_: None)
    old = json.loads(P15_CRITERIA.read_text(encoding="utf-8"))
    references = {
        **REFERENCES,
        "real_two_people": Reference((1920, 1080), 900.0, Rect(500, 40, 600, 1000)),
    }
    times = {
        name: [i * 33 for i in range(count)]
        for name, count in (("real_single_kick", 18), ("real_punt", 97), ("real_two_people", 30))
    }
    content: list[Any] = []
    for job in select_clips.p15_jobs(old, references, times, {}, seen):
        try:
            content.append([job.name, *job.make(Path("unused"))])
        except ValueError as error:
            content.append([job.name, str(error)])
    assert len(content) == 244
    assert digest(content) == "2a378a81a344aa16"


# ---- the new sets in the container ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("which", "clips", "first"),
    [("development17", 22, "dev17-t02-W1"), ("final17", 104, "final17-t01-W1"),
     ("new", 148, "s01-A1")],
)  # fmt: skip
def test_the_container_draws_the_set_it_is_asked_for_from_the_file_that_has_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str, clips: int, first: str
) -> None:
    import argparse
    import shutil
    import sys
    import types

    spike = types.ModuleType("app.tools.pose_spike")
    spike.__dict__.update(network_reachable=lambda: False, memory_kb=lambda _: 0)
    monkeypatch.setitem(sys.modules, "app.tools.pose_spike", spike)
    monkeypatch.setattr(subject_clips, "_infer", lambda *_: None)
    monkeypatch.setattr(subject_clips, "reference_of", lambda *_: None)
    monkeypatch.setattr(subject_clips, "read", lambda _: ([], [0, 33]))
    jobs: list[str] = []
    monkeypatch.setattr(
        select_clips, "draw_jobs", lambda found, *_: jobs.extend(j.name for j in found) or {}
    )
    code = tmp_path / "in"
    code.mkdir()
    for path in (CRITERIA, LATER, P15_CRITERIA):
        shutil.copy2(path, code / path.name)
    args = argparse.Namespace(
        work=tmp_path / "out", set=which, limit=None, criteria=code / CRITERIA.name,
        clips=tmp_path, models=tmp_path,
    )  # fmt: skip
    assert select_clips._inside(args) == 0
    assert len(jobs) == clips and jobs[0] == first
    log = (tmp_path / "out/closed/log.jsonl").read_text(encoding="utf-8")
    assert ("prompt17" in log or "later_criteria_sha256" in log) is (which != "new")


@pytest.mark.parametrize("which", NEW_SETS)
def test_a_new_set_can_be_asked_for_and_its_criteria_go_along(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    fake_repository(tmp_path, monkeypatch)
    docker = Docker(monkeypatch)
    work = tmp_path / "work"
    assert select_clips.main(["--set", which, "--work", str(work)]) == 0
    [command] = docker.commands
    assert command[command.index("--set") + 1] == which
    for path in (CRITERIA, LATER, P15_CRITERIA):
        assert (work / "in" / path.name).read_bytes() == path.read_bytes()
