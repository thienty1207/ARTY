"""Judges the numbers of a kick benchmark against the criteria register, every level and every case
(W38: a round of Prompt 18 left a level out and nothing noticed).

The register is tests/evidence/SPEC-003/phases/prompt19-criteria.json. Standard library only.

    report = judge(register, results)          # or: python -m tests.support.kick_levels IN OUT

``results`` holds the numbers of one group of people (develop and kept back are judged apart)::

    {
     "version 1": [row, ...],
     "version 2": [row, ...],
     "candidate": [row, ...],
     "earlier_tests": {"passed": 120, "failed": 0,           # L6
                       "changed_expectations": [{"test": "...", "why": "..."}]},
    }

A **row** is one case. Its keys are ``set`` and the case keys of that set, then ``clips`` (the
number of clips behind it, an int) and its quantities. A quantity is what
``research_data.over_people`` returns, ``{"people", "without_a_value", "mean", "median"}``; write
it with ``digits=6``, so that no level is met by rounding.

``set``             case keys                           quantities
``kicks``           view, fps, foot, mark (-2 to 2)     mark -2 to 2: side_wrong
                                                        mark 0 besides: side_right, side_unknown,
                                                        swing, neither, error_ms, approach,
                                                        preparation, follow_through,
                                                        why_no_swing
``kicks_pooled``    foot                                turn_far
``other_movements`` movement, view, fps, foot           called_a_kick, with_a_swing, why_no_swing
``mark_elsewhere``  view, fps, foot                     called_a_kick

``view`` is side, diagonal or front; ``fps`` 30 or 60; ``foot`` none, same or other; ``movement``
one of the register's. ``neither`` is the share of the clear kicks without a swing and without a
follow-through. ``error_ms`` is, per person, the median absolute error of the turn (the median over
people is judged). ``turn_far`` is, per person, the share of the kicks with a swing whose turn is
more than 100 ms off, marks -2 to 2, views and rates together. ``why_no_swing`` is
``{reason: mean share}`` without "swing given". Every version runs the same clips: a case whose
``clips`` differ between a version and the candidate makes the whole incomplete.

Where a level names no foot, it is judged with the foot of the kicking leg (``same``), the base
condition of the criteria. Shares are compared after rounding the excess over the limit to 5
decimals (0.001 points), so that 0.15 - 0.10 is not above 0.05; a limit of 0 allows nothing at all.

The verdict of a case is pass, fail, not_enough_people (fewer than 5, not a pass), reported (a
number without a level) or missing. The verdict of the whole is ``incomplete`` when anything that
the register or this file demands is not there, else ``fail`` unless every case passes, else
``pass``.
"""

import itertools
import json
import math
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from statistics import fmean
from typing import Any, cast

from tests.support.research_data import EVIDENCE, LEAST_PEOPLE

VERSIONS = ("version 1", "version 2", "candidate")
CASES: dict[str, tuple[Any, ...]] = {
    "movement": ("run_faster", "run_slower", "turn_180", "cut_90", "jump"),
    "view": ("side", "diagonal", "front"),
    "fps": (30, 60),
    "foot": ("none", "same", "other"),
}
"""What the register demanded when this was written. It may demand more, never less."""
MARKS = (-2, -1, 0, 1, 2)
PHASES = ("approach", "preparation", "swing", "follow_through")
KEYS = {
    "kicks": ("view", "fps", "foot", "mark"),
    "kicks_pooled": ("foot",),
    "other_movements": ("movement", "view", "fps", "foot"),
    "mark_elsewhere": ("view", "fps", "foot"),
}
ROUND = 5
NOT_SIDE = "view without side"


@dataclass(frozen=True)
class Rule:
    dims: tuple[str, ...]
    """The ``cases`` of the register, as this rule is written for them."""
    rows: str
    quantity: str
    kind: str
    """at_most, at_least, rise (over version 1), not_below (version 1), drop (below foot same)."""
    limit: float
    fixed: Mapping[str, Any] = field(default_factory=dict[str, Any])
    stat: str = "mean"
    marks: bool = False
    """Every one of ``MARKS`` is a case of its own."""


_ALL = ("movement", "view", "fps", "foot")
_KICK = ("view", "fps", "foot")
_RIGHT = {"mark": 0, "foot": "same"}

