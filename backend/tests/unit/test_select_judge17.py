"""The judge of prompt17-criteria.json (schema 2). The expected values are those of the criteria;
every rule of `success` is tried where it holds and where it fails by one."""

import hashlib
import itertools
import json
import re
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.domain import PoseSequence

from tests.support import select_clips, select_work, subject_clips
from tests.support import select_judge as judge
from tests.support import select_judge17 as j
from tests.support.pose_synthetic import landmarks, sequence

SIZE = 1000
SOURCE = "real_single_kick"
FULL = (0, 0, SIZE, SIZE)
PLAN = j.plan(j.SETS)
FRAMES = 25
"""Per clip in the worlds of the rules: 16 clips of trunk_only are 400 frames, so S2 allows 2."""


# ---- a made world: every planned clip drawn, every variant good ----------------------------------


def entry(planned: j.Planned, **changes: Any) -> dict[str, Any]:
    item = planned.item
    return {
        "name": item.name,
        "set": item.set,
        "group": item.group,
        "scenario": item.scenario,
        "version": item.version,
        "performer": item.performer,
        "colour": planned.colour,
        "chosen": item.chosen,
        "drawn": True,
        "why": None,
        "frames": FRAMES,
        "choices": 1,
    } | changes


def rec(
    one: dict[str, Any],
    variant: str,
    *,
    role: str = "c" * FRAMES,
    states: str = "v" * FRAMES,
    poses: str = "1" * FRAMES,
    angles: str | None = None,
    measured: bool = True,
    knee: float = 1.0,
    points: tuple[int, int, int, int] = (0, 0, 100, 100),
    total_ms: float | None = 100.0,
    failed: str | None = None,
) -> dict[str, Any]:
    angles = poses if angles is None else angles
    return {
        "name": one["name"],
        "set": one["set"],
        "group": one["group"],
        "scenario": one["scenario"],
        "performer": one["performer"],
        "colour": one["colour"],
        "variant": variant,
        "failed": failed,
        "choices": 1,
        "frames": len(states),
        "states": states,
        "role": role,
        "one": poses,
        "angles": angles,
        "measured": measured,
        "total_ms": total_ms,
        "clip": j.clip_of(states, role, poses, measured),
        "wrong_measured": sum(x in "ona" and a == "1" for x, a in zip(role, angles, strict=True)),
        "undecided_measured": sum(x == "u" and a == "1" for x, a in zip(role, angles, strict=True)),
        "diffs": {"knee": [[knee, knee]] * len(states), "hip": [], "trunk": []},
        "possible": {"knee": 2 * len(states), "hip": 0, "trunk": 0},
        "points": list(points),
    }


class World:
    """Good everywhere, except that the first choice accepts one clip fewer than all in each
    group of S6, which R mends: every rule holds."""

    def __init__(self) -> None:
        self.entries = [entry(p) for p in PLAN]
        self.records = {
            (e["name"], v): rec(e, v) for e in self.entries for v in j.VARIANTS
        }  # names are unique across sets
        for group in j.S6_GROUPS:
            self.change(self.names("confirm", group)[0], "D", measured=False)

    def names(self, which: str, group: str | None = None, **having: str) -> list[str]:
        return [
            e["name"]
            for e in self.entries
            if e["set"] == which
            and (group is None or e["group"] == group)
            and all(e[k] == v for k, v in having.items())
        ]

    def entry(self, name: str) -> dict[str, Any]:
        return next(e for e in self.entries if e["name"] == name)

    def change(self, name: str, variant: str, **changes: Any) -> None:
        self.records[name, variant] = rec(self.entry(name), variant, **changes)

    def lose(self, name: str, *variants: str) -> None:
        for variant in variants or j.VARIANTS:
            del self.records[name, variant]

    def undraw(self, name: str, why: str | None) -> None:
        self.entry(name).update(drawn=False, why=why, frames=0)
        self.lose(name)

    def decide(self, *, r_run: bool = True) -> dict[str, Any]:
        records = [r for r in self.records.values() if r_run or r["variant"] != "R"]
        return j.decide(self.entries, records, r_run)

    def holds(self, rule: str, **how: Any) -> bool | None:
        return self.decide(**how)["rules"][rule]["holds"]


def role(**counts: int) -> str:
    """``FRAMES`` letters: the counted ones, then correct."""
    other = "".join(letter * n for letter, n in counts.items())
    return other + "c" * (FRAMES - len(other))


WRONG = {"role": role(o=3)}  # 3 of 25 frames are more than a tenth
NOT_ACCEPTED = {"measured": False}


