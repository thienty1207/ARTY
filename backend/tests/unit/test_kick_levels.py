"""The judge of the kick criteria register: nothing that is registered can be left out unnoticed.
Every number here is invented; the expectations come from the words of the register."""

import copy
import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from tests.support import kick_levels as k
from tests.support.research_data import EVIDENCE, over_people

REGISTER = json.loads((EVIDENCE / "phases/prompt19-criteria.json").read_text(encoding="utf-8"))
REGISTERED_2027_01_01 = (
    "FP-ABS",
    "FP-REG-KICK",
    "FP-REG-SWING",
    "SIDE-RIGHT",
    "SIDE-WRONG",
    "FOOT-MISMATCH",
    "L1",
    "L2",
    "L3",
    "L4",
    "L5",
    "L6",
    "MARK-ELSEWHERE",
    "FN",
)
MOVEMENTS = ("run_faster", "run_slower", "turn_180", "cut_90", "jump")
VIEWS, RATES, FEET = ("side", "diagonal", "front"), (30, 60), ("none", "same", "other")


def share(value: float, people: int = 5) -> dict[str, Any]:
    return over_people([value] * people, 6)


def rows() -> list[dict[str, Any]]:
    """A table of one version that meets every level."""
    good = {"swing": 0.9, "neither": 0.05, "side_right": 1.0, "side_unknown": 0.0}
    good |= {"approach": 0.4, "preparation": 0.8, "follow_through": 0.8}
    found: list[dict[str, Any]] = []
    for view, fps, foot, mark in itertools.product(VIEWS, RATES, FEET, (-2, -1, 0, 1, 2)):
        row: dict[str, Any] = {"set": "kicks", "view": view, "fps": fps, "foot": foot, "mark": mark}
        row |= {"clips": 60, "side_wrong": share(0.0)}
        if mark == 0:
            row |= {name: share(value) for name, value in good.items()}
            row |= {"error_ms": share(20.0), "why_no_swing": {"no_turn_seen": 0.1}}
        found.append(row)
    for movement, view, fps, foot in itertools.product(MOVEMENTS, VIEWS, RATES, FEET):
        row = {"set": "other_movements", "movement": movement, "view": view, "fps": fps}
        row |= {"foot": foot, "clips": 60, "why_no_swing": {"no_turn_seen": 0.95}}
        found.append(row | {"called_a_kick": share(0.04), "with_a_swing": share(0.02)})
    for view, fps, foot in itertools.product(VIEWS, RATES, FEET):
        row = {"set": "mark_elsewhere", "view": view, "fps": fps, "foot": foot, "clips": 60}
        found.append(row | {"called_a_kick": share(0.0)})
    found.append({"set": "kicks_pooled", "foot": "same", "turn_far": share(0.01)})
    return found


def results() -> dict[str, Any]:
    return {
        **{version: rows() for version in ("version 1", "version 2", "candidate")},
        "earlier_tests": {"passed": 100, "failed": 0, "changed_expectations": []},
    }


def pick(given: dict[str, Any], version: str, **wanted: Any) -> list[dict[str, Any]]:
    found = [r for r in given[version] if all(r.get(n) == v for n, v in wanted.items())]
    assert found
    return found


def set_to(given: dict[str, Any], version: str, quantity: str, value: float, **wanted: Any) -> None:
    for row in pick(given, version, **wanted):
        row[quantity] = share(value)