RULES: dict[str, Rule] = {
    "FP-ABS": Rule(_ALL, "other_movements", "called_a_kick", "at_most", 0.10),
    "FP-REG-KICK": Rule(_ALL, "other_movements", "called_a_kick", "rise", 0.05),
    "FP-REG-SWING": Rule(_ALL, "other_movements", "with_a_swing", "rise", 0.05),
    "SIDE-RIGHT": Rule(_KICK, "kicks", "side_right", "at_least", 0.95, {"mark": 0}),
    "SIDE-WRONG": Rule(_KICK, "kicks", "side_wrong", "at_most", 0.0, marks=True),
    "FOOT-MISMATCH": Rule(
        ("view", "fps"), "kicks", "swing", "drop", 0.05, {"mark": 0, "foot": "other"}
    ),
    "L1": Rule(("fps", "foot"), "kicks", "swing", "at_least", 0.80, {"mark": 0, "view": "side"}),
    "L2": Rule((NOT_SIDE, "fps"), "kicks", "swing", "not_below", 0.0, _RIGHT),
    "L3": Rule(("view", "fps"), "kicks", "error_ms", "at_most", 33.0, _RIGHT, stat="median"),
    "L4": Rule((), "kicks_pooled", "turn_far", "at_most", 0.05, {"foot": "same"}),
    "L5": Rule(
        ("movement", "view", "fps"),
        "other_movements",
        "called_a_kick",
        "rise",
        0.05,
        {"foot": "none"},
    ),
    "MARK-ELSEWHERE": Rule(
        ("view", "fps"), "mark_elsewhere", "called_a_kick", "at_most", 0.10, {"foot": "same"}
    ),
    "FN": Rule(_KICK, "kicks", "neither", "at_most", 0.10, {"mark": 0}),
}
TESTS_RULE = "L6"
"""The only level that is not a number over people."""

type Key = tuple[Any, ...]
type Table = dict[Key, Mapping[str, Any]]


def _key(rows: str, case: Mapping[str, Any]) -> Key:
    return (rows, *(case.get(name) for name in KEYS[rows]))


def _table(rows: Any, version: str, missing: list[str]) -> Table:
    found: Table = {}
    if not isinstance(rows, list) or not rows:
        missing.append(f"{version}: no rows")
        return found
    for row in cast("list[dict[str, Any]]", rows):
        if row.get("set") not in KEYS:
            missing.append(f"{version}: a row of an unknown set {row.get('set')!r}")
            continue
        key = _key(row["set"], row)
        if key in found:
            missing.append(f"{version}: two rows for {key}")
        found[key] = row
    return found


def _number(row: Mapping[str, Any] | None, quantity: str, stat: str) -> tuple[str, Any, Any]:
    """(ok, few or missing; the value; the people)."""
    found = None if row is None else row.get(quantity)
    if not isinstance(found, Mapping):
        return "missing", None, None
    share = cast("Mapping[str, Any]", found)
    people, value = share.get("people"), share.get(stat)
    if type(people) is not int or people < 0:
        return "missing", None, None
    if people < LEAST_PEOPLE:
        return "few", None, people
    if not isinstance(value, int | float) or not math.isfinite(value) or value < 0:
        return "missing", None, people  # a number that 5 people have cannot be absent
    if quantity != "error_ms" and value > 1:
        return "missing", None, people
    return "ok", float(value), people


def _values(register: Mapping[str, Any], dim: str, missing: list[str]) -> list[Any]:
    name = "view" if dim == NOT_SIDE else dim
    values = list(register.get("cases", {}).get(name, []))
    if lost := [value for value in CASES[name] if value not in values]:
        missing.append(f"the register no longer demands {name} {lost}")
        values += lost
    return [value for value in values if dim != NOT_SIDE or value != "side"]


def _cases(register: Mapping[str, Any], rule: Rule, missing: list[str]) -> Iterator[dict[str, Any]]:
    dims = [(d, _values(register, d, missing)) for d in rule.dims]
    if rule.marks:
        dims.append(("mark", list(MARKS)))
    names = ["view" if d == NOT_SIDE else d for d, _ in dims]
    for combination in itertools.product(*(values for _, values in dims)):
        yield dict(rule.fixed) | dict(zip(names, combination, strict=True))


