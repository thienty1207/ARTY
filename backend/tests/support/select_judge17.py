"""The judge of prompt17-criteria.json (schema 2) and the step in which the simulated user chooses
again. The judge of schema 1 is ``select_judge`` and stays as it is; what is the same is imported.

From backend/ (WORK was made by ``select_clips``, FOLDER by ``select_run --results``):

  uv run --offline --with "numpy==2.5.5" python -m tests.support.select_judge17 again \
      --work WORK --results FOLDER --number 2|3
  uv run --offline --with "numpy==2.5.5" python -m tests.support.select_judge17 judge \
      --work WORK [--work WORK2] --set final17 p15 confirm --results FOLDER \
      [--results-r FOLDER2 FOLDER3] --out FILE [--evidence FILE] [--variants R]

FOLDER is round 1 (A, D, maybe R), FOLDER2 the run of R after ``again --number 2``, FOLDER3 the run
after ``again --number 3``. ``again`` writes down in WORK/closed which folder it read for which
choice, so that R is never taken from a run that was made before the choice existed.

A result of ``select_run --fewer-looks`` is judged on the pictures that it looked at; its record
says how many were decoded and looked at. ``--variants`` is for a run that has not all three.

No output is ever replaced. A rule is ``holds`` (True), FAILS (False) or not run (None): it is not
run when a set or a result that it needs is not there, unless what is there already breaks it.
"""

import argparse
import json
import math
import os
import textwrap
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.modules.pose.domain import PoseFrame, PoseSequence
from app.modules.pose.landmarks import INDEX
from app.tools import performer as method2
from app.tools.private_data import is_protected

from tests.support import sampling, select_clips, select_work, subject_clips
from tests.support import select_judge as judge
from tests.support.subject_clips import Rect, Reference

SCHEMA = "arty.subject_selection_criteria/2"
SETS = ("development17", "final17", "p15", "confirm")
VARIANTS = ("A", "D", "R")
STOPPED = ("lost", "not_started")
LEDGER = "again.json"
"""WORK/closed: opaque name -> the folders that ``again`` read for choice 2 and choice 3."""
COLOURS = {235: "white", 128: "grey", 30: "black"}
S4_SCENARIOS = ("t01", "t02", "t08")
S4_NEEDED = 9
S5_BARS = (
    ("p15", "another_person", 122),
    ("confirm", "two_people", 41),
    ("confirm", "one_person", 44),
)
S6_GROUPS = ("two_people", "one_person")
RULES = (
    "S1_nobody_else",
    "S2_wrong_frames",
    "S3_plain_shirts",
    "S4_useful_beside_a_double",
    "S5_nothing_lost",
    "S6_choosing_again",
    "S7_joints",
    "S8_cost",
)
READY = "READY TO PROPOSE FOR THE APP"
NOT_YET = "NOT YET"
SILENT = "SAFE BUT TOO SILENT"
CLEARLY = 0.05
"""Of the height of the nearer person's picture: by so much one body has to be nearer."""
SECOND = {"c": "u", "o": "u", "u": "u", "x": "x"}
"""What becomes of the first judge's letter when the nearer body is not the other person."""
NEARER = tuple(
    f"{side}_{joint}"
    for joint in ("shoulder", "hip", "knee", "ankle")
    for side in ("left", "right")
)
"""The trunk (shoulders and hips), knees and ankles."""

Record = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Planned:
    item: judge.Item
    colour: str
    """``own``, ``white``, ``grey``, ``black``, or ``-`` for a set of the first file."""


def plan(sets: Iterable[str]) -> list[Planned]:
    """Every clip that the criteria owe for ``sets``, drawn or not."""
    new, later, old = (
        judge.read_json(path)
        for path in (select_clips.CRITERIA, select_clips.LATER, subject_clips.CRITERIA)
    )
    if later["schema"] != SCHEMA:
        raise select_work.WorkError(f"the criteria are {later['schema']}, not {SCHEMA}")
    found: list[Planned] = []
    before = judge.items(new, old, development=False, fresh="confirm")
    for which in dict.fromkeys(sets):
        if which not in select_clips.LATER_PREFIX:
            found += [Planned(item, "-") for item in before if item.set == which]
            continue
        for scene in select_clips.later_scenes(new, later, which):
            chosen = "performer"
            if scene.select.get("on") == "other":
                chosen = "other"
            elif "at" in scene.select:
                chosen = "nobody"
            colour = "own"
            if isinstance(scene.clothes, tuple):
                colour = COLOURS.get(scene.clothes[0], "painted")
            item = judge.Item(
                scene.name,
                which,
                scene.group,
                scene.scenario,
                scene.version,
                scene.performer,
                scene.canvas,
                chosen,
                False,
            )
            found.append(Planned(item, colour))
    return found


# ---- roles ---------------------------------------------------------------------------------------


def swapped(name: str) -> str:
    side, joint = name.split("_", 1)
    return f"{'right' if side == 'left' else 'left'}_{joint}"


def nearer_body(
    frame: PoseFrame, row: dict[str, Any], seen: dict[str, judge.Seen], size: tuple[int, int]
) -> str | None:
    """Whose points, where the program put them, lie nearer to the usable trunk, knee and ankle
    points of the pose, on average. Both are compared over the same points. A flipped picture is
    mirrored, and what the model calls left on it is the source's right. None: no point to compare,
    or neither is nearer by ``CLEARLY`` of the height of his picture."""
    mine = method2.evidence(frame)
    flipped = {p["who"] for p in row["people"] if p.get("flipped")}
    far: dict[str, list[float]] = {}
    people = judge.placed_of(row)
    for name in NEARER:
        if INDEX[name] not in mine:
            continue
        x, y = mine[INDEX[name]]
        here = (x * size[0], y * size[1])
        there: dict[str, float] = {}
        for one in people:
            source = seen[one.clip].pose
            point = (source.frames[one.frame].landmarks or [])[
                INDEX[swapped(name) if one.who in flipped else name]
            ]
            if point[0] is None or point[1] is None:
                break
            at_x, at_y = judge.mapped(
                one, point[0] * source.display_width, point[1] * source.display_height
            )
            if one.who in flipped:
                at_x = 2 * one.rect.x + one.rect.width - at_x
            there[one.who] = math.dist(here, (at_x, at_y))
        else:  # a point that one of them does not have is not used for either
            for who, distance in there.items():
                far.setdefault(who, []).append(distance)
    means = sorted((sum(found) / len(found), who) for who, found in far.items())
    if not means:
        return None
    nearest = means[0][1]
    clearly = CLEARLY * next(p.rect.height for p in people if p.who == nearest)
    if len(means) > 1 and means[1][0] - means[0][0] <= clearly:
        return None
    return nearest


