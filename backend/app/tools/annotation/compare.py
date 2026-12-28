"""Compares two people's exports of one video and says where they disagree.

    python -m app.tools.annotation.compare A.annotation.json B.annotation.json \
        --max-mark-ms 80 --max-angle-degrees 10 [--min-performer-overlap SHARE] --out FOLDER

The limits are an experiment the caller states; nobody has approved a value. The last one is needed
when either person marked who performs the action. Those marks are compared on the same frame only,
never on a near one, and without a frame on which both saw the performer, or at least one dispute,
they are ``insufficient_data``: then nothing else can make the whole ``agreed``. Nothing is merged,
averaged or chosen: each person's labels stay their own. Unless the whole is ``agreed``, both are
written again as ``disputed``, which the evaluator keeps and never scores: people who could not be
compared have not agreed either. After that, the ``disputed`` files that earlier runs left in FOLDER
for this clip and either of these two people, of any version, are removed. Nothing here makes a
label ``coach_reviewed``; only a coach can. Before anything is compared, ``reader`` holds each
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
from collections.abc import Callable, Iterable
from fractions import Fraction
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

from app.tools.annotation.geometry import LEAN_METHOD
from app.tools.annotation.labels import (
    ANNOTATOR,
    EXPORT_SCHEMA,
    FIXTURE_ID,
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
DISPUTED_NAME = re.compile(r"(.+)\.v[1-9][0-9]*\.disputed\.dataset\.json")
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
    ``not_compared`` (only one of them judged it)."""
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

    # An export of version 1 has no word about the performer.
    who, performer = _performer(
        a.get("performer", []), b.get("performer", []), min_performer_overlap
    )
    found = [row for row in rows if row is not None] + who
    results = [row["result"] for row in found]
    order = ("disputed", "agreed", "not_compared")
    result = next(kind for kind in order if kind in results)
    if performer["result"] == "insufficient_data" and result != "disputed":
        result = "insufficient_data"
    return {
        "schema_name": "arty.annotation_comparison",
        "schema_version": 2,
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
        "rows": found,
    }


def disputed_item(export: Json) -> Json | None:
    """The person's own dataset item, unchanged but for its status."""
    if export["dataset_item"] is None:
        return None
    item = copy.deepcopy(export["dataset_item"])
    item["annotation"]["status"] = "disputed"
    return item


def _earlier(out: Path, exports: Iterable[Json]) -> list[Path]:
    """The disputed items that comparisons of this clip left in ``out`` for these people, of any
    version. The whole name counts (pilot-1 is not pilot-10), and a link or a folder is not ours."""
    ours = {f"{export['fixture_id']}.{export['annotator']}" for export in exports}
    return [
        path
        for path in out.iterdir()
        if (named := DISPUTED_NAME.fullmatch(path.name))
        and named[1] in ours
        and path.is_file(follow_symlinks=False)
    ]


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
        targets: dict[Path, Json] = {options.out / f"{stem}.comparison.json": report}
        if report["result"] != "agreed":
            for name, export in zip(names, exports, strict=True):
                item = disputed_item(export)
                if item is not None:
                    targets[options.out / f"{name}.disputed.dataset.json"] = as_dataset(item)
        # All of it can be written, or nothing is: a number that is no number stops here.
        contents = {path: encoded(content) for path, content in targets.items()}
        options.out.mkdir(parents=True, exist_ok=True)
        for path, whole in contents.items():
            write_whole(path, whole)
        # Last, so that a run that could not write its files takes nothing away.
        for path in _earlier(options.out, exports):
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
    print(f"{report['result']}: {counts} (experimental limits); performer: {said}")
    return 0 if report["result"] == "agreed" else 1


if __name__ == "__main__":
    sys.exit(main())
