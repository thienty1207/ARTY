"""Compares two people's exports of one video and says where they disagree.

    python -m app.tools.annotation.compare A.annotation.json B.annotation.json \
        --max-mark-ms 80 --max-angle-degrees 10 [--min-performer-overlap SHARE] --out FOLDER

The limits are an experiment the caller states; nobody has approved a value. The last one is needed
when either person marked who performs the action. Those marks are compared on the same frame only,
never on a near one, and without a frame on which both saw the performer, or at least one dispute,
they are ``insufficient_data``: then nothing else can make the whole ``agreed``. Nothing is merged,
averaged or chosen: each person's labels stay their own. Unless the whole is ``agreed``, both are
written again as ``disputed``, which the evaluator keeps and never scores: people who could not be
compared have not agreed either. When it is ``agreed``, what of each person's own item both judged
and nobody disputed is written as ``NAME.agreed.dataset.json``: the file to score. A label that only
one of them judged is left out and counted in ``agreed_labels``, a phase with all its boundaries; no
file is written when nothing is left. A person's own export stays what one person said, and the
evaluator lists it for review.

After that, the ``agreed`` and ``disputed`` files that earlier runs left in FOLDER for this clip and
either of these two people, of any version, are removed. A ``disputed`` one stays while FOLDER holds
a comparison that did not end ``agreed`` and names that export or a later one of the same person,
until the same two people are compared again with later exports: a third person settles nothing.
Such comparisons are the ``open_disputes`` of the report, and while there is one no ``agreed`` file
is written for either of these two. Nothing here makes a label
``coach_reviewed``; only a coach can.

An occlusion is compared by whether a person marked one, not from when to when. The page has no
answer "none", so two people without one agree about it, but that alone never makes the whole
``agreed``.

Before anything is compared, ``reader`` holds each
export against its own labels, and its dataset item has to be one the dataset can hold. Exit code 0
agreed, 1 disputed or not enough to compare, 2 refused: one code on stderr, the same whoever is A,
no file written and none removed. Only a disk that fails in the middle (``file_error``) can leave
some of the files: run it again. ``agreed`` says that nothing both people judged differs, not that
both judged everything: see ``counts.not_compared``. What is made of a private clip goes into an
``arty-private`` folder (``private_data``), and ``license`` and ``source`` of the report are the
stricter ones of the two exports.
"""

import argparse
import copy
import re
import sys
from collections.abc import Callable, Iterable, Iterator
from fractions import Fraction
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

from app.tools.annotation.geometry import LEAN_METHOD
from app.tools.annotation.labels import (
    ACTION_LIMITS,
    AFTER_LIMIT,
    ANNOTATOR,
    CLOSES_THE_SWING,
    EXPORT_SCHEMA,
    FIXTURE_ID,
    ONE_PERSON,
    PHASES,
    QUESTIONS,
    READABLE,
    Json,
    LabelError,
)
from app.tools.annotation.labels import dataset_file as as_dataset
from app.tools.annotation.reader import NO_EXPORT, check_export, read_file, stated_frames
from app.tools.annotation.session import encoded, write_whole
from app.tools.dataset import Dataset, newer_export
from app.tools.private_data import (
    PrivateDataError,
    keep_private,
    keep_recordings_private,
    refuse_agent,
    strictest_terms,
)

SAME_VIDEO = (
    "fixture_id",
    "video_sha256",
    "coordinate_space",
    "time_origin",
    "display_width",
    "display_height",
    "rotation_degrees",
    "duration_ms",
)
WRITTEN_NAME = re.compile(r"(.+)\.v([1-9][0-9]*)\.(disputed|agreed)\.dataset\.json")
_WHO = rf"({ANNOTATOR.pattern})\.v([1-9][0-9]*)"
COMPARISON_NAME = re.compile(rf"({FIXTURE_ID.pattern})\.{_WHO}\.with\.{_WHO}\.comparison\.json")
CONFIRMED = (
    "Labelled by two people; only what {} judged too, and did not dispute within experimental "
    "limits, is here; not reviewed by a coach."
)
NOT_JUDGED = (None, "unlabelled", "unknown", "not_stated", "not_visible")