def agreed(
    seen: dict[str, judge.Seen], size: tuple[int, int]
) -> Callable[[str, PoseFrame, dict[str, Any]], str]:
    """The second look of schema 2 at the first judge's letter."""

    def revise(letter: str, frame: PoseFrame, row: dict[str, Any]) -> str:
        there = {p["who"] for p in row["people"]}
        if letter not in SECOND or not {"performer", "other"} <= there:
            return letter
        if any(
            seen[one.clip].pose.frames[one.frame].landmarks is None for one in judge.placed_of(row)
        ):
            return letter  # nobody knows where that body was: there is nothing to compare
        nearer = nearer_body(frame, row, seen, size)
        if nearer == "other" and frame.status == "pose":
            return "o"
        return SECOND[letter] if nearer != "performer" or letter != "c" else "c"

    return revise


# ---- one clip ------------------------------------------------------------------------------------


def clip_of(states: str, role: str, one: str, measured: bool) -> dict[str, Any]:
    """``right_clip``, ``wrong_clip``, ``accepted`` and ``steadily_wrong`` of schema 2."""
    poses = one.count("1")
    bad = sum(role.count(letter) for letter in "ona")
    correct = role.count("c")
    wrong = poses > 0 and 10 * bad > poses
    visible = states.count("v")
    on_other = sum(s == "v" and r == "o" for s, r in zip(states, role, strict=True))
    return {
        "one_pose": poses,
        "bad_frames": bad,
        "correct": correct,
        "wrong": wrong,
        "right": correct > 0 and not wrong and 2 * correct >= poses,
        "accepted": measured,
        "steadily_wrong": visible > 0 and 10 * on_other >= 8 * visible,
    }


def record_of(
    planned: Planned,
    variant: str,
    rows: Sequence[dict[str, Any]],
    seen: dict[str, judge.Seen],
    path: Path | None,
    foot: Any,
    failed: str | None = None,
) -> Record:
    """``path``: the result file; None with ``failed`` when there is none to read."""
    item = planned.item
    if any(p["who"] == "performer" and p.get("flipped") for row in rows for p in row["people"]):
        raise select_work.WorkError("a flipped performer: the joints are not defined for it")
    pose, engine, reasons, timings = None, None, {}, None
    decoded = len(rows)
    if path is not None:
        pose, failed, reasons, timings = judge.read_result(path)
    fewer = path is not None and pose is not None and "looks" in (content := judge.read_json(path))
    if fewer:
        rows = _seen_rows(content, rows, path)
    if pose is not None:
        failed = judge.usable_result(pose, rows, item, "lite") or None
    if pose is not None and failed is None:
        try:
            engine = judge.engine_of(pose, foot)
        except ImportError:  # this machine, not the clip
            raise
        except Exception as error:  # listed with the clip, never hidden
            failed = f"the engine failed: {type(error).__name__}"
    if failed is not None:
        pose = None
    record = judge.record_of(
        item,
        "lite",
        variant,
        rows,
        seen,
        pose,
        engine,
        failed=failed,
        reasons=reasons,
        total_ms=judge.milliseconds(timings),
        revise=agreed(seen, item.canvas),
    )
    role, angles = record["role"], record["angles"]
    record["clip"] = clip_of(record["states"], role, record["one"], record["measured"])
    record["colour"] = planned.colour
    record["times_ms"] = [row["time_ms"] for row in rows]
    if fewer:
        record |= {"decoded": decoded, "looked_at": len(rows)}
    record["wrong_measured"] = sum(
        letter in "ona" and angle == "1" for letter, angle in zip(role, angles, strict=True)
    )
    # Not a rule of the criteria: said beside S2, which cannot see these frames.
    record["undecided_measured"] = sum(
        letter == "u" and angle == "1" for letter, angle in zip(role, angles, strict=True)
    )
    return record


# ---- what made the results ---------------------------------------------------------------------

UNSTAMPED = (
    "names no method version: it was made before a result named what made it, and nobody may "
    "guess it. Run the clips again into a new results folder."
)


def made_by(works: Sequence[Path], folders: Iterable[str]) -> dict[str, Any]:
    """The one method and model behind every result of these folders; refuses a mix, and a result
    that names none (W39). A file that cannot be read is listed by the judge as a failed clip."""
    found: dict[str, dict[str, str]] = {"method": {}, "whole_picture": {}, "model": {}}
    for work, folder, variant in ((w, f, v) for w in works for f in folders for v in VARIANTS):
        for path in sorted((work / folder / "lite" / variant).glob("*.json")):
            try:
                content = judge.read_json(path)
            except ValueError:
                continue
            where = f"{folder}/lite/{variant}/{path.name}"
            try:
                stamp = content["made_by"]
                method, model = stamp["method"], stamp["model"]
                whole = method["name"] == "whole_picture"
                named = whole or (type(method["version"]) is int and bool(method["code_sha256"]))
                named = named and whole == (variant == "A") and bool(model["sha256"])
            except KeyError, TypeError:
                method, model, whole, named = None, None, False, False
            if not named:
                raise select_work.WorkError(f"{where} {UNSTAMPED}")
            kind = "whole_picture" if whole else "method"
            found[kind].setdefault(json.dumps(method, sort_keys=True), where)
            found["model"].setdefault(json.dumps(model, sort_keys=True), where)
    for kind, seen in found.items():
        if len(seen) > 1:
            told = "; ".join(f"{where}: {text[:90]}" for text, where in seen.items())
            raise select_work.WorkError(f"results of more than one {kind} are mixed: {told}")
    if not found["model"]:
        raise select_work.WorkError("there is no result that names what made it")
    return {kind: json.loads(next(iter(seen))) if seen else None for kind, seen in found.items()}