def _one_case(
    rule: Rule, case: Mapping[str, Any], tables: Mapping[str, Table]
) -> tuple[str, dict[str, Any]]:
    def read(version: str, **changes: Any) -> tuple[str, Any, Any]:
        row = tables[version].get(_key(rule.rows, {**case, **changes}))
        return _number(row, rule.quantity, rule.stat)

    state, value, people = read("candidate")
    told: dict[str, Any] = {"case": dict(case), "value": value, "people": people}
    states = [state]
    base = None
    if rule.kind in ("rise", "not_below"):
        state, base, told["version_1_people"] = read("version 1")
        told["version_1"] = base
        states.append(state)
    elif rule.kind == "drop":
        state, base, _ = read("candidate", foot="same")
        told["foot_same"] = base
        states.append(state)
    if "missing" in states:
        return "missing", told
    if "few" in states:
        return "not_enough_people", told
    if rule.quantity == "neither" and case.get("view") == "front":
        return "reported", told
    told["limit"] = rule.limit
    excess = {
        "at_most": lambda: value - rule.limit,
        "at_least": lambda: rule.limit - value,
        "rise": lambda: value - base - rule.limit,
        "not_below": lambda: base - value,
        "drop": lambda: base - value - rule.limit,
    }[rule.kind]()
    if not (rule.kind == "at_most" and rule.limit == 0):
        excess = round(excess, ROUND)
    return ("pass" if excess <= 0 else "fail"), told


def _level(verdicts: Sequence[str]) -> str:
    if not verdicts or "missing" in verdicts:
        return "incomplete"
    for worst in ("fail", "not_enough_people"):
        if worst in verdicts:
            return worst
    return "pass"


def _earlier_tests(found: Any) -> dict[str, Any]:
    told: dict[str, Any] = {"verdict": "incomplete", "cases": []}
    if not isinstance(found, Mapping):
        return told
    ran = cast("Mapping[str, Any]", found)
    passed, failed = ran.get("passed"), ran.get("failed")
    changed = ran.get("changed_expectations")
    if type(passed) is not int or type(failed) is not int or not isinstance(changed, list):
        return told
    explained = all(
        one.get("test") and str(one.get("why", "")).strip()
        for one in cast("list[Mapping[str, Any]]", changed)
    )
    told["verdict"] = "pass" if passed > 0 and failed == 0 and explained else "fail"
    told["cases"] = [dict(ran)]
    return told


def _mean(values: Sequence[float]) -> float | None:
    return round(fmean(values), 6) if values else None


def _overview(register: Mapping[str, Any], table: Table, missing: list[str]) -> dict[str, Any]:
    """What ``every_report_gives`` names, for one version, by the foot that was given. A number is
    the mean of the cases that have one; ``cases_without_a_number`` counts the others."""
    ignored: list[str] = []  # the register's own faults are said by the levels
    values = {name: _values(register, name, ignored) for name in CASES}
    people: list[int] = []
    clips = {"kicks": 0, "other_movements": 0, "mark_elsewhere": 0}
    found: dict[str, Any] = {}
    for foot in values["foot"]:
        shares: dict[str, list[float]] = {}
        reasons: dict[str, list[dict[str, float]]] = {"kicks": [], "other_movements": []}
        without = 0
        for rows, wanted in (
            ("kicks", (*PHASES, "neither", "side_unknown")),
            ("other_movements", ("called_a_kick", "with_a_swing")),
            ("mark_elsewhere", ()),
        ):
            if rows == "mark_elsewhere" and foot != "same":
                continue
            names = [n for n in KEYS[rows] if n not in ("foot", "mark")]
            for combination in itertools.product(*(values[n] for n in names)):
                case = dict(zip(names, combination, strict=True)) | {"foot": foot, "mark": 0}
                row = table.get(_key(rows, case))
                if row is None or type(row.get("clips")) is not int:
                    missing.append(f"no row or no clips: {_key(rows, case)}")
                    continue
                if foot == "same":
                    clips[rows] += row["clips"]
                for quantity in wanted:
                    state, value, known = _number(row, quantity, "mean")
                    if state == "missing":
                        missing.append(f"no {quantity}: {_key(rows, case)}")
                    elif state == "few":
                        without += 1
                    else:
                        people.append(known)
                        shares.setdefault(quantity, []).append(value)
                if rows in reasons:
                    why = row.get("why_no_swing")
                    if not isinstance(why, Mapping):
                        missing.append(f"no why_no_swing: {_key(rows, case)}")
                    else:
                        given = cast("Mapping[str, float | None]", why)
                        reasons[rows].append({k: v for k, v in given.items() if v is not None})
        found[foot] = {
            "false_positives": {
                q: _mean(shares.get(q, [])) for q in ("called_a_kick", "with_a_swing")
            },
            "false_negatives": _mean(shares.get("neither", [])),
            "coverage": {phase: _mean(shares.get(phase, [])) for phase in PHASES},
            "unknown": {
                "side": _mean(shares.get("side_unknown", [])),
                "swing_of_a_kick": _mean([1 - v for v in shares.get("swing", [])]),
                "why_no_swing": {
                    rows: {
                        reason: _mean([one.get(reason, 0.0) for one in each])
                        for reason in sorted({r for one in each for r in one})
                    }
                    for rows, each in reasons.items()
                },
            },
            "cases_without_a_number": without,
        }
    return {
        "by_foot": found,
        "people": {"fewest": min(people, default=0), "most": max(people, default=0)},
        "clips": clips,
    }