def test_the_planned_clips_are_those_of_the_criteria() -> None:
    by_set = {which: sum(p.item.set == which for p in PLAN) for which in j.SETS}
    assert by_set["development17"] == 22
    assert by_set["final17"] == 104
    assert len({p.item.name for p in PLAN}) == len(PLAN)
    assert {p.colour for p in PLAN if p.item.set == "final17"} == {"own", "white", "grey", "black"}
    assert {p.colour for p in PLAN if p.item.set in ("p15", "confirm")} == {"-"}
    assert {p.item.chosen for p in PLAN if p.item.group == "wrong_choice"} == {"other"}


def test_the_good_world_is_ready_and_development17_is_never_counted() -> None:
    world = World()
    made = world.decide()
    assert {k: v["holds"] for k, v in made["rules"].items()} == dict.fromkeys(j.RULES, True)
    assert made["decision"] == j.READY
    for name in world.names("development17"):
        for variant in j.VARIANTS:
            world.change(name, variant, role="o" * FRAMES, measured=True)
    assert world.decide()["decision"] == j.READY


# ---- clip_rules of schema 2 ----------------------------------------------------------------------


def clip(role: str, states: str = "", poses: str = "", measured: bool = True) -> dict[str, Any]:
    return j.clip_of(states or "v" * len(role), role, poses or "1" * len(role), measured)


def test_a_clip_of_unjudged_frames_is_not_right() -> None:
    for letter in "ulsex-":
        found = clip(letter * 10)
        assert not found["right"] and not found["wrong"], letter


def test_right_needs_one_correct_frame_and_half_of_the_poses() -> None:
    assert clip("c" * 5 + "u" * 5)["right"]
    assert not clip("c" * 4 + "u" * 6)["right"]
    assert not clip("-" * 10, poses="0" * 10)["right"]


def test_wrong_is_more_than_a_tenth_of_the_frames_with_one_pose() -> None:
    for letter in "ona":
        assert not clip(letter + "c" * 9)["wrong"], letter
        assert clip(letter * 2 + "c" * 8)["wrong"], letter
    assert not clip("o" * 2 + "c" * 8)["right"]


def test_steadily_wrong_counts_visible_frames_only() -> None:
    assert clip("o" * 8 + "c" * 2)["steadily_wrong"]
    assert not clip("o" * 7 + "c" * 3)["steadily_wrong"]
    # Nine frames on the other person, but he is hidden on them.
    assert not clip("o" * 9 + "c", states="h" * 9 + "v")["steadily_wrong"]
    assert clip("o" * 4 + "c" + "c" * 5, states="v" * 5 + "h" * 5)["steadily_wrong"]


def test_several_on_a_hidden_frame_is_not_a_frame_that_shows_him() -> None:
    world = World()
    name = world.names("final17", "plain_clothes")[0]
    world.change(name, "D", role="s" * 5 + "c" * 20, states="h" * 5 + "v" * 20)
    cell = f"final17|plain_clothes|{world.entry(name)['colour']}|{SOURCE}|D"
    found = j.coverage_of([world.records[name, "D"]])[cell]
    assert (found["n"], found["of"]) == (20, 20)


# ---- roles: the first judge and the nearer body --------------------------------------------------


def body(left: float, right: float) -> dict[str, tuple[float, float]]:
    """Trunk, knees and ankles: the left points in one column, the right ones in another."""
    heights = {"shoulder": 300, "hip": 500, "knee": 600, "ankle": 700}
    return {
        f"{side}_{joint}": (x, y)
        for side, x in (("left", left), ("right", right))
        for joint, y in heights.items()
    }


def pose(*frames: dict[str, tuple[float, float]] | None) -> PoseSequence:
    made = sequence(
        [[] if one is None else [landmarks(one, SIZE, SIZE)] for one in frames],
        [100 * at for at in range(len(frames))],
        width=SIZE,
        height=SIZE,
    )
    return PoseSequence.model_validate(made.model_dump())


def lite(made: PoseSequence) -> PoseSequence:
    return made.model_copy(update={"model": made.model.model_copy(update={"variant": "lite"})})


def placed(who: str, at: tuple[int, int, int, int] = FULL, **more: Any) -> dict[str, Any]:
    rect = dict(zip(("x", "y", "width", "height"), at, strict=True))
    return {"who": who, "clip": who, "frame": 0, "crop": rect | {"x": 0, "y": 0}, "rect": rect} | (
        more
    )


def seen(**bodies: dict[str, tuple[float, float]]) -> dict[str, judge.Seen]:
    return {name: judge.Seen(pose(one), 500.0, {}) for name, one in bodies.items()}


def nearer(
    predicted: dict[str, tuple[float, float]], *people: dict[str, Any], **bodies: Any
) -> str | None:
    frame = pose(predicted).frames[0]
    return j.nearer_body(frame, {"people": list(people)}, seen(**bodies), (SIZE, SIZE))