# ---- the simulated user chooses again ------------------------------------------------------------


def trace_of(path: Path) -> list[dict[str, Any]] | None:
    """The states of a run; None when the run ended in an error and says nothing."""
    content = judge.read_json(path)
    if content.get("error"):
        return None
    trace = content.get("trace")
    if not trace:
        raise select_work.WorkError(f"a result without a trace: {path.parent.name}/{path.name}")
    return trace


def _seen_rows(
    content: dict[str, Any], rows: Sequence[dict[str, Any]], path: Path
) -> Sequence[dict[str, Any]]:
    """The rows of the pictures that this result is about."""
    try:
        return sampling.rows_of(content, rows)
    except ValueError as error:
        raise select_work.WorkError(f"{path.name}: {error}") from None


def stopped_at(trace: Sequence[dict[str, Any]], rows: Sequence[dict[str, Any]]) -> int | None:
    """The time of the frame on which it stopped for good; None when its last state is another."""
    if len(trace) != len(rows):
        raise select_work.WorkError(f"a trace of {len(trace)} steps for {len(rows)} frames")
    first = None
    for step, row in zip(trace, rows, strict=True):
        if step["state"] not in STOPPED:
            first = None
        elif first is None:
            first = row["time_ms"]
    return first


def user_eyes(work: Path) -> tuple[dict[str, Reference], select_clips.Seen]:
    """What the drawing program knew when the user chose first."""
    closed = work / "closed"
    references = {
        name: Reference((r["size"][0], r["size"][1]), r["height_px"], Rect(**r["box"]))
        for name, r in judge.read_json(closed / "references.json").items()
    }
    poses = {
        name: PoseSequence.model_validate_json(
            (closed / "poses" / "lite" / f"unchanged-{name}.json").read_bytes()
        )
        for name in references
    }

    def seen(source: str, index: int) -> list[tuple[float, float]] | None:
        pose = poses[source]
        rows = pose.frames[index].landmarks
        if rows is None or any(row[0] is None or row[1] is None for row in rows):
            return None
        return [(row[0] * pose.display_width, row[1] * pose.display_height) for row in rows]  # type: ignore[operator]

    return references, seen


def choices_of(value: Any) -> list[dict[str, Any]]:
    return value if isinstance(value, list) else [value]


def optional(path: Path) -> dict[str, Any]:
    return judge.read_json(path) if path.is_file() else {}


def _replace(path: Path, content: Any, beside: Path) -> None:
    """Atomic; the part lies in ``beside``, never in open/, where a left over would stop every
    tool."""
    part = beside / f"{path.name}.part"
    part.write_text(json.dumps(content), encoding="utf-8", newline="\n")
    os.replace(part, path)


def again(work: Path, folder: str, number: int) -> dict[str, int]:
    """Choice ``number`` for every clip that has one fewer and whose run stopped. All or nothing:
    a run that is not complete writes nothing. A second time changes nothing."""
    folder = select_work.result_folder(folder)
    if number not in (2, select_clips.CHOICES):
        raise select_work.WorkError("--number is 2 or 3")
    select_work.check(work, ("open", "closed", folder))
    with select_work.claim(work):
        closed = work / "closed"
        selections = judge.read_json(work / "open" / "selections.json")
        names = {o: n for n, o in judge.read_json(closed / "names.json").items()}
        planned = {p.item.name: p.item for p in plan(SETS)}
        ledger = optional(closed / LEDGER)
        made_by([work], dict.fromkeys([folder, *(f for read in ledger.values() for f in read)]))
        eyes = user_eyes(work)
        counts = {"got": 0, "without": 0, "did_not_stop": 0, "failed": 0, "had_one": 0}
        made: dict[str, Any] = {}
        for opaque, value in selections.items():
            choices = choices_of(value)
            if len(choices) != number - 1:
                counts["had_one"] += len(choices) >= number
                continue
            name = names.get(opaque)
            if name not in planned:
                raise select_work.WorkError(f"a clip of no set of the criteria: {opaque}")
            read = ledger.get(opaque, [])
            if number > 2 and (len(read) < number - 2 or folder in read[: number - 2]):
                raise select_work.WorkError(
                    f"{opaque}: {folder} was run before choice {number - 1}, or choice "
                    f"{number - 1} was not written by `again`"
                )
            path = work / folder / "lite" / "R" / f"{opaque}.json"
            if number == 2 and not path.is_file():
                path = work / folder / "lite" / "D" / f"{opaque}.json"
            if not path.is_file():
                raise select_work.WorkError(
                    f"{opaque} has no result in {folder}: the run is not complete"
                )
            trace = trace_of(path)
            if trace is None:
                counts["failed"] += 1
                continue
            rows = judge.read_json(closed / "truth" / f"{name}.json")
            stopped = stopped_at(trace, _seen_rows(judge.read_json(path), rows, path))
            if stopped is None:
                counts["did_not_stop"] += 1
                continue
            canvas = planned[name].canvas
            choice = select_clips.next_choice(rows, stopped, name, choices, canvas, *eyes)
            if choice is None:
                counts["without"] += 1
                continue
            made[opaque] = [*choices, choice]
            ledger[opaque] = [*read[: number - 2], folder]
            counts["got"] += 1
        if made:
            # The ledger first: a choice without its line is refused, never trusted.
            _replace(closed / LEDGER, ledger, closed)
            _replace(work / "open" / "selections.json", selections | made, closed)
    return counts


