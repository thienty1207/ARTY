"""The comparison of performer marks and the drafts, checked by someone who did not write them.

Seeded, not random: a failing seed is named in the assertion and gives the same edits again. The
expected comparison comes from ``tests/support/annotation_check.py``, written from the contract.
"""

import contextlib
import copy
import json
import os
import random
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from app.tools.annotation.compare import compare, main
from app.tools.annotation.labels import LabelError, export
from app.tools.annotation.reader import check_export, read_file
from app.tools.annotation.session import Session, encoded
from app.tools.dataset import Dataset

from tests.support.annotation import TIMES, clip, prepared
from tests.support.annotation_check import QUESTIONS, Mark
from tests.support.annotation_check import compare as expected

Json = dict[str, Any]
MARKABLE = (0, 3, 7, 12, 20, 24)


@pytest.fixture(autouse=True)
def _no_fsync(monkeypatch: pytest.MonkeyPatch) -> None:
    """Thousands of saved steps; whether the disk has flushed them is not what is asked here."""
    monkeypatch.setattr(os, "fsync", lambda _: None)


# --- two people ----------------------------------------------------------------------------------


def _box(rng: random.Random) -> tuple[float, float, float, float]:
    left, right = sorted(rng.sample(range(21), 2))
    top, bottom = sorted(rng.sample(range(21), 2))
    return left / 20, top / 20, right / 20, bottom / 20


def _mark(rng: random.Random) -> Mark:
    state = rng.choices(("visible", "hidden", "outside", "unknown"), (7, 1, 1, 1))[0]
    if state != "visible":
        return Mark(state)
    box = _box(rng)
    at_edge = 0.0 in box[:2] or 1.0 in box[2:]
    answers = (rng.random() < 0.3, at_edge and rng.random() < 0.5, rng.random() < 0.3)
    return Mark(state, box, answers)


def _pair(rng: random.Random) -> tuple[dict[int, Mark], dict[int, Mark]]:
    """Frame index -> mark. The second is often a copy of the first, changed here and there."""
    one = {frame: _mark(rng) for frame in MARKABLE if rng.random() < rng.choice((0.1, 0.5, 0.9))}
    if rng.random() < 0.5:
        two = {frame: _mark(rng) for frame in MARKABLE if rng.random() < 0.5}
    else:
        two = dict(one)
        for frame in MARKABLE:
            if rng.random() < rng.choice((0.0, 0.1, 0.4)):
                if rng.random() < 0.3:
                    two.pop(frame, None)
                else:
                    two[frame] = _mark(rng)
    return one, two


def _labelled(
    folder: Path, annotator: str, marks: dict[int, Mark], order: random.Random
) -> tuple[Json, Path]:
    session = Session(folder, annotator)
    session.edit({"type": "set_action", "value": "one_kick"})
    session.edit({"type": "set_contact", "state": "marked", "frame": 17})
    for frame in order.sample(list(marks), len(marks)):
        mark = marks[frame]
        if mark.box is None:
            session.edit({"type": "set_performer", "frame": frame, "state": mark.state})
            continue
        edges = dict(zip(("left", "top", "right", "bottom"), mark.box, strict=True))
        session.edit({"type": "set_performer_box", "frame": frame, "uncertainty_px": 2} | edges)
        assert mark.answers is not None
        for question, value in zip(QUESTIONS, mark.answers, strict=True):
            session.edit(
                {"type": "answer_performer", "frame": frame, "question": question, "value": value}
            )
    written = session.export()
    path = folder.parent / annotator / "exports" / written["files"]["annotation"]
    return read_file(path), path


def _forget(folder: Path, *annotators: str) -> None:
    for annotator in annotators:
        shutil.rmtree(folder.parent / annotator, ignore_errors=True)