def _each[T](take: Callable[[Any], T], pair: Iterable[Any]) -> tuple[T, T]:
    """``take`` of both. Both are always looked at, so a refusal does not depend on who is A."""
    taken: list[T] = []
    codes: list[str] = []
    for one in pair:
        try:
            taken.append(take(one))
        except LabelError as error:
            codes.append(error.code)
        except OSError:
            codes.append("file_error")
        except KeyError, TypeError, AttributeError:
            codes.append(NO_EXPORT)
    if codes:
        raise LabelError(min(codes))
    one, two = taken
    return one, two


def _head(export: Json) -> Json:
    """Who and which video it says it is; what it says about them is not looked at yet."""
    if export["schema_name"] != EXPORT_SCHEMA or export["schema_version"] not in READABLE:
        raise LabelError(NO_EXPORT)
    if export["status"] != "human" or not ANNOTATOR.fullmatch(export["annotator"]):
        raise LabelError("not_a_person")
    # Both become file names below, and the file is another person's.
    version = export["annotation_version"]
    named = FIXTURE_ID.fullmatch(export["fixture_id"])
    if not named or type(version) is not int or version < 1:
        raise LabelError(NO_EXPORT)
    return {key: export[key] for key in SAME_VIDEO}


def _check_one(export: Json) -> None:
    check_export(export)
    item = export["dataset_item"]
    if item is not None:
        try:
            Dataset.model_validate(as_dataset(item))
        except ValueError as error:
            raise LabelError(NO_EXPORT) from error


def _check(one: Json, two: Json) -> None:
    ours, theirs = _each(_head, (one, two))
    if one["annotator"] == two["annotator"]:
        raise LabelError("same_annotator")
    if ours != theirs:
        raise LabelError("different_video")
    _each(_check_one, (one, two))
    ours, theirs = stated_frames(one), stated_frames(two)
    both = ours | theirs
    # One frame of one file has one time, later than that of every frame before it.
    if both != theirs | ours or any(
        both[a]["pts_ms"] >= both[b]["pts_ms"] for a, b in pairwise(sorted(both))
    ):
        raise LabelError("different_video")


def _turn(metric: str, a: float, b: float) -> float:
    """Degrees between two values; the lean goes round, so 179 and -179 are 2 apart."""
    gap = abs(a - b)
    return min(gap, 360 - gap) if metric == LEAN_METHOD else gap


def _choice(what: str, a: Any, b: Any) -> Json:
    judged = a not in NOT_JUDGED, b not in NOT_JUDGED
    result = "not_compared" if not all(judged) else "agreed" if a == b else "disputed"
    return {"what": what, "a": a, "b": b, "result": result}


def _measured(
    what: str, a: Json | None, b: Json | None, value: str, error: str, unit: str, limit: float,
    gap: Callable[[float, float], float],
) -> Json | None:  # fmt: skip
    if a is None and b is None:
        return None
    found: Json = {"what": what, "unit": unit, "limit": limit}
    for name, side in (("a", a), ("b", b)):
        found[name] = side and side[value]
        found[f"{name}_uncertainty"] = side and side[error]
    if a is None or b is None:
        return found | {"difference": None, "result": "not_compared"}
    difference = gap(a[value], b[value])
    return found | {
        "difference": difference,
        "result": "disputed" if difference > limit else "agreed",
    }


def _overlap(a: Json, b: Json) -> Fraction:
    """What two boxes share of all they cover: 1 the same box, 0 nothing in common. The same
    number in pixels and in shares of the picture, whose sides cancel out. Exact for the edges as
    they are written, so that rounding never decides which side of the limit it is on."""
    one, two = ({edge: Fraction(str(value)) for edge, value in box.items()} for box in (a, b))
    wide = min(one["right"], two["right"]) - max(one["left"], two["left"])
    high = min(one["bottom"], two["bottom"]) - max(one["top"], two["top"])
    common = max(wide, Fraction(0)) * max(high, Fraction(0))
    first, second = ((c["right"] - c["left"]) * (c["bottom"] - c["top"]) for c in (one, two))
    return common / (first + second - common)