def r_result(
    work: Path,
    opaque: str,
    name: str,
    canvas: tuple[int, int],
    choices: list[dict[str, Any]],
    rows: Sequence[dict[str, Any]],
    rounds: Sequence[str],
    ledger: dict[str, Any],
    eyes: tuple[dict[str, Reference], select_clips.Seen],
) -> tuple[Path | None, str | None]:
    """The run of R that was given all ``choices``: that of their round, or a later one."""
    given = len(choices)
    if given > 1 and ledger.get(opaque, [])[: given - 1] != list(rounds[: given - 1]):
        return None, "its choices were not read by `again` from the rounds given"
    for folder in reversed(rounds[given - 1 :]):
        path = work / folder / "lite" / "R" / f"{opaque}.json"
        if not path.is_file():
            continue
        content = judge.read_result(path)
        if content[1] is None and given < select_clips.CHOICES:
            trace = trace_of(path)
            shown = _seen_rows(judge.read_json(path), rows, path)
            stopped = None if trace is None else stopped_at(trace, shown)
            if stopped is not None and select_clips.next_choice(
                rows, stopped, name, choices, canvas, *eyes
            ):
                return None, f"he would have chosen again: round {given + 1} is missing"
        return path, None
    return None, f"no result of round {given}"


# ---- judging -------------------------------------------------------------------------------------


def judge_works(
    works: Sequence[Path],
    sets: Sequence[str],
    results: str,
    results_r: Sequence[str] = (),
    variants: Sequence[str] = VARIANTS,
) -> tuple[list[dict[str, Any]], list[Record], bool]:
    """Every planned clip with what became of it, the records, and whether R was run."""
    rounds = [select_work.result_folder(name) for name in (results, *results_r)]
    if len(rounds) > select_clips.CHOICES or len(set(rounds)) != len(rounds):
        raise select_work.WorkError("every round has its own folder, and there are at most three")
    r_run = bool(results_r) or any((w / results / "lite" / "R").is_dir() for w in works)
    old = judge.read_json(subject_clips.CRITERIA)
    of = {
        w: (
            optional(w / "closed" / "names.json"),
            optional(w / "open" / "selections.json"),
            optional(w / "closed" / LEDGER),
            optional(w / "closed" / "could_not_draw.json"),
        )
        for w in works
    }
    cache: dict[Path, tuple[dict[str, judge.Seen], Any]] = {}
    entries: list[dict[str, Any]] = []
    records: list[Record] = []
    for planned in plan(sets):
        item = planned.item
        entry: dict[str, Any] = {
            "name": item.name,
            "set": item.set,
            "group": item.group,
            "scenario": item.scenario,
            "version": item.version,
            "performer": item.performer,
            "colour": planned.colour,
            "chosen": item.chosen,
            "drawn": False,
            "why": None,
        }
        entries.append(entry)
        work = next(
            (
                w
                for w in works
                if (w / "closed" / "truth" / f"{item.name}.json").is_file()
                and of[w][0].get(item.name) in of[w][1]
            ),
            None,
        )
        if work is None:
            entry["why"] = next((of[w][3][item.name] for w in works if item.name in of[w][3]), None)
            continue
        names, selections, ledger, _ = of[work]
        opaque = names[item.name]
        choices = choices_of(selections[opaque])
        rows = judge.read_json(work / "closed" / "truth" / f"{item.name}.json")
        entry |= {"drawn": True, "frames": len(rows), "choices": len(choices)}
        if work not in cache:
            cache[work] = (judge.seen_of(work, "lite", old), user_eyes(work))
        seen, eyes = cache[work]
        foot = old["sources"][item.performer]["foot"]
        for variant in variants:
            failed = None
            path: Path | None = work / results / "lite" / variant / f"{opaque}.json"
            if variant == "R":
                if not r_run:
                    continue
                path, failed = r_result(
                    work,
                    opaque,
                    item.name,
                    item.canvas,
                    choices,
                    rows,
                    rounds,
                    ledger,
                    eyes,
                )
            record = record_of(planned, variant, rows, seen, path, foot, failed)
            record["choices"] = len(choices) if variant == "R" else 1
            records.append(record)
    return entries, records, r_run


# ---- the rules -----------------------------------------------------------------------------------


def right_accepted(records: Iterable[Record]) -> int:
    return sum(r["clip"]["right"] and r["clip"]["accepted"] for r in records)


def wrong_accepted(records: Iterable[Record]) -> list[str]:
    return [r["name"] for r in records if r["clip"]["wrong"] and r["clip"]["accepted"]]


@dataclass(frozen=True)
class Scope:
    """The planned clips that one part of a rule speaks of, for one variant."""

    planned: int
    judged: dict[str, Record]
    missing: list[str]
    """Drawn without a judged result, or neither drawn nor said why not."""
    not_drawn: list[str]
    frames: int
    run: bool

    def numbers(self) -> dict[str, Any]:
        return {
            "planned": self.planned,
            "missing": len(self.missing),
            "not_drawn": len(self.not_drawn),
        }


