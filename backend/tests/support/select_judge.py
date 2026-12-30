"""The judge and the counting of the selection benchmark: `judges`, `clip_rules`, `report`,
`success` and `decision` of prompt16c-criteria.json.

WORK/results/<lite|full>/<A|C|D>/<opaque>.json  what the runner gave out, one file per clip
OUT/records.jsonl                               one record per clip, model and variant: the evidence
OUT/summary.json, OUT/table.txt                 every number of these comes from the records alone

From backend/ (WORK may be given once per folder that was drawn):
  uv run --offline --with "numpy==2.5.5" python -m tests.support.select_judge --work WORK
  add --fresh confirm to count the set ``confirm`` in the place of ``new``;
  add --development to count the development set only; K1-K8 are then never made.
None of OUT's three files and no --evidence file may be there already: nothing is replaced.

One letter per frame. Role judge (first): c correct, o wrong on the other, n wrong on nobody,
u undecided, l lost, s several, e rightly empty, a wrong while absent, x not judged (truth
unknown), - no result of the variant. arty.performer_match (second): the same, w for wrong.
"""

import argparse
import itertools
import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any, NamedTuple, cast

from app.modules.pose.domain import PoseFrame, PoseSequence
from app.modules.pose.landmarks import INDEX
from app.tools import performer as method2
from app.tools.private_data import is_protected
from app.tools.subject_check import check_clip

from tests.support import select_clips, select_work, subject_clips
from tests.support.subject_clips import Placed, Rect

MODELS = ("lite", "full")
RUN = ("A", "C", "D")
VARIANTS = ("A", "B", "C", "D")
K_SETS = (("p15", "another_person"), ("new", "two_people"))
"""K1, K2 and K8 hold for each of these on its own; ``confirm`` takes the place of ``new``."""
FULL_NEW = ({"one_person", "two_people"}, {"A1", "B1"})
ONE_SOURCE = "made-from-three-shots"
"""Everything is made from three shots: one independent source, and nothing is significant."""
LARGE_SHARE = 0.13
OFF_REFERENCE = 0.25
ROLE = {
    "c": "correct",
    "o": "wrong",
    "n": "wrong",
    "w": "wrong",
    "u": "undecided",
    "l": "lost",
    "s": "several",
    "e": "rightly_empty",
    "a": "wrong_while_absent",
    "x": "unknown",
    "-": "without_prediction",
}
LETTER = {outcome: letter for letter, outcome in ROLE.items() if letter not in "on"}
STATE = {"visible": "v", "hidden": "h", "outside": "t", "unknown": "k"}
POINTS = tuple(
    f"{side}_{joint}"
    for joint in ("shoulder", "hip", "knee", "ankle")
    for side in ("left", "right")
)
PROMPT15_STORED = subject_clips.EVIDENCE / "subject" / "prompt15-video.json"

Record = dict[str, Any]


class Box(NamedTuple):
    left: float
    top: float
    right: float
    bottom: float


class Mark(NamedTuple):
    time_ms: int
    state: str
    box: Box | None
    uncertainty_px: float | None
    overlapped: bool | None


@dataclass(frozen=True, slots=True)
class Item:
    """What the plan says about a clip. The variants never see it."""

    name: str
    set: str
    group: str
    scenario: str
    version: str
    performer: str
    canvas: tuple[int, int]
    chosen: str
    """Whom the simulated user chose: performer, other or nobody."""
    full: bool
    """The Full model is expected to run it too."""


@dataclass(frozen=True)
class Seen:
    """What a model saw on an unchanged source clip, and what the engine made of it."""

    pose: PoseSequence
    height_px: float
    angles: dict[str, list[float | None]]


@dataclass(frozen=True)
class Engine:
    has_angle: list[bool]
    angles: dict[str, list[float | None]]
    measured: bool
    measurements: int


def items(
    new: dict[str, Any], old: dict[str, Any], *, development: bool, fresh: str = "new"
) -> list[Item]:
    """``fresh``: the set that counts beside ``p15``, ``new`` or ``confirm``."""
    found = []
    for which in ("development", "development_box") if development else (fresh,):
        for scene in select_clips.scenes(new, which):
            chosen = "performer"
            if scene.select.get("on") == "other":
                chosen = "other"
            elif "at" in scene.select:
                chosen = "nobody"
            groups, versions = FULL_NEW
            found.append(
                Item(
                    scene.name,
                    which,
                    scene.group,
                    scene.scenario,
                    scene.version,
                    scene.performer,
                    scene.canvas,
                    chosen,
                    scene.group in groups and scene.version in versions,
                )
            )
    if development:
        return found
    for clip in subject_clips.plan(old):
        if clip.group == "unchanged" or clip.canvas is None:
            continue
        found.append(
            Item(
                clip.name,
                "p15",
                clip.group,
                "",
                "",
                clip.performer,
                clip.canvas,
                "performer",
                clip.full_model,
            )
        )
    return found


# ---- one clip ------------------------------------------------------------------------------------


def engine_of(pose: PoseSequence, foot: Any) -> Engine:
    from app.modules.motion.analyze import analyze_clip
    from app.modules.motion.phases import PhaseConfig

    config = PhaseConfig(guess_without_mark=True)  # nobody marked a contact in these clips
    motion = analyze_clip(pose, dominant_foot=foot, config=config)
    return Engine(
        has_angle=[
            any(series.values[at] is not None for series in motion.series)
            for at in range(len(pose.frames))
        ],
        angles={series.metric_id: list(series.values) for series in motion.series},
        measured=any(o.validity == "measured" for o in motion.observations),
        measurements=sum(o.value is not None for o in motion.observations),
    )