def _performer(
    ours: list[Json], theirs: list[Json], limit: float | None
) -> tuple[list[Json], Json]:
    """The rows of every frame either person marked, and what they come to."""
    a, b = ({mark["time_ms"]: mark for mark in marks} for marks in (ours, theirs))
    if (a or b) and limit is None:
        raise LabelError("performer_limit_missing")
    least = Fraction(str(limit or 0))
    rows: list[Json] = []
    compared = seen = 0
    for time in sorted(a.keys() | b.keys()):
        left, right, what = a.get(time), b.get(time), f"performer@{time}ms"
        state = _choice(f"{what}.state", left and left["state"], right and right["state"])
        rows.append(state)
        compared += state["result"] != "not_compared"
        if left is None or right is None or not left["state"] == right["state"] == "visible":
            continue
        seen += 1
        overlap = _overlap(left["box"], right["box"])
        rows.append(
            {
                "what": f"{what}.overlap",
                "unit": "iou",
                "limit": limit,
                "a": left["box"],
                "a_uncertainty": left["uncertainty_px"],
                "b": right["box"],
                "b_uncertainty": right["uncertainty_px"],
                "uncertainty_unit": "px",
                "overlap": float(overlap),
                "result": "agreed" if overlap and overlap >= least else "disputed",
            }
        )
        rows.extend(_choice(f"{what}.{asked}", left[asked], right[asked]) for asked in QUESTIONS)
    result, reason = "insufficient_data", None
    if not a and not b:
        result, reason = "not_labelled", "nobody_marked"
    elif any(row["result"] == "disputed" for row in rows):
        result = "disputed"
    elif seen:
        result = "agreed"
    elif not a or not b:
        reason = "only_one_person"
    elif not a.keys() & b.keys():
        reason = "no_common_frame"
    else:
        # Of the same frames: somebody could not tell, or both say the performer is not in sight.
        reason = "never_seen_by_both" if compared else "cannot_tell"
    frames = {
        "a": len(a),
        "b": len(b),
        "both": len(a.keys() & b.keys()),
        "compared": compared,
        "not_compared": len(a.keys() | b.keys()) - compared,
    }
    return rows, {"result": result, "reason": reason, "frames": frames}


def compare(
    one: Json,
    two: Json,
    max_mark_ms: int,
    max_angle_degrees: float,
    min_performer_overlap: float | None = None,
) -> Json:
    """Every label of either person, side by side, each ``agreed``, ``disputed`` or
    ``not_compared`` (only one of them judged it). ``agreed_labels`` counts, when the whole is
    ``agreed``, what of each person's dataset item both judged and what is left out."""
    _check(one, two)
    a, b = one["labels"], two["labels"]
    rows: list[Json | None] = [
        _choice("action", a["action"], b["action"]),
        _choice("kicking_side", a["kicking_side"], b["kicking_side"]),
    ]

    def mark(what: str, left: Json | None, right: Json | None) -> Json | None:
        apart: Callable[[float, float], float] = lambda x, y: abs(x - y)  # noqa: E731
        return _measured(what, left, right, "time_ms", "uncertainty_ms", "ms", max_mark_ms, apart)

    for phase in PHASES:
        left, right = a["phases"][phase], b["phases"][phase]
        rows.append(_choice(f"{phase}.state", left["state"], right["state"]))
        for end in ("start", "end"):
            rows.append(mark(f"{phase}.{end}", left[end], right[end]))
    rows.append(mark("contact", a["contact"]["mark"], b["contact"]["mark"]))
    rows.append(mark("deepest_knee_bend", a["deepest_knee_bend"], b["deepest_knee_bend"]))

    def values(side: Json) -> dict[tuple[str, int], Json]:
        given = (v for v in side["angles"] if v["degrees"] is not None)
        return {(v["metric_id"], v["time_ms"]): v for v in given}

    ours, theirs = values(a), values(b)
    for spot in sorted(ours.keys() | theirs.keys()):
        metric, time = spot
        what, unit, error = f"{metric}@{time}ms", "degrees", "uncertainty_degrees"
        left, right, turn = ours.get(spot), theirs.get(spot), partial(_turn, metric)
        rows.append(_measured(what, left, right, unit, error, unit, max_angle_degrees, turn))

    spans = [
        sorted([span["first"]["time_ms"], span["last"]["time_ms"]] for span in side["occlusions"])
        for side in (a, b)
    ]
    # Whether there is one, not from when to when.
    same = "agreed" if bool(spans[0]) == bool(spans[1]) else "not_compared"
    occlusions = {"what": "occlusions", "a": spans[0], "b": spans[1], "result": same}

    # An export of version 1 has no word about the performer.
    who, performer = _performer(
        a.get("performer", []), b.get("performer", []), min_performer_overlap
    )
    found = [row for row in rows if row is not None] + who
    order = ("disputed", "agreed", "not_compared")
    # Without the occlusions: the page has no answer "none", so two empty lists agree although
    # perhaps nobody looked. That alone does not make the whole agreed.
    result = next(kind for kind in order if kind in [row["result"] for row in found])
    found.append(occlusions)
    results = [row["result"] for row in found]
    if performer["result"] == "insufficient_data" and result != "disputed":
        result = "insufficient_data"
    agreed_labels = None
    if result == "agreed":
        agreed_labels = {
            "a": _kept(one, agreed_item(one, two, found)),
            "b": _kept(two, agreed_item(two, one, found)),
        }
    return {
        "schema_name": "arty.annotation_comparison",
        "schema_version": 3,
        "fixture_id": one["fixture_id"],
        "video_sha256": one["video_sha256"],
        **strictest_terms((one, two)),
        "a": {"annotator": one["annotator"], "annotation_version": one["annotation_version"]},
        "b": {"annotator": two["annotator"], "annotation_version": two["annotation_version"]},
        "limits": {
            "max_mark_ms": max_mark_ms,
            "max_angle_degrees": max_angle_degrees,
            "min_performer_overlap": min_performer_overlap,
            "status": "experimental, not approved by a person",
        },
        "result": result,
        "counts": {kind: results.count(kind) for kind in order},
        "performer": performer,
        "agreed_labels": agreed_labels,
        "rows": found,
    }