class Book:
    def __init__(
        self, entries: Sequence[dict[str, Any]], records: Sequence[Record], r_run: bool
    ) -> None:
        self.entries = entries
        self.records = {(r["set"], r["variant"], r["name"]): r for r in records}
        self.r_run = r_run

    def scope(
        self, which: str, variant: str, keep: Callable[[dict[str, Any]], bool] = lambda e: True
    ) -> Scope:
        wanted = [e for e in self.entries if e["set"] == which and keep(e)]
        judged, missing, not_drawn = {}, [], []
        for entry in wanted:
            record = self.records.get((which, variant, entry["name"]))
            if record is not None and record["failed"] is None:
                judged[entry["name"]] = record
            elif not entry["drawn"] and entry["why"] is not None:
                not_drawn.append(entry["name"])
            else:
                missing.append(entry["name"])
        run = any(e["set"] == which and e["drawn"] for e in self.entries)
        frames = sum(e.get("frames", 0) for e in wanted)
        return Scope(len(wanted), judged, missing, not_drawn, frames, run and bool(wanted))

    def groups(self, which: str, *, right_choice: bool = False) -> list[str]:
        return list(
            dict.fromkeys(
                e["group"]
                for e in self.entries
                if e["set"] == which and (not right_choice or e["chosen"] == "performer")
            )
        )


def verdict(found: Iterable[bool | None]) -> bool | None:
    """One failed part fails the rule; else one that was not run leaves it not run."""
    all_ = list(found)
    if False in all_:
        return False
    return None if None in all_ or not all_ else True


def at_least(scope: Scope, count: int, bar: int) -> bool | None:
    """``count`` clips of a scope must reach ``bar``; a clip without a result might yet."""
    if not scope.run:
        return None
    if count + len(scope.missing) < bar:
        return False
    return None if scope.missing else count >= bar


def s1_nobody_else(book: Book) -> dict[str, Any]:
    parts = []
    for which in ("final17", "p15", "confirm"):
        groups = book.groups(which, right_choice=True)
        if not groups:
            parts.append({"set": which, "holds": None, "why": "set not run"})
        for group in groups:
            for variant in ("D", "R"):

                def keep(e: dict[str, Any], group: str = group) -> bool:
                    return e["group"] == group and e["chosen"] == "performer"

                scope = book.scope(which, variant, keep)
                found = wrong_accepted(scope.judged.values())
                holds = None
                if scope.run:
                    holds = False if found else (None if scope.missing else True)
                part = {"set": which, "group": group, "variant": variant}
                part |= {"wrong_accepted": len(found), "clips": found, **scope.numbers()}
                parts.append(part | {"holds": holds})
    return {"holds": verdict(p["holds"] for p in parts), "parts": parts}


def s2_wrong_frames(book: Book) -> dict[str, Any]:
    parts = []
    groups = book.groups("final17")
    for group in groups:
        for variant in ("D", "R"):

            def keep(e: dict[str, Any], group: str = group) -> bool:
                return e["group"] == group

            scope = book.scope("final17", variant, keep)
            bad = sum(r["wrong_measured"] for r in scope.judged.values())
            holds = None
            if scope.run and scope.frames:
                holds = False if 200 * bad > scope.frames else (None if scope.missing else True)
            part = {"set": "final17", "group": group, "variant": variant}
            part |= {"wrong_and_measured": bad, "of_frames": scope.frames, **scope.numbers()}
            part["undecided_and_measured_not_counted"] = sum(
                r["undecided_measured"] for r in scope.judged.values()
            )
            part["clips"] = [n for n, r in scope.judged.items() if r["wrong_measured"]]
            parts.append(part | {"holds": holds})
    return {"holds": verdict(p["holds"] for p in parts), "parts": parts}


def s3_plain_shirts(book: Book) -> dict[str, Any]:
    parts = []
    plain = [e for e in book.entries if (e["set"], e["group"]) == ("final17", "plain_clothes")]
    performers = sorted({e["performer"] for e in plain})
    scenario_of = {e["name"]: e["scenario"] for e in plain}
    for colour in COLOURS.values():
        for performer in performers:
            sides = []
            for worn in (colour, "own"):

                def keep(e: dict[str, Any], worn: str = worn, who: str = performer) -> bool:
                    return (e["group"], e["colour"], e["performer"]) == ("plain_clothes", worn, who)

                sides.append(book.scope("final17", "D", keep))
            painted, own = sides
            out = {scenario_of[name] for name in painted.not_drawn + own.not_drawn}
            here, there = (
                [r for r in side.judged.values() if r["scenario"] not in out] for side in sides
            )
            (hit, of), (own_hit, own_of) = judge.coverage(here), judge.coverage(there)
            holds = None
            if painted.run and of and own_of and not (painted.missing or own.missing):
                holds = 10 * (hit * own_of - own_hit * of) >= -of * own_of
            parts.append(
                {
                    "colour": colour,
                    "performer": performer,
                    "coverage_D": judge.share(hit, of),
                    "coverage_own": judge.share(own_hit, own_of),
                    "scenarios_left_out_on_both_sides": sorted(out),
                    "missing": len(painted.missing) + len(own.missing),
                    "holds": holds,
                }
            )
    return {"holds": verdict(p["holds"] for p in parts), "parts": parts}


def s4_useful(book: Book) -> dict[str, Any]:
    def keep(e: dict[str, Any]) -> bool:
        return e["group"] == "same_clothes" and e["scenario"] in S4_SCENARIOS

    scope = book.scope("final17", "R", keep)
    count = right_accepted(scope.judged.values())
    elsewhere: dict[str, Any] = {}
    for variant in ("D", "R"):
        every = book.scope("final17", variant, lambda e: e["group"] == "same_clothes")
        for name in dict.fromkeys(e["scenario"] for e in book.entries if e["set"] == "final17"):
            mine = [r for r in every.judged.values() if r["scenario"] == name]
            if mine:
                elsewhere.setdefault(name, {})[variant] = [right_accepted(mine), len(mine)]
    holds = at_least(scope, count, S4_NEEDED) if book.r_run else None
    return {
        "holds": holds,
        "right_accepted_R": count,
        "needed": S4_NEEDED,
        **scope.numbers(),
        "right_accepted_of_judged_by_scenario": elsewhere,
    }