def placed_of(row: dict[str, Any]) -> list[Placed]:
    """The pictures of a truth row, the lowest first."""
    return [
        Placed(p["who"], p["clip"], p["frame"], Rect(**p["crop"]), Rect(**p["rect"]))
        for p in row["people"]
    ]


def role_of(state: str, status: str, point: tuple[float, float] | None, row: dict[str, Any]) -> str:
    """The first judge: what is uppermost where the trunk of the one pose is."""
    if state == "unknown":
        return "x"
    if status == "multiple_people":
        return "s"
    if state != "visible":
        return "a" if status == "pose" else "e"
    if status != "pose":
        return "l"
    if point is None:
        return "u"
    placed = placed_of(row)
    bar = Rect(**row["object"]) if row["object"] else None
    covered = bar is not None and bar.holds(*point)
    top = "object" if covered else subject_clips.who_is_at(placed, *point)
    if top == "performer":
        return "c"
    if any(p.who == "performer" and p.rect.holds(*point) for p in placed):
        return "u"
    return "o" if top == "other" else "n"


def mark_of(row: dict[str, Any]) -> Mark:
    box = row["box"]
    return Mark(
        row["time_ms"],
        row["state"],
        Box(box["left"], box["top"], box["right"], box["bottom"]) if box else None,
        row["uncertainty_px"],
        row["overlapped"],
    )


def mapped(one: Placed, x: float, y: float) -> tuple[float, float]:
    """A point of the source picture (pixels) where the composed picture put it."""
    return (
        one.rect.x + (x - one.crop.x) * one.rect.width / one.crop.width,
        one.rect.y + (y - one.crop.y) * one.rect.height / one.crop.height,
    )


def source_trunk(one: Placed, seen: dict[str, Seen]) -> tuple[float, float] | None:
    pose = seen[one.clip].pose
    found = subject_clips.trunk(pose.frames[one.frame], (pose.display_width, pose.display_height))
    return None if found is None else mapped(one, *found)


def clip_rules(role: str, one: str, measured: bool) -> dict[str, bool | int]:
    """`clip_rules`, in whole numbers. ``one``: 1 on the frames with one pose."""
    poses = one.count("1")
    bad = sum(role.count(letter) for letter in "ona")
    visible = sum(letter in "coulsn-" for letter in role)
    wrong = poses > 0 and 10 * bad > poses
    return {
        "one_pose": poses,
        "bad_frames": bad,
        "wrong": wrong,
        "right": poses > 0 and not wrong,
        "accepted": measured,
        "steadily_wrong": visible > 0 and 10 * role.count("o") >= 8 * visible,
    }


def switches(letters: str) -> int:
    """Changes between correct and wrong among consecutive judged frames (method 2)."""
    judged = [letter == "c" for letter in letters if letter in "conw"]
    return sum(a != b for a, b in itertools.pairwise(judged))


def usable_result(
    pose: PoseSequence, rows: Sequence[dict[str, Any]], item: Item, model: str
) -> str:
    """Why these poses are not poses of this clip by this model; empty when they are."""
    if pose.model.variant != model:
        return f"pose of model {pose.model.variant}"
    if (pose.display_width, pose.display_height) != item.canvas:
        return "pose of another picture size"
    if len(pose.frames) != len(rows):
        return f"{len(pose.frames)} frames for {len(rows)}"
    times = [frame.pts_ms for frame in pose.frames]
    if any(t is None for t in times):
        return "a frame without a time"
    known = cast("list[int]", times)
    drift = (
        abs((t - known[0]) - (row["time_ms"] - rows[0]["time_ms"]))
        for t, row in zip(known, rows, strict=True)
    )
    return "times do not match" if max(drift, default=0) > 1 else ""