def disputed_item(export: Json) -> Json | None:
    """The person's own dataset item, unchanged but for its status."""
    if export["dataset_item"] is None:
        return None
    item = copy.deepcopy(export["dataset_item"])
    item["annotation"]["status"] = "disputed"
    return item


def _parts(item: Json) -> Json:
    """How many labels of each kind the item holds. ``conditions`` counts the clip's own too."""
    truth = item["annotation"]["reference"]
    phases, who = truth["phases"], truth.get("performer")
    return {
        "phases": len(phases["labelled_phase_ids"] or PHASES) if phases else 0,
        "angles": len(truth["angles"]),
        "contact": int(truth["contact_ms"] is not None),
        "kicking_side": int(truth["kicking_side"] is not None),
        "performer_marks": len(who["marks"]) if who else 0,
        "conditions": len(item["conditions"]),
    }


def _agreed_phases(said: Json, phases: Json, agreed: set[str]) -> Json | None:
    """A phase with a boundary that only its own author judged goes as a whole."""
    if said["action"] == "no_action":  # one answer about all four of them
        return phases if "action" in agreed else None
    judged = phases["labelled_phase_ids"] or list(PHASES)

    def stands(phase: str) -> bool:
        ends = [end for end in ("start", "end") if said["phases"][phase][end]]
        return all(f"{phase}.{part}" in agreed for part in ("state", *ends))

    kept = [phase for phase in judged if stands(phase)]
    if not kept or len(kept) == len(judged):
        return phases if kept else None
    intervals = [one for one in phases["intervals"] if one["phase_id"] in kept]
    return {"scope": "partial", "labelled_phase_ids": kept, "intervals": intervals}


def _agreed_limits(export: Json, other: Json, agreed: set[str], truth: Json) -> str:
    """The person's own limits; a sentence about a label that is not kept goes with it."""
    said, limits = export["labels"], export["dataset_item"]["limits"].removeprefix(ONE_PERSON)
    closing = next((p for p, end in CLOSES_THE_SWING if said["phases"][p][end]), None)
    phases: Json | None = truth["phases"]
    kept = (phases["labelled_phase_ids"] or PHASES) if phases else ()
    if truth["contact_ms"] is None or closing not in kept:
        limits = limits.removesuffix(AFTER_LIMIT)
    if "action" not in agreed:
        limits = limits.removesuffix(ACTION_LIMITS["multiple_actions"])
    who = f"{other['annotator']} v{other['annotation_version']}"
    return f"{CONFIRMED.format(who)} {limits.strip()}".strip()