def s5_nothing_lost(book: Book) -> dict[str, Any]:
    parts = []
    for which, group, bar in S5_BARS:

        def keep(e: dict[str, Any], group: str = group) -> bool:
            return e["group"] == group

        scope = book.scope(which, "D", keep)
        count = right_accepted(scope.judged.values())
        part = {"set": which, "group": group, "right_accepted_D": count, "needed": bar}
        parts.append(part | scope.numbers() | {"holds": at_least(scope, count, bar)})
    return {"holds": verdict(p["holds"] for p in parts), "parts": parts}


def s6_choosing_again(book: Book) -> dict[str, Any]:
    """More right and accepted clips of R than of D in each of the two groups on its own."""
    parts = []
    for group in S6_GROUPS:

        def keep(e: dict[str, Any], group: str = group) -> bool:
            return e["group"] == group

        d, r = (book.scope("confirm", variant, keep) for variant in ("D", "R"))
        before, after = (right_accepted(s.judged.values()) for s in (d, r))
        added = sorted(
            set(wrong_accepted(r.judged.values())) - set(wrong_accepted(d.judged.values()))
        )
        holds = None
        if book.r_run and r.run:
            if added:
                holds = False
            elif not (d.missing or r.missing):
                holds = after > before
        part = {"group": group, "right_accepted_D": before, "right_accepted_R": after}
        part |= {"wrong_accepted_added_by_R": added, "planned": r.planned}
        parts.append(part | {"missing": len(d.missing) + len(r.missing), "holds": holds})
    pooled = [sum(p[key] for p in parts) for key in ("right_accepted_D", "right_accepted_R")]
    return {
        "holds": verdict(p["holds"] for p in parts),
        "parts": parts,
        "both_groups_together_D_R": pooled,
    }


def s7_joints(book: Book) -> dict[str, Any]:
    a, d = (
        book.scope("final17", variant, lambda e: e["group"] != "wrong_choice")
        for variant in ("A", "D")
    )
    if not d.run:
        return {"holds": None, "why": "set not run"}
    found = judge.joints_of(a.judged, d.judged)
    visible = found["points_D_of_all_visible_not_used"]["of"]
    whole = found["points_D_of_correct_whole_frames"]["of"]
    possible = sum(r["possible"]["knee"] for r in d.judged.values())
    missing = len(a.missing) + len(d.missing)
    return found | {
        "holds": None if missing else found["holds"],
        "knee_values_possible": possible,
        "knee_values_left_out": possible - found["pairs"],
        "points_left_out_of_the_ratio": visible - whole,
        "planned": d.planned,
        "missing": missing,
        "not_drawn": len(d.not_drawn),
    }


def s8_cost(book: Book) -> dict[str, Any]:
    a, d = (book.scope("final17", variant) for variant in ("A", "D"))
    if not d.run:
        return {"holds": None, "why": "set not run"}
    timed = [
        (a.judged[name], one)
        for name, one in d.judged.items()
        if name in a.judged
        and 10 * one["clip"]["one_pose"] >= 9 * one["frames"]
        and one["total_ms"] is not None
        and a.judged[name]["total_ms"] is not None
    ]
    frames = sum(one["frames"] for _, one in timed)
    spent = [sum(pair[i]["total_ms"] for pair in timed) for i in (0, 1)]
    found: dict[str, Any] = {"clips_timed": len(timed), "planned": d.planned, "holds": None}
    if timed and spent[0] > 0:
        found |= {
            "A_ms_per_frame": spent[0] / frames,
            "D_ms_per_frame": spent[1] / frames,
            "ratio": spent[1] / spent[0],
            "holds": None if a.missing or d.missing else spent[1] <= 2 * spent[0],
        }
    return found


def decide(
    entries: Sequence[dict[str, Any]], records: Sequence[Record], r_run: bool
) -> dict[str, Any]:
    """`success` and `decision`, on Lite."""
    book = Book(entries, records, r_run)
    made = (
        s1_nobody_else,
        s2_wrong_frames,
        s3_plain_shirts,
        s4_useful,
        s5_nothing_lost,
        s6_choosing_again,
        s7_joints,
        s8_cost,
    )
    rules = {name: rule(book) for name, rule in zip(RULES, made, strict=True)}
    safe = [rules[name]["holds"] for name in RULES[:2]]
    rest = {name: rules[name]["holds"] for name in RULES[2:7]}
    undrawn = [e["name"] for e in entries if e["set"] == "final17" and not e["drawn"]]
    decision, because, named = None, [], []
    if False in safe:
        decision = NOT_YET
        because = [name for name in RULES[:2] if rules[name]["holds"] is False]
        named = sorted(
            {c for name in because for p in rules[name]["parts"] for c in p.get("clips", [])}
        )
    elif None in safe:
        because = [f"{name} not run" for name in RULES[:2] if rules[name]["holds"] is None]
    elif False in rest.values():
        decision = SILENT
        because = [name for name, holds in rest.items() if holds is False]
    elif None in rest.values():
        because = [f"{name} not run" for name, holds in rest.items() if holds is None]
    elif undrawn:
        because = [f"{len(undrawn)} clips of final17 are not drawn: it is all counted or none"]
    else:
        decision = READY
    return {"rules": rules, "decision": decision, "because": because, "clips_named": named}


# ---- what is written -----------------------------------------------------------------------------


def groups_of(entries: Sequence[dict[str, Any]], records: Sequence[Record]) -> list[dict[str, Any]]:
    """Per set, group and variant: every planned clip is counted, whatever became of it."""
    book = Book(entries, records, False)
    variants = [v for v in VARIANTS if any(r["variant"] == v for r in records)] or ["A", "D"]
    found = []
    for which in dict.fromkeys(e["set"] for e in entries):
        for group in book.groups(which):
            for variant in variants:

                def keep(e: dict[str, Any], group: str = group) -> bool:
                    return e["group"] == group

                scope = book.scope(which, variant, keep)
                judged = scope.judged.values()
                clips = {
                    key: sum(r["clip"][key] for r in judged)
                    for key in ("right", "wrong", "accepted", "steadily_wrong")
                }
                found.append(
                    {
                        "set": which,
                        "group": group,
                        "variant": variant,
                        **scope.numbers(),
                        **clips,
                        "right_accepted": right_accepted(judged),
                        "wrong_accepted": len(wrong_accepted(judged)),
                        "coverage": judge.share(*judge.coverage(list(judged))),
                        "undecided_and_measured": sum(r["undecided_measured"] for r in judged),
                    }
                )
    return found