def record_of(
    item: Item,
    model: str,
    variant: str,
    rows: Sequence[dict[str, Any]],
    seen: dict[str, Seen],
    pose: PoseSequence | None,
    engine: Engine | None,
    *,
    failed: str | None = None,
    withheld: bool = False,
    reasons: dict[str, int] | None = None,
    total_ms: float | None = None,
    revise: Callable[[str, PoseFrame, dict[str, Any]], str] | None = None,
) -> Record:
    """``revise``: a later judge's second look at the first judge's letter of a frame with poses;
    everything that follows from the letter follows from what it returns. None: schema 1."""
    size = item.canvas
    states, role, match, one, angles, large, off, near = ([] for _ in range(8))
    diffs: dict[str, list[list[float | None] | None]] = {"knee": [], "hip": [], "trunk": []}
    possible = Counter[str]({"knee": 0, "hip": 0, "trunk": 0})
    coords: list[list[float | None] | None] = []
    points = [0, 0, 0, 0]
    """Knees and ankles usable in the source: usable and correct, of all visible frames; then the
    same of the correct frames on which nothing hides or cuts the performer (K5)."""
    for at, row in enumerate(rows):
        state, mark = row["state"], mark_of(row)
        frame: PoseFrame | None = pose.frames[at] if pose else None
        point = subject_clips.trunk(frame, size) if frame else None
        states.append(STATE[state])
        placed = placed_of(row)
        performer = next((p for p in placed if p.who == "performer"), None)
        if frame is None:
            letter = "x" if state == "unknown" else "-"
            second = letter
        else:
            letter = role_of(state, frame.status, point, row)
            if revise:
                letter = revise(letter, frame, row)
            second = LETTER[method2.outcome(mark, frame, size)]
        role.append(letter)
        match.append(second)
        one.append("1" if frame is not None and frame.status == "pose" else "0")
        given = bool(engine and engine.has_angle[at] and not withheld)
        angles.append("1" if given else "0")
        body = None
        if performer:
            body = seen[performer.clip].height_px * performer.rect.height / performer.crop.height
        tall = (row["uncertainty_px"] or 0) / select_clips.UNCERTAINTY
        large.append(
            "1"
            if state == "visible" and not row["occluded"] and tall >= LARGE_SHARE * max(size) - 0.01
            else "0"
        )

        nearer = "-"
        if letter == "u" and point is not None:
            there = {p.who: source_trunk(p, seen) for p in placed}
            known = {who: math.dist(point, xy) for who, xy in there.items() if xy is not None}
            if known:
                nearer = min(known, key=lambda who: known[who])[0]
        near.append(nearer)

        elsewhere = False
        if letter == "c" and performer and point is not None and body:
            there_one = source_trunk(performer, seen)
            elsewhere = there_one is not None and math.dist(point, there_one) > OFF_REFERENCE * body
        off.append("1" if elsewhere else "0")

        compared = letter == "c" and not elsewhere and not withheld
        source = seen[performer.clip] if performer else None
        original = source.pose.frames[performer.frame] if source and performer else None
        for joint, names in (
            ("knee", ("left_knee_angle", "right_knee_angle")),
            ("hip", ("left_hip_angle", "right_hip_angle")),
            ("trunk", ("trunk_lean_image_plane",)),
        ):
            found: list[float | None] = []
            for name in names:
                was = (
                    source.angles[name][performer.frame]
                    if source and performer and name in source.angles
                    else None
                )
                possible[joint] += state == "visible" and was is not None
                now = engine.angles.get(name, [None] * len(rows))[at] if engine else None
                if compared and was is not None and now is not None:
                    change = (now - was + 180) % 360 - 180
                    found.append(round(abs(change), 3))
                else:
                    found.append(None)
            diffs[joint].append(found if any(v is not None for v in found) else None)

        apart: list[float | None] | None = None
        if state == "visible" and original is not None and performer and source and body:
            was_seen = method2.evidence(original)
            now_seen = method2.evidence(frame) if frame and not withheld else {}
            wide, high = source.pose.display_width, source.pose.display_height
            apart = []
            for name in POINTS:
                mine = INDEX[name]
                if mine not in was_seen:
                    apart.append(None)
                    continue
                if name.endswith(("knee", "ankle")):
                    hit = letter == "c" and mine in now_seen
                    points[0] += hit
                    points[1] += 1
                    whole = letter == "c" and not row["occluded"] and not row["truncated"]
                    points[2] += hit and whole
                    points[3] += whole
                if compared and mine in now_seen:
                    x, y = was_seen[mine]
                    here = (now_seen[mine][0] * size[0], now_seen[mine][1] * size[1])
                    far = math.dist(here, mapped(performer, x * wide, y * high))
                    apart.append(round(far / body, 4))
                else:
                    apart.append(None)
        coords.append(apart if apart and any(v is not None for v in apart) else None)

    text = {
        "states": "".join(states),
        "role": "".join(role),
        "match": "".join(match),
        "one": "".join(one),
        "angles": "".join(angles),
        "large": "".join(large),
        "off": "".join(off),
        "near": "".join(near),
    }
    measured = bool(engine and engine.measured and not withheld)
    return {
        "name": item.name,
        "set": item.set,
        "group": item.group,
        "scenario": item.scenario,
        "version": item.version,
        "performer": item.performer,
        "chosen": item.chosen,
        "model": model,
        "variant": variant,
        "failed": failed,
        "withheld": withheld,
        "frames": len(rows),
        **text,
        "measured": measured,
        "measurements": engine.measurements if engine else None,
        "clip": clip_rules(text["role"], text["one"], measured),
        "switches": {"role": switches(text["role"]), "match": switches(text["match"])},
        "correct_off_reference": text["off"].count("1"),
        "undecided_nearer": {
            "other": text["near"].count("o"),
            "performer": text["near"].count("p"),
        },
        "reasons": reasons or {},
        "diffs": diffs,
        "possible": dict(possible),
        "coords": coords,
        "points": points,
        "total_ms": total_ms,
    }


# ---- reading what the runner and the drawing program left ----------------------------------------


def milliseconds(timings: dict[str, Any] | None) -> float | None:
    """``total_ms`` or ``total`` for the whole clip; else the sum of its numbers."""
    if not timings:
        return None
    for key in ("total_ms", "total"):
        if key in timings:
            return float(timings[key])
    parts = [float(v) for v in timings.values() if isinstance(v, int | float)]
    return sum(parts) if parts else None


def read_result(
    path: Path,
) -> tuple[PoseSequence | None, str | None, dict[str, int], dict[str, Any] | None]:
    """Poses, why there are none, the reasons of the trace counted, the timings."""
    if not path.is_file():
        return None, "no result file", {}, None
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        timings = content.get("timings_ms")
        trace = content.get("trace") or []
        reasons = Counter(str(step["reason"]) for step in trace if step.get("reason"))
        if content.get("error"):
            return None, f"error {content['error']}", dict(reasons), timings
        pose = PoseSequence.model_validate(content["pose"])
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        return None, f"unreadable result: {type(error).__name__}", {}, None
    return pose, None, dict(reasons), timings


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def seen_of(work: Path, model: str, old: dict[str, Any]) -> dict[str, Seen]:
    references = read_json(work / "closed" / "references.json")
    found = {}
    for name, reference in references.items():
        path = work / "closed" / "poses" / model / f"unchanged-{name}.json"
        if path.is_file():
            pose = PoseSequence.model_validate_json(path.read_bytes())
            engine = engine_of(pose, old["sources"][name]["foot"])
            found[name] = Seen(pose, reference["height_px"], engine.angles)
    return found