def agreed_item(export: Json, other: Json, rows: list[Json]) -> Json | None:
    """The person's own dataset item, reduced to what ``other`` judged too and did not dispute.
    None when nothing is left to score. ``rows`` are those of an ``agreed`` comparison."""
    if export["dataset_item"] is None:
        return None
    agreed = {row["what"] for row in rows if row["result"] == "agreed"}
    item = copy.deepcopy(export["dataset_item"])
    said, note = export["labels"], item["annotation"]
    truth = note["reference"]
    had_angles = bool(truth["angles"])
    if truth["phases"]:
        truth["phases"] = _agreed_phases(said, truth["phases"], agreed)
    truth["angles"] = [
        angle for angle in truth["angles"] if f"{angle['metric_id']}@{angle['time_ms']}ms" in agreed
    ]
    if "contact" not in agreed:
        truth["contact_ms"] = truth["contact_uncertainty_ms"] = None
    if "kicking_side" not in agreed:
        truth["kicking_side"] = None
    if truth.get("performer"):
        marks = truth["performer"]["marks"]
        marks = [mark for mark in marks if f"performer@{mark['time_ms']}ms.state" in agreed]
        truth["performer"] = truth["performer"] | {"marks": marks} if marks else None

    left = _parts(item)
    if not any(left[part] for part in left if part != "conditions"):
        return None
    if not any(left[part] for part in ("phases", "angles", "contact", "kicking_side")):
        note["method"] = "manual_boxes"
    elif had_angles and not truth["angles"]:
        note["method"] = "manual_times"
    # A condition the person added is not in the other one's item. One the clip has is in both.
    added = [
        *(["occlusion"] if said["occlusions"] else []),
        *(["multiple_shots"] if said["action"] == "multiple_actions" else []),
    ]
    theirs: list[str] = other["dataset_item"]["conditions"] if other["dataset_item"] else []
    item["conditions"] = [c for c in item["conditions"] if c not in added or c in theirs]
    item["limits"] = _agreed_limits(export, other, agreed, truth)
    return item


def _kept(export: Json, item: Json | None) -> Json:
    """What the ``agreed`` file of one person holds, or why there is none."""
    if export["dataset_item"] is None:
        return {"reason": "no_dataset_item", "kept": None, "left_out": None}
    whole = _parts(export["dataset_item"])
    kept = _parts(item) if item else dict.fromkeys(whole, 0)
    left_out = {part: whole[part] - kept[part] for part in whole}
    reason = None if item else "nothing_both_judged"
    return {"reason": reason, "kept": kept, "left_out": left_out}


def _is_agreed(comparison: Path) -> bool:
    """One that cannot be read settles nothing."""
    try:
        return read_file(comparison)["result"] == "agreed"
    except LabelError, OSError, KeyError, TypeError:
        return False


def _open_disputes(out: Path, exports: tuple[Json, Json]) -> list[tuple[str, dict[str, int]]]:
    """The comparisons in ``out`` that name one of these two people and did not end ``agreed``: the
    name of the file, and both people with the version it is about. One that the same two people
    made again with a later export, now or before, does not count any more."""
    if not out.is_dir():
        return []
    fixture = exports[0]["fixture_id"]
    now = {export["annotator"]: int(export["annotation_version"]) for export in exports}
    found: list[tuple[Path, dict[str, int]]] = []
    for path in out.iterdir():
        named = COMPARISON_NAME.fullmatch(path.name)
        if named and named[1] == fixture and path.is_file(follow_symlinks=False):
            about = {named[2]: int(named[3]), named[4]: int(named[5])}
            if about.keys() & now.keys() and about != now:
                found.append((path, about))

    def is_made_again(about: dict[str, int]) -> bool:
        return any(
            later != about
            and later.keys() == about.keys()
            and all(later[person] >= about[person] for person in about)
            for later in (now, *(other for _, other in found))
        )

    standing = [(path, about) for path, about in found if not is_made_again(about)]
    return sorted((path.name, about) for path, about in standing if not _is_agreed(path))