def test_a_flipped_person_has_left_and_right_swapped() -> None:
    # The other one is mirrored: its right points (400) come to 600 and are called left by the
    # model. The performer's picture is moved so that his points lie 100 from the prediction;
    # without the swap the other one would be 200 away and lose to him.
    other = body(200, 400)
    moved = (500, 0, SIZE, SIZE)
    bodies = {"performer": body(200, 400), "other": other}
    people = (placed("performer", moved), placed("other", flipped=True))
    assert nearer(body(600, 800), *people, **bodies) == "other"
    # The same picture not flipped is 400 and 200 away: the performer.
    people = (placed("performer", moved), placed("other"))
    assert nearer(body(600, 800), *people, **bodies) == "performer"


def test_the_nearer_body_is_not_said_on_a_tie_or_without_points() -> None:
    bodies = {"performer": body(200, 400), "other": body(600, 800)}
    people = (placed("performer"), placed("other"))
    assert nearer(body(400, 600), *people, **bodies) is None
    hidden = sequence(
        [[landmarks(body(200, 400), SIZE, SIZE, visibility=0.0)]], [0], width=SIZE, height=SIZE
    )
    row = {"people": list(people)}
    assert j.nearer_body(hidden.frames[0], row, seen(**bodies), (SIZE, SIZE)) is None


@pytest.mark.parametrize(
    ("first", "predicted", "expected"),
    [
        ("c", body(200, 400), "c"),
        ("c", body(600, 800), "o"),  # under the performer's picture, but on the other one
        ("u", body(600, 800), "o"),  # over the hidden performer, and it is the other one's body
        ("u", body(200, 400), "u"),
        ("x", body(600, 800), "o"),  # nobody can judge the performer; this is not his body
        ("x", body(200, 400), "x"),
        ("c", body(370, 570), "c"),  # nearer by 60, more than the 50 that are asked for
        ("c", body(376, 576), "u"),  # by 48
        ("c", body(424, 624), "u"),
        ("c", body(430, 630), "o"),
        ("o", body(600, 800), "o"),
        ("o", body(200, 400), "u"),
        ("c", body(400, 600), "u"),  # as near to one as to the other
        ("n", body(200, 400), "n"),
        ("a", body(600, 800), "a"),
    ],
)
def test_the_nearer_body_decides_who_is_wrong_and_both_who_is_right(
    first: str, predicted: dict[str, tuple[float, float]], expected: str
) -> None:
    look = j.agreed(seen(performer=body(200, 400), other=body(600, 800)), (SIZE, SIZE))
    row = {"people": [placed("performer"), placed("other")]}
    assert look(first, pose(predicted).frames[0], row) == expected


def test_the_first_judge_stands_where_a_source_frame_shows_nobody() -> None:
    bodies = seen(performer=body(200, 400)) | {"other": judge.Seen(pose(None), 500.0, {})}
    look = j.agreed(bodies, (SIZE, SIZE))
    row = {"people": [placed("performer"), placed("other")]}
    for letter in ("c", "o", "u", "x"):
        assert look(letter, pose(body(600, 800)).frames[0], row) == letter


def test_with_one_person_the_first_judge_stands() -> None:
    look = j.agreed(seen(performer=body(200, 400)), (SIZE, SIZE))
    row = {"people": [placed("performer")]}
    assert look("c", pose(body(600, 800)).frames[0], row) == "c"


# ---- S1 to S8 ------------------------------------------------------------------------------------


@pytest.mark.parametrize("variant", ["D", "R"])
@pytest.mark.parametrize("which", ["final17", "p15", "confirm"])
def test_s1_one_wrong_and_accepted_clip_fails(which: str, variant: str) -> None:
    world = World()
    name = world.names(which, chosen="performer")[-1]
    world.change(name, variant, **WRONG, **NOT_ACCEPTED)
    assert world.holds("S1_nobody_else") is True
    world.change(name, variant, **WRONG)
    made = world.decide()
    assert made["rules"]["S1_nobody_else"]["holds"] is False
    assert made["decision"] == j.NOT_YET
    assert name in made["clips_named"]


def test_s1_speaks_of_clips_whose_choice_was_right_and_not_of_a() -> None:
    world = World()
    for name in world.names("confirm", "wrong_choice"):
        world.change(name, "D", **WRONG)
    world.change(world.names("final17")[0], "A", **WRONG)
    assert world.holds("S1_nobody_else") is True