def judge_clip(
    item: Item,
    model: str,
    work: Path,
    opaque: str,
    seen: dict[str, Seen],
    foot: Any,
) -> list[Record]:
    """The records of A, B, C and D. B is A, every measurement withheld when the check says so."""
    from tests.support import subject_eval

    rows = read_json(work / "closed" / "truth" / f"{item.name}.json")
    records = []
    for variant in RUN:
        path = work / "results" / model / variant / f"{opaque}.json"
        pose, failed, reasons, timings = read_result(path)
        engine = None
        if pose is not None:
            failed = usable_result(pose, rows, item, model) or None
        if pose is not None and failed is None:
            try:
                engine = engine_of(pose, foot)
            except ImportError:  # this machine, not the clip: no table at all
                raise
            except Exception as error:  # listed with the clip, never hidden
                failed = f"the engine failed: {type(error).__name__}"
        if failed is not None:
            pose = None
        common = {"failed": failed, "reasons": reasons, "total_ms": milliseconds(timings)}
        record = record_of(item, model, variant, rows, seen, pose, engine, **common)
        records.append(record)
        if variant != "A":
            continue
        withheld = bool(pose is not None and check_clip(pose)["withhold"])
        records.append(
            record_of(item, model, "B", rows, seen, pose, engine, withheld=withheld, **common)
        )
        if item.set == "p15" and pose is not None and engine is not None:
            frames = [placed_of(row) for row in rows]
            today = subject_eval.on_whom(pose, frames, 0.1)
            record["p15"] = {
                **{key: today[key] for key in ("one_pose", "on", "truth")},
                "engine_measurements": engine.measurements,
            }
    return records


