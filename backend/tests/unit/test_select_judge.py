"""The judge of the selection benchmark, on poses and truths made by hand.

Every expected number here was worked out from the criteria: a canvas of 1000 x 1000, the
performer's picture at x 100-500 and y 100-900, a second one beside it or half over it.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

from tests.support import select_clips, subject_clips
from tests.support import select_judge as judge
from tests.support.pose_synthetic import landmarks, sequence

SIZE = 1000
PERFORMER = (100, 100, 400, 800)
BESIDE = (600, 100, 300, 800)
HALF_OVER = (400, 100, 300, 800)


def body(cx: float = 300, cy: float = 400) -> dict[str, tuple[float, float]]:
    """Twelve joints; the middle of shoulders and hips is (cx, cy)."""
    at = {
        "shoulder": (50, -100),
        "elbow": (80, 0),
        "wrist": (90, 80),
        "hip": (30, 100),
        "knee": (30, 200),
        "ankle": (30, 300),
    }
    return {
        f"{side}_{joint}": (cx + sign * x, cy + y)
        for side, sign in (("left", -1), ("right", 1))
        for joint, (x, y) in at.items()
    }


def pose(*frames: list[dict[str, tuple[float, float]]], model: str = "lite") -> PoseSequence:
    """``frames[i]`` are the bodies the model gives on frame ``i``."""
    made = sequence(
        [[landmarks(one, SIZE, SIZE) for one in bodies] for bodies in frames],
        [100 * at for at in range(len(frames))],
        width=SIZE,
        height=SIZE,
    )
    return made.model_copy(update={"model": made.model.model_copy(update={"variant": model})})


def placed(who: str, clip: str, at: tuple[int, int, int, int]) -> dict[str, Any]:
    """A picture whose crop is where it lies: source and canvas coordinates are the same."""
    rect = dict(zip(("x", "y", "width", "height"), at, strict=True))
    return {"who": who, "clip": clip, "frame": 0, "crop": rect, "rect": rect}


def row(
    at: int,
    state: str = "visible",
    *,
    other: tuple[int, int, int, int] | None = None,
    bar: tuple[int, int, int, int] | None = None,
) -> dict[str, Any]:
    people = [placed("performer", "src", PERFORMER)]
    people += [placed("other", "oth", other)] if other else []
    seen = state == "visible"
    return {
        "time_ms": 100 * at,
        "state": state,
        "box": {"left": 0.1, "top": 0.1, "right": 0.5, "bottom": 0.9} if seen else None,
        "uncertainty_px": 75.0 if seen else None,
        "occluded": False,
        "truncated": False,
        "overlapped": bool(other == HALF_OVER) if seen else None,
        "people": people,
        "object": dict(zip(("x", "y", "width", "height"), bar, strict=True)) if bar else None,
    }


ANGLES = {
    "left_knee_angle": 170.0,
    "right_knee_angle": 100.0,
    "trunk_lean_image_plane": 5.0,
}


def seen() -> dict[str, judge.Seen]:
    """The unchanged sources: the performer at (300, 400), the other at (550, 400)."""
    angles = {name: [value] for name, value in ANGLES.items()}
    return {
        "src": judge.Seen(pose([body()]), 500.0, angles),
        "oth": judge.Seen(pose([body(550)]), 500.0, angles),
    }


def engine(frames: int, *, angles: str | None = None, **values: float) -> judge.Engine:
    given = angles or "1" * frames
    series = {name: [values.get(name, value)] * frames for name, value in ANGLES.items()}
    return judge.Engine([c == "1" for c in given], series, "1" in given, given.count("1"))


def item(**changes: Any) -> judge.Item:
    given = {
        "name": "clip",
        "set": "new",
        "group": "two_people",
        "scenario": "p01",
        "version": "A1",
        "performer": "src",
        "canvas": (SIZE, SIZE),
        "chosen": "performer",
        "full": False,
    }
    return judge.Item(**(given | changes))


def one_record(
    rows: list[dict[str, Any]],
    frames: list[list[dict[str, tuple[float, float]]]],
    *,
    given: judge.Engine | None = None,
    **changes: Any,
) -> dict[str, Any]:
    withheld = changes.pop("withheld", False)
    return judge.record_of(
        item(**changes),
        "lite",
        "D",
        rows,
        seen(),
        pose(*frames),
        given or engine(len(rows)),
        withheld=withheld,
    )


# ---- the letters ---------------------------------------------------------------------------------


def test_every_letter_of_both_judges() -> None:
    cases = [
        (row(0), [body()], "c", "c"),
        (row(1, other=BESIDE), [body(750)], "o", "w"),
        (row(2), [body(750)], "n", "w"),
        # The other picture lies on top where this trunk is, inside the performer's box.
        (row(3, other=HALF_OVER), [body(450)], "u", "u"),
        (row(4), [], "l", "l"),
        (row(5), [body(), body(750)], "s", "s"),
        (row(6, "hidden"), [], "e", "e"),
        (row(7, "outside"), [body()], "a", "a"),
        (row(8, "unknown"), [body()], "x", "x"),
        # A bar over the trunk, inside his box: not him, not proven wrong.
        (row(9, bar=(280, 380, 40, 40)), [body()], "u", "c"),
        # A bar outside his box, where the trunk is: wrong on nobody.
        (row(10, bar=(720, 380, 60, 60)), [body(750)], "n", "w"),
    ]
    found = one_record([c[0] for c in cases], [c[1] for c in cases])
    assert found["role"] == "".join(c[2] for c in cases)
    assert found["match"] == "".join(c[3] for c in cases)
    assert found["states"] == "vvvvvvhtkvv"
    assert found["one"] == "11110001111"


def test_a_wrong_frame_with_no_picture_there_counts_and_the_box_of_him_saves_only_undecided() -> (
    None
):
    """Just inside and just outside the right edge of the performer's picture (x 500)."""
    rows = [row(0, other=HALF_OVER), row(1, other=HALF_OVER)]
    assert one_record(rows, [[body(499)], [body(501)]])["role"] == "uo"