def verdicts(report: dict[str, Any], level: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for case in report["levels"][level]["cases"]:
        found[case["verdict"]] = found.get(case["verdict"], 0) + 1
    return found


def test_numbers_that_meet_every_level_pass_and_every_case_is_there() -> None:
    report = k.judge(REGISTER, results())
    assert (report["verdict"], report["missing"], report["failed_levels"]) == ("pass", [], [])
    # Counted by hand from the register: 5 movements x 3 views x 2 rates x 3 feet = 90, and so on.
    counted = {name: len(level["cases"]) for name, level in report["levels"].items()}
    assert counted == {
        "FP-ABS": 90,
        "FP-REG-KICK": 90,
        "FP-REG-SWING": 90,
        "SIDE-RIGHT": 18,
        "SIDE-WRONG": 90,  # 18 cases at each of 5 marks
        "FOOT-MISMATCH": 6,
        "L1": 6,
        "L2": 4,
        "L3": 6,
        "L4": 1,
        "L5": 30,
        "L6": 1,
        "MARK-ELSEWHERE": 6,
        "FN": 18,
    }
    assert verdicts(report, "FN") == {"pass": 12, "reported": 6}  # the front has no level


def test_the_ids_of_1_january_2027_are_still_registered_and_each_has_a_rule() -> None:
    assert set(REGISTERED_2027_01_01) <= set(REGISTER["register"])
    assert set(REGISTER["register"]) <= set(k.RULES) | {"L6"}
    assert set(MOVEMENTS) <= set(REGISTER["cases"]["movement"])
    assert set(VIEWS) <= set(REGISTER["cases"]["view"])
    assert set(RATES) <= set(REGISTER["cases"]["fps"])
    assert set(FEET) <= set(REGISTER["cases"]["foot"])


@pytest.mark.parametrize("level", REGISTERED_2027_01_01)
def test_a_level_that_is_taken_out_of_the_register_is_incomplete(level: str) -> None:
    register = copy.deepcopy(REGISTER)
    del register["register"][level]
    assert k.judge(register, results())["verdict"] == "incomplete"


def test_a_level_without_a_rule_is_incomplete() -> None:
    register = copy.deepcopy(REGISTER)
    register["register"]["NEW"] = {"level": "something", "cases": []}
    report = k.judge(register, results())
    assert report["verdict"] == "incomplete"
    assert "NEW: no rule here" in report["missing"]


def demanded(version: str, row: dict[str, Any]) -> bool:
    """By the words of the register: the levels judge the candidate, with its five marks and the
    one number of L4; version 1 and version 2 owe what every report gives, with the right mark."""
    if row["set"] == "mark_elsewhere":
        return row["foot"] == "same"
    if version == "candidate":
        return True
    return row["set"] == "other_movements" or row.get("mark") == 0


def test_every_row_that_is_demanded_is_needed() -> None:
    whole = results()
    for version in ("version 1", "version 2", "candidate"):
        for at, row in enumerate(whole[version]):
            if demanded(version, row):
                fewer = whole | {version: whole[version][:at] + whole[version][at + 1 :]}
                assert k.judge(REGISTER, fewer)["verdict"] == "incomplete", (version, row)


def test_every_quantity_of_a_row_is_needed() -> None:
    for row in rows():
        if not demanded("candidate", row):
            continue
        for quantity in set(row) - {*k.KEYS[row["set"]], "set", "clips"}:
            if quantity == "error_ms" and row["foot"] != "same":
                continue  # L3 names no foot and is judged with the foot of the kicking leg
            given = results()
            key = {name: row[name] for name in (*k.KEYS[row["set"]], "set")}
            del pick(given, "candidate", **key)[0][quantity]
            assert k.judge(REGISTER, given)["verdict"] == "incomplete", (key, quantity)


@pytest.mark.parametrize("version", ["version 1", "version 2"])
def test_versions_that_did_not_run_the_same_clips_are_not_compared(version: str) -> None:
    given = results()
    pick(given, version, set="other_movements")[0]["clips"] = 59
    assert k.judge(REGISTER, given)["verdict"] == "incomplete"


@pytest.mark.parametrize("foot", FEET)
def test_a_foot_condition_that_was_not_run_is_incomplete(foot: str) -> None:
    given = results()
    given["candidate"] = [r for r in given["candidate"] if r.get("foot") != foot]
    assert k.judge(REGISTER, given)["verdict"] == "incomplete"


@pytest.mark.parametrize(
    ("dimension", "value"), [("foot", "other"), ("movement", "jump"), ("fps", 60)]
)
def test_the_register_cannot_demand_less(dimension: str, value: Any) -> None:
    register = copy.deepcopy(REGISTER)
    register["cases"][dimension].remove(value)
    given = results()
    for version in ("version 1", "version 2", "candidate"):
        given[version] = [r for r in given[version] if r.get(dimension) != value]
    assert k.judge(register, given)["verdict"] == "incomplete"


def test_a_level_cannot_drop_one_of_its_case_keys() -> None:
    register = copy.deepcopy(REGISTER)
    register["register"]["FP-ABS"]["cases"] = ["movement", "view", "fps"]
    assert k.judge(register, results())["verdict"] == "incomplete"


def test_a_version_or_the_earlier_tests_that_are_not_there_are_incomplete() -> None:
    for name in ("version 1", "version 2", "candidate", "earlier_tests"):
        given = results()
        del given[name]
        assert k.judge(REGISTER, given)["verdict"] == "incomplete", name


def test_two_rows_for_one_case_contradict_each_other() -> None:
    given = results()
    given["candidate"].append(copy.deepcopy(given["candidate"][0]))
    assert k.judge(REGISTER, given)["verdict"] == "incomplete"


def test_round_2_of_prompt_18_would_have_failed() -> None:
    """With the foot given the share of wrongly called kicks rose by 37 points; without a foot it
    stayed. The level that round kept (L5, no foot) passes; the one it dropped does not."""
    given = results()
    set_to(given, "candidate", "called_a_kick", 0.41, set="other_movements", foot="same")
    report = k.judge(REGISTER, given)
    assert report["verdict"] == "fail"
    assert report["levels"]["L5"]["verdict"] == "pass"
    assert verdicts(report, "FP-REG-KICK") == {"pass": 60, "fail": 30}
    first = next(c for c in report["levels"]["FP-REG-KICK"]["cases"] if c["verdict"] == "fail")
    assert (first["value"], first["version_1"], first["limit"]) == (0.41, 0.04, 0.05)
    assert first["case"]["foot"] == "same"
    assert report["failed_levels"] == ["FP-ABS", "FP-REG-KICK"]  # the order of weight


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [(0.10, 0.15, "pass"), (1 / 12, 2 / 15, "pass"), (0.10, 0.150006, "fail")],
)
def test_five_points_more_is_allowed_and_not_failed_by_noise(
    before: float, after: float, expected: str
) -> None:
    given = results()
    where: dict[str, Any] = {"set": "other_movements", "movement": "jump", "foot": "none"}
    set_to(given, "version 1", "with_a_swing", before, **where)
    set_to(given, "candidate", "with_a_swing", after, **where)
    assert k.judge(REGISTER, given)["levels"]["FP-REG-SWING"]["verdict"] == expected