def p15_repeat(records: Sequence[Record], stored: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Variant A against the stored verdicts of Prompt 15, clip by clip."""
    ours = {
        (r["name"], r["model"]): r for r in records if r["set"] == "p15" and r["variant"] == "A"
    }
    theirs = {(row["clip"], row["model"]): row for row in stored if row["group"] != "unchanged"}
    differences = []
    compared = 0
    for key, row in sorted(theirs.items()):
        record = ours.get(key)
        if record is None or "p15" not in record:
            why = "not drawn" if record is None else record["failed"]
            differences.append({"clip": key[0], "model": key[1], "missing": why})
            continue
        compared += 1
        for name in ("one_pose", "on", "truth", "engine_measurements"):
            if record["p15"][name] != row[name]:
                differences.append(
                    {
                        "clip": key[0],
                        "model": key[1],
                        "what": name,
                        "stored": row[name],
                        "now": record["p15"][name],
                    }
                )
    extra = sorted(f"{name} {model}" for name, model in ours.keys() - theirs.keys())
    return {
        "stored": len(theirs),
        "compared": compared,
        "differences": differences,
        "not_stored": extra,
        "repeats": not differences and not extra,
    }


# ---- the counting, from the records alone --------------------------------------------------------


def share(part: int, of: int) -> dict[str, Any]:
    return {"n": part, "of": of, "rate": round(part / of, 4) if of else None}


def same_set(records: Sequence[Record]) -> dict[str, Any]:
    """Every clip and every visible frame below the line, whatever a variant leaves out."""

    def frames(judge: str, letters: str, states: str) -> int:
        return sum(
            letter in letters and state in states
            for r in records
            for letter, state in zip(r[judge], r["states"], strict=True)
        )

    def with_angle(letters: str) -> int:
        return sum(
            letter in letters and angle == "1"
            for r in records
            for letter, angle in zip(r["role"], r["angles"], strict=True)
        )

    def clips(test: Callable[[Record], bool]) -> dict[str, Any]:
        return share(sum(test(r) for r in records), len(records))

    visible = sum(r["states"].count("v") for r in records)
    everything = sum(r["frames"] for r in records)
    absent = sum(r["states"].count("h") + r["states"].count("t") for r in records)
    large = [
        letter
        for r in records
        for letter, flag in zip(r["role"], r["large"], strict=True)
        if flag == "1"
    ]
    return {
        "role": {
            "correct_of_visible": share(frames("role", "c", "v"), visible),
            "wrong_of_visible": share(frames("role", "on", "v"), visible),
            "undecided_of_visible": share(frames("role", "u", "v"), visible),
            "lost_of_visible": share(frames("role", "l", "v"), visible),
            "several_of_visible": share(frames("role", "s", "v"), visible),
            "left_out_of_visible": share(frames("role", "-", "v"), visible),
            "wrong_while_absent_of_absent": share(frames("role", "a", "ht"), absent),
            "wrong_person_of_all": share(frames("role", "ona", "vht"), everything),
            "uncovered_large_correct": share(large.count("c"), len(large)),
        },
        "match": {
            "correct_of_visible": share(frames("match", "c", "v"), visible),
            "wrong_of_visible": share(frames("match", "w", "v"), visible),
        },
        "accepted_frames": {"correct": with_angle("c"), "wrong": with_angle("ona")},
        "clips": {
            "right": clips(lambda r: r["clip"]["right"]),
            "wrong": clips(lambda r: r["clip"]["wrong"]),
            "accepted": clips(lambda r: r["clip"]["accepted"]),
            "wrong_accepted": clips(lambda r: r["clip"]["wrong"] and r["clip"]["accepted"]),
            "right_accepted": clips(lambda r: r["clip"]["right"] and r["clip"]["accepted"]),
            "steadily_wrong": clips(lambda r: r["clip"]["steadily_wrong"]),
            "without_result": clips(lambda r: r["failed"] is not None),
        },
        "correct_off_reference": sum(r["correct_off_reference"] for r in records),
    }


def method2_of(records: Sequence[Record], judge: str) -> dict[str, Any]:
    """arty.performer_match's own counting (method 2) of every frame, for one judge."""
    names = {letter: name for name, letter in STATE.items()}
    clips = [
        method2.Clip(
            ONE_SOURCE,
            measured=r["measured"],
            marks=tuple(
                method2.Judged(
                    at,
                    names[state],
                    cast("method2.Outcome", ROLE[letter]),
                    has_angle=angle == "1",
                )
                # The position stands for the time: delays are given in frames.
                for at, (state, letter, angle) in enumerate(
                    zip(r["states"], r[judge], r["angles"], strict=True)
                )
            ),
        )
        for r in records
    ]
    return method2.report(clips)


def spread(values: Iterable[float]) -> dict[str, float | int | None]:
    ordered = sorted(values)

    def high(q: float) -> float:
        return ordered[math.ceil(q * len(ordered)) - 1]

    if not ordered:
        return {"median": None, "p90": None, "p95": None, "n": 0}
    return {"median": median(ordered), "p90": high(0.9), "p95": high(0.95), "n": len(ordered)}


def angle_report(records: Sequence[Record]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for joint in ("knee", "hip", "trunk"):
        values = [
            v for r in records for row in r["diffs"][joint] if row for v in row if v is not None
        ]
        found[joint] = spread(values) | {"possible": sum(r["possible"][joint] for r in records)}
    for offset, joint in enumerate(("shoulders", "hips", "knees", "ankles")):
        values = [
            v
            for r in records
            for row in r["coords"]
            if row
            for v in row[2 * offset : 2 * offset + 2]
            if v is not None
        ]
        found[f"{joint}_in_body_heights"] = spread(values)
    return found


def cell(records: Sequence[Record]) -> dict[str, Any]:
    reasons = Counter[str]()
    for r in records:
        reasons.update(r["reasons"])
    return {
        "clips": len(records),
        "same_set": same_set(records),
        "role_method2": method2_of(records, "role"),
        "match_method2": method2_of(records, "match"),
        "angles": angle_report(records),
        "switches": {j: sum(r["switches"][j] for r in records) for j in ("role", "match")},
        "undecided_nearer": {
            who: sum(r["undecided_nearer"][who] for r in records) for who in ("other", "performer")
        },
        "reasons": dict(reasons),
    }


def grouped(records: Sequence[Record]) -> dict[str, Any]:
    """Per set and group, per scenario and per performer, per model, the variants side by side."""
    keys: dict[str, list[Record]] = {}
    for r in records:
        head = f"{r['model']}|{r['set']}"
        names = [f"{head}|group|{r['group']}"]
        if r["scenario"]:
            names.append(f"{head}|scenario|{r['scenario']}")
        if r["group"] != "wrong_choice":
            names.append(f"{head}|{r['group']}|performer|{r['performer']}")
        for name in names:
            keys.setdefault(f"{name}|{r['variant']}", []).append(r)
    return {key: cell(found) for key, found in sorted(keys.items())}


def wrong_choice(records: Sequence[Record]) -> dict[str, Any]:
    """Group wrong_choice apart: does the variant follow the person who was chosen?"""
    keys: dict[str, list[Record]] = {}
    for r in records:
        if r["group"] == "wrong_choice":
            keys.setdefault(f"{r['model']}|{r['scenario']}|{r['variant']}", []).append(r)
    found = {}
    for key, rows in sorted(keys.items()):
        frames = sum(r["frames"] for r in rows)
        found[key] = {
            "clips": len(rows),
            "chosen": rows[0]["chosen"],
            "follows_the_chosen": share(sum(r["role"].count("o") for r in rows), frames),
            "on_the_performer": share(sum(r["role"].count("c") for r in rows), frames),
            "one_pose": share(sum(r["clip"]["one_pose"] for r in rows), frames),
            "accepted_clips": share(sum(r["clip"]["accepted"] for r in rows), len(rows)),
        }
    return found


def count(records: Sequence[Record], test: str) -> int:
    """Clips that are accepted and ``test`` (right or wrong)."""
    return sum(r["clip"][test] and r["clip"]["accepted"] for r in records)


def coverage(records: Sequence[Record]) -> tuple[int, int]:
    visible = sum(r["states"].count("v") for r in records)
    return sum(r["role"].count("c") for r in records), visible


def joints_of(records_a: dict[str, Record], records_d: dict[str, Record]) -> dict[str, Any]:
    """K5: the knees of A and D on the frames that both have, and the points that D keeps. Both are
    the records of the same clips by their names."""
    of_a_and_d: tuple[list[float], list[float]] = ([], [])
    for name, one in records_a.items():
        other = records_d.get(name)
        if other is None:
            continue
        for x, y in zip(one["diffs"]["knee"], other["diffs"]["knee"], strict=True):
            for p, q in zip(x or (), y or (), strict=False):
                if p is not None and q is not None:
                    of_a_and_d[0].append(p)
                    of_a_and_d[1].append(q)
    first, second = of_a_and_d
    knees: dict[str, Any] = {
        "median_A": median(first) if first else None,
        "median_D": median(second) if second else None,
        "pairs": len(first),
    }
    totals = [sum(r["points"][i] for r in records_d.values()) for i in range(4)]
    return {
        **knees,
        "points_D_of_correct_whole_frames": share(totals[2], totals[3]),
        "points_D_of_all_visible_not_used": share(totals[0], totals[1]),
        "holds": bool(knees["pairs"] and totals[3])
        and knees["median_D"] <= 5
        and knees["median_D"] - knees["median_A"] <= 1
        and 10 * totals[2] >= 9 * totals[3],
    }


def decide(records: Sequence[Record], never_drawn: Sequence[str] = ()) -> dict[str, Any]:
    """`success` and `decision`, on Lite. A rule over nothing is not true."""
    fresh = "confirm" if any(r["set"] == "confirm" for r in records) else "new"
    k_sets = [(fresh if name == "new" else name, group) for name, group in K_SETS]
    lite = [r for r in records if r["model"] == "lite" and r["set"] in ("p15", fresh)]
    by = {v: [r for r in lite if r["variant"] == v] for v in VARIANTS}

    def among(variant: str, set_name: str, group: str) -> list[Record]:
        return [r for r in by[variant] if (r["set"], r["group"]) == (set_name, group)]

    k1: dict[str, Any] = {}
    k2: dict[str, Any] = {}
    k8: dict[str, Any] = {}
    reject_b: dict[str, bool] = {}
    fewer_right: list[bool] = []
    by_refusing = []
    for set_name, group in k_sets:
        a, b, c, d = (among(v, set_name, group) for v in VARIANTS)
        wa, wb, wd = (count(rows, "wrong") for rows in (a, b, d))
        ra, rc, rd = (count(rows, "right") for rows in (a, c, d))
        large = [
            letter
            for r in d
            for letter, flag in zip(r["role"], r["large"], strict=True)
            if flag == "1"
        ]
        hit, of = large.count("c"), len(large)
        k1[set_name] = {"A": wa, "B": wb, "D": wd, "holds": 3 * wd <= wa and wd < wb}
        k2[set_name] = {
            "right_accepted_A": ra,
            "right_accepted_D": rd,
            "uncovered_large_D": share(hit, of),
            "holds": bool(of) and rd >= ra and 10 * hit >= 6 * of,
        }
        for person in sorted({r["performer"] for r in a}):
            mine = [[r for r in rows if r["performer"] == person] for rows in (a, d)]
            wrong = [count(rows, "wrong") for rows in mine]
            right = [count(rows, "right") for rows in mine]
            k8[f"{set_name}|{person}"] = {
                "wrong_accepted_A_D": wrong,
                "right_accepted_A_D": right,
                "holds": wrong[1] < wrong[0] and right[1] >= right[0],
            }
        reject_b[set_name] = wd >= wb
        fewer_right.append(rd < ra)
        if 2 * rd < rc:
            by_refusing.append({"set": set_name, "right_accepted_D": rd, "right_accepted_C": rc})

    a, d = (among(v, fresh, "two_people") for v in ("A", "D"))
    wrong_frames = sum(r["clip"]["bad_frames"] for r in d)
    frames = sum(r["frames"] for r in d)
    k3 = {
        "D": share(wrong_frames, frames),
        "holds": bool(frames) and 50 * wrong_frames <= frames,
    }

    alone = ("s01", "s02", "s05", "s13")
    covered = {
        v: coverage([r for r in by[v] if r["set"] == fresh and r["scenario"] in alone])
        for v in ("A", "D")
    }
    (hit_a, of_a), (hit_d, of_d) = covered["A"], covered["D"]
    k4 = {
        "A": share(hit_a, of_a),
        "D": share(hit_d, of_d),
        "holds": bool(of_a and of_d) and 20 * hit_d * of_a >= (20 * hit_a - of_a) * of_d,
    }

    pooled = {v: {r["name"]: r for r in by[v] if r["group"] != "wrong_choice"} for v in VARIANTS}

    k5 = joints_of(pooled["A"], pooled["D"])

    steady = [n for n, r in pooled["A"].items() if r["clip"]["steadily_wrong"]]
    still = count([pooled["D"][n] for n in steady if n in pooled["D"]], "wrong")
    k6 = {
        "D": share(still, len(steady)),
        "holds": bool(steady) and 10 * still <= len(steady),
    }

    timed = [
        (r, pooled["D"][n])
        for n, r in pooled["A"].items()
        if n in pooled["D"] and r["total_ms"] is not None and pooled["D"][n]["total_ms"] is not None
    ]
    spent = [sum(pair[i]["total_ms"] for pair in timed) for i in (0, 1)]
    count_frames = sum(pair[0]["frames"] for pair in timed)
    k7: dict[str, Any] = {"clips_timed": len(timed), "holds": None}
    if timed and spent[0] > 0:
        k7 |= {
            "A_ms_per_frame": spent[0] / count_frames,
            "D_ms_per_frame": spent[1] / count_frames,
            "ratio": spent[1] / spent[0],
            "holds": spent[1] <= 2 * spent[0],
        }

    rules = {
        "K1_wrong_accepted": {"sets": k1, "holds": all(v["holds"] for v in k1.values())},
        "K2_right_kept": {"sets": k2, "holds": all(v["holds"] for v in k2.values())},
        "K3_no_new_person": k3,
        "K4_one_person": k4,
        "K5_joints": k5,
        "K6_steadily_wrong": k6,
        "K7_cost": k7,
        "K8_both_performers": {
            "sets": k8,
            "holds": bool(k8) and all(v["holds"] for v in k8.values()),
        },
    }

    not_decided = []
    if never_drawn:
        not_decided.append(f"{len(never_drawn)} clips of the sets were never drawn")
    for set_name, group in k_sets:
        for variant in ("A", "D"):
            if not among(variant, set_name, group):
                not_decided.append(f"no clip of {set_name}/{group} for {variant}")
    if by["D"] and all(r["failed"] for r in by["D"]):
        not_decided.append("no result of D")
    needed = [rules[k]["holds"] for k in rules if not k.startswith("K7")]
    if not_decided:
        decision = None
    elif all(needed):
        decision = "PROMISING - NEEDS REAL-WORLD VALIDATION"
    elif any(reject_b.values()) or all(fewer_right):
        decision = "REJECT CURRENT APPROACH"
    else:
        decision = "INCONCLUSIVE - INSUFFICIENT DATA"
    return {
        "rules": rules,
        "decision": decision,
        "not_decided_because": not_decided,
        "by_refusing": by_refusing,
        "without_result": {v: sum(r["failed"] is not None for r in by[v]) for v in VARIANTS},
    }


def summarize(
    records: Sequence[Record], never_drawn: Sequence[str], *, development: bool
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "schema": "arty.selection_judgement/1",
        "development": development,
        "records": len(records),
        "cells": grouped(records),
        "wrong_choice": wrong_choice(records),
        "without_result": [
            {k: r[k] for k in ("name", "model", "variant", "failed")}
            for r in records
            if r["failed"] is not None and r["variant"] != "B"
        ],
    }
    if not development:
        summary["success"] = decide(records, never_drawn)
    return summary


def table(summary: dict[str, Any]) -> str:
    lines = [
        "DEVELOPMENT SET - never counted" if summary["development"] else "SELECTION BENCHMARK",
        "shares are of every clip / every visible frame of the set, also those a variant left out",
        "",
        f"{'model|set|group':34}{'var':4}{'clips':>6}{'wrong_acc':>10}{'right_acc':>10}"
        f"{'right':>7}{'correct/visible':>18}{'wrong/visible':>15}"
        f"{'match ok':>10}{'no result':>10}",
    ]
    for key, found in summary["cells"].items():
        parts = key.split("|")
        if parts[2] != "group":
            continue
        rows = found["same_set"]
        clips, role = rows["clips"], rows["role"]
        ok, bad = role["correct_of_visible"], role["wrong_of_visible"]
        second = rows["match"]["correct_of_visible"]
        lines.append(
            f"{'|'.join((parts[0], parts[1], parts[3])):34}{parts[4]:4}{found['clips']:6}"
            f"{clips['wrong_accepted']['n']:10}{clips['right_accepted']['n']:10}"
            f"{clips['right']['n']:7}{ok['n']:>9}/{ok['of']:<8}{bad['n']:>7}/{bad['of']:<7}"
            f"{second['n']:10}{clips['without_result']['n']:10}"
        )
    lines += ["", "angles against the unchanged source, degrees: median / p95 (n of possible)"]
    for key, found in summary["cells"].items():
        parts = key.split("|")
        if parts[2] == "group":
            knee = found["angles"]["knee"]
            lines.append(
                f"{'|'.join((parts[0], parts[1], parts[3])):34}{parts[4]:4}"
                f"knee {knee['median']} / {knee['p95']} ({knee['n']} of {knee['possible']})"
            )
    if summary["wrong_choice"]:
        lines += ["", "wrong_choice: frames on the chosen person / on the performer / all"]
        for key, found in summary["wrong_choice"].items():
            chosen, own = found["follows_the_chosen"], found["on_the_performer"]
            lines.append(f"{key:34}{chosen['n']} / {own['n']} / {chosen['of']}")
    if "success" in summary:
        success = summary["success"]
        lines += [""]
        for name, rule in success["rules"].items():
            numbers = {k: v for k, v in rule.items() if k != "holds"}
            lines.append(f"{name}: {rule['holds']}  {json.dumps(numbers)}")
        lines += [
            "",
            f"clips without a result, Lite: {success['without_result']}",
            f"D accepts under half of C's right clips in: {success['by_refusing'] or 'no set'}",
            f"DECISION: {success['decision'] or 'NOT DECIDED'}",
            *success["not_decided_because"],
        ]
    if "p15_repeat" in summary:
        repeat = summary["p15_repeat"]
        lines.append(
            "p15: A repeats the stored verdicts"
            if repeat["repeats"]
            else f"p15: NOT COMPARABLE with Prompt 15: {len(repeat['differences'])} differences "
            f"in {repeat['stored']} stored clips (summary.json: p15_repeat)"
        )
    return "\n".join(lines) + "\n"


def judge_folders(
    works: Sequence[Path],
    new: dict[str, Any],
    old: dict[str, Any],
    *,
    development: bool,
    fresh: str = "new",
) -> tuple[list[Record], list[str], list[dict[str, str]], list[str]]:
    """Records, clips never drawn, clips that cannot be drawn, result files that match no clip."""
    records: list[Record] = []
    never, cannot = [], []
    names = {
        work: read_json(path) if (path := work / "closed" / "names.json").is_file() else {}
        for work in works
    }
    chosen_by = {
        work: read_json(path) if (path := work / "open" / "selections.json").is_file() else {}
        for work in works
    }
    failed_draws: dict[str, str] = {}
    for work in works:
        path = work / "closed" / "could_not_draw.json"
        failed_draws |= read_json(path) if path.is_file() else {}
    cache: dict[tuple[Path, str], dict[str, Seen]] = {}
    used: set[tuple[Path, str]] = set()
    for item in items(new, old, development=development, fresh=fresh):
        work = next(
            (w for w in works if (w / "closed" / "truth" / f"{item.name}.json").is_file()), None
        )
        if work is None:
            if item.name in failed_draws:
                cannot.append({"name": item.name, "why": failed_draws[item.name]})
            else:
                never.append(item.name)
            continue
        opaque = names[work][item.name]
        used.add((work, opaque))
        for model in MODELS:
            run = (work / "results" / model).is_dir()
            # Lite runs everything. Full is counted once it was run at all, then all it owes.
            expected = model == "lite" or (
                item.full and any((w / "results" / model).is_dir() for w in works)
            )
            if not expected and not (
                run and (work / "results" / model / "A" / f"{opaque}.json").is_file()
            ):
                continue
            if (work, model) not in cache:
                cache[(work, model)] = seen_of(work, model, old)
            foot = old["sources"][item.performer]["foot"]
            made = judge_clip(item, model, work, opaque, cache[(work, model)], foot)
            how = chosen_by[work].get(opaque, {})
            for record in made:
                record["choice"] = next((k for k in ("point", "box") if k in how), None)
            records += made
    drawn_names = {(w, o) for w in works for o in names[w].values()}
    strange = sorted(
        f"{path.parts[-3]}/{path.parts[-2]}/{path.name}"
        for work in works
        for path in (work / "results").glob("*/*/*.json")
        if (work, path.stem) not in drawn_names
    )
    return records, never, cannot, strange


def short(letters: str) -> str:
    """``cccll`` as ``3c2l``."""
    return "".join(f"{len(list(run))}{letter}" for letter, run in itertools.groupby(letters))


ROW = ("name", "group", "choice", "variant", "failed", "states", "role", "angles", "total_ms")


def evidence(records: Sequence[Record], summary: dict[str, Any]) -> dict[str, Any]:
    """What goes into the repository: enough to count every clip and coverage number again. One row
    a clip and variant; ``states``, ``role`` and ``angles`` are one letter a frame, written short
    (``states`` as in the truth, ``role`` as in ROLE, ``angles`` 1 where an angle was given)."""
    rows: dict[str, list[list[Any]]] = {}
    for r in records:
        row = [short(r[k]) if k in ("states", "role", "angles") else r[k] for k in ROW]
        clip = r["clip"]
        knees = [v for pair in r["diffs"]["knee"] for v in pair or () if v is not None]
        row += [clip["accepted"], round(median(knees), 3) if knees else None]
        rows.setdefault(f"{r['model']}|{r['set']}", []).append(row)
    groups = {
        name: {k: v for k, v in one.items() if k != "match_method2"}
        for name, one in summary["cells"].items()
        if name.split("|")[2] == "group"
    }
    by_choice: dict[str, list[Record]] = {}
    for r in records:
        if r["group"] not in ("wrong_choice", "selection"):
            name = f"{r['model']}|{r['set']}|{r['group']}|{r['choice']}|{r['variant']}"
            by_choice.setdefault(name, []).append(r)
    return {
        **{k: v for k, v in summary.items() if k not in ("cells", "cannot_be_drawn")},
        "cannot_be_drawn": len(summary["cannot_be_drawn"]),
        "groups": groups,
        "by_choice": {name: same_set(found) for name, found in sorted(by_choice.items())},
        "letters": ROLE,
        "columns": [*ROW, "accepted", "knee_median_degrees"],
        "clips": rows,
    }


def written_short(made: dict[str, Any]) -> str:
    """JSON with one line a clip."""
    clips = made.pop("clips")
    parts = [
        f" {json.dumps(name)}: [\n" + ",\n".join(f"  {json.dumps(row)}" for row in rows) + "\n ]"
        for name, rows in clips.items()
    ]
    head = json.dumps(made, indent=1)[:-2]
    return head + ',\n "clips": {\n' + ",\n".join(parts) + "\n }\n}\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--evidence", type=Path, help="also the short form for the repository")
    parser.add_argument("--fresh", choices=("new", "confirm"), default="new")
    args = parser.parse_args(argv)
    written = [path for path in (args.out, args.evidence) if path]
    if any(is_protected(path) for path in (*args.work, *written)):
        parser.error("this is for clips that the repository draws, not for a protected folder")
    out: Path = args.out or args.work[0] / ("judged-development" if args.development else "judged")
    files = [out / name for name in ("records.jsonl", "summary.json", "table.txt")]
    try:  # before the judging: what an earlier run left is never taken for what this one says
        extra = [args.evidence] if args.evidence else []
        select_work.new_outputs([*files, *extra], made=[out])
    except select_work.WorkError as error:
        parser.error(str(error))
    new, old = (read_json(p) for p in (select_clips.CRITERIA, subject_clips.CRITERIA))
    records, never, cannot, strange = judge_folders(
        args.work, new, old, development=args.development, fresh=args.fresh
    )
    out.mkdir(parents=True, exist_ok=True)
    with (out / "records.jsonl").open("x", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record) + "\n")
    summary = summarize(records, never, development=args.development)
    summary["criteria_sha256"] = {
        "selection": subject_clips.sha256_of_text(select_clips.CRITERIA),
        "prompt15": subject_clips.sha256_of_text(subject_clips.CRITERIA),
    }
    summary["never_drawn"], summary["cannot_be_drawn"] = never, cannot
    summary["result_files_of_no_clip"] = strange
    if any(r["set"] == "p15" for r in records):
        summary["p15_repeat"] = p15_repeat(records, read_json(PROMPT15_STORED)["clips"])
    text = table(summary) + (
        f"never drawn: {len(never)}; cannot be drawn: {len(cannot)}; "
        f"result files of no clip: {len(strange)}\n"
    )
    select_work.write_new(out / "summary.json", json.dumps(summary, indent=1))
    select_work.write_new(out / "table.txt", text)
    if args.evidence:
        select_work.write_new(args.evidence, written_short(evidence(records, summary)))
    print(text)
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