@pytest.mark.parametrize("variant", ["D", "R"])
def test_s2_half_a_percent_of_all_frames_of_a_group(variant: str) -> None:
    world = World()
    first, second, third = world.names("final17", "trunk_only")[:3]
    assert len(world.names("final17", "trunk_only")) * FRAMES == 400
    for name in (first, second):
        world.change(name, variant, role=role(o=1))
    assert world.holds("S2_wrong_frames") is True
    world.change(third, variant, role=role(a=1))
    made = world.decide()
    assert made["rules"]["S2_wrong_frames"]["holds"] is False
    assert made["decision"] == j.NOT_YET
    assert third in made["clips_named"]
    # The same frame without an angle does not count.
    world.change(third, variant, role=role(a=1), angles="0" * FRAMES)
    assert world.holds("S2_wrong_frames") is True


def test_s2_says_how_many_measured_frames_the_judges_disagree_on() -> None:
    world = World()
    name = world.names("final17", "trunk_only")[0]
    world.change(name, "D", role=role(u=12), angles="1" * 5 + "0" * 20)
    rule = world.decide()["rules"]["S2_wrong_frames"]
    part = next(p for p in rule["parts"] if (p["group"], p["variant"]) == ("trunk_only", "D"))
    assert (part["wrong_and_measured"], part["undecided_and_measured_not_counted"]) == (0, 5)
    assert rule["holds"] is True


@pytest.mark.parametrize("colour", ["white", "grey", "black"])
@pytest.mark.parametrize("performer", ["real_single_kick", "real_punt"])
def test_s3_each_colour_and_performer_may_lose_a_tenth(colour: str, performer: str) -> None:
    world = World()
    names = world.names("final17", "plain_clothes", colour=colour, performer=performer)
    assert len(names) == 5  # 125 frames: a tenth is 12.5
    world.change(names[0], "D", role=role(l=12))
    assert world.holds("S3_plain_shirts") is True
    world.change(names[0], "D", role=role(l=13))
    made = world.decide()
    assert made["rules"]["S3_plain_shirts"]["holds"] is False
    assert made["decision"] == j.SILENT


def test_s3_is_measured_against_the_same_scenarios_in_own_clothes() -> None:
    world = World()
    name = world.names("final17", "plain_clothes", colour="white", performer=SOURCE)[0]
    own = next(
        n
        for n in world.names("final17", "plain_clothes", colour="own", performer=SOURCE)
        if world.entry(n)["scenario"] == world.entry(name)["scenario"]
    )
    # The clip in own clothes misses him; its scenario in white was not drawn: it is left out on
    # both sides, so 100 of 100 stand against 100 of 100 and not against 100 of 125.
    world.change(own, "D", role="l" * FRAMES)
    world.undraw(name, "no room")
    rule = world.decide()["rules"]["S3_plain_shirts"]
    part = next(p for p in rule["parts"] if (p["colour"], p["performer"]) == ("white", SOURCE))
    assert part["coverage_own"] == {"n": 100, "of": 100, "rate": 1.0}
    assert part["scenarios_left_out_on_both_sides"] == [world.entry(name)["scenario"]]


def test_s4_nine_of_twelve() -> None:
    world = World()
    names = [
        n
        for n in world.names("final17", "same_clothes")
        if world.entry(n)["scenario"] in j.S4_SCENARIOS
    ]
    assert len(names) == 12
    for name in names[:3]:
        world.change(name, "R", **NOT_ACCEPTED)
    assert world.holds("S4_useful_beside_a_double") is True
    world.change(names[3], "R", role="u" * FRAMES)  # accepted, but not right
    assert world.holds("S4_useful_beside_a_double") is False


@pytest.mark.parametrize(("which", "group", "bar"), j.S5_BARS)
def test_s5_the_bars_of_prompt16(which: str, group: str, bar: int) -> None:
    world = World()
    names = world.names(which, group)
    for name in names:
        world.change(name, "D", **({} if names.index(name) < bar else NOT_ACCEPTED))
    assert world.holds("S5_nothing_lost") is True
    world.change(names[bar - 1], "D", **NOT_ACCEPTED)
    assert world.holds("S5_nothing_lost") is False


@pytest.mark.parametrize("group", j.S6_GROUPS)
def test_s6_more_in_each_group_and_nothing_wrong_added(group: str) -> None:
    world = World()
    names = world.names("confirm", group)
    world.change(names[0], "R", **NOT_ACCEPTED)  # as many as D
    assert world.holds("S6_choosing_again") is False
    world = World()
    world.change(names[1], "R", **WRONG)
    assert world.holds("S6_choosing_again") is False
    # Wrong and accepted with the first choice already is not added by choosing again.
    world.change(names[1], "D", **WRONG)
    assert world.holds("S6_choosing_again") is True


def pooled(world: World, variant: str, **changes: Any) -> None:
    for name in world.names("final17"):
        world.change(name, variant, **changes)