def check_pairs(root: Path, seeds: range) -> dict[str, int]:
    """Every pair through ``Session``, the command and the oracle. Returns what was met."""
    met: dict[str, int] = {}
    folder = prepared(root)  # one clip for all: the pictures are not what differs
    for seed in seeds:
        rng = random.Random(seed)  # noqa: S311 - repeatable test data
        _forget(folder, "annotator-a", "annotator-b")
        a, b = _pair(rng)
        one, one_path = _labelled(folder, "annotator-a", a, rng)
        two, two_path = _labelled(folder, "annotator-b", b, rng)
        limit = rng.choice((0.1, 0.25, 0.5, 0.75, 1.0))
        by_time = [{TIMES[frame]: mark for frame, mark in side.items()} for side in (a, b)]
        _, frames = expected(by_time[0], by_time[1], limit)
        shared = [f.overlap for f in frames.values() if f.overlap]
        if shared and rng.random() < 0.3:  # the limit lies exactly on a pair of boxes
            limit = float(rng.choice(shared))
        result, frames = expected(by_time[0], by_time[1], limit)

        report = compare(one, two, 40, 5.0, limit)
        rows = {row["what"]: row for row in report["rows"] if row["what"].startswith("performer@")}
        for time, frame in frames.items():
            mine = {
                what: row for what, row in rows.items() if what.startswith(f"performer@{time}m")
            }
            disputed = {w.split(".")[1] for w, row in mine.items() if row["result"] == "disputed"}
            assert disputed == frame.differs, (seed, time)
            state = mine[f"performer@{time}ms.state"]
            assert (state["result"] != "not_compared") == frame.compared, (seed, time)
            if frame.overlap is not None:
                got = mine[f"performer@{time}ms.overlap"]["overlap"]
                assert got == pytest.approx(float(frame.overlap), abs=1e-12), (seed, time)
        said = report["performer"]
        seen = any(f.overlap is not None for f in frames.values())
        both = a.keys() & b.keys()
        compared = sum(f.compared for f in frames.values())
        assert said["frames"] == {
            "a": len(a),
            "b": len(b),
            "both": len(both),
            "compared": compared,
            "not_compared": len(frames) - compared,
        }, seed
        # Two readings section 6 does not settle, both stated by the product's reason: nobody
        # marked anything, and frames compared on state alone without the performer ever in sight.
        if not a and not b:
            want = ("not_labelled", "nobody_marked")
        elif result == "disagree":
            want = ("disputed", None)
        elif seen:
            want = ("agreed", None)
        elif not a or not b:
            want = ("insufficient_data", "only_one_person")
        elif not both:
            want = ("insufficient_data", "no_common_frame")
        elif result == "insufficient_data":
            want = ("insufficient_data", "cannot_tell")
        else:
            want = ("insufficient_data", "never_seen_by_both")
        assert (said["result"], said["reason"]) == want, seed

        swapped = compare(two, one, 40, 5.0, limit)
        assert (swapped["result"], swapped["counts"]) == (report["result"], report["counts"]), seed
        assert swapped["performer"]["result"] == said["result"], seed
        assert swapped["performer"]["reason"] == said["reason"], seed
        assert [(r["what"], r["result"], r.get("overlap")) for r in swapped["rows"]] == [
            (r["what"], r["result"], r.get("overlap")) for r in report["rows"]
        ], seed

        out = root / str(seed) / "out"
        arguments = [str(one_path), str(two_path), "--out", str(out), "--max-mark-ms", "40"]
        arguments += ["--max-angle-degrees", "5", "--min-performer-overlap", repr(limit)]
        overall = (
            "disputed"
            if want[0] == "disputed"
            else "insufficient_data"
            if want[0] == "insufficient_data"
            else "agreed"
        )
        assert report["result"] == overall, seed
        assert main(arguments) == (0 if overall == "agreed" else 1), seed
        names = sorted(path.name for path in out.iterdir())
        assert len(names) == 3, (seed, names)  # agreed or not: the report and a file each
        for path in out.glob("*.disputed.dataset.json"):
            items = Dataset.model_validate(json.loads(path.read_bytes())).items
            assert [i.annotation and i.annotation.status for i in items] == ["disputed"], seed
        met[want[1] or want[0]] = met.get(want[1] or want[0], 0) + 1
        met["on_the_limit"] = met.get("on_the_limit", 0) + any(
            f.overlap is not None and float(f.overlap) == limit for f in frames.values()
        )
    return met