def _earlier(
    out: Path, exports: tuple[Json, Json], disputes: list[dict[str, int]]
) -> Iterator[Path]:
    """The files that comparisons of this clip left in ``out`` for these people, of any version,
    without the ``disputed`` ones that an open dispute is still about. The whole
    name counts (pilot-1 is not pilot-10), and a link or a folder is not ours."""
    ours = {
        f"{export['fixture_id']}.{export['annotator']}": export["annotator"] for export in exports
    }
    for path in list(out.iterdir()):
        named = WRITTEN_NAME.fullmatch(path.name)
        if not named or named[1] not in ours or not path.is_file(follow_symlinks=False):
            continue
        person, version, kind = ours[named[1]], int(named[2]), named[3]
        if kind == "disputed" and any(about.get(person, 0) >= version for about in disputes):
            continue
        yield path


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare two annotation exports of one video")
    parser.add_argument("one", type=Path)
    parser.add_argument("two", type=Path)
    parser.add_argument("--max-mark-ms", type=int, required=True)
    parser.add_argument("--max-angle-degrees", type=float, required=True)
    parser.add_argument(
        "--min-performer-overlap",
        type=float,
        help="more than 0, at most 1: what two boxes of one frame share of all they cover (IoU)",
    )
    parser.add_argument("--out", type=Path, required=True, help="a folder")
    options = parser.parse_args(arguments)
    try:
        given = (options.one, options.two)
        refuse_agent([*given, options.out])
        keep_private(given, [options.out])
        keep_recordings_private(given, options.out, "--out")
        # Written this way, NaN is refused too.
        if not (options.max_mark_ms >= 0 and 0 <= options.max_angle_degrees <= 180):
            raise LabelError("invalid_limit")
        overlap = options.min_performer_overlap
        if overlap is not None and not 0 < overlap <= 1:
            raise LabelError("invalid_limit")
        if any(newer_export(path) is not None for path in given):
            raise LabelError("newer_export_exists")
        exports: tuple[Json, Json] = _each(read_file, given)
        report = compare(*exports, options.max_mark_ms, options.max_angle_degrees, overlap)
        names = [f"{e['fixture_id']}.{e['annotator']}.v{e['annotation_version']}" for e in exports]
        stem = f"{names[0]}.with.{exports[1]['annotator']}.v{exports[1]['annotation_version']}"
        open_disputes = _open_disputes(options.out, exports)
        report["open_disputes"] = [name for name, _ in open_disputes]
        if open_disputes and report["agreed_labels"]:
            held = {"reason": "open_dispute", "kept": None, "left_out": None}
            report["agreed_labels"] = {"a": held, "b": held}
        targets: dict[Path, Json] = {options.out / f"{stem}.comparison.json": report}
        kind = "agreed" if report["result"] == "agreed" else "disputed"
        for name, export, other in zip(names, exports, reversed(exports), strict=True):
            if kind == "disputed":
                item = disputed_item(export)
            elif open_disputes:  # with somebody else, about a label that this one agrees with
                item = None
            else:
                item = agreed_item(export, other, report["rows"])
            if item is not None:
                targets[options.out / f"{name}.{kind}.dataset.json"] = as_dataset(item)
        # All of it can be written, or nothing is: a number that is no number stops here.
        contents = {path: encoded(content) for path, content in targets.items()}
        options.out.mkdir(parents=True, exist_ok=True)
        for path, whole in contents.items():
            write_whole(path, whole)
        # Last, so that a run that could not write its files takes nothing away.
        for path in _earlier(options.out, exports, [about for _, about in open_disputes]):
            if path not in contents:
                path.unlink()
    except (ValueError, OSError, RecursionError) as error:
        code = "file_error" if isinstance(error, OSError) else NO_EXPORT
        if isinstance(error, PrivateDataError):
            code = f"refused: {error}"
        print(error.code if isinstance(error, LabelError) else code, file=sys.stderr)
        return 2
    counts = ", ".join(f"{n} {kind}" for kind, n in report["counts"].items())
    who = report["performer"]
    said = f"{who['result']} ({who['reason']})" if who["reason"] else who["result"]
    marked = who["frames"]["compared"] + who["frames"]["not_compared"]
    if marked:
        said += f", {who['frames']['compared']} of {marked} marked frames compared"
    if open_disputes:
        said += f"; {len(open_disputes)} open dispute(s), see open_disputes"
    print(f"{report['result']}: {counts} (experimental limits); performer: {said}")
    return 0 if report["result"] == "agreed" else 1


if __name__ == "__main__":
    sys.exit(main())