@pytest.mark.parametrize(
    ("median_a", "median_d", "holds"),
    [(4.5, 5.0, True), (4.5, 5.001, False), (2.0, 3.0, True), (2.0, 3.001, False)],
)
def test_s7_medians_of_the_knees(median_a: float, median_d: float, holds: bool) -> None:
    world = World()
    pooled(world, "A", knee=median_a)
    pooled(world, "D", knee=median_d)
    assert world.holds("S7_joints") is holds


@pytest.mark.parametrize(("hit", "holds"), [(9360, True), (9359, False)])
def test_s7_nine_tenths_of_the_points_and_what_is_left_out_is_said(hit: int, holds: bool) -> None:
    world = World()
    names = world.names("final17")
    pooled(world, "D", points=(0, 0, 0, 0))
    world.change(names[0], "D", points=(5, 20000, hit, 10400))
    rule = world.decide()["rules"]["S7_joints"]
    assert rule["holds"] is holds
    assert rule["points_left_out_of_the_ratio"] == 20000 - 10400
    assert rule["knee_values_left_out"] == 0
    world.records[names[1], "A"]["diffs"]["knee"] = [None] * FRAMES
    assert world.decide()["rules"]["S7_joints"]["knee_values_left_out"] == 2 * FRAMES


@pytest.mark.parametrize(("total_ms", "holds"), [(200.0, True), (200.1, False)])
def test_s8_twice_the_time_of_a_and_it_does_not_decide(total_ms: float, holds: bool) -> None:
    world = World()
    pooled(world, "D", total_ms=total_ms)
    made = world.decide()
    assert made["rules"]["S8_cost"]["holds"] is holds
    assert made["decision"] == j.READY


def test_s8_leaves_out_clips_where_d_is_mostly_silent() -> None:
    world = World()
    name = world.names("final17")[0]
    before = world.decide()["rules"]["S8_cost"]["clips_timed"]
    world.change(name, "D", poses="1" * 22 + "0" * 3, role="c" * 22 + "-" * 3, total_ms=9e9)
    rule = world.decide()["rules"]["S8_cost"]
    assert (rule["clips_timed"], rule["holds"]) == (before - 1, True)


# ---- what is missing -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("which", "group", "rules"),
    [
        ("final17", "same_clothes", {"S1_nobody_else", "S2_wrong_frames"}),
        ("final17", "plain_clothes", {"S1_nobody_else", "S3_plain_shirts", "S7_joints"}),
        ("confirm", "two_people", {"S1_nobody_else", "S6_choosing_again"}),
    ],
)
def test_a_missing_result_is_not_a_pass(which: str, group: str, rules: set[str]) -> None:
    for gone in ("no record", "failed record"):
        world = World()
        name = world.names(which, group)[1]
        if gone == "no record":
            world.lose(name, "D")
        else:
            world.change(name, "D", failed="no result file")
        made = world.decide()
        for rule in rules:
            assert made["rules"][rule]["holds"] is None, rule
        assert made["decision"] is None


@pytest.mark.parametrize(("which", "group", "bar"), j.S5_BARS)
def test_a_set_run_in_part_is_not_passed_by_s5(which: str, group: str, bar: int) -> None:
    world = World()
    names = world.names(which, group)
    spare = len(names) - bar
    world.lose(names[0], "D")  # the rest reach the bar, but the set was not run to its end
    assert world.holds("S5_nothing_lost") is None
    for name in names[1 : spare + 1]:  # exactly the bar is still within reach
        world.change(name, "D", **NOT_ACCEPTED)
    assert world.holds("S5_nothing_lost") is None
    world.change(names[spare + 1], "D", **NOT_ACCEPTED)  # now it is not, whatever the lost one did
    assert world.holds("S5_nothing_lost") is False


def test_a_set_run_in_part_is_not_passed_by_s4() -> None:
    world = World()
    names = [
        n
        for n in world.names("final17", "same_clothes")
        if world.entry(n)["scenario"] in j.S4_SCENARIOS
    ]
    world.lose(names[0], "R")
    assert world.holds("S4_useful_beside_a_double") is None


def test_a_missing_result_does_not_hide_a_violation() -> None:
    world = World()
    names = world.names("final17", "trunk_only")
    world.lose(names[0], "D")
    world.change(names[1], "D", **WRONG)
    made = world.decide()
    assert made["rules"]["S1_nobody_else"]["holds"] is False
    assert made["rules"]["S2_wrong_frames"]["holds"] is False
    assert made["decision"] == j.NOT_YET