def test_seeded_pairs_compare_as_the_contract_says(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    met = check_pairs(tmp_path, range(25))
    assert met["agreed"] and met["disputed"] and met["on_the_limit"], met


# --- changed by hand -----------------------------------------------------------------------------


def _changes(export_: Json) -> Iterator[tuple[str, Callable[[Json], None]]]:
    """Every field of every performer mark, in the export's labels, in its item, or in both."""
    marks = export_["labels"]["performer"]
    own = export_["dataset_item"]["annotation"]["reference"]["performer"]["marks"]
    others: dict[str, tuple[Any, ...]] = {
        "state": ("hidden", "visible", "outside", "seen", None),
        "uncertainty_px": (3, 0, -1, 1e308, 10**400, float("nan"), "2", None, True),
        "time_ms": (1, 40, 999999, -40, 10**400, float("nan"), "0", None, 12.0),
        "frame_index": (1, 24, 25, -1, 10**400, float("inf"), "3", None, True),
        "source_pts_ms": (1, 10**400, float("nan"), None),
        **{question: (True, False, None, 1, "true") for question in QUESTIONS},
        "extra": (1, None),
    }
    edges: tuple[Any, ...] = (0.0, 0.3, 1.0, 1.5, -0.1, 1e308, float("nan"), float("-inf"), None)
    for index, mark in enumerate(marks):
        for field, values in others.items():
            for number, value in enumerate(values):
                if field in mark and mark[field] == value and type(mark[field]) is type(value):
                    continue

                def both(doc: Json, i: int = index, f: str = field, v: Any = value) -> None:
                    labels(doc, i, f, v)
                    item(doc, i, f, v)

                def labels(doc: Json, i: int = index, f: str = field, v: Any = value) -> None:
                    doc["labels"]["performer"][i][f] = v

                def item(doc: Json, i: int = index, f: str = field, v: Any = value) -> None:
                    reference = doc["dataset_item"]["annotation"]["reference"]
                    reference["performer"]["marks"][i][f] = v

                yield f"labels[{index}].{field}={number}", labels
                if field in own[index] or field == "extra":
                    yield f"item[{index}].{field}={number}", item
                    yield f"both[{index}].{field}={number}", both
        if mark["state"] != "visible":
            continue
        for edge in mark["box"]:
            for number, value in enumerate(edges):
                if mark["box"][edge] == value:
                    continue

                def box_of(place: Json, e: str = edge, v: Any = value) -> None:
                    place["box"][e] = v

                def in_labels(doc: Json, i: int = index, f: Any = box_of) -> None:
                    f(doc["labels"]["performer"][i])

                def in_item(doc: Json, i: int = index, f: Any = box_of) -> None:
                    f(doc["dataset_item"]["annotation"]["reference"]["performer"]["marks"][i])

                def in_both(doc: Json, a: Any = in_labels, b: Any = in_item) -> None:
                    a(doc)
                    b(doc)

                yield f"labels[{index}].box.{edge}={number}", in_labels
                yield f"item[{index}].box.{edge}={number}", in_item
                yield f"both[{index}].box.{edge}={number}", in_both


def _lists(export_: Json) -> Iterator[tuple[str, Callable[[Json], None]]]:
    """The marks as a list: twice, out of order, gone, and the versions that do not fit them."""
    changes: dict[str, Callable[[list[Json]], None]] = {
        "duplicated": lambda marks: marks.insert(0, copy.deepcopy(marks[0])),
        "unsorted": lambda marks: marks.reverse(),
        "one_gone": lambda marks: marks.pop(0),
        "all_gone": lambda marks: marks.clear(),
    }
    for name, change in changes.items():

        def labels(doc: Json, f: Callable[[list[Json]], None] = change) -> None:
            f(doc["labels"]["performer"])

        def item(doc: Json, f: Callable[[list[Json]], None] = change) -> None:
            f(doc["dataset_item"]["annotation"]["reference"]["performer"]["marks"])

        def both(doc: Json, a: Any = labels, b: Any = item) -> None:
            a(doc)
            b(doc)

        yield f"labels.{name}", labels
        yield f"item.{name}", item
        yield f"both.{name}", both

    def version_1(doc: Json) -> None:
        doc["schema_version"] = 1

    def version_1_labels_dropped(doc: Json) -> None:
        version_1(doc)
        del doc["labels"]["performer"]

    def version_2_without(doc: Json) -> None:
        del doc["labels"]["performer"]

    def version_2_item_without(doc: Json) -> None:
        del doc["dataset_item"]["annotation"]["reference"]["performer"]

    yield "version_1_with_marks", version_1
    yield "version_1_item_keeps_marks", version_1_labels_dropped
    yield "version_2_labels_without", version_2_without
    yield "version_2_item_without", version_2_item_without
    for wrong in (3, 2.0, True, "2", None):
        yield f"version={wrong!r}", lambda doc, v=wrong: doc.__setitem__("schema_version", v)
    yield (
        "method_version=2",
        lambda doc: doc["dataset_item"]["annotation"]["reference"]["performer"].__setitem__(
            "method_version", 2
        ),
    )


def tamper(folder: Path) -> tuple[int, int, list[str]]:
    """(refused, taken as a real difference, taken with a report that says nothing new)."""
    marks = {
        3: Mark("visible", (0.2, 0.1, 0.5, 0.9), (True, False, False)),
        7: Mark("hidden"),
        12: Mark("visible", (0.0, 0.1, 0.25, 0.9), (False, True, True)),
        20: Mark("unknown"),
    }
    order = random.Random(0)  # noqa: S311 - repeatable test data
    clip_folder = prepared(folder)
    one, _ = _labelled(clip_folder, "annotator-a", marks, order)
    two, _ = _labelled(clip_folder, "annotator-b", marks, order)
    plain = compare(one, two, 40, 5.0, 0.5)
    refused, different, silent = 0, 0, []
    for name, change in (*_changes(one), *_lists(one)):
        changed = copy.deepcopy(one)
        change(changed)
        if json.dumps(changed, sort_keys=True) == json.dumps(one, sort_keys=True):
            continue  # that value was already there
        try:
            report = compare(changed, two, 40, 5.0, 0.5)
        except LabelError:
            refused += 1
            continue
        if report == plain:
            silent.append(name)
        else:
            different += 1
    return refused, different, silent


def test_a_changed_performer_field_is_refused_or_shows(tmp_path: Path) -> None:
    refused, different, silent = tamper(tmp_path)
    assert refused > 500 and different
    # An item without a change of its labels cannot be a difference: it has to be refused.
    assert not silent, silent


def test_a_refused_comparison_leaves_no_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = prepared(tmp_path)
    marks = {3: Mark("visible", (0.2, 0.1, 0.5, 0.9), (True, False, False))}
    _, one_path = _labelled(folder, "annotator-a", marks, random.Random(0))  # noqa: S311 - repeatable test data
    two, two_path = _labelled(folder, "annotator-b", marks, random.Random(0))  # noqa: S311 - repeatable test data
    two["labels"]["performer"][0]["box"]["left"] = 0.4
    two_path.write_bytes(encoded(two))
    out = tmp_path / "out"
    arguments = [str(one_path), str(two_path), "--out", str(out), "--max-mark-ms", "40"]
    arguments += ["--max-angle-degrees", "5", "--min-performer-overlap", "0.5"]
    assert main(arguments) == 2
    assert not out.exists()
    assert capsys.readouterr().err.strip() == "export_contradicts_itself"

    text = one_path.read_text(encoding="utf-8")
    twice = text.replace('"state": "visible",', '"state": "hidden",\n "state": "visible",', 1)
    assert twice != text  # the later value would hide the earlier one
    two_path.write_text(twice.replace("annotator-a", "annotator-b"), encoding="utf-8")
    assert main(arguments) == 2
    assert not out.exists()
    assert capsys.readouterr().err.strip() == "not_an_annotation_export"


# --- drafts --------------------------------------------------------------------------------------


def _edit(rng: random.Random) -> Json:
    """Any edit the page sends, many of them refused."""
    frame = rng.choice((*MARKABLE, 14, 17))
    phase = rng.choice(("approach", "preparation", "swing", "follow_through"))
    box = dict(zip(("left", "top", "right", "bottom"), _box(rng), strict=True))
    question = rng.choice(QUESTIONS)
    choices: tuple[tuple[int, Json], ...] = (
        (6, {"type": "set_performer_box", "frame": frame, "uncertainty_px": 2} | box),
        (9, {"type": "answer_performer", "frame": frame, "question": question,
             "value": rng.random() < 0.3}),
        (2, {"type": "set_performer", "frame": frame,
             "state": rng.choice(("hidden", "outside", "unknown"))}),
        (2, {"type": "remove_performer", "frame": frame}),
        (1, {"type": "set_action", "value": rng.choice(
            ("not_stated", "one_kick", "no_action", "multiple_actions", "unknown"))}),
        (1, {"type": "set_boundary", "phase": phase, "frame": frame,
             "boundary": rng.choice(("start", "end"))}),
        (1, {"type": "clear_boundary", "phase": phase, "boundary": rng.choice(("start", "end"))}),
        (1, {"type": "set_phase", "phase": phase, "state": rng.choice(("unlabelled", "absent"))}),
        (1, {"type": "set_contact", "frame": frame,
             "state": rng.choice(("unlabelled", "marked", "not_visible"))}),
        (1, {"type": "set_kicking_side", "value": rng.choice((None, "left", "unknown"))}),
        (1, {"type": "place_point", "frame": frame, "landmark": "left_knee",
             "x": rng.random(), "y": rng.random(), "uncertainty_px": 2}),
        (1, {"type": "set_note", "text": rng.choice(("", "late", "  "))}),
    )  # fmt: skip
    return rng.choices([e for _, e in choices], [w for w, _ in choices])[0]


def walk(root: Path, seeds: range) -> dict[str, int]:
    """Edits and undos with a list of drafts kept here, saved, opened again and exported."""
    met = {"exported": 0, "blocked": 0, "blocked_by_a_question": 0, "items": 0, "undone": 0}
    folder = prepared(root, clip())
    for seed in seeds:
        rng = random.Random(seed)  # noqa: S311 - repeatable test data
        _forget(folder, "annotator-a")
        session = Session(folder, "annotator-a")
        history = [copy.deepcopy(session.draft)]
        for _ in range(rng.randrange(2, 40)):
            if rng.random() < 0.2:
                if len(history) > 1:
                    session.undo()
                    history.pop()
                    met["undone"] += 1
                else:
                    with pytest.raises(LabelError, match="nothing_to_undo"):
                        session.undo()
            else:
                with contextlib.suppress(LabelError):
                    session.edit(_edit(rng))
                if session.draft != history[-1]:
                    history.append(copy.deepcopy(session.draft))
            assert session.draft == history[-1], seed
        if rng.random() < 0.5:  # close what is open, so that enough of them reach an export
            session.edit({"type": "set_action", "value": "one_kick"})
            for key, mark in list(session.draft["performer"].items()):
                for question in QUESTIONS:
                    if mark["state"] == "visible" and mark[question] is None:
                        session.edit({"type": "answer_performer", "frame": int(key),
                                      "question": question, "value": False})  # fmt: skip
        state = session.state()
        again = Session(folder, "annotator-a")
        assert again.state() | {"can_undo": state["can_undo"]} == state, seed

        unanswered = [
            f"performer:{key}"
            for key, mark in sorted(again.draft["performer"].items(), key=lambda m: int(m[0]))
            if mark["state"] == "visible" and None in [mark[q] for q in QUESTIONS]
        ]
        named = [p["where"] for p in state["problems"] if p["code"] == "performer_question_open"]
        assert named == unanswered, seed
        if state["problems"]:
            with pytest.raises(LabelError, match="not_valid"):
                again.export()
            met["blocked"] += 1
            met["blocked_by_a_question"] += bool(unanswered)
            continue
        written = again.export()
        exports = folder.parent / "annotator-a" / "exports"
        finished = read_file(exports / written["files"]["annotation"])
        check_export(finished)
        item = json.loads((folder / "item.json").read_bytes())
        assert finished == json.loads(encoded(export(session.draft, session.clip, item, 1))), seed
        assert again.export()["new"] is False, seed
        met["exported"] += 1
        if written["files"]["dataset"]:
            Dataset.model_validate(json.loads((exports / written["files"]["dataset"]).read_bytes()))
            met["items"] += 1
    return met


def test_seeded_edits_saved_and_opened_again_export_the_same(tmp_path: Path) -> None:
    met = walk(tmp_path, range(25))
    assert met["items"] and met["blocked_by_a_question"] and met["undone"], met