def test_a_pose_without_its_trunk_is_not_proven_anywhere() -> None:
    made = pose([body()])
    marks = [list(point) for point in made.frames[0].landmarks or []]
    marks[INDEX["left_hip"]][0] = None
    frame = made.frames[0].model_copy(update={"landmarks": marks})
    without = made.model_copy(update={"frames": [frame]})
    found = judge.record_of(item(), "lite", "D", [row(0)], seen(), without, engine(1))
    assert found["role"] == "u" and found["clip"]["right"]


def test_the_nearer_person_of_an_undecided_frame_is_listed_apart() -> None:
    rows = [row(0, other=HALF_OVER), row(1, other=HALF_OVER)]
    # Sources: performer at 300, other at 550. 450 is nearer the other, 410 nearer the performer.
    found = one_record(rows, [[body(450)], [body(410)]])
    assert found["undecided_nearer"] == {"other": 1, "performer": 1}
    assert found["role"] == "uu"


def test_far_from_where_the_player_was_in_the_source_is_counted_apart() -> None:
    """A quarter of the body (500 px) is 125 px: 125 is not far, 126 is."""
    found = one_record([row(0), row(1)], [[body(425)], [body(426)]])
    assert found["role"] == "cc"
    assert found["off"] == "01"
    assert found["correct_off_reference"] == 1
    assert found["diffs"]["knee"][0] is not None
    assert found["diffs"]["knee"][1] is None


# ---- angles and coordinates ----------------------------------------------------------------------


@pytest.mark.parametrize("version", ["A1", "A2", "B2"])
def test_angles_against_the_source_frame_keep_their_side_in_every_version(version: str) -> None:
    """Criteria, keyframes: "Mirrored: x becomes 1 - x, the pictures themselves are not mirrored."
    The person's left stays left, and the trunk leans the same way."""
    given = engine(1, left_knee_angle=172.0, right_knee_angle=99.0, trunk_lean_image_plane=8.0)
    found = one_record([row(0)], [[body()]], given=given, version=version)
    assert found["diffs"]["knee"] == [[2.0, 1.0]]
    assert found["diffs"]["trunk"] == [[3.0]]
    assert found["possible"] == {"knee": 2, "hip": 0, "trunk": 1}
    assert found["coords"] == [[0.0] * 8]


def test_an_angle_difference_goes_the_short_way_round() -> None:
    sources = seen()
    sources["src"].angles["trunk_lean_image_plane"] = [179.0]
    given = engine(1, trunk_lean_image_plane=-179.0)
    made = pose([body()])
    found = judge.record_of(item(), "lite", "D", [row(0)], sources, made, given)
    assert found["diffs"]["trunk"] == [[2.0]]