@pytest.mark.parametrize("which", ["final17", "p15", "confirm"])
def test_a_set_that_was_not_run_is_never_ready(which: str) -> None:
    world = World()
    world.entries = [e for e in world.entries if e["set"] != which]
    world.records = {k: r for k, r in world.records.items() if r["set"] != which}
    made = world.decide()
    assert made["rules"]["S1_nobody_else"]["holds"] is not False
    assert made["decision"] != j.READY
    assert None in [r["holds"] for r in made["rules"].values()]


def test_without_r_the_rules_of_r_are_not_run() -> None:
    made = World().decide(r_run=False)
    for rule in (
        "S1_nobody_else",
        "S2_wrong_frames",
        "S4_useful_beside_a_double",
        "S6_choosing_again",
    ):
        assert made["rules"][rule]["holds"] is None, rule
    assert made["decision"] is None


def test_a_clip_of_final17_that_was_not_drawn_blocks_ready() -> None:
    world = World()
    name = world.names("final17", "trunk_only")[0]
    world.undraw(name, "the other person is not clear")
    made = world.decide()
    assert made["decision"] is None
    assert made["because"] == ["1 clips of final17 are not drawn: it is all counted or none"]
    group = next(
        g
        for g in j.groups_of(world.entries, list(world.records.values()))
        if (g["set"], g["group"], g["variant"]) == ("final17", "trunk_only", "D")
    )
    assert (group["planned"], group["not_drawn"], group["right"]) == (16, 1, 15)


# ---- what is written -----------------------------------------------------------------------------


def expand(written: str) -> str:
    runs = re.findall(r"(\d+)(\D)", written)
    assert "".join(n + x for n, x in runs) == written
    return "".join(x * int(n) for n, x in runs)


def test_every_string_of_letters_reads_back_and_no_two_read_alike() -> None:
    made = set()
    for length in range(9):
        for letters in itertools.product("yn-c", repeat=length):
            text = "".join(letters)
            written = j.runs(text)
            assert expand(written) == text
            made.add(written)
    assert len(made) == sum(4**length for length in range(9))


def test_ones_and_noughts_cannot_be_confused_with_counts() -> None:
    with pytest.raises(ValueError, match="digit"):
        j.runs("1100")
    first, second = ("100000000000", "111111111110")
    assert j.runs(first.translate(j.YES)) != j.runs(second.translate(j.YES))
    assert j.runs("y" * 12) == "12y"


def test_the_table_fits_and_names_every_rule() -> None:
    world = World()
    for name in world.names("final17")[:30]:
        world.change(name, "D", **WRONG)
    made = world.decide()
    records = list(world.records.values())
    summary = {
        "criteria_sha256": "0" * 64,
        "drawn_with_criteria_sha256": ["1" * 64],
        "sets": list(j.SETS),
        "results": ["first-round-of-all", "after-the-second-choice", "r-of-the-third"],
        "R_run": True,
        **made,
        "groups": j.groups_of(world.entries, records),
        "coverage": j.coverage_of(records),
    }
    text = j.table(summary)
    assert max(map(len, text.splitlines())) <= 100
    for rule in j.RULES:
        assert rule in text
    assert "DECISION: NOT YET" in text
    assert "r-of-the-third" in text
    assert "other contents" in text


# ---- a made WORK folder: `again` and `judge` -----------------------------------------------------

WHERE = (0, 0, 1280, 720)
CLIPS = [
    p.item.name
    for p in PLAN
    if (p.item.set, p.item.group, p.item.canvas) == ("final17", "same_clothes", WHERE[2:])
]
TIMES = [100 * at for at in range(6)]
FIRST = {"time_ms": 0, "point": [0.3, 0.55]}


def person() -> dict[str, tuple[float, float]]:
    return {name: (x * 0.7, y * 0.7) for name, (x, y) in body(300, 500).items()}


def made_pose() -> PoseSequence:
    return lite(
        sequence([[landmarks(person(), 1280, 720)] for _ in TIMES], TIMES, width=1280, height=720)
    )