def judge(register: Mapping[str, Any], results: Mapping[str, Any]) -> dict[str, Any]:
    missing: list[str] = []
    registered: Mapping[str, Any] = register.get("register", {})
    rules = [*RULES, TESTS_RULE]
    missing += [f"{name}: no rule here" for name in registered if name not in rules]
    missing += [f"{name}: not in the register" for name in rules if name not in registered]
    tables = {v: _table(results.get(v), v, missing) for v in VERSIONS}
    for version in VERSIONS[:-1]:
        for key, row in tables[version].items():
            mine = tables["candidate"].get(key)
            if mine is not None and mine.get("clips") != row.get("clips"):
                missing.append(f"{version} and the candidate ran different clips for {key}")
    levels: dict[str, Any] = {}
    for name in registered:
        if name == TESTS_RULE:
            levels[name] = _earlier_tests(results.get("earlier_tests"))
        elif name in RULES:
            rule = RULES[name]
            if tuple(registered[name].get("cases", ())) != rule.dims:
                missing.append(
                    f"{name}: the register's cases are {registered[name].get('cases')}, "
                    f"the rule is written for {list(rule.dims)}"
                )
            cases: list[dict[str, Any]] = []
            for case in _cases(register, rule, missing):
                verdict, told = _one_case(rule, case, tables)
                cases.append({"verdict": verdict, **told})
                if verdict == "missing":
                    missing.append(f"{name}: no number for {case}")
            levels[name] = {"verdict": _level([c["verdict"] for c in cases]), "cases": cases}
        else:
            levels[name] = {"verdict": "incomplete", "cases": []}
        if levels[name]["verdict"] == "incomplete":
            missing.append(f"{name}: incomplete")
    given = {v: _overview(register, tables[v], missing) for v in VERSIONS}
    if missing:
        verdict = "incomplete"
    elif any(level["verdict"] != "pass" for level in levels.values()):
        verdict = "fail"
    else:
        verdict = "pass"
    order = [n.strip() for n in str(register.get("order_of_weight", "")).split(".")[0].split(",")]
    failed = [n for n, level in levels.items() if level["verdict"] != "pass"]
    return {
        "schema": "arty.kick_levels_report/1",
        "verdict": verdict,
        "failed_levels": sorted(failed, key=lambda n: order.index(n) if n in order else len(order)),
        "missing": list(dict.fromkeys(missing)),
        "levels": levels,
        "every_report_gives": given,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """IN is a file with ``results`` (see above), OUT a new file for the report."""
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 2:
        raise SystemExit("usage: python -m tests.support.kick_levels RESULTS.json REPORT.json")
    register = EVIDENCE / "phases/prompt19-criteria.json"
    report = judge(
        json.loads(register.read_text(encoding="utf-8")),
        json.loads(Path(args[0]).read_text(encoding="utf-8")),
    )
    with Path(args[1]).open("x", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(report, indent=1) + "\n")
    print(f"{report['verdict']}; not passed: {', '.join(report['failed_levels']) or 'none'}")
    for sentence in report["missing"][:20]:
        print(f"  missing: {sentence}")
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