def coverage_of(records: Sequence[Record]) -> dict[str, Any]:
    """set|group|colour|performer|variant -> correct frames / frames that show him."""
    keys: dict[str, list[Record]] = {}
    for r in records:
        if r["failed"] is None:
            name = f"{r['set']}|{r['group']}|{r['colour']}|{r['performer']}|{r['variant']}"
            keys.setdefault(name, []).append(r)
    return {key: judge.share(*judge.coverage(found)) for key, found in sorted(keys.items())}


def runs(letters: str) -> str:
    """``cccll`` as ``3c2l``; every run is counted, also of one. The letters are never digits, so
    it reads one way."""
    if any(letter.isdigit() for letter in letters):
        raise ValueError("a digit cannot be a letter of a run")
    found, at = [], 0
    for end in range(1, len(letters) + 1):
        if end == len(letters) or letters[end] != letters[at]:
            found.append(f"{end - at}{letters[at]}")
            at = end
    return "".join(found)


YES = str.maketrans("10", "yn")
COLUMNS = (
    "name",
    "group",
    "variant",
    "choices",
    "failed",
    "states",
    "role",
    "one_pose",
    "angles",
    "total_ms",
    "accepted",
    "knee_median_degrees",
)


def evidence(summary: dict[str, Any], records: Sequence[Record]) -> dict[str, Any]:
    """What goes into the repository: every planned clip, and enough to count clips, wrong and
    measured frames and coverage again."""
    rows: dict[str, list[list[Any]]] = {}
    for r in records:
        knees = sorted(v for pair in r["diffs"]["knee"] for v in pair or () if v is not None)
        middle = None
        if knees:
            middle = round((knees[(len(knees) - 1) // 2] + knees[len(knees) // 2]) / 2, 3)
        rows.setdefault(r["set"], []).append(
            [
                r["name"],
                r["group"],
                r["variant"],
                r["choices"],
                r["failed"],
                runs(r["states"]),
                runs(r["role"]),
                runs(r["one"].translate(YES)),
                runs(r["angles"].translate(YES)),
                r["total_ms"],
                r["clip"]["accepted"],
                middle,
            ]
        )
    return {
        **{k: v for k, v in summary.items() if k != "planned"},
        "not_drawn": {
            e["name"]: e["why"] or "never drawn" for e in summary["planned"] if not e["drawn"]
        },
        "planned_clips": {
            which: sum(e["set"] == which for e in summary["planned"]) for which in summary["sets"]
        },
        "letters": judge.ROLE,
        "columns": list(COLUMNS),
        "clips": rows,
    }


def drawn_with(works: Sequence[Path]) -> list[str]:
    """The sha256 of these criteria as the drawing program found them, from its logs."""
    found = set()
    for work in works:
        log = work / "closed" / "log.jsonl"
        for line in log.read_text(encoding="utf-8").splitlines() if log.is_file() else []:
            content = json.loads(line)
            if content.get("later_criteria_sha256"):
                found.add(content["later_criteria_sha256"])
    return sorted(found)


def summarize(
    works: Sequence[Path],
    sets: Sequence[str],
    results: str,
    results_r: Sequence[str],
    variants: Sequence[str] = VARIANTS,
) -> tuple[dict[str, Any], list[Record]]:
    folders = [select_work.result_folder(name) for name in (results, *results_r)]
    maker = made_by(works, folders)  # before the judging
    entries, records, r_run = judge_works(works, sets, results, results_r, variants)
    summary = {
        "made_by": maker,
        "schema": "arty.selection_judgement/2",
        "criteria_sha256": subject_clips.sha256_of_text(select_clips.LATER),
        "prompt16c_criteria_sha256": subject_clips.sha256_of_text(select_clips.CRITERIA),
        "prompt15_criteria_sha256": subject_clips.sha256_of_text(subject_clips.CRITERIA),
        "drawn_with_criteria_sha256": drawn_with(works),
        "sets": list(dict.fromkeys(sets)),
        "results": [results, *results_r],
        "R_run": r_run,
        **decide(entries, records, r_run),
        "groups": groups_of(entries, records),
        "coverage": coverage_of(records),
        "without_result": [
            {k: r[k] for k in ("name", "set", "variant", "failed")}
            for r in records
            if r["failed"] is not None
        ],
        "planned": entries,
    }
    return summary, records


def _detail(name: str, rule: dict[str, Any]) -> str:
    parts = rule.get("parts", [])
    if name == "S1_nobody_else":
        bad = [p for p in parts if p.get("wrong_accepted")]
        return "; ".join(
            f"{p['set']}/{p['group']} {p['variant']} {p['wrong_accepted']}" for p in bad
        )
    if name == "S2_wrong_frames":
        return "; ".join(
            f"{p['group']} {p['variant']} {p['wrong_and_measured']}/{p['of_frames']}" for p in parts
        )
    if name == "S3_plain_shirts":
        return "; ".join(
            f"{p['colour']} {p['performer'][5:]} {p['coverage_D']['rate']}"
            f" (own {p['coverage_own']['rate']})"
            for p in parts
            if p["coverage_D"]["of"]
        )
    if name == "S4_useful_beside_a_double" and rule["planned"]:
        return f"R {rule['right_accepted_R']} of {rule['planned']}, needs {rule['needed']}"
    if name == "S5_nothing_lost":
        return "; ".join(
            f"{p['set']}/{p['group']} {p['right_accepted_D']}/{p['planned']} (>={p['needed']})"
            for p in parts
            if p["planned"]
        )
    if name == "S6_choosing_again":
        return "; ".join(
            f"{p['group']} D {p['right_accepted_D']} R {p['right_accepted_R']}"
            f" added wrong {len(p['wrong_accepted_added_by_R'])}"
            for p in parts
            if p["planned"]
        )
    if name == "S7_joints" and "pairs" in rule:
        kept = rule["points_D_of_correct_whole_frames"]
        return (
            f"knee A {rule['median_A']} D {rule['median_D']}, pairs {rule['pairs']}, "
            f"left out {rule['knee_values_left_out']}; points {kept['n']}/{kept['of']}"
        )
    if name == "S8_cost" and "ratio" in rule:
        return f"D/A {rule['ratio']:.2f} on {rule['clips_timed']} of {rule['planned']} clips"
    return ""


def made_line(maker: dict[str, Any]) -> list[str]:
    method, model = maker["method"], maker["model"]
    ran = (
        f"{method['name']} version {method['version']}, code {method['code_sha256'][:16]}"
        if method
        else "the whole picture only"
    )
    if method and "rate" in method:
        ran += ", FEWER LOOKS"
    return [f"made by {ran}; model {model['variant']}", f"model sha256 {model['sha256']}"]


def table(summary: dict[str, Any]) -> str:
    """At most 100 columns."""
    lines = [
        f"SELECTION, schema 2, Lite; criteria sha256 {summary['criteria_sha256'][:16]}",
        *(made_line(summary["made_by"]) if summary.get("made_by") else []),
        *textwrap.wrap(
            f"sets: {' '.join(summary['sets'])}; R: {'run' if summary['R_run'] else 'not run'}; "
            f"rounds: {' '.join(summary['results'])}",
            100,
        ),
        "clips = planned; nodrw = not drawn; nores = no judged result",
        "",
        f"{'set':14}{'group':15}{'var':3}{'clips':>6}{'nodrw':>6}{'nores':>6}{'right':>6}"
        f"{'wrong':>6}{'acc':>5}{'r&acc':>6}{'w&acc':>6}  coverage",
    ]
    for g in summary["groups"]:
        covered = g["coverage"]
        rate = "-" if covered["rate"] is None else f"{covered['rate']:.3f}"
        lines.append(
            f"{g['set']:14}{g['group']:15}{g['variant']:3}{g['planned']:6}{g['not_drawn']:6}"
            f"{g['missing']:6}{g['right']:6}{g['wrong']:6}{g['accepted']:5}"
            f"{g['right_accepted']:6}{g['wrong_accepted']:6}  "
            f"{rate} {covered['n']}/{covered['of']}"
        )
    plain: dict[str, dict[str, str]] = {}
    for key, found in summary["coverage"].items():
        which, group, colour, performer, variant = key.split("|")
        if group == "plain_clothes":
            head = f"{which} {colour} {performer}"
            plain.setdefault(head, {})[variant] = f"{variant} {found['n']}/{found['of']}"
    if plain:
        lines += ["", "coverage, plain_clothes (correct / shown), by colour and performer"]
        lines += [f"  {head:46}{'  '.join(v.values())}" for head, v in plain.items()]
    undecided = [g for g in summary["groups"] if g["undecided_and_measured"]]
    if undecided:
        lines += ["", "frames with an angle that the two judges disagree on (no rule counts them)"]
        lines += [
            f"  {g['set']:14}{g['group']:15}{g['variant']:3}{g['undecided_and_measured']:6}"
            for g in undecided
        ]
    lines.append("")
    words = {True: "holds", False: "FAILS", None: "not run"}
    for name, rule in summary["rules"].items():
        line = f"{name:27}{words[rule['holds']]:9}{_detail(name, rule)}".rstrip()
        lines.append(textwrap.shorten(line, 100, placeholder=" ...") if len(line) > 100 else line)
    lines += ["", f"DECISION: {summary['decision'] or 'NOT DECIDED'}"]
    for text in (*summary["because"], *summary["clips_named"]):
        lines.append(f"  {text}")
    stale = set(summary["drawn_with_criteria_sha256"]) - {summary["criteria_sha256"]}
    if stale:
        lines.append("NOTE: some clips were drawn while the criteria file had other contents")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("again")
    one.add_argument("--work", type=Path, required=True)
    one.add_argument("--results", required=True)
    one.add_argument("--number", type=int, choices=(2, 3), required=True)
    two = commands.add_parser("judge")
    two.add_argument("--work", type=Path, action="append", required=True)
    two.add_argument("--set", nargs="+", choices=SETS, required=True, dest="sets")
    two.add_argument("--results", required=True)
    two.add_argument("--results-r", nargs="+", default=[])
    two.add_argument("--out", type=Path, required=True)
    two.add_argument("--evidence", type=Path)
    two.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    args = parser.parse_args(argv)
    try:
        if args.command == "again":
            counts = again(args.work, args.results, args.number)
            print(
                f"choice {args.number}: {counts['got']} clips got one, {counts['without']} stopped "
                f"without one, {counts['did_not_stop']} did not stop, {counts['failed']} ended in "
                f"an error, {counts['had_one']} had it already"
            )
            return 0
        outputs = [path for path in (args.out, args.evidence) if path]
        if any(is_protected(path) for path in (*args.work, *outputs)):
            parser.error("this is for clips that the repository draws, not for a protected folder")
        select_work.new_outputs(outputs)  # before the judging
        summary, records = summarize(
            args.work, args.sets, args.results, args.results_r, args.variants
        )
        select_work.write_new(args.out, json.dumps(summary | {"records": records}, indent=1))
        if args.evidence:
            select_work.write_new(args.evidence, judge.written_short(evidence(summary, records)))
        print(table(summary), end="")
        return 0
    except select_work.WorkError as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