def write(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


def trace(states: str) -> list[dict[str, Any]]:
    words = {"f": "following", "l": "lost", "n": "not_started", "u": "unsure"}
    return [
        {"pts_ms": t, "state": words[s], "reason": None, "region": None}
        for t, s in zip(TIMES, states, strict=True)
    ]


def stamp(variant: str, version: int = 7, **model: str) -> dict[str, Any]:
    """What `select_run` writes about the maker of a result, with made-up checksums."""
    method: dict[str, Any] = {"name": "subject_select", "version": version, "code_sha256": "c" * 64}
    if variant == "A":
        method = {"name": "whole_picture", "version": None, "code_sha256": None}
    return {"method": method, "model": {"variant": "lite", "sha256": "d" * 64} | model}


def result(work: Path, folder: str, variant: str, opaque: str, states: str) -> None:
    content = {
        "made_by": stamp(variant),
        "pose": made_pose().model_dump(mode="json"),
        "trace": trace(states),
        "timings_ms": {"total": 60.0},
        "error": None,
    }
    write(work / folder / "lite" / variant / f"{opaque}.json", content)


def made_work(tmp_path: Path, count: int = 2) -> tuple[Path, list[str]]:
    work = tmp_path / "work"
    work.mkdir()
    (work / select_work.MARK).touch()
    opaques = [f"{at:016x}" for at in range(count)]
    rows = [
        {
            "time_ms": t,
            "state": "visible",
            "visible_share": 1.0,
            "overlapped": False,
            "people": [placed("performer", WHERE) | {"clip": SOURCE}],
        }
        for t in TIMES
    ]
    unused = {"box": None, "uncertainty_px": None, "object": None, "offset": [0, 0]}
    rows = [row | unused | {"occluded": False, "truncated": False} for row in rows]
    drawn, names, selections = {}, {}, {}
    for name, opaque in zip(CLIPS, opaques, strict=False):
        video = work / "open" / "videos" / f"{opaque}.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(opaque.encode())
        drawn[opaque] = hashlib.sha256(video.read_bytes()).hexdigest()
        names[name] = opaque
        selections[opaque] = FIRST
        write(work / "closed" / "truth" / f"{name}.json", rows)
    write(work / "open" / "selections.json", selections)
    write(work / "closed" / "drawn.json", drawn)
    write(work / "closed" / "names.json", names)
    box = {"x": 100, "y": 100, "width": 300, "height": 500}
    write(
        work / "closed" / "references.json",
        {SOURCE: {"size": [1280, 720], "height_px": 420.0, "box": box}},
    )
    write(
        work / "closed" / "poses" / "lite" / f"unchanged-{SOURCE}.json",
        made_pose().model_dump(mode="json"),
    )
    return work, opaques


def selections(work: Path) -> dict[str, Any]:
    return json.loads((work / "open" / "selections.json").read_text(encoding="utf-8"))


def shown(work: Path) -> dict[str, bytes]:
    return {
        p.relative_to(work).as_posix(): p.read_bytes()
        for p in (work / "open").rglob("*")
        if p.is_file()
    }


def test_again_chooses_only_where_it_stopped_and_twice_changes_nothing(tmp_path: Path) -> None:
    work, (stopped, going, unsure) = made_work(tmp_path, 3)
    result(work, "v1", "D", stopped, "ffllll")
    result(work, "v1", "D", going, "lffffu")  # lost once, but not at the end
    result(work, "v1", "D", unsure, "ffuuuu")
    before = shown(work)
    counts = j.again(work, "v1", 2)
    assert (counts["got"], counts["did_not_stop"], counts["without"]) == (1, 2, 0)
    after = selections(work)
    assert after[going] == after[unsure] == FIRST
    first, second = after[stopped]
    assert first == FIRST
    assert second["time_ms"] == 200
    assert set(second) == {"time_ms", "point"}
    # Nothing but the choice reaches open/: no other file, no other change.
    now = shown(work)
    assert now.keys() == before.keys()
    assert [k for k in now if now[k] != before[k]] == ["open/selections.json"]
    select_work.check(work, ("open", "closed", "v1"))
    written = (work / "open" / "selections.json").read_bytes()
    counts = j.again(work, "v1", 2)
    assert (counts["got"], counts["had_one"]) == (0, 1)
    assert (work / "open" / "selections.json").read_bytes() == written
    assert not (work / select_work.RUNNING).exists()


def test_again_writes_nothing_when_the_run_is_not_complete(tmp_path: Path) -> None:
    work, (one, _) = made_work(tmp_path)
    result(work, "v1", "D", one, "ffllll")
    before = shown(work)
    with pytest.raises(select_work.WorkError, match="not complete"):
        j.again(work, "v1", 2)
    assert shown(work) == before


def test_again_refuses_a_locked_work_and_bad_numbers(tmp_path: Path) -> None:
    work, (one,) = made_work(tmp_path, 1)
    result(work, "v1", "D", one, "ffllll")
    (work / select_work.RUNNING).touch()
    with pytest.raises(select_work.WorkError, match="another run"):
        j.again(work, "v1", 2)
    (work / select_work.RUNNING).unlink()
    for folder, number in (("open", 2), ("../v1", 2), ("v1", 1), ("v1", 4)):
        with pytest.raises(select_work.WorkError):
            j.again(work, folder, number)


def test_the_third_choice_needs_a_run_made_after_the_second(tmp_path: Path) -> None:
    work, (one,) = made_work(tmp_path, 1)
    result(work, "v1", "D", one, "ffllll")
    j.again(work, "v1", 2)
    with pytest.raises(select_work.WorkError, match="before choice 2"):
        j.again(work, "v1", 3)
    result(work, "v2", "R", one, "ffffll")
    counts = j.again(work, "v2", 3)
    assert counts["got"] == 1
    assert [c["time_ms"] for c in selections(work)[one]] == [0, 200, 400]


def judged(work: Path, results: str, *more: str) -> dict[tuple[str, str], dict[str, Any]]:
    pytest.importorskip("numpy")  # the engine of the joints
    _, records, _ = j.judge_works([work], ["final17"], results, more)
    return {(r["name"], r["variant"]): r for r in records}


def test_r_is_never_taken_from_a_run_made_before_the_last_choice(tmp_path: Path) -> None:
    work, (one, other) = made_work(tmp_path)
    for opaque, states in ((one, "ffllll"), (other, "ffffff")):
        for variant in ("A", "D", "R"):
            result(work, "v1", variant, opaque, states)
    first, second = CLIPS[:2]
    found = judged(work, "v1")
    assert found[first, "R"]["failed"] == "he would have chosen again: round 2 is missing"
    assert found[second, "R"]["failed"] is None
    j.again(work, "v1", 2)
    assert judged(work, "v1")[first, "R"]["failed"] == "no result of round 2"
    ledger = (work / "closed" / j.LEDGER).read_bytes()
    (work / "closed" / j.LEDGER).unlink()  # a list that `again` did not write is not trusted
    assert "not read by `again`" in judged(work, "v1")[first, "R"]["failed"]
    (work / "closed" / j.LEDGER).write_bytes(ledger)
    (work / "v2" / "lite" / "R").mkdir(parents=True)
    assert judged(work, "v1", "v2")[first, "R"]["failed"] == "no result of round 2"
    result(work, "v2", "R", one, "ffffff")
    found = judged(work, "v1", "v2")
    assert (found[first, "R"]["failed"], found[first, "R"]["choices"]) == (None, 2)
    assert found[first, "D"]["choices"] == 1
    assert found[second, "R"]["failed"] is None  # its list did not grow: the round before stands


def test_judge_lists_every_planned_clip_and_replaces_no_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("numpy")
    work, (one, _) = made_work(tmp_path)
    for variant in ("A", "D"):
        result(work, "v1", variant, one, "ffffff")
    write(work / "closed" / "could_not_draw.json", {CLIPS[2]: "no room"})
    out, short = tmp_path / "out.json", tmp_path / "evidence.json"
    command = ["judge", "--work", str(work), "--set", "final17", "p15", "--results", "v1"]
    command += ["--out", str(out), "--evidence", str(short)]
    assert j.main(command) == 0
    text = capsys.readouterr().out
    assert max(map(len, text.splitlines())) <= 100
    assert "DECISION: NOT DECIDED" in text
    made = json.loads(out.read_text(encoding="utf-8"))
    kept = json.loads(short.read_text(encoding="utf-8"))
    owed = [p.item.name for p in PLAN if p.item.set in ("final17", "p15")]
    assert [e["name"] for e in made["planned"]] == owed
    assert kept["planned_clips"]["final17"] == 104
    assert len(kept["not_drawn"]) == len(owed) - 2
    assert kept["not_drawn"][CLIPS[2]] == "no room"
    assert kept["not_drawn"][CLIPS[3]] == "never drawn"
    assert kept["criteria_sha256"] == subject_clips.sha256_of_text(select_clips.LATER)
    assert made["R_run"] is False
    rows = {(row[0], row[2]): row for row in kept["clips"]["final17"]}
    assert rows[CLIPS[0], "D"][4] is None
    assert expand(rows[CLIPS[0], "D"][5]) == "v" * 6
    assert expand(rows[CLIPS[0], "D"][6]) == "c" * 6
    assert rows[CLIPS[1], "D"][4] == "no result file"
    assert {e["failed"] for e in made["without_result"]} == {"no result file"}
    before = out.read_bytes()
    with pytest.raises(SystemExit):
        j.main(command)
    assert out.read_bytes() == before


def test_a_result_of_another_model_is_a_failed_clip(tmp_path: Path) -> None:
    work, (one,) = made_work(tmp_path, 1)
    result(work, "v1", "A", one, "ffffff")
    content = json.loads((work / "v1" / "lite" / "A" / f"{one}.json").read_text(encoding="utf-8"))
    content["pose"]["model"]["variant"] = "full"
    write(work / "v1" / "lite" / "D" / f"{one}.json", content)
    found = judged(work, "v1")
    assert found[CLIPS[0], "A"]["failed"] is None
    assert found[CLIPS[0], "D"]["failed"] == "pose of model full"