def test_coordinates_are_shares_of_the_body_height_and_points_count_every_visible_frame() -> None:
    found = one_record([row(0), row(1)], [[body(310)], []])
    assert found["coords"] == [[0.02] * 8, None]
    # Knees and ankles: 4 on the correct frame; the lost frame stays in the denominator.
    assert found["points"] == [4, 8, 4, 4]


@pytest.mark.parametrize("flag", ["occluded", "truncated"])
def test_a_hidden_or_cut_performer_says_nothing_about_the_joints_a_region_costs(flag: str) -> None:
    found = one_record([row(0), row(1) | {flag: True}], [[body()], [body()]])
    assert found["points"] == [8, 8, 4, 4]


def test_the_evidence_counts_to_the_same_numbers() -> None:
    rows = [row(i) for i in range(12)]
    record = one_record(rows, [[body()]] * 7 + [[]] * 5) | {"choice": "box"}
    summary = judge.summarize([record], [], development=True) | {"cannot_be_drawn": []}
    made = json.loads(judge.written_short(judge.evidence([record], summary)))
    ((only,),) = made["clips"].values()
    found = dict(zip(made["columns"], only, strict=True))
    assert (found["role"], found["states"], found["choice"]) == ("7c5l", "12v", "box")
    assert found["accepted"] is record["clip"]["accepted"]
    ((name, shares),) = made["by_choice"].items()
    assert name.endswith("|box|D") and shares["role"]["correct_of_visible"]["n"] == 7


# ---- clip rules ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("wrong", "is_wrong"), [(0, False), (1, False), (2, True)])
def test_more_than_a_tenth_of_the_frames_with_one_pose(wrong: int, is_wrong: bool) -> None:
    role = "o" * wrong + "c" * (10 - wrong) + "l" * 30
    rules = judge.clip_rules(role, "1" * 10 + "0" * 30, True)
    assert (rules["wrong"], rules["right"]) == (is_wrong, not is_wrong)


@pytest.mark.parametrize(("on_other", "steady"), [(7, False), (8, True)])
def test_steadily_wrong_needs_eight_tenths_of_the_visible_frames(
    on_other: int, steady: bool
) -> None:
    role = "o" * on_other + "l" * (10 - on_other) + "a" * 5
    assert judge.clip_rules(role, "1" * len(role), True)["steadily_wrong"] is steady


def test_no_pose_is_neither_right_nor_wrong() -> None:
    rules = judge.clip_rules("llll", "0000", False)
    assert not rules["wrong"] and not rules["right"] and not rules["steadily_wrong"]


def test_accepted_through_other_frames_than_the_wrong_ones() -> None:
    rows = [row(at, other=BESIDE) for at in range(4)]
    frames = [[body()], [body()], [body(750)], [body(750)]]
    found = one_record(rows, frames, given=engine(4, angles="1100"))
    assert found["clip"]["wrong"] and found["clip"]["accepted"]
    counted = judge.same_set([found])
    assert counted["accepted_frames"] == {"correct": 2, "wrong": 0}
    assert counted["clips"]["wrong_accepted"]["n"] == 1
    method = judge.method2_of([found], "role")
    assert method["frames"]["wrong_subject_tracking"]["numerator"] == 2
    assert method["frames"]["wrong_subject_accepted"]["numerator"] == 0
    assert found["switches"] == {"role": 1, "match": 1}


def test_withheld_leaves_no_angle_and_nothing_measured_and_no_angle_difference() -> None:
    found = one_record([row(0)], [[body()]], withheld=True)
    assert found["angles"] == "0"
    assert not found["measured"] and not found["clip"]["accepted"]
    assert found["clip"]["right"] and found["role"] == "c"
    assert found["diffs"]["knee"] == [None] and found["coords"] == [None]


# ---- results on disk -----------------------------------------------------------------------------