@pytest.mark.parametrize(
    ("level", "quantity", "where", "good", "bad"),
    [
        ("FP-ABS", "called_a_kick", {"set": "other_movements"}, 0.10, 0.101),
        ("SIDE-RIGHT", "side_right", {"set": "kicks", "mark": 0}, 0.95, 0.949),
        ("SIDE-WRONG", "side_wrong", {"set": "kicks", "mark": -2}, 0.0, 0.000001),
        ("FOOT-MISMATCH", "swing", {"set": "kicks", "mark": 0, "foot": "other"}, 0.85, 0.849),
        ("L1", "swing", {"set": "kicks", "mark": 0, "view": "side"}, 0.80, 0.799),
        ("L2", "swing", {"set": "kicks", "mark": 0, "view": "front", "foot": "same"}, 0.9, 0.89),
        ("L3", "error_ms", {"set": "kicks", "mark": 0}, 33.0, 33.1),
        ("L4", "turn_far", {"set": "kicks_pooled"}, 0.05, 0.051),
        ("MARK-ELSEWHERE", "called_a_kick", {"set": "mark_elsewhere"}, 0.10, 0.101),
        ("FN", "neither", {"set": "kicks", "mark": 0, "view": "diagonal"}, 0.10, 0.101),
    ],
)
def test_each_limit(
    level: str, quantity: str, where: dict[str, Any], good: float, bad: float
) -> None:
    for value, expected in ((good, "pass"), (bad, "fail")):
        given = results()
        set_to(given, "candidate", quantity, value, **where)
        assert k.judge(REGISTER, given)["levels"][level]["verdict"] == expected, value


@pytest.mark.parametrize("version", ["version 1", "candidate"])
def test_four_people_are_not_a_number_and_not_a_pass(version: str) -> None:
    given = results()
    pick(given, version, set="other_movements")[0]["called_a_kick"] = share(0.0, people=4)
    report = k.judge(REGISTER, given)
    assert report["verdict"] == "fail"
    assert report["levels"]["FP-REG-KICK"]["verdict"] == "not_enough_people"


@pytest.mark.parametrize("bad", [None, float("nan"), -0.1, 1.5])
def test_five_people_with_a_number_that_cannot_be_are_incomplete(bad: float | None) -> None:
    given = results()
    pick(given, "candidate", set="other_movements")[0]["called_a_kick"]["mean"] = bad
    assert k.judge(REGISTER, given)["verdict"] == "incomplete"


@pytest.mark.parametrize(
    "found",
    [
        {"passed": 99, "failed": 1, "changed_expectations": []},
        {"passed": 0, "failed": 0, "changed_expectations": []},
        {"passed": 99, "failed": 0, "changed_expectations": [{"test": "a", "why": " "}]},
    ],
)
def test_an_earlier_test_that_fails_or_changed_without_a_reason(found: dict[str, Any]) -> None:
    report = k.judge(REGISTER, results() | {"earlier_tests": found})
    assert (report["verdict"], report["levels"]["L6"]["verdict"]) == ("fail", "fail")


def test_the_overview_gives_what_every_report_gives_for_each_version() -> None:
    given = results()
    set_to(given, "version 2", "neither", 0.25, set="kicks", mark=0, foot="none")
    report = k.judge(REGISTER, given)
    assert set(report["every_report_gives"]) == {"version 1", "version 2", "candidate"}
    told = report["every_report_gives"]["version 2"]
    assert told["people"] == {"fewest": 5, "most": 5}
    # Rows of one foot: 6 of kicks, 30 of other movements, 6 with the mark elsewhere; 60 each.
    assert told["clips"] == {"kicks": 360, "other_movements": 1800, "mark_elsewhere": 360}
    none = told["by_foot"]["none"]
    assert none["false_negatives"] == 0.25
    assert none["false_positives"] == {"called_a_kick": 0.04, "with_a_swing": 0.02}
    assert none["coverage"]["swing"] == 0.9
    assert none["unknown"]["swing_of_a_kick"] == pytest.approx(0.1)
    assert none["unknown"]["why_no_swing"]["other_movements"] == {"no_turn_seen": 0.95}


def test_the_command_writes_a_new_report_and_replaces_none(tmp_path: Path) -> None:
    given, out = tmp_path / "in.json", tmp_path / "out.json"
    given.write_text(json.dumps(results()), encoding="utf-8")
    assert k.main([str(given), str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["verdict"] == "pass"
    with pytest.raises(FileExistsError):
        k.main([str(given), str(out)])