def write_work(work: Path, results: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    (work / "closed" / "truth").mkdir(parents=True)
    (work / "closed" / "truth" / "clip.json").write_text(json.dumps(rows), encoding="utf-8")
    for variant, content in results.items():
        folder = work / "results" / "lite" / variant
        folder.mkdir(parents=True)
        (folder / "xy.json").write_text(json.dumps(content), encoding="utf-8")


def result(made: PoseSequence | None, error: str | None = None, **timings: float) -> dict[str, Any]:
    return {
        "pose": made.model_dump(mode="json") if made else None,
        "trace": [{"pts_ms": 0, "state": "s", "reason": "lost_target", "region": None}],
        "timings_ms": timings or None,
        "error": error,
    }


def test_b_is_a_with_everything_withheld_and_a_missing_or_failed_result_stays_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("numpy")  # the engine measures the angles
    rows = [row(0), row(1)]
    write_work(
        tmp_path,
        {
            "A": result(pose([body()], [body()]), total_ms=10),
            "D": result(None, "no_target"),
        },
        rows,
    )
    monkeypatch.setattr(judge, "check_clip", lambda _: {"withhold": True})
    records = judge.judge_clip(item(), "lite", tmp_path, "xy", seen(), None)
    by = {r["variant"]: r for r in records}
    assert sorted(by) == ["A", "B", "C", "D"]
    assert by["A"]["role"] == by["B"]["role"] == "cc"
    assert by["B"]["withheld"] and by["B"]["angles"] == "00" and not by["B"]["measured"]
    assert by["C"]["failed"] == "no result file"
    assert by["D"]["failed"] == "error no_target"
    assert by["C"]["role"] == by["D"]["role"] == by["D"]["match"] == "--"
    assert by["D"]["reasons"] == {"lost_target": 1}
    counted = {v: judge.same_set([r]) for v, r in by.items()}
    assert {v: c["role"]["correct_of_visible"]["of"] for v, c in counted.items()} == {
        v: 2 for v in "ABCD"
    }
    assert counted["D"]["role"]["left_out_of_visible"]["n"] == 2
    assert counted["D"]["clips"]["without_result"] == {"n": 1, "of": 1, "rate": 1.0}
    assert by["A"]["total_ms"] == 10


@pytest.mark.parametrize(
    ("made", "why"),
    [
        (pose([body()]), "1 frames for 2"),
        (pose([body()], [body()], model="full"), "pose of model full"),
    ],
)
def test_a_result_that_is_not_of_this_clip_is_refused(
    made: PoseSequence, why: str, tmp_path: Path
) -> None:
    write_work(tmp_path, {"A": result(made)}, [row(0), row(1)])
    found = judge.judge_clip(item(), "lite", tmp_path, "xy", seen(), None)[0]
    assert (found["failed"], found["role"]) == (why, "--")


def test_a_broken_result_file_is_listed_not_dropped(tmp_path: Path) -> None:
    write_work(tmp_path, {"A": {"pose": {"nothing": 1}}}, [row(0)])
    found = judge.judge_clip(item(), "lite", tmp_path, "xy", seen(), None)[0]
    assert found["failed"].startswith("unreadable result")


def test_time_of_a_clip_and_spreads() -> None:
    assert judge.milliseconds({"total_ms": 5, "pose": 3}) == 5
    assert judge.milliseconds({"decode": 2, "pose": 3}) == 5
    assert judge.milliseconds(None) is None and judge.milliseconds({}) is None
    assert judge.spread(range(1, 11)) == {"median": 5.5, "p90": 9, "p95": 10, "n": 10}
    assert judge.spread([])["median"] is None


# ---- the plan ------------------------------------------------------------------------------------


def plans() -> tuple[dict[str, Any], dict[str, Any]]:
    read = judge.read_json
    return read(select_clips.CRITERIA), read(subject_clips.CRITERIA)


def test_the_plan_gives_every_clip_its_set_and_whom_the_user_chose() -> None:
    new, old = plans()
    counted = judge.items(new, old, development=False)
    assert sum(i.set == "new" for i in counted) == 148
    assert sum(i.set == "p15" for i in counted) == 198 + 46 - sum(
        1 for c in subject_clips.plan(old) if c.group != "unchanged" and c.canvas is None
    )
    assert not any(i.set == "development" for i in counted)
    chosen = {i.scenario: i.chosen for i in counted if i.scenario in ("q01", "q03", "q05")}
    assert chosen == {"q01": "performer", "q03": "nobody", "q05": "other"}
    full = [i for i in counted if i.set == "new" and i.full]
    assert {(i.group, i.version) for i in full} == {
        (group, version) for group in ("one_person", "two_people") for version in ("A1", "B1")
    }
    only = judge.items(new, old, development=True)
    assert len(only) == 32 and {i.set for i in only} == {"development", "development_box"}


# ---- success and decision ------------------------------------------------------------------------


def rec(
    set_name: str,
    name: str,
    variant: str,
    role: str,
    *,
    group: str,
    performer: str = "x",
    scenario: str = "",
    accepted: bool = True,
    knee: float = 1.0,
    points: tuple[int, int] = (10, 10),
    ms: float = 100.0,
) -> dict[str, Any]:
    one = "".join("1" if c in "cuona" else "0" for c in role)
    return {
        "model": "lite",
        "set": set_name,
        "name": name,
        "variant": variant,
        "role": role,
        "match": role,
        "states": "v" * len(role),
        "large": "1" * len(role),
        "frames": len(role),
        "group": group,
        "performer": performer,
        "scenario": scenario,
        "failed": None,
        "clip": judge.clip_rules(role, one, accepted),
        "diffs": {"knee": [[knee]] * len(role)},
        "points": [*points, *points],
        "total_ms": ms * len(role) / 10,
    }


def passing() -> list[dict[str, Any]]:
    """In both sets and for both performers: A follows the other on one clip of two, D on none."""
    found = []
    for set_name, group in judge.K_SETS:
        for who in ("x", "y"):
            for variant in judge.VARIANTS:
                first = "o" * 10 if variant in "AB" else "c" * 10
                for name, role in (
                    (f"{set_name}-{who}-1", first),
                    (f"{set_name}-{who}-2", "c" * 10),
                ):
                    ms = 150.0 if variant == "D" else 100.0
                    found.append(
                        rec(set_name, name, variant, role, group=group, performer=who, ms=ms)
                    )
    for variant in judge.VARIANTS:
        found.append(
            rec("new", "alone", variant, "c" * 20, group="one_person", scenario="s01", ms=100.0)
        )
    return found


def change(
    records: list[dict[str, Any]],
    where: Callable[[dict[str, Any]], bool],
    role: str | None = None,
    **given: Any,
) -> list[dict[str, Any]]:
    """The records that ``where`` picks, made anew. A pattern of half the length is doubled."""
    made = []
    for r in records:
        if where(r):
            here = role or r["role"]
            if 2 * len(here) == len(r["role"]):
                here = "".join(c * 2 for c in here)
            keep = {
                "group": r["group"],
                "performer": r["performer"],
                "scenario": r["scenario"],
                "ms": r["total_ms"] * 10 / r["frames"],
                "knee": r["diffs"]["knee"][0][0],
            }
            r = rec(r["set"], r["name"], r["variant"], here, **(keep | given))
        made.append(r)
    return made


def longer(records: list[dict[str, Any]], name: str, frames: int) -> list[dict[str, Any]]:
    """That clip with more frames, the same for every variant: a clip has one truth."""
    return [
        change([r], lambda _: True, r["role"][0] * frames)[0] if r["name"] == name else r
        for r in records
    ]


def of(variant: str, *names: str) -> Callable[[dict[str, Any]], bool]:
    return lambda r: r["variant"] == variant and (not names or r["name"] in names)


def test_the_tiny_set_that_passes() -> None:
    success = judge.decide(passing())
    assert {name: rule["holds"] for name, rule in success["rules"].items()} == dict.fromkeys(
        success["rules"], True
    )
    assert success["decision"] == "PROMISING - NEEDS REAL-WORLD VALIDATION"
    assert success["rules"]["K1_wrong_accepted"]["sets"]["p15"] == {
        "A": 2,
        "B": 2,
        "D": 0,
        "holds": True,
    }
    assert success["rules"]["K7_cost"]["ratio"] == pytest.approx(1400 / 1000)
    assert success["by_refusing"] == []


FIRST = ("p15-x-1", "p15-y-1", "new-x-1", "new-y-1")
FAILING: list[tuple[str, Callable[[list[dict[str, Any]]], list[dict[str, Any]]]]] = [
    ("K1_wrong_accepted", lambda r: change(r, of("D", "p15-x-1"), "o" * 10)),
    # D has none, but so has B: not fewer than B.
    ("K1_wrong_accepted", lambda r: change(r, of("B", "p15-x-1", "p15-y-1"), "c" * 10)),
    ("K2_right_kept", lambda r: change(r, of("D"), "c" * 5 + "l" * 5)),
    (
        "K3_no_new_person",
        lambda r: change(longer(r, "new-x-1", 19), of("D", "new-x-1"), "c" * 18 + "o"),
    ),
    ("K4_one_person", lambda r: change(r, of("D", "alone"), "c" * 18 + "l" * 2)),
    ("K5_joints", lambda r: change(r, of("D"), knee=6.0)),
    ("K5_joints", lambda r: change(r, of("D"), knee=2.5)),
    ("K5_joints", lambda r: change(r, of("D"), points=(8, 10))),
    ("K6_steadily_wrong", lambda r: change(r, of("D", "new-x-1"), "o" * 10)),
    ("K7_cost", lambda r: change(r, of("D"), ms=201.0)),
    ("K8_both_performers", lambda r: change(r, of("A", "p15-y-1"), "c" * 10)),
]


@pytest.mark.parametrize(
    ("rule", "breaks"), FAILING, ids=[f"{n}-{i}" for i, (n, _) in enumerate(FAILING)]
)
def test_each_rule_fails_when_its_requirement_is_broken(
    rule: str, breaks: Callable[[list[dict[str, Any]]], list[dict[str, Any]]]
) -> None:
    success = judge.decide(breaks(passing()))
    assert success["rules"][rule]["holds"] is False
    promising = success["decision"] == "PROMISING - NEEDS REAL-WORLD VALIDATION"
    assert promising is (rule == "K7_cost")


@pytest.mark.parametrize(
    ("breaks", "rule"),
    [
        (lambda r: change(r, of("D"), "c" * 6 + "l" * 4), "K2_right_kept"),
        (
            lambda r: change(longer(r, "new-x-1", 20), of("D", "new-x-1"), "c" * 19 + "o"),
            "K3_no_new_person",
        ),
        (lambda r: change(r, of("D", "alone"), "c" * 19 + "l"), "K4_one_person"),
        (lambda r: change(r, of("D"), knee=2.0), "K5_joints"),
        (lambda r: change(r, of("D"), points=(9, 10)), "K5_joints"),
        (lambda r: change(r, of("D"), ms=200.0), "K7_cost"),
    ],
)
def test_the_limit_itself_is_inside(
    breaks: Callable[[list[dict[str, Any]]], list[dict[str, Any]]], rule: str
) -> None:
    records = breaks(passing())
    if rule == "K7_cost":
        records = change(records, of("A"), ms=100.0)
    assert judge.decide(records)["rules"][rule]["holds"] is True


@pytest.mark.parametrize(
    ("breaks", "decision"),
    [
        # As many wrong accepted clips as B in one set.
        (lambda r: change(r, of("D", "p15-x-1", "p15-y-1"), "o" * 10), "REJECT CURRENT APPROACH"),
        # Fewer right clips than A in both sets.
        (lambda r: change(r, of("D"), "l" * 10, accepted=False), "REJECT CURRENT APPROACH"),
        # Fewer in one set only.
        (
            lambda r: change(
                r, lambda x: x["variant"] == "D" and x["set"] == "p15", "l" * 10, accepted=False
            ),
            "INCONCLUSIVE - INSUFFICIENT DATA",
        ),
        (
            lambda r: change(longer(r, "new-x-1", 19), of("D", "new-x-1"), "c" * 18 + "o"),
            "INCONCLUSIVE - INSUFFICIENT DATA",
        ),
    ],
)
def test_the_decision_rule(
    breaks: Callable[[list[dict[str, Any]]], list[dict[str, Any]]], decision: str
) -> None:
    assert judge.decide(breaks(passing()))["decision"] == decision


def test_refusing_is_named() -> None:
    records = change(passing(), of("D"), "l" * 10, accepted=False)
    assert [found["set"] for found in judge.decide(records)["by_refusing"]] == ["p15", "new"]


def test_nothing_is_decided_over_clips_that_are_not_there() -> None:
    drawn = judge.decide(passing(), never_drawn=["one"])
    assert drawn["decision"] is None and drawn["not_decided_because"]
    without_p15 = [r for r in passing() if r["set"] != "p15"]
    found = judge.decide(without_p15)
    assert found["decision"] is None
    assert not found["rules"]["K1_wrong_accepted"]["holds"]
    nothing = judge.decide([])
    assert not any(rule["holds"] for rule in nothing["rules"].values())


def test_development_counts_only_and_prints_no_k_rule() -> None:
    record = one_record([row(0)], [[body()]], set="development")
    summary = judge.summarize([record], [], development=True)
    text = judge.table(summary)
    assert "success" not in summary
    assert "DECISION" not in text and "K1" not in text and "DEVELOPMENT" in text


def test_the_summary_keeps_wrong_choice_apart_and_shows_variants_side_by_side() -> None:
    rows = [row(at, other=BESIDE) for at in range(2)]
    chosen = one_record(
        rows, [[body(750)], [body(750)]], group="wrong_choice", scenario="q05", chosen="other"
    )
    normal = one_record([row(0)], [[body()]])
    summary = judge.summarize([chosen, normal], [], development=True)
    assert summary["wrong_choice"]["lite|q05|D"]["follows_the_chosen"] == judge.share(2, 2)
    assert "lite|new|group|two_people|D" in summary["cells"]
    assert not any("wrong_choice|performer" in key for key in summary["cells"])
    assert summary["cells"]["lite|new|two_people|performer|src|D"]["clips"] == 1


def test_prompt15_numbers_must_be_repeated() -> None:
    today = {"one_pose": 3, "on": {"performer": 3}, "truth": "right", "engine_measurements": 2}
    mine = {"set": "p15", "variant": "A", "name": "c1", "model": "lite", "failed": None}
    stored = {"clip": "c1", "model": "lite", "group": "distance", **today}
    assert judge.p15_repeat([mine | {"p15": today}], [stored])["repeats"]
    off = judge.p15_repeat([mine | {"p15": today | {"truth": "wrong"}}], [stored])
    assert not off["repeats"]
    assert [d["what"] for d in off["differences"]] == ["truth"]
    gone = judge.p15_repeat([], [stored])
    assert not gone["repeats"] and gone["differences"][0]["missing"] == "not drawn"


# ---- the judge writes new files only, and a fault of this machine is no result -------------------


@pytest.fixture
def judged(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """``main`` without the judging itself: what is tested is when and what it writes."""
    calls: list[int] = []

    def nothing(*_: object, **__: object) -> tuple[list[Any], list[str], list[str], list[str]]:
        calls.append(1)
        return [], [], [], []

    monkeypatch.setattr(judge, "judge_folders", nothing)
    monkeypatch.setattr(judge, "summarize", lambda *_, **__: {})
    monkeypatch.setattr(judge, "table", lambda _: "the table\n")
    monkeypatch.setattr(judge, "evidence", lambda *_: {})
    monkeypatch.setattr(judge, "written_short", lambda _: "the short form\n")
    return calls


@pytest.mark.parametrize(
    "there", ["out/records.jsonl", "out/summary.json", "out/table.txt", "evidence.json"]
)
def test_the_judge_replaces_no_file(tmp_path: Path, judged: list[int], there: str) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / there).write_text("of an earlier run", encoding="utf-8")
    argv = ["--work", str(tmp_path), "--out", str(tmp_path / "out")]

    with pytest.raises(SystemExit) as stopped:
        judge.main([*argv, "--evidence", str(tmp_path / "evidence.json")])

    assert (stopped.value.code, judged) == (2, [])
    assert (tmp_path / there).read_text(encoding="utf-8") == "of an earlier run"


@pytest.mark.parametrize(
    "extra",
    [
        ["--evidence", "no-such-folder/e.json"],
        ["--evidence", "out/summary.json"],
        ["--out", "a-file"],
        ["--out", "a-file/below"],
    ],
)
def test_the_judge_says_before_the_run_what_it_cannot_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, judged: list[int], extra: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a-file").write_text("", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        judge.main(["--work", "work", "--out", "out", *extra])

    assert (stopped.value.code, judged) == (2, [])


def test_new_files_of_the_judge_are_written_as_before(tmp_path: Path, judged: list[int]) -> None:
    out = tmp_path / "out"
    argv = ["--work", str(tmp_path), "--out", str(out), "--evidence", str(out / "short.json")]

    assert judge.main(argv) == 0

    assert judged == [1]
    assert (out / "records.jsonl").read_bytes() == b""
    assert (out / "table.txt").read_text(encoding="utf-8").startswith("the table\n")
    assert (out / "short.json").read_bytes() == b"the short form\n"


def test_an_engine_that_cannot_be_imported_stops_the_judge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not ``failed`` for each clip: the machine is at fault, so there is no table at all."""

    def missing(*_: object) -> None:
        raise ImportError("no engine here")

    monkeypatch.setattr(judge, "engine_of", missing)
    rows = [row(0), row(1)]
    made = pose([body()], [body()])
    write_work(tmp_path, {"A": result(made)}, rows)

    with pytest.raises(ImportError, match="no engine here"):
        judge.judge_clip(item(), "lite", tmp_path, "xy", seen(), None)
