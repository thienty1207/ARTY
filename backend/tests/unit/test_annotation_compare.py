"""P14-ANNOTATE: where two people disagree, stated and kept, never settled by the tool.

Both "people" here are test data on a drawn clip.
"""

import copy
import importlib
import json
import os
import random
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from app.tools.annotation.compare import agreed_item, compare, main
from app.tools.annotation.labels import (
    ACTIONS,
    PHASES,
    LabelError,
    apply,
    dataset_file,
    export,
    new_draft,
    problems,
)
from app.tools.annotation.reader import check_export
from app.tools.annotation.session import encoded
from app.tools.dataset import Dataset, evaluate
from app.tools.private_data import agent_session

from tests.support.annotation import (
    ONE_KICK,
    PERFORMER,
    VERSION_1,
    Json,
    answers,
    boundary,
    clip,
    item,
    performer_box,
    point,
)

CLIP = clip()
ACTION: Json = {"type": "set_action", "value": "one_kick"}
LEG = (
    ACTION,
    point(3, "left_hip", 0.25, 0.1),
    point(3, "left_knee", 0.25, 0.5),
    point(3, "left_ankle", 0.45, 0.5),
)


def _export(annotator: str, *edits: Json, facts: Json = CLIP, version: int = 1) -> Json:
    draft = new_draft(facts, annotator)
    for edit in edits:
        draft = apply(draft, facts, edit)
    return json.loads(encoded(export(draft, facts, item(facts), version)))


def _row(report: Json, what: str) -> Json:
    (found,) = (row for row in report["rows"] if row["what"] == what)
    return found


def test_the_same_labels_agree() -> None:
    a, b = (_export(name, *ONE_KICK, *LEG) for name in ("annotator-a", "annotator-b"))
    report = compare(a, b, 0, 0)
    assert report["result"] == "agreed" and report["counts"]["disputed"] == 0
    assert _row(report, "left_knee_angle@120ms")["difference"] == 0
    assert "experimental" in report["limits"]["status"]


def test_a_mark_apart_by_more_than_the_limit_is_disputed() -> None:
    a = _export("annotator-a", *ONE_KICK)
    # Contact two frames of 40 ms later.
    later: Json = {"type": "set_contact", "state": "marked", "frame": 19}
    b = _export("annotator-b", *ONE_KICK, later)
    row = _row(compare(a, b, 79, 10), "contact")
    assert (row["a"], row["b"], row["difference"], row["unit"]) == (680, 760, 80, "ms")
    assert (row["a_uncertainty"], row["result"]) == (40, "disputed")
    assert _row(compare(a, b, 80, 10), "contact")["result"] == "agreed"  # at the limit, not over


def test_an_angle_is_compared_at_the_same_joint_and_frame() -> None:
    a = _export("annotator-a", *LEG)
    # Ankle at (90, 90) px instead of (90, 50): the knee opens from 90 to 135 degrees.
    b = _export("annotator-b", *LEG, point(3, "left_ankle", 0.45, 0.9))
    row = _row(compare(a, b, 0, 44.9), "left_knee_angle@120ms")
    assert row["difference"] == pytest.approx(45) and row["result"] == "disputed"
    assert _row(compare(a, b, 0, 45.1), "left_knee_angle@120ms")["result"] == "agreed"
    moved = (ACTION, *(edit | {"frame": 4} for edit in LEG[1:]))
    report = compare(a, _export("annotator-b", *moved), 0, 10)
    assert _row(report, "left_knee_angle@120ms")["result"] == "not_compared"
    assert _row(report, "left_knee_angle@120ms")["difference"] is None
    assert _row(report, "left_knee_angle@160ms")["a"] is None
    assert report["result"] == "agreed"


def test_a_lean_goes_round_the_circle() -> None:
    def upside_down(shift: float) -> list[Json]:
        hips = [point(0, f"{side}_hip", 0.5, 0.2) for side in ("left", "right")]
        tops = [point(0, f"{side}_shoulder", 0.5 + shift, 0.9) for side in ("left", "right")]
        return [ACTION, *hips, *tops]

    a = _export("annotator-a", *upside_down(0.005))
    b = _export("annotator-b", *upside_down(-0.005))
    row = _row(compare(a, b, 0, 5), "trunk_lean_image_plane@0ms")
    assert row["a"] > 179 and row["b"] < -179 and row["difference"] < 2
    assert row["result"] == "agreed"


@pytest.mark.parametrize(
    ("change", "what", "result"),
    [
        ({"type": "set_kicking_side", "value": "left"}, "kicking_side", "disputed"),
        ({"type": "set_kicking_side", "value": "unknown"}, "kicking_side", "not_compared"),
        (
            {"type": "set_phase", "phase": "approach", "state": "absent"},
            "approach.state",
            "disputed",
        ),
        (
            {"type": "set_phase", "phase": "approach", "state": "unknown"},
            "approach.state",
            "not_compared",
        ),
    ],
)
def test_not_judged_is_no_disagreement(change: Json, what: str, result: str) -> None:
    a = _export("annotator-a", *ONE_KICK)
    b = _export("annotator-b", *ONE_KICK, change)
    assert _row(compare(a, b, 0, 0), what)["result"] == result


def test_one_kick_against_none_is_disputed() -> None:
    a = _export("annotator-a", *ONE_KICK)
    b = _export("annotator-b", {"type": "set_action", "value": "no_action"})
    report = compare(a, b, 1000, 180)
    assert _row(report, "action")["result"] == report["result"] == "disputed"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"annotator": "annotator-a"}, "same_annotator"),
        ({"video_sha256": "cd" * 32}, "different_video"),
        ({"rotation_degrees": 90}, "different_video"),
        ({"duration_ms": 1}, "different_video"),
        ({"schema_version": 3}, "not_an_annotation_export"),
        ({"status": "coach_reviewed"}, "not_a_person"),
        ({"annotator": "model"}, "not_a_person"),
    ],
)
def test_what_cannot_be_compared_is_refused(change: Json, code: str) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    with pytest.raises(LabelError, match=code):
        compare(a, b | change, 0, 0)


def _run(folder: Path, a: Any, b: Any, *limits: str) -> int:
    for name, content in (("a", a), ("b", b)):
        (folder / f"{name}.json").write_bytes(encoded(content))
    limits = limits or ("--max-mark-ms", "40", "--max-angle-degrees", "10")
    out = str(folder / "out")
    return main([str(folder / "a.json"), str(folder / "b.json"), *limits, "--out", out])


def _as_the_owner(monkeypatch: pytest.MonkeyPatch, folder: Path) -> Path:
    """His folder, in his own session. The stored files of version 1 call their drawn clip his
    recording, so ``main`` takes them nowhere else."""
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    kept = folder / "arty-private"
    kept.mkdir()
    return kept


@pytest.mark.parametrize(
    ("with_item", "redistribution"), [(True, "not_allowed"), (False, "not_allowed"), (False, None)]
)
def test_what_is_made_of_a_private_clip_stays_in_the_private_folder(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    with_item: bool,
    redistribution: str | None,
) -> None:
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    for one in (a, b):
        if not with_item:  # several actions: the dataset has no field for what was said
            several = {"type": "set_action", "value": "multiple_actions"}
            one.update(_export(one["annotator"], several))
            assert one["dataset_item"] is None
        for part in filter(None, (one, one["dataset_item"])):
            part["license"] = part["license"] | {"redistribution": redistribution}
    assert _run(tmp_path, a, b) == 2
    assert "arty-private" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
    (tmp_path / "arty-private").mkdir()
    assert _run(tmp_path / "arty-private", a, b) == 0
    assert any((tmp_path / "arty-private" / "out").iterdir())
    monkeypatch.setenv("CLAUDECODE", "1")
    capsys.readouterr()
    assert _run(tmp_path, a, b) == 2  # an agent, from a folder with an ordinary name
    assert "no agent opened" in capsys.readouterr().err


def _from(export: Json, redistribution: str | None, source: str) -> Json:
    """The export of a clip with another licence and source, in both places that say it."""
    for part in filter(None, (export, export["dataset_item"])):
        part["license"] = part["license"] | {"redistribution": redistribution}
        part["source"] = part["source"] | {"type": source}
    return export


@pytest.mark.parametrize("redistribution", ["allowed", "numbers_only", "not_allowed", None])
def test_a_recording_of_the_owner_is_private_whatever_its_licence_says(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    redistribution: str | None,
) -> None:
    said = (redistribution, "owner_recording")
    drawn = _export("annotator-a", *ONE_KICK)
    own = _from(_export("annotator-b", *ONE_KICK), *said)
    # These two are refused anyway, with a code that tells something about the labels.
    marked = _from(_export("annotator-b", *ONE_KICK, *PERFORMER), *said)
    broken = own | {"labels": None}
    pairs = [pair for one in (own, marked, broken) for pair in ((drawn, one), (one, drawn))]
    monkeypatch.setenv("CLAUDECODE", "1")
    for a, b in pairs:
        assert _run(tmp_path, a, b) == 2
        seen = capsys.readouterr()
        assert "no agent opened" in seen.err and not seen.out
        assert "syn-clip" not in seen.err and tmp_path.name not in seen.err
        assert not (tmp_path / "out").exists()
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    for a, b in pairs:
        assert _run(tmp_path, a, b) == 2
        assert "arty-private" in capsys.readouterr().err
        assert not (tmp_path / "out").exists()
    if redistribution is not None:  # the dataset has no word for a licence that is not known
        (tmp_path / "arty-private").mkdir()
        assert _run(tmp_path / "arty-private", drawn, own) == 0


def test_the_report_says_how_private_it_is(tmp_path: Path) -> None:
    """A renamed copy is known by these two keys (tests/harness/test_private_files.py)."""
    drawn, licensed, owner = "synthetic_generator", "licensed_download", "owner_recording"
    several = {"type": "set_action", "value": "multiple_actions"}  # so there is no dataset item
    a, b = (_export(name, several) for name in ("annotator-a", "annotator-b"))
    for ours, theirs, licence, source in (
        (("allowed", drawn), ("allowed", drawn), "allowed", drawn),
        (("allowed", drawn), ("numbers_only", licensed), "numbers_only", licensed),
        (("allowed", owner), ("numbers_only", drawn), "numbers_only", owner),
        (("not_allowed", drawn), ("allowed", licensed), "not_allowed", licensed),
        ((None, drawn), ("allowed", drawn), "not_allowed", drawn),
    ):
        one, two = _from(a, *ours), _from(b, *theirs)
        for report in (compare(one, two, 0, 0), compare(two, one, 0, 0)):
            assert report["license"] == {"redistribution": licence}
            assert report["source"] == {"type": source}
    assert _run(tmp_path, *(_export(name, several) for name in ("annotator-a", "annotator-b"))) == 0
    (only,) = (tmp_path / "out").iterdir()
    assert '"redistribution": "allowed"' in only.read_text(encoding="utf-8")


def test_both_answers_stay_and_the_evaluator_scores_neither(tmp_path: Path) -> None:
    a = _export("annotator-a", *ONE_KICK)
    b = _export("annotator-b", *ONE_KICK, boundary("swing", "start", 16))
    kept = copy.deepcopy((a, b))
    assert _run(tmp_path, a, b) == 1
    names = {path.name for path in (tmp_path / "out").iterdir()}
    assert names == {
        "syn-clip.annotator-a.v1.with.annotator-b.v1.comparison.json",
        "syn-clip.annotator-a.v1.disputed.dataset.json",
        "syn-clip.annotator-b.v1.disputed.dataset.json",
    }
    for name, original in zip("ab", kept, strict=True):
        path = tmp_path / "out" / f"syn-clip.annotator-{name}.v1.disputed.dataset.json"
        data = Dataset.model_validate_json(path.read_bytes())
        mine = json.loads(path.read_bytes())["items"][0]
        assert mine["annotation"].pop("status") == "disputed"
        original["dataset_item"]["annotation"].pop("status")
        assert mine == original["dataset_item"]  # nothing merged, nothing moved
        report = evaluate(data, {})
        assert report["human"]["labelled_items"] == report["coach"]["labelled_items"] == 0
        assert [entry["reason"] for entry in report["excluded"]] == ["disputed"]
    assert json.loads((tmp_path / "a.json").read_bytes()) == _export("annotator-a", *ONE_KICK)


@pytest.mark.parametrize("result", ["insufficient_data", "not_compared"])
def test_two_people_who_could_not_be_compared_are_not_scored_as_agreed(
    tmp_path: Path, result: str
) -> None:
    """Only A's ordinary export would be left to combine, and it counts as an agreed label."""
    a = _export("annotator-a", *ONE_KICK)
    b = _export("annotator-b", *ONE_KICK, *PERFORMER)  # only this one says who kicks
    if result == "not_compared":  # nothing that both of them judged
        b = _export("annotator-b", {"type": "set_action", "value": "unknown"})
    assert compare(a, b, 40, 10, 0.5)["result"] == result
    assert _run(tmp_path, a, b, *OVERLAP, "0.5") == 1
    said = [one["dataset_item"] for one in (a, b) if one["dataset_item"]]
    assert len(said) == (1 if result == "not_compared" else 2)
    paths = sorted((tmp_path / "out").glob("*.disputed.dataset.json"))
    for path, own in zip(paths, said, strict=True):
        whole = json.loads(path.read_bytes())
        assert whole["items"] == [own | {"annotation": own["annotation"] | {"status": "disputed"}}]
        report = evaluate(Dataset.model_validate(whole), {})
        assert report["human"]["labelled_items"] == 0
        assert [entry["reason"] for entry in report["excluded"]] == ["disputed"]


LEFT: Json = {"type": "set_kicking_side", "value": "left"}


def _disputed(annotator: str, version: int, fixture_id: str = "syn-clip") -> str:
    return f"{fixture_id}.{annotator}.v{version}.disputed.dataset.json"


def _dispute(folder: Path) -> tuple[Json, set[str]]:
    """Two people disagree and it is written down: what A said, and the names of the files."""
    a, b = _export("annotator-a", *ONE_KICK), _export("annotator-b", *ONE_KICK, LEFT)
    assert _run(folder, a, b) == 1
    names = {path.name for path in (folder / "out").iterdir()}
    assert {_disputed("annotator-a", 1), _disputed("annotator-b", 1)} < names
    return a, names


@pytest.mark.parametrize("b_first", [False, True])
def test_a_new_comparison_takes_away_the_disputed_items_of_the_earlier_one(
    tmp_path: Path, b_first: bool
) -> None:
    a, before = _dispute(tmp_path)
    out = tmp_path / "out"
    v2 = _export("annotator-b", *ONE_KICK, LEFT, boundary("swing", "start", 16), version=2)
    assert _run(tmp_path, *((v2, a) if b_first else (a, v2))) == 1  # still not agreed
    left = {path.name for path in out.glob("*.disputed.dataset.json")}
    assert left == {_disputed("annotator-a", 1), _disputed("annotator-b", 2)}
    v10 = _export("annotator-b", *ONE_KICK, version=10)
    assert _run(tmp_path, *((v10, a) if b_first else (a, v10))) == 0
    after = {path.name for path in out.iterdir()}
    assert not [name for name in after if "disputed" in name]
    # What each comparison found is kept.
    comparisons = {name for name in after if "comparison" in name}
    assert len(comparisons) == 3 and {name for name in before if "comparison" in name} < after
    assert after - comparisons == {_agreed("annotator-a"), _agreed("annotator-b", 10)}


def test_only_the_disputed_items_of_this_clip_and_these_two_are_taken_away(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    gone = {_disputed("annotator-a", 1), _disputed("annotator-a", 12), _disputed("annotator-b", 3)}
    kept = {
        _disputed("annotator-c", 1),
        _disputed("annotator-ab", 1),
        _disputed("annotator-a.v1", 1),
        _disputed("annotator-a", 1, "syn-clip-1"),
        _disputed("annotator-a", 1, "syn-clip0"),
        _disputed("annotator-a", 1, "my-syn-clip"),
        _disputed("annotator-a", 1, "x.syn-clip"),
        "syn-clip.annotator-a.v0.disputed.dataset.json",
        "syn-clip.annotator-a.v01.disputed.dataset.json",
        "syn-clip.annotator-a.vx.disputed.dataset.json",
        "syn-clip.annotator-a.disputed.dataset.json",
        "syn-clip-annotator-a.v1.disputed.dataset.json",
        "syn-clip.annotator-a.v1.dataset.json",
        "syn-clip.annotator-a.v1.annotation.json",
        "syn-clip.annotator-a.v1.disputed.dataset.json.bak",
        "syn-clip.annotator-c.v1.with.annotator-d.v1.comparison.json",
        "syn-clip.annotator-c.v1.agreed.dataset.json",
    }
    gone.add(_agreed("annotator-b", 3))
    for name in gone | kept:
        (out / name).write_text(name, encoding="utf-8")
    (out / "earlier").mkdir()
    (out / "earlier" / _disputed("annotator-a", 1)).write_text("mine", encoding="utf-8")
    a, b = (_export(name, *ONE_KICK, version=2) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, a, b) == 0
    made = {"syn-clip.annotator-a.v2.with.annotator-b.v2.comparison.json"}
    made |= {_agreed("annotator-a", 2), _agreed("annotator-b", 2)}
    assert {path.name for path in out.iterdir()} == kept | {"earlier"} | made
    assert all((out / name).read_text(encoding="utf-8") == name for name in kept)
    assert (out / "earlier" / _disputed("annotator-a", 1)).is_file()


def test_a_refused_comparison_takes_nothing_away(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, before = _dispute(tmp_path)
    out = tmp_path / "out"
    b = _export("annotator-b", *ONE_KICK, version=2)
    capsys.readouterr()
    nan = ("--max-mark-ms", "40", "--max-angle-degrees", "nan")
    assert _run(tmp_path, a, b, *nan) == 2
    assert _run(tmp_path, a, _export("annotator-b", *ONE_KICK, *PERFORMER, version=2)) == 2
    assert _run(tmp_path, a, b | {"video_sha256": "cd" * 32}) == 2
    assert _run(tmp_path, a, b | {"labels": None}) == 2
    assert _run(tmp_path, a, a) == 2
    assert {path.name for path in out.iterdir()} == before
    # The comparison is made, but what it found cannot be written.
    (out / "syn-clip.annotator-a.v1.with.annotator-b.v2.comparison.json").mkdir()
    assert _run(tmp_path, a, b) == 2
    assert capsys.readouterr().err.splitlines()[-1] == "file_error"
    assert before <= {path.name for path in out.iterdir()}


@pytest.mark.parametrize("kind", ["folder", "link to a folder", "link to a file"])
def test_a_folder_or_a_link_with_such_a_name_is_left_alone(tmp_path: Path, kind: str) -> None:
    """The tool writes files, so it did not make these."""
    out, other = tmp_path / "out", tmp_path / "other"
    out.mkdir()
    other.mkdir()
    mine = other / _disputed("annotator-a", 1)
    mine.write_text("mine", encoding="utf-8")
    named = out / _disputed("annotator-a", 1)
    if kind == "folder":
        named.mkdir()
    else:
        target = other if kind == "link to a folder" else mine
        try:
            named.symlink_to(target, target_is_directory=target.is_dir())
        except OSError:  # Windows lets anyone make a junction, but not a link to a file
            if not target.is_dir():
                pytest.skip("this account may not make links to files")
            importlib.import_module("_winapi").CreateJunction(str(target), str(named))
    a, b = (_export(name, *ONE_KICK, version=2) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, a, b) == 0
    assert os.path.lexists(named) and mine.read_text(encoding="utf-8") == "mine"


# What both judged, and only that


def _agreed(annotator: str, version: int = 1) -> str:
    return f"syn-clip.{annotator}.v{version}.agreed.dataset.json"


def _item_in(path: Path) -> Json:
    (found,) = Dataset.model_validate_json(path.read_bytes()).items  # the contract takes it
    (written,) = json.loads(path.read_bytes())["items"]
    assert found.annotation.status == "human"
    return written


def _names(folder: Path, kind: str) -> set[str]:
    return {path.name for path in folder.glob(f"*.{kind}.dataset.json")}


CONTACT: Json = {"type": "set_contact", "state": "marked", "frame": 17}
NOTHING_SAID: Json = {
    "phases": None,
    "angles": [],
    "contact_ms": None,
    "contact_uncertainty_ms": None,
    "kicking_side": None,
    "performer": None,
}


def test_only_what_the_other_person_judged_too_is_kept_as_agreed(tmp_path: Path) -> None:
    """P16-28. A said everything; B only the contact, one frame (40 ms) later."""
    a = _export("annotator-a", *ONE_KICK, *LEG)
    b = _export("annotator-b", ACTION, CONTACT | {"frame": 18})
    assert _run(tmp_path, a, b) == 0
    out = tmp_path / "out"
    assert _names(out, "agreed") == {_agreed("annotator-a"), _agreed("annotator-b")}
    assert not _names(out, "disputed")
    ours, theirs = (_item_in(out / _agreed(f"annotator-{name}")) for name in "ab")
    contact = {"contact_uncertainty_ms": 40}
    assert ours["annotation"]["reference"] == NOTHING_SAID | contact | {"contact_ms": 680}
    assert theirs["annotation"]["reference"] == NOTHING_SAID | contact | {"contact_ms": 720}
    # No angle is left, so what is left was made by marking times.
    assert (a["method"], ours["annotation"]["method"]) == ("manual_points", "manual_times")
    # Whose label it is and on what stays; so does everything the clip itself is.
    for part in ("annotator", "version", "subject", "status"):
        assert ours["annotation"][part] == a["dataset_item"]["annotation"][part]
    assert {k for k in ours if ours[k] != a["dataset_item"][k]} == {"annotation", "limits"}

    report = json.loads(next(out.glob("*.comparison.json")).read_bytes())
    assert report["agreed_labels"] == {
        "a": {
            "reason": None,
            "kept": {
                "phases": 0, "angles": 0, "contact": 1, "kicking_side": 0,
                "performer_marks": 0, "conditions": 0,
            },
            "left_out": {
                "phases": 4, "angles": 1, "contact": 0, "kicking_side": 1,
                "performer_marks": 0, "conditions": 0,
            },
        },
        "b": {
            "reason": None,
            "kept": {
                "phases": 0, "angles": 0, "contact": 1, "kicking_side": 0,
                "performer_marks": 0, "conditions": 0,
            },
            "left_out": dict.fromkeys(report["agreed_labels"]["b"]["left_out"], 0),
        },
    }  # fmt: skip


def test_two_people_who_said_the_same_keep_all_of_it(tmp_path: Path) -> None:
    said = (*ONE_KICK, *LEG, *PERFORMER)
    a, b = (_export(name, *said) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, a, b, *OVERLAP, "0.5") == 0
    kept = _item_in(tmp_path / "out" / _agreed("annotator-a"))["annotation"]
    whole = copy.deepcopy(a["dataset_item"]["annotation"])
    marks = whole["reference"]["performer"]["marks"]
    # Both looked at the last one and could not tell: nobody judged it.
    assert [mark["state"] for mark in marks] == ["visible", "hidden", "visible", "unknown"]
    marks.pop()
    assert kept == whole


def test_a_phase_is_kept_with_all_its_ends_or_not_at_all(tmp_path: Path) -> None:
    approach = (boundary("approach", "start", 0), boundary("approach", "end", 10))
    a = _export("annotator-a", *ONE_KICK)
    # B marks where the swing starts, not where it ends, and cannot tell the preparation.
    unsure: Json = {"type": "set_phase", "phase": "preparation", "state": "unknown"}
    b = _export("annotator-b", ACTION, *approach, unsure, boundary("swing", "start", 15))
    assert _run(tmp_path, a, b) == 0
    ours, theirs = (
        _item_in(tmp_path / "out" / _agreed(name))["annotation"]["reference"]["phases"]
        for name in ("annotator-a", "annotator-b")
    )
    walked = {"phase_id": "approach", "start_ms": 0, "end_ms": 400, "uncertainty_ms": 40}
    # The end of A's swing is the word of A alone, and with it goes the whole phase.
    only = {"scope": "partial", "labelled_phase_ids": ["approach"], "intervals": [walked]}
    assert ours == only
    # B never spoke of an end: all that B said about the swing is agreed.
    swing = {"phase_id": "swing", "start_ms": 600, "end_ms": None, "uncertainty_ms": 40}
    both = {"labelled_phase_ids": ["approach", "swing"], "intervals": [walked, swing]}
    assert theirs == only | both


def test_a_confirmed_absence_is_kept(tmp_path: Path) -> None:
    gone: Json = {"type": "set_phase", "phase": "approach", "state": "absent"}
    a = _export("annotator-a", *ONE_KICK, gone)
    b = _export("annotator-b", ACTION, CONTACT, gone)
    assert _run(tmp_path, a, b) == 0
    truth = _item_in(tmp_path / "out" / _agreed("annotator-a"))["annotation"]["reference"]
    absent = {"scope": "partial", "labelled_phase_ids": ["approach"], "intervals": []}
    assert truth["phases"] == absent
    # And both say that there is no kick at all.
    none: Json = {"type": "set_action", "value": "no_action"}
    a, b = (_export(f"annotator-{name}", none, version=2) for name in "ab")
    assert _run(tmp_path, a, b) == 0
    truth = _item_in(tmp_path / "out" / _agreed("annotator-a", 2))["annotation"]["reference"]
    assert truth["phases"] == {"scope": "complete", "labelled_phase_ids": None, "intervals": []}


def test_an_angle_and_a_mark_of_the_performer_are_kept_where_both_judged_them(
    tmp_path: Path,
) -> None:
    more = tuple(edit | {"frame": 8} for edit in LEG[1:])
    a = _export("annotator-a", *LEG, *more, *PERFORMER)
    b = _export("annotator-b", *LEG, performer_box(3), *answers(3, occluded=True))
    assert _run(tmp_path, a, b, *OVERLAP, "0.5") == 0
    truth = _item_in(tmp_path / "out" / _agreed("annotator-a"))["annotation"]["reference"]
    assert [angle["time_ms"] for angle in truth["angles"]] == [120]
    assert [mark["time_ms"] for mark in truth["performer"]["marks"]] == [120]
    only_who = _export("annotator-b", ACTION, performer_box(3), *answers(3, occluded=True))
    assert _run(tmp_path, a, only_who | {"annotation_version": 1}, *OVERLAP, "0.5") == 0
    note = _item_in(tmp_path / "out" / _agreed("annotator-a"))["annotation"]
    assert (note["method"], note["reference"]["angles"]) == ("manual_boxes", [])


def test_agreement_about_nothing_that_can_be_scored_writes_no_label(tmp_path: Path) -> None:
    """Both say one kick, and then each marks something else."""
    a, b = _export("annotator-a", *LEG), _export("annotator-b", ACTION, CONTACT)
    assert _run(tmp_path, a, b) == 0
    (only,) = (tmp_path / "out").iterdir()
    report = json.loads(only.read_bytes())
    assert report["agreed_labels"]["a"]["reason"] == "nothing_both_judged"
    assert report["agreed_labels"]["a"]["left_out"]["angles"] == 1
    assert not any(report["agreed_labels"]["a"]["kept"].values())
    several: Json = {"type": "set_action", "value": "multiple_actions"}
    a, b = (_export(name, several) for name in ("annotator-a", "annotator-b"))
    assert compare(a, b, 40, 10)["agreed_labels"] == {
        name: {"reason": "no_dataset_item", "kept": None, "left_out": None} for name in "ab"
    }
    apart = compare(
        _export("annotator-a", *ONE_KICK), _export("annotator-b", *ONE_KICK, LEFT), 0, 0
    )
    assert (apart["result"], apart["agreed_labels"]) == ("disputed", None)


HIDDEN: Json = {"type": "add_occlusion", "first": 2, "last": 4}


@pytest.mark.parametrize(("ours", "theirs"), [(1, 1), (1, 0), (0, 1), (0, 0)])
def test_the_occlusion_is_a_label_like_any_other(tmp_path: Path, ours: int, theirs: int) -> None:
    a = _export("annotator-a", *ONE_KICK, *[HIDDEN] * ours)
    b = _export("annotator-b", *ONE_KICK, *[HIDDEN | {"first": 6, "last": 9}] * theirs)
    row = _row(compare(a, b, 0, 0), "occlusions")
    assert row == {
        "what": "occlusions",
        "a": [[80, 160]] * ours,
        "b": [[240, 360]] * theirs,
        "result": "agreed" if ours == theirs else "not_compared",
    }
    assert _run(tmp_path, a, b) == 0
    for name in "ab":  # so the slice of the report does not depend on whose file is taken
        kept = _item_in(tmp_path / "out" / _agreed(f"annotator-{name}"))
        assert kept["conditions"] == ["occlusion"] * (ours and theirs)


def test_a_condition_of_the_clip_is_not_the_opinion_of_one_person() -> None:
    own = item(CLIP, conditions=["occlusion", "low_light"])
    drafts = [new_draft(CLIP, "annotator-a"), new_draft(CLIP, "annotator-b")]
    for edit in (*ONE_KICK, HIDDEN):
        drafts[0] = apply(drafts[0], CLIP, edit)
    for edit in ONE_KICK:
        drafts[1] = apply(drafts[1], CLIP, edit)
    a, b = (json.loads(encoded(export(draft, CLIP, own, 1))) for draft in drafts)
    kept = agreed_item(a, b, compare(a, b, 0, 0)["rows"])
    assert kept and kept["conditions"] == ["occlusion", "low_light"]


def test_nobody_seeing_an_occlusion_is_not_yet_an_agreement() -> None:
    """The page has no answer "none", so an empty list alone does not say that somebody looked."""
    a = _export("annotator-a", *ONE_KICK)
    b = _export("annotator-b", {"type": "set_action", "value": "unknown"})
    report = compare(a, b, 0, 0)
    assert _row(report, "occlusions")["result"] == "agreed"
    assert (report["result"], report["agreed_labels"]) == ("not_compared", None)


def test_the_evaluator_says_which_labels_nobody_else_confirmed(tmp_path: Path) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    alone = Dataset.model_validate(dataset_file(a["dataset_item"]))
    code = {"fixture_id": "syn-clip", "code": "not_confirmed_by_a_second_person"}
    report = evaluate(alone, {})
    assert report["review"] == [code] and report["practice"]["labelled_items"] == 1
    assert _run(tmp_path, a, b) == 0
    path = tmp_path / "out" / _agreed("annotator-a")
    report = evaluate(Dataset.model_validate_json(path.read_bytes()), {})
    assert report["review"] == [] and report["practice"]["labelled_items"] == 1
    limits = _item_in(path)["limits"]
    assert "annotator-b v1" in limits and "not reviewed by a coach" in limits


def test_a_late_contact_is_only_listed_while_both_its_marks_are_there(tmp_path: Path) -> None:
    code = {"fixture_id": "syn-clip", "code": "contact_after_swing"}
    same = [_export(name, *LATE) for name in ("annotator-a", "annotator-b")]
    for theirs, listed in ((same[1], [code]), (_export("annotator-b", ACTION, LATE[-2]), [])):
        assert _run(tmp_path, same[0], theirs) == 0
        path = tmp_path / "out" / _agreed("annotator-a")
        report = evaluate(Dataset.model_validate_json(path.read_bytes()), {})
        assert report["review"] == listed


def test_what_is_kept_is_a_dataset_and_the_other_kept_it_too() -> None:
    """Of random work: every value is the person's own, and the other one has its counterpart."""
    seen: set[str] = set()
    for _, a, b in _pairs(1628, 400):
        report = compare(a, b, 400, 60)
        if report["result"] != "agreed":
            continue
        rows = report["rows"]
        items = agreed_item(a, b, rows), agreed_item(b, a, rows)
        kept: list[Json] = []
        for export_, one in zip((a, b), items, strict=True):
            if one is None:
                continue
            Dataset.model_validate(dataset_file(one))
            own, truth = (i["annotation"]["reference"] for i in (export_["dataset_item"], one))
            assert all(angle in own["angles"] for angle in truth["angles"])
            assert truth["contact_ms"] in (None, own["contact_ms"])
            assert truth["kicking_side"] in (None, own["kicking_side"])
            listed = truth["phases"]["intervals"] if truth["phases"] else []
            assert all(interval in own["phases"]["intervals"] for interval in listed)
            other = b if export_ is a else a
            if "occlusion" in one["conditions"] and export_["labels"]["occlusions"]:
                assert "occlusion" in other["dataset_item"]["conditions"]
            kept.append(truth)
        if len(kept) < 2:
            continue
        ours, theirs = kept
        spots = [{(g["metric_id"], g["time_ms"]) for g in truth["angles"]} for truth in kept]
        assert spots[0] == spots[1]
        assert ours["kicking_side"] == theirs["kicking_side"]
        assert (ours["contact_ms"] is None) == (theirs["contact_ms"] is None)
        seen |= {part for part in NOTHING_SAID if ours[part]}
    assert seen == {"phases", "angles", "contact_ms", "contact_uncertainty_ms", "kicking_side"}


# A dispute stays one until the same two people settle it


def _comparison(a: str, b: str) -> str:
    return f"syn-clip.{a}.with.{b}.comparison.json"


def _report(folder: Path, a: str, b: str) -> Json:
    return json.loads((folder / "out" / _comparison(a, b)).read_bytes())


def test_a_third_person_does_not_settle_a_dispute(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, _ = _dispute(tmp_path)
    out = tmp_path / "out"
    capsys.readouterr()
    assert _run(tmp_path, a, _export("annotator-c", *ONE_KICK)) == 0
    assert _names(out, "disputed") == {_disputed("annotator-a", 1), _disputed("annotator-b", 1)}
    # It is not done quietly either.
    open_ = [_comparison("annotator-a.v1", "annotator-b.v1")]
    assert _report(tmp_path, "annotator-a.v1", "annotator-c.v1")["open_disputes"] == open_
    assert "1 open dispute" in capsys.readouterr().out
    # Until then nobody can score either of them as agreed.
    assert not _names(out, "agreed")
    held = _report(tmp_path, "annotator-a.v1", "annotator-c.v1")["agreed_labels"]
    assert {side["reason"] for side in held.values()} == {"open_dispute"}
    # Nor by a new export that the other one has not seen, whoever is named first.
    v2 = _export("annotator-a", *ONE_KICK, version=2)
    assert _run(tmp_path, _export("annotator-c", *ONE_KICK), v2) == 0
    assert _names(out, "disputed") == {_disputed("annotator-a", 1), _disputed("annotator-b", 1)}
    assert _report(tmp_path, "annotator-c.v1", "annotator-a.v2")["open_disputes"] == open_
    # The same two people can.
    b2 = _export("annotator-b", *ONE_KICK, version=2)
    assert _run(tmp_path, v2, b2) == 0
    assert not _names(out, "disputed")
    assert _names(out, "agreed") == {_agreed("annotator-a", 2), _agreed("annotator-b", 2)}
    assert _report(tmp_path, "annotator-a.v2", "annotator-b.v2")["open_disputes"] == []


def test_a_dispute_that_was_settled_later_holds_nothing_back(tmp_path: Path) -> None:
    a, _ = _dispute(tmp_path)
    b2 = _export("annotator-b", *ONE_KICK, version=2)
    assert _run(tmp_path, a, b2) == 0
    # A dispute of A with C, and D takes no part in it. Then C agrees after a correction.
    assert _run(tmp_path, a, _export("annotator-c", *ONE_KICK, LEFT)) == 1
    out = tmp_path / "out"
    disputed = {_disputed("annotator-a", 1), _disputed("annotator-c", 1)}
    assert _names(out, "disputed") == disputed
    assert _run(tmp_path, a, _export("annotator-d", *ONE_KICK)) == 0
    assert _names(out, "disputed") == disputed
    # Only the comparison with C holds it: the one with B's version 1 was made again.
    open_ = [_comparison("annotator-a.v1", "annotator-c.v1")]
    assert _report(tmp_path, "annotator-a.v1", "annotator-d.v1")["open_disputes"] == open_
    assert _run(tmp_path, a, _export("annotator-c", *ONE_KICK, version=2)) == 0
    assert not _names(out, "disputed")


def test_a_comparison_that_cannot_be_read_settles_nothing(tmp_path: Path) -> None:
    a, _ = _dispute(tmp_path)
    broken = tmp_path / "out" / _comparison("annotator-a.v1", "annotator-b.v1")
    for content in ("{", "[]", "{}"):
        broken.write_text(content, encoding="utf-8")
        assert _run(tmp_path, a, _export("annotator-c", *ONE_KICK)) == 0
        assert _disputed("annotator-a", 1) in _names(tmp_path / "out", "disputed")


def test_what_was_agreed_goes_when_the_same_person_is_compared_again(tmp_path: Path) -> None:
    out = tmp_path / "out"
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, a, b) == 0
    assert _names(out, "agreed") == {_agreed("annotator-a"), _agreed("annotator-b")}
    b2 = _export("annotator-b", *ONE_KICK, version=2)
    assert _run(tmp_path, b2, a) == 0
    assert _names(out, "agreed") == {_agreed("annotator-a"), _agreed("annotator-b", 2)}
    b3 = _export("annotator-b", *ONE_KICK, LEFT, version=3)
    assert _run(tmp_path, a, b3) == 1  # they do not agree any more
    assert not _names(out, "agreed")
    assert _names(out, "disputed") == {_disputed("annotator-a", 1), _disputed("annotator-b", 3)}
    # Agreed, but nothing to score: the label of the last time does not stay either.
    b4 = _export("annotator-b", *ONE_KICK, version=4)
    assert _run(tmp_path, a, b4) == 0 and _agreed("annotator-a") in _names(out, "agreed")
    assert _run(tmp_path, a, _export("annotator-b", *LEG, version=5)) == 0
    assert not _names(out, "agreed")


def test_an_older_pair_of_exports_does_not_settle_the_newer_dispute(tmp_path: Path) -> None:
    a2 = _export("annotator-a", *ONE_KICK, version=2)
    b2 = _export("annotator-b", *ONE_KICK, LEFT, version=2)
    assert _run(tmp_path, a2, b2) == 1
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, b, a) == 0
    disputed = {_disputed("annotator-a", 2), _disputed("annotator-b", 2)}
    assert _names(tmp_path / "out", "disputed") == disputed
    open_ = [_comparison("annotator-a.v2", "annotator-b.v2")]
    assert _report(tmp_path, "annotator-b.v1", "annotator-a.v1")["open_disputes"] == open_


def test_agreement_changes_no_label_and_promotes_nothing(tmp_path: Path) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, a, b) == 0
    for path in (tmp_path / "out").iterdir():
        assert "coach_reviewed" not in path.read_text(encoding="utf-8")
    for name, own in (("annotator-a", a), ("annotator-b", b)):
        kept = _item_in(tmp_path / "out" / _agreed(name))
        assert kept["annotation"] == own["dataset_item"]["annotation"]


def test_the_limits_are_stated_and_the_files_are_checked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    with pytest.raises(SystemExit):
        _run(tmp_path, a, b, "--max-mark-ms", "40")
    for bad in ("nan", "-1", "181"):
        assert _run(tmp_path, a, b, "--max-mark-ms", "40", "--max-angle-degrees", bad) == 2
    for broken in ([], {}, "x", a | {"labels": None}, a | {"annotator": "../../x"}):
        assert _run(tmp_path, broken, b) == 2
    assert not (tmp_path / "out").exists()
    assert str(tmp_path) not in capsys.readouterr().err


@pytest.mark.parametrize("fixture_id", ["../../x", "a/b", "C:x", "x.y", "", None, 1])
def test_a_fixture_id_never_becomes_a_path(tmp_path: Path, fixture_id: Any) -> None:
    both = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    a, b = (export | {"fixture_id": fixture_id} for export in both)
    assert _run(tmp_path, a, b) == 2
    assert {path.name for path in tmp_path.iterdir()} == {"a.json", "b.json"}


def test_an_export_that_was_corrected_later_is_not_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files: dict[str, Path] = {}
    for person in ("annotator-a", "annotator-b"):
        files[person] = tmp_path / f"clip.{person}.v1.annotation.json"
        files[person].write_text(json.dumps(_export(person, *ONE_KICK)), encoding="utf-8")
    (tmp_path / "clip.annotator-b.v2.annotation.json").write_text("{}", encoding="utf-8")
    limits = ["--max-mark-ms", "0", "--max-angle-degrees", "1", "--out", str(tmp_path / "out")]
    for order in (files.values(), reversed(files.values())):
        assert main([*map(str, order), *limits]) == 2
        assert capsys.readouterr().err.strip() == "newer_export_exists"
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("version", ["1/../../x", "1", 0, -1, 1.0, True, None])
def test_a_version_is_a_whole_number_from_one(tmp_path: Path, version: Any) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    wrong = {"annotation_version": version}
    assert _run(tmp_path, a, b | wrong) == _run(tmp_path, a | wrong, b) == 2
    assert {path.name for path in tmp_path.iterdir()} == {"a.json", "b.json"}


@pytest.mark.parametrize(
    "change",
    [
        lambda e: e.pop("dataset_item"),
        lambda e: e.update(dataset_item={}),
        lambda e: e["dataset_item"].update(fixture_id="another-clip"),
        lambda e: e["dataset_item"].update(sha256="0" * 64),
        lambda e: e["dataset_item"]["annotation"].update(annotator="annotator-c"),
        lambda e: e["labels"]["angles"][0].update(degrees=float("nan")),
    ],
    ids=["no item", "empty item", "another clip", "another video", "another person", "NaN"],
)
def test_an_export_that_contradicts_itself_is_refused_and_writes_nothing(
    tmp_path: Path, change: Callable[[Json], Any]
) -> None:
    a = _export("annotator-a", *ONE_KICK, *LEG)
    b = _export("annotator-b", *ONE_KICK, *LEG, point(3, "left_ankle", 0.9, 0.5))
    change(b)
    for name, labels in (("a", a), ("b", b)):
        (tmp_path / f"{name}.json").write_text(json.dumps(labels), encoding="utf-8")
    limits = ["--max-mark-ms", "0", "--max-angle-degrees", "1", "--out", str(tmp_path / "out")]
    assert main([str(tmp_path / "a.json"), str(tmp_path / "b.json"), *limits]) == 2
    assert not list((tmp_path / "out").glob("*")) if (tmp_path / "out").exists() else True


# An export is taken only when its parts are one statement (W26, W27)

FULL = (
    *ONE_KICK,
    *LEG,
    {"type": "set_deepest_knee_bend", "frame": 12},
    {"type": "add_occlusion", "first": 4, "last": 6},
    {"type": "add_occlusion", "first": 20, "last": 22},
    {"type": "set_note", "text": "the ball is hidden"},
)
CONTRADICTION = "export_contradicts_itself"
NO_EXPORT = "not_an_annotation_export"
REFERENCE = "dataset_item.annotation.reference"
type Steps = tuple[str | int, ...]


def _place(whole: Any, path: Steps) -> Any:
    for step in path:
        whole = whole[step]
    return whole


def _with(whole: Json, path: Steps, value: Any) -> Json:
    changed = copy.deepcopy(whole)
    _place(changed, path[:-1])[path[-1]] = value
    return changed


def _path(dotted: str) -> Steps:
    return tuple(int(step) if step.isdigit() else step for step in dotted.split("."))


def _refusal(folder: Path, one: Json, two: Json, capsys: pytest.CaptureFixture[str]) -> str:
    """The code both directions give; neither may write a file or say anything else."""
    said: list[str] = []
    capsys.readouterr()
    for a, b in ((one, two), (two, one)):
        assert _run(folder, a, b) == 2
        assert not (folder / "out").exists()
        out, err = capsys.readouterr()
        assert out == ""
        said.append(err.strip())
    assert said[0] == said[1]
    return said[0]


@pytest.mark.parametrize(
    ("where", "value"),
    [
        # The embedded dataset item.
        ("dataset_item", None),
        ("dataset_item.fixture_id", "another-clip"),
        ("dataset_item.sha256", "0" * 64),
        ("dataset_item.media", "pose_document"),
        ("dataset_item.width", 201),
        ("dataset_item.height", 101),
        ("dataset_item.rotation_degrees", 90),
        ("dataset_item.duration_ms", 961),
        ("dataset_item.coordinate_space", "pixels"),
        ("dataset_item.time_origin", "file"),
        ("dataset_item.source.description", "somebody else's"),
        ("dataset_item.license.redistribution", "not_allowed"),
        ("dataset_item.conditions", []),
        ("dataset_item.limits", "Reviewed by a coach."),
        ("dataset_item.annotation.status", "coach_reviewed"),
        ("dataset_item.annotation.method", "manual_times"),
        ("dataset_item.annotation.annotator", "annotator-c"),
        ("dataset_item.annotation.version", "2"),
        ("dataset_item.annotation.version", 1),
        ("dataset_item.annotation.subject", None),
        ("dataset_item.annotation.subject.fixture_id", "another-clip"),
        ("dataset_item.annotation.subject.sha256", "0" * 64),
        ("dataset_item.annotation.coordinate_space", "pixels"),
        ("dataset_item.annotation.time_origin", "file"),
        (REFERENCE, None),
        (f"{REFERENCE}.phases", None),
        (f"{REFERENCE}.phases.scope", "partial"),
        (f"{REFERENCE}.phases.labelled_phase_ids", list(PHASES)),
        (f"{REFERENCE}.phases.intervals", []),
        (f"{REFERENCE}.phases.intervals.2.phase_id", "approach"),
        (f"{REFERENCE}.phases.intervals.2.start_ms", 600),
        (f"{REFERENCE}.phases.intervals.2.end_ms", None),
        (f"{REFERENCE}.phases.intervals.2.uncertainty_ms", 40),
        (f"{REFERENCE}.contact_ms", 640),
        (f"{REFERENCE}.contact_uncertainty_ms", 80),
        (f"{REFERENCE}.kicking_side", "left"),
        (f"{REFERENCE}.angles", []),
        (f"{REFERENCE}.angles.0.metric_id", "right_knee_angle"),
        (f"{REFERENCE}.angles.0.time_ms", 160),
        (f"{REFERENCE}.angles.0.degrees", 5),
        (f"{REFERENCE}.angles.0.uncertainty_degrees", 0),
        # The fields beside it.
        ("annotation_version", 2),
        ("annotator", "annotator-c"),
        ("fixture_id", "another-clip"),
        ("video_sha256", "0" * 64),
        ("method", "manual_times"),
        ("status", "coach_reviewed"),
        ("coordinate_space", "pixels"),
        ("time_origin", "file"),
        ("display_width", 201),
        ("display_height", 101),
        ("rotation_degrees", 90),
        ("duration_ms", 961),
        ("source.description", "somebody else's"),
        ("license.name", "none"),
        ("limits", "Reviewed by a coach."),
        # What the tool works out from the person's marks and points.
        ("labels.scope", "partial"),
        ("labels.contact.state", "not_visible"),
        ("labels.contact.mark.time_ms", 640),
        ("labels.contact.mark.uncertainty_ms", 80),
        ("labels.phases.swing.start.time_ms", 600),
        ("labels.phases.swing.start.source_pts_ms", 1),
        ("labels.phases.swing.state", "unknown"),
        ("labels.deepest_knee_bend.time_ms", 481),
        ("labels.occlusions.0.first.time_ms", 161),
        ("labels.points.0.time_ms", 121),
        ("labels.points.0.landmarks.left_ankle.x", 0.9),
        ("labels.points.0.landmarks.left_ankle.uncertainty_px", 9),
        ("labels.angles", []),
        ("labels.angles.0.degrees", 5),
        ("labels.angles.0.uncertainty_degrees", 0),
        ("labels.angles.0.time_ms", 160),
        ("labels.angles.0.frame_index", 4),
        ("labels.angles.0.metric_id", "right_knee_angle"),
        ("labels.angles.0.method", "guess"),
        ("labels.angles.0.method_version", 2),
        ("labels.angles.1.reason", "points_coincide"),
        ("labels.angles.1.degrees", 0),
        ("labels.kicking_side", "left"),
    ],
)
def test_a_part_that_says_something_else_is_refused_both_ways(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], where: str, value: Any
) -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    path = _path(where)
    assert _place(b, path) != value
    _refusal(tmp_path, a, _with(b, path, value), capsys)
    # The same change in both exports makes them agree with each other, not with themselves.
    _refusal(tmp_path, _with(a, path, value), _with(b, path, value), capsys)


def test_the_embedded_answer_is_the_answer_of_the_labels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """W26 as it was found: the labels of both say 90 degrees, the item of B says 5."""
    a, b = (_export(name, *ONE_KICK, *LEG) for name in ("annotator-a", "annotator-b"))
    assert compare(a, b, 40, 10)["result"] == "agreed"
    wrong = _with(b, _path(f"{REFERENCE}.angles.0.degrees"), 5)
    assert _refusal(tmp_path, a, wrong, capsys) == CONTRADICTION


@pytest.mark.parametrize("item_too", [False, True], ids=["no item", "item"])
@pytest.mark.parametrize("backwards", [False, True], ids=["10 first", "10 last"])
def test_two_values_for_one_angle_are_refused_in_any_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], item_too: bool, backwards: bool
) -> None:
    """W27, first case: the later of the two used to win."""
    a, b = (_export(name, *ONE_KICK, *LEG) for name in ("annotator-a", "annotator-b"))
    for listed in (a["labels"]["angles"], _place(a, _path(f"{REFERENCE}.angles"))):
        listed.insert(0, listed[0] | {"degrees": 10.0})
        if backwards:
            listed.reverse()
    if not item_too:
        a["dataset_item"] = b["dataset_item"] = None
    assert _refusal(tmp_path, a, b, capsys) == CONTRADICTION


@pytest.mark.parametrize("phase", PHASES)
def test_a_phase_that_is_missing_is_not_a_phase_without_a_label(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], phase: str
) -> None:
    """W27, second case: only the phases of A were looked at."""
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    del b["labels"]["phases"][phase]
    assert _refusal(tmp_path, a, b, capsys) == NO_EXPORT
    del a["labels"]["phases"][phase]
    assert _refusal(tmp_path, a, b, capsys) == NO_EXPORT


def test_one_frame_has_one_set_of_points_and_one_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    twice = copy.deepcopy(b)
    twice["labels"]["points"] *= 2
    assert _refusal(tmp_path, a, twice, capsys) == CONTRADICTION
    # Frame 12 is at 480 ms and the file's clock is 500 ms ahead. The first of these is a clock of
    # its own, the others are the times of frames 10 and 14 and one after the last frame.
    for time, source in ((480, 981), (400, 900), (560, 1060), (1000, 1500)):
        moved = copy.deepcopy(b)
        moved["labels"]["deepest_knee_bend"] |= {"time_ms": time, "source_pts_ms": source}
        assert _refusal(tmp_path, a, moved, capsys) == CONTRADICTION


def test_a_mark_is_not_surer_than_the_next_frame_the_export_states(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Contact is at frame 17 and the swing ends at frame 18, 40 ms later.
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    b["labels"]["contact"]["mark"]["uncertainty_ms"] = 39
    b["dataset_item"]["annotation"]["reference"]["contact_uncertainty_ms"] = 39
    assert _refusal(tmp_path, a, b, capsys) == NO_EXPORT


@pytest.mark.parametrize(
    "where",
    [
        "labels.angles.0.degrees",
        "labels.angles.0.uncertainty_degrees",
        "dataset_item.annotation.reference.angles.0.degrees",
        "labels.contact.mark.time_ms",
        "labels.contact.mark.uncertainty_ms",
        "labels.points.0.landmarks.left_ankle.x",
        "duration_ms",
        "annotation_version",
        "dataset_item.fps",
    ],
)
def test_a_number_too_large_to_be_one_is_refused(
    tmp_path: Path, where: str, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    assert _place(b, _path(where)) is not None
    for huge in (10**400, -(10**400)):
        assert _refusal(tmp_path, a, _with(b, _path(where), huge), capsys)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("split", None),
        ("split", "unassignedx"),
        ("fps", "25"),
        ("sport", 7),
        ("dominant_foot", "both"),
        ("conditions", ["occlusion", 0]),
        ("shot_group", ""),
    ],
)
def test_an_item_no_dataset_could_hold_is_refused(
    tmp_path: Path, field: str, value: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    """Whether they agree or not: a disputed item would be written into a dataset file."""
    a = _export("annotator-a", *ONE_KICK)
    for side in ("left", "right"):
        b = _export("annotator-b", *ONE_KICK, {"type": "set_kicking_side", "value": side})
        b["dataset_item"][field] = value
        assert _refusal(tmp_path, a, b, capsys) == NO_EXPORT


def test_frames_of_two_clocks_are_not_of_one_video() -> None:
    """No frame in common, but frame 6 of the one is before frame 5 of the other."""
    even = clip([frame * 40 for frame in range(25)])
    odd = clip([*range(24), 960])
    action: Json = {"type": "set_action", "value": "one_kick"}

    def contact(who: str, frame: int, facts: Json) -> Json:
        mark: Json = {"type": "set_contact", "state": "marked", "frame": frame}
        return _export(who, action, mark, facts=facts)

    for later in (4, 6):
        one, two = contact("annotator-a", 5, even), contact("annotator-b", later, odd)
        assert _taken(one, two) is (later == 4)
    # The same time for two frames is one frame too many.
    again = contact("annotator-b", 6, clip([*range(6), 200, *range(201, 218), 960]))
    assert not _taken(contact("annotator-a", 5, even), again)
    # Both could be of the video that has the frames of both.
    assert _taken(contact("annotator-a", 5, even), contact("annotator-b", 7, even))


def test_a_key_given_twice_in_the_file_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    text = encoded(b).decode()
    twice = text.replace('"note": ""', '"note": "x", "note": ""')
    assert twice != text
    (tmp_path / "a.json").write_bytes(encoded(a))
    (tmp_path / "b.json").write_text(twice, encoding="utf-8")
    limits = ["--max-mark-ms", "0", "--max-angle-degrees", "0", "--out", str(tmp_path / "out")]
    for order in ("ab", "ba"):
        assert main([*(str(tmp_path / f"{name}.json") for name in order), *limits]) == 2
        assert capsys.readouterr().err.strip() == NO_EXPORT
    assert not (tmp_path / "out").exists()


def test_two_bad_files_give_one_code_in_either_order(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    bad: list[Json] = [
        {},
        a | {"schema_version": 3},
        a | {"status": "coach_reviewed"},
        a | {"annotator": None},
        a | {"labels": None},
        a | {"method": "manual_times"},
    ]
    for one in bad:
        for two in (*bad, b, b | {"display_width": 7}, b | {"labels": {}}):
            _refusal(tmp_path, one, two, capsys)


def test_a_value_nested_too_deep_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    for depth in (400, 900, 5000, 200_000):
        deep = encoded(b).decode().replace('"unassigned"', "[" * depth + "]" * depth)
        (tmp_path / "a.json").write_bytes(encoded(a))
        (tmp_path / "b.json").write_text(deep, encoding="utf-8")
        files = [str(tmp_path / f"{name}.json") for name in "ab"]
        limits = ["--max-mark-ms", "0", "--max-angle-degrees", "0", "--out", str(tmp_path / "out")]
        codes = {main([*order, *limits]) for order in (files, files[::-1])}
        assert codes == {2}, depth
        assert "Traceback" not in capsys.readouterr().err


def _leaves(value: Any, path: Steps = ()) -> Iterator[tuple[Steps, Any]]:
    for step, inner in value.items() if isinstance(value, dict) else enumerate(value):
        if isinstance(inner, dict | list) and inner:
            yield from _leaves(inner, (*path, step))
        else:
            yield (*path, step), inner


def _other(value: Any) -> Any:
    if isinstance(value, str):
        return value + "x"
    return 1 if value is None else [1] if isinstance(value, list) else value + 1


def _taken(one: Json, two: Json) -> bool:
    """Whether they can be compared; both directions have to say the same."""
    answers: set[bool] = set()
    for a, b in ((one, two), (two, one)):
        try:
            compare(a, b, 40, 10)
        except LabelError:
            answers.add(False)
        else:
            answers.add(True)
    (answer,) = answers
    return answer


def test_what_one_export_alone_cannot_prove_is_this_and_no_more() -> None:
    """Every value of an export is changed in turn. The ones still taken are what the person said
    and nothing else repeats, and what only the real dataset knows about the clip. The other export
    states no frame, so its clock proves nothing about this one."""
    side: Json = {"type": "set_kicking_side", "value": "right"}
    a, b = _export("annotator-a", ACTION, side), _export("annotator-b", *FULL)
    changed = {".".join(map(str, path)): _with(b, path, _other(v)) for path, v in _leaves(b)}
    assert len(changed) > 150
    assert {where for where, export in changed.items() if _taken(a, export)} == {
        "labels.note",
        # Which frame it is, as long as the clock still runs forward through the stated frames. The
        # deepest bend cannot be frame 13: frame 14 is stated 80 ms later and the mark says 40.
        "labels.phases.approach.start.frame_index",
        "labels.occlusions.0.first.frame_index",
        "labels.occlusions.0.last.frame_index",
        "labels.occlusions.1.first.frame_index",
        "labels.occlusions.1.last.frame_index",
        # How sure a mark is, where the dataset has no field for it or keeps the wider of two.
        "labels.deepest_knee_bend.uncertainty_ms",
        "labels.phases.swing.start.uncertainty_ms",
        # The clip as the dataset describes it.
        "dataset_item.shot_group",
        "dataset_item.fps",
    }
    # Its other words have to be words of the dataset.
    words = {
        "split": "tuning",
        "timing": "variable",
        "sport": "football",
        "skill": "shooting_basic",
        "dominant_foot": "left",
        "camera_view": "side",
    }
    for field, word in words.items():
        assert _taken(a, _with(b, ("dataset_item", field), word)), field
        assert not _taken(a, _with(b, ("dataset_item", field), word + "x")), field


def _objects(value: Any, path: Steps = ()) -> Iterator[Steps]:
    if isinstance(value, dict):
        yield path
    for step, inner in value.items() if isinstance(value, dict) else enumerate(value):
        if isinstance(inner, dict | list):
            yield from _objects(inner, (*path, step))


def test_no_field_may_be_missing_or_added() -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    tried = 0
    for path in _objects(b):
        for key in _place(b, path):
            less = copy.deepcopy(b)
            del _place(less, path)[key]
            assert not _taken(a, less), (*path, key)
            tried += 1
        assert not _taken(a, _with(b, (*path, "extra"), None)), path
    assert tried > 150


def test_the_same_number_written_another_way_is_the_same() -> None:
    a, b = (_export(name, *FULL) for name in ("annotator-a", "annotator-b"))
    angle, copied = b["labels"]["angles"][0], _place(b, _path(f"{REFERENCE}.angles.0"))
    assert angle["degrees"] == pytest.approx(90)
    angle["degrees"], copied["degrees"] = 90, 90.0
    # The last digits of an arc cosine differ between machines.
    angle["uncertainty_degrees"] += 1e-9
    assert compare(a, b, 0, 1e-6)["result"] == "agreed"
    # A whole number of the contract stays one, and true is no number.
    assert not _taken(a, _with(b, _path("labels.angles.0.method_version"), True))
    assert not _taken(a, _with(b, _path("labels.points.0.time_ms"), 120.0))


# Order


def _work(rng: random.Random, facts: Json) -> Iterator[Json]:
    """Random edits of one person: often partial, with unknown and absent phases."""
    count = len(facts["frames"])
    one_kick = rng.random() < 0.75
    yield ACTION if one_kick else {"type": "set_action", "value": rng.choice(ACTIONS[1:])}
    if one_kick:
        frames = iter(sorted(rng.sample(range(count), 2 * len(PHASES))))
        for phase in PHASES:
            state = rng.choice(("marked", "marked", "absent", "unknown", "unlabelled"))
            for end in ("start", "end"):
                unsure = {"uncertainty_ms": rng.randrange(1, 900)} if rng.random() < 0.3 else {}
                frame = next(frames)
                if state == "marked" and rng.random() < 0.8:
                    yield boundary(phase, end, frame, **unsure)
            if state != "marked":
                yield {"type": "set_phase", "phase": phase, "state": state}
        state = rng.choice(("marked", "not_visible", "unlabelled"))
        yield {"type": "set_contact", "state": state, "frame": rng.randrange(count)}
        side = rng.choice((None, "left", "right", "unknown"))
        yield {"type": "set_kicking_side", "value": side}
        yield {"type": "set_deepest_knee_bend", "frame": rng.choice((None, rng.randrange(count)))}
    for _ in range(rng.randrange(4)):
        frame = rng.randrange(count)
        for joint in ("shoulder", "hip", "knee", "ankle"):
            for side in ("left", "right"):
                name = f"{side}_{joint}"
                spot = (rng.random(), rng.random(), rng.choice((1, 0.5, 7.25)))
                hidden: Json = {"type": "mark_not_visible", "frame": frame, "landmark": name}
                yield hidden if rng.random() < 0.1 else point(frame, name, *spot)
    for _ in range(rng.randrange(3)):
        at = rng.randrange(count)
        yield {"type": "add_occlusion", "first": at, "last": min(count - 1, at + 2)}


def _person(rng: random.Random, annotator: str, facts: Json) -> Json | None:
    """Their export, or None when the tool would not write one."""
    draft = new_draft(facts, annotator)
    for edit in _work(rng, facts):
        try:
            draft = apply(draft, facts, edit)
        except LabelError:
            continue
    if problems(draft, facts):
        return None
    own = item(facts, conditions=rng.choice(([], ["occlusion"], ["good_light", "low_light"])))
    own["limits"] = rng.choice((own["limits"], "", "Drawn.  Twice. "))
    return json.loads(encoded(export(draft, facts, own, rng.randrange(1, 4))))


def _pairs(seed: int, count: int) -> Iterator[tuple[random.Random, Json, Json]]:
    """Two people's exports of a clip with a constant or variable rate and frames without time."""
    rng = random.Random(seed)  # noqa: S311 - repeatable test data
    while count:
        steady, now = rng.random() < 0.3, 0
        times: list[int | None] = [0] if steady or rng.random() < 0.7 else [None, 0]
        for _ in range(24):
            now += 40 if steady else rng.choice((1, 17, 33, 100, 400))
            times.append(None if not steady and rng.random() < 0.2 else now)
        facts = clip(times)
        a, b = (_person(rng, name, facts) for name in ("annotator-a", "annotator-b"))
        if a is not None and b is not None:
            count -= 1
            yield rng, a, b


def test_every_export_of_the_tool_is_taken_and_the_people_can_change_places() -> None:
    results: set[str] = set()
    columns = {
        "a": "b",
        "b": "a",
        "a_uncertainty": "b_uncertainty",
        "b_uncertainty": "a_uncertainty",
    }
    for _, a, b in _pairs(1527, 400):
        here, there = compare(a, b, 100, 20), compare(b, a, 100, 20)
        assert (here["result"], here["counts"]) == (there["result"], there["counts"])
        assert (here["a"], here["b"]) == (there["b"], there["a"])
        turned = [{columns.get(k, k): v for k, v in row.items()} for row in there["rows"]]
        assert here["rows"] == turned
        results.add(here["result"])
    assert results == {"agreed", "disputed", "not_compared"}


def _shuffled(rng: random.Random, value: Any) -> Any:
    """Keys anywhere, and the lists without an order of their own: angles, points, occlusions."""
    if isinstance(value, list):
        return [_shuffled(rng, inner) for inner in value]
    if not isinstance(value, dict):
        return value
    mixed: Json = {}
    for key in rng.sample(list(value), len(value)):
        mixed[key] = _shuffled(rng, value[key])
        if key in ("angles", "points", "occlusions"):
            rng.shuffle(mixed[key])
    return mixed


def test_the_order_in_the_file_means_nothing() -> None:
    moved = 0
    for rng, a, b in _pairs(2715, 200):
        mixed = _shuffled(rng, a), _shuffled(rng, b)
        kept = copy.deepcopy(mixed)
        moved += mixed[0]["labels"]["angles"] != a["labels"]["angles"]
        assert compare(*mixed, 100, 20) == compare(a, b, 100, 20)
        assert mixed == kept
    assert moved > 50


def test_a_phase_only_one_or_nobody_judged_is_not_compared() -> None:
    swing = boundary("swing", "start", 14)
    unknown: Json = {"type": "set_phase", "phase": "approach", "state": "unknown"}
    absent: Json = {"type": "set_phase", "phase": "preparation", "state": "absent"}
    a = _export("annotator-a", ACTION, swing)
    b = _export("annotator-b", ACTION, swing, unknown, absent)
    for report in (compare(a, b, 0, 0), compare(b, a, 0, 0)):
        assert report["result"] == "agreed"
        for phase in ("approach", "preparation", "follow_through"):
            assert _row(report, f"{phase}.state")["result"] == "not_compared"
        # Action, swing.state, swing.start and that neither saw an occlusion; the fourth not
        # compared is the kicking side.
        assert report["counts"] == {"disputed": 0, "agreed": 4, "not_compared": 4}


# A contact clearly after the swing (W28), and the frames both exports state

LATE: tuple[Json, ...] = (
    *ONE_KICK,
    {"type": "set_contact", "state": "marked", "frame": 23},
    {"type": "set_note", "text": "The ball bounced back to the foot."},
)
AFTER_SENTENCE = (
    "The contact is marked clearly after the swing; the annotator's note is in the export."
)


def test_a_late_contact_with_a_reason_is_compared_like_any_other(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = _export("annotator-a", *LATE), _export("annotator-b", *ONE_KICK)
    row = _row(compare(a, b, 100, 10), "contact")
    assert (row["a"], row["b"], row["result"]) == (920, 680, "disputed")
    assert a["limits"].endswith(AFTER_SENTENCE)
    # Without the sentence, in one place or in both, or without the reason, it is no export.
    cut = {w: _place(a, _path(w)).removesuffix(AFTER_SENTENCE).strip() for w in LIMITS}
    for where in LIMITS:
        changed = _with(a, _path(where), cut[where])
        assert _refusal(tmp_path, changed, b, capsys) == CONTRADICTION
    both = a
    for where in LIMITS:
        both = _with(both, _path(where), cut[where])
    assert _refusal(tmp_path, both, b, capsys) == CONTRADICTION
    silent = _with(a, _path("labels.note"), " ")
    assert _refusal(tmp_path, silent, b, capsys) == NO_EXPORT


LIMITS = ("limits", "dataset_item.limits")


def test_a_disputed_late_contact_keeps_its_sentence_and_is_listed(tmp_path: Path) -> None:
    a, b = _export("annotator-a", *LATE), _export("annotator-b", *ONE_KICK)
    assert _run(tmp_path, a, b) == 1
    listed = {
        path.name: evaluate(Dataset.model_validate_json(path.read_bytes()), {})["review"]
        for path in (tmp_path / "out").glob("*.disputed.dataset.json")
    }
    late = [{"fixture_id": "syn-clip", "code": "contact_after_swing"}]
    assert listed == {
        "syn-clip.annotator-a.v1.disputed.dataset.json": late,
        "syn-clip.annotator-b.v1.disputed.dataset.json": [],
    }


def _late_clock(change: Json, at: int) -> Json:
    facts = clip()
    facts["frames"][at] |= change
    return facts


@pytest.mark.parametrize(
    ("facts", "same_video"),
    [
        (_late_clock({"pts_ms": 681, "source_pts_ms": 1181}, 17), False),  # the contact of both
        (_late_clock({"pts_ms": 401, "source_pts_ms": 901}, 10), False),  # a boundary of both
        (_late_clock({"pts_ms": 481, "source_pts_ms": 981}, 12), True),  # nobody states it
        (clip(frames=[f | {"source_pts_ms": f["pts_ms"] + 600} for f in CLIP["frames"]]), False),
    ],
)
def test_one_frame_of_one_video_has_one_time(
    facts: Json, same_video: bool, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each export is right by itself; only together they show two different readings."""
    a, b = _export("annotator-a", *ONE_KICK), _export("annotator-b", *ONE_KICK, facts=facts)
    if same_video:
        assert compare(a, b, 0, 0)["result"] == compare(b, a, 0, 0)["result"] == "agreed"
    else:
        assert _refusal(tmp_path, a, b, capsys) == "different_video"


def test_a_frame_only_one_of_them_states_is_no_other_video() -> None:
    contact: Json = {"type": "set_contact", "state": "marked", "frame": 16}
    facts = _late_clock({"pts_ms": 681, "source_pts_ms": 1181}, 17)
    a = _export("annotator-a", *ONE_KICK)
    b = _export("annotator-b", *ONE_KICK, contact, facts=facts)
    assert compare(a, b, 100, 0)["result"] == compare(b, a, 100, 0)["result"] == "agreed"


# Where the performer is, and exports of version 1 (P16B)

WHO = f"{REFERENCE}.performer"


def _code(given: Any) -> str | None:
    try:
        check_export(given)
    except LabelError as error:
        return error.code
    return None


def _version_1(name: str = "export") -> Json:
    return json.loads((VERSION_1 / f"{name}.json").read_bytes())


def _in_both(whole: Json, mark: int, field: str, value: Any) -> Json:
    """The same lie in the labels and in the item, so that the two agree with each other."""
    changed = _with(whole, _path(f"labels.performer.{mark}.{field}"), value)
    return _with(changed, _path(f"{WHO}.marks.{mark}.{field}"), value)


@pytest.mark.parametrize("action", ACTIONS[1:])
def test_an_export_with_the_performer_is_taken(action: str) -> None:
    said = _export("annotator-a", {"type": "set_action", "value": action}, *PERFORMER)
    assert _code(said) is None
    lost: Json = {"type": "set_performer", "frame": 3, "state": "unknown"}
    several = _export("annotator-a", {"type": "set_action", "value": "multiple_actions"}, lost)
    assert several["dataset_item"] is None and _code(several) is None
    assert _code(_export("annotator-a", *FULL, *PERFORMER)) is None


@pytest.mark.parametrize(
    ("where", "value"),
    [
        *((f"labels.performer.0.box.{edge}", 0.3) for edge in ("left", "top", "right", "bottom")),
        *((f"{WHO}.marks.0.box.{edge}", 0.3) for edge in ("left", "top", "right", "bottom")),
        *((f"{place}.0.uncertainty_px", 3) for place in ("labels.performer", f"{WHO}.marks")),
        *((f"{place}.0.time_ms", 121) for place in ("labels.performer", f"{WHO}.marks")),
        ("labels.performer.0.source_pts_ms", 621),
        ("labels.performer.0.frame_index", 7),
        ("labels.performer.0.frame_index", 1200),
        *((f"{place}.0.occluded", False) for place in ("labels.performer", f"{WHO}.marks")),
        *((f"{place}.0.truncated", True) for place in ("labels.performer", f"{WHO}.marks")),
        *((f"{place}.0.overlapped", None) for place in ("labels.performer", f"{WHO}.marks")),
        *((f"{place}.0.occluded", 1) for place in ("labels.performer", f"{WHO}.marks")),
        *((f"{place}.1.state", "outside") for place in ("labels.performer", f"{WHO}.marks")),
        *((f"{place}.0.state", "hidden") for place in ("labels.performer", f"{WHO}.marks")),
        (f"{WHO}.marks", []),
        (f"{WHO}.method_version", 2),
        (WHO, None),
        ("labels.performer", []),
        ("labels.performer", None),
        ("labels.performer", {}),
        ("method", "manual_boxes"),
        ("dataset_item.annotation.method", "manual_boxes"),
    ],
)
def test_a_performer_mark_that_was_changed_afterwards_is_refused(where: str, value: Any) -> None:
    said = _export("annotator-a", *ONE_KICK, *PERFORMER)
    path = _path(where)
    assert _place(said, path) != value or type(_place(said, path)) is not type(value)
    assert _code(_with(said, path, value)) in (CONTRADICTION, NO_EXPORT)


@pytest.mark.parametrize("place", ["labels.performer", f"{WHO}.marks"])
def test_the_marks_of_the_item_are_the_marks_of_the_labels(place: str) -> None:
    said = _export("annotator-a", *ONE_KICK, *PERFORMER)
    marks = _place(said, _path(place))
    for other in (
        marks[1:],
        marks[:-1],
        [*marks, marks[-1]],
        [marks[0], *marks],
        marks[::-1],
        [*marks, marks[-1] | {"time_ms": 840, "source_pts_ms": 1340, "frame_index": 21}],
    ):
        assert _code(_with(said, _path(place), other)) in (CONTRADICTION, NO_EXPORT)


@pytest.mark.parametrize(
    ("mark", "field", "value"),
    [
        (0, "box", None),
        (0, "box", {"left": 0.2, "top": 0.1, "right": 1.2, "bottom": 0.9}),
        (0, "box", {"left": 0.5, "top": 0.1, "right": 0.2, "bottom": 0.9}),
        (0, "box", {"left": 0.2, "top": 0.1, "right": 0.201, "bottom": 0.9}),
        (0, "uncertainty_px", 0.1),
        (0, "uncertainty_px", 201),
        (0, "overlapped", None),
        (0, "truncated", True),  # 10 px from the nearest edge, and at most 2 px off
        (0, "state", "hidden"),
        (1, "state", "gone"),
        (1, "box", {"left": 0.2, "top": 0.1, "right": 0.5, "bottom": 0.9}),
        (1, "occluded", True),
    ],
)
def test_a_mark_no_edit_could_make_is_refused_although_both_places_agree(
    mark: int, field: str, value: Any
) -> None:
    said = _export("annotator-a", *ONE_KICK, *PERFORMER)
    assert _code(_in_both(said, mark, field, value)) in (CONTRADICTION, NO_EXPORT)


def test_what_a_performer_mark_cannot_prove_is_its_frame_number_and_no_more() -> None:
    said = _export("annotator-a", {"type": "set_action", "value": "unknown"}, *PERFORMER)
    changed = {
        ".".join(map(str, path)): _with(said, path, _other(value))
        for path, value in _leaves(said)
        if "performer" in path
    }
    assert len(changed) > 50
    assert {where for where, export in changed.items() if _code(export) is None} == {
        f"labels.performer.{mark}.frame_index" for mark in range(4)
    }
    for path in _objects(said):
        if "performer" not in path:
            continue
        for key in _place(said, path):
            less = copy.deepcopy(said)
            del _place(less, path)[key]
            assert _code(less) is not None, (*path, key)
        assert _code(_with(said, (*path, "extra"), None)) is not None, path


def test_an_export_of_version_1_is_held_to_the_rules_of_version_1() -> None:
    old, plain = _version_1(), _version_1("export_without_item")
    assert (old["schema_version"], plain["schema_version"]) == (1, 1)
    before = copy.deepcopy(old)
    assert _code(old) is None and _code(plain) is None
    assert old == before
    # Everything that contradicts itself is still found.
    assert _code(_with(old, _path(f"{REFERENCE}.angles.0.degrees"), 5)) == CONTRADICTION
    assert _code(_with(old, _path("labels.contact.mark.time_ms"), 640)) == CONTRADICTION
    # It had no word about the performer, so it cannot hold one, not even an empty one.
    marked = _export("annotator-a", *ONE_KICK, *PERFORMER)
    who, truth = marked["labels"]["performer"], _place(marked, _path(WHO))
    for said, reference in ((who, truth), (who, None), ([], None)):
        with_who = _with(old, _path("labels.performer"), said)
        assert _code(with_who) == NO_EXPORT
        assert _code(_with(with_who, _path(WHO), reference)) == NO_EXPORT
        assert _code(_with(old, _path(WHO), reference)) == NO_EXPORT
    assert _code(marked | {"schema_version": 1}) == NO_EXPORT
    boxes = _export("annotator-a", ACTION, *PERFORMER)
    assert _code(boxes | {"schema_version": 1}) == NO_EXPORT


@pytest.mark.parametrize("version", [0, 3, True, 1.0, 2.0, "1", "2", None])
def test_an_export_of_another_version_is_refused(version: Any) -> None:
    for said in (_version_1(), _export("annotator-a", *FULL)):
        assert _code(said | {"schema_version": version}) is not None
        assert _code({k: v for k, v in said.items() if k != "schema_version"}) is not None
    # An old file does not become a new one by its number, nor the other way round.
    assert _code(_version_1() | {"schema_version": 2}) is not None
    assert _code(_export("annotator-a", *FULL) | {"schema_version": 1}) is not None


def test_an_old_and_a_new_export_of_one_clip_are_compared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = _as_the_owner(monkeypatch, tmp_path)
    old, new = _version_1(), _export("annotator-b", *ONE_KICK, *LEG)
    here, there = compare(old, new, 40, 10), compare(new, old, 40, 10)
    assert here["result"] == there["result"] == "agreed"
    late = _export("annotator-b", *ONE_KICK, boundary("approach", "start", 5))
    assert _run(kept, old, late) == 1
    for name in ("a", "b"):
        written = kept / "out" / f"syn-clip.annotator-{name}.v1.disputed.dataset.json"
        assert Dataset.model_validate_json(written.read_bytes()).schema_version == 3


def test_what_a_clip_was_made_from_is_passed_on() -> None:
    source: Json = item(CLIP)["source"] | {"type": "composed_footage"}
    licence: Json = item(CLIP)["license"] | {"url": "https://example.org/licence"}
    own = item(CLIP, made_from=["shot-1", "shot-2"], source=source, license=licence)
    draft = new_draft(CLIP, "annotator-a")
    for edit in (ACTION, *PERFORMER):
        draft = apply(draft, CLIP, edit)
    said = json.loads(encoded(export(draft, CLIP, own, 1)))
    assert _code(said) is None
    (kept,) = Dataset.model_validate(dataset_file(said["dataset_item"])).items
    assert kept.made_from == ["shot-1", "shot-2"]


# Two people's performer marks (P16B-E). The picture is 200 x 100 px; ``performer_box`` without
# edges is 60 x 80 = 4800 px, from 40 to 100 and from 10 to 90.

EXCHANGED = {"a": "b", "b": "a", "a_uncertainty": "b_uncertainty", "b_uncertainty": "a_uncertainty"}


def _turned(report: Json) -> Json:
    """The report as it has to be with the two people exchanged."""

    def turn(part: Json) -> Json:
        return {EXCHANGED.get(key, key): value for key, value in part.items()}

    who = report["performer"]
    return turn(report) | {
        "rows": [turn(row) for row in report["rows"]],
        "performer": who | {"frames": turn(who["frames"])},
        "agreed_labels": turn(report["agreed_labels"]) if report["agreed_labels"] else None,
    }


def _both_ways(a: Json, b: Json, limit: float | None = 0.5) -> Json:
    here, there = compare(a, b, 40, 10, limit), compare(b, a, 40, 10, limit)
    assert here == _turned(there)
    return here


def _seen(frame: int, error: float = 2, *, said: Json | None = None, **edges: float) -> list[Json]:
    return [performer_box(frame, error, **edges), *answers(frame, **(said or {}))]


def _not_seen(frame: int, state: str) -> Json:
    return {"type": "set_performer", "frame": frame, "state": state}


def _marked(name: str, *edits: Json | list[Json], facts: Json = CLIP) -> Json:
    """A person who also said the action and the contact, so that something else always agrees."""
    listed = [edit for given in edits for edit in (given if isinstance(given, list) else [given])]
    contact: Json = {"type": "set_contact", "state": "marked", "frame": 17}
    return _export(name, ACTION, contact, *listed, facts=facts)


def test_the_same_box_agrees_with_every_number_beside_it() -> None:
    a, b = _marked("annotator-a", _seen(3)), _marked("annotator-b", _seen(3, 7.5))
    report = _both_ways(a, b, 1)
    assert report["schema_version"] == 3
    assert report["limits"]["min_performer_overlap"] == 1
    box = {"left": 0.2, "top": 0.1, "right": 0.5, "bottom": 0.9}
    assert _row(report, "performer@120ms.overlap") == {
        "what": "performer@120ms.overlap",
        "unit": "iou",
        "limit": 1,
        "a": box,
        "a_uncertainty": 2,
        "b": box,
        "b_uncertainty": 7.5,
        "uncertainty_unit": "px",
        "overlap": 1.0,
        "result": "agreed",
    }
    for part, value in (("state", "visible"), ("occluded", False), ("truncated", False)):
        row = _row(report, f"performer@120ms.{part}")
        assert (row["a"], row["b"], row["result"]) == (value, value, "agreed")
    assert _row(report, "performer@120ms.overlapped")["result"] == "agreed"
    frames = {"a": 1, "b": 1, "both": 1, "compared": 1, "not_compared": 0}
    assert report["performer"] == {"result": "agreed", "reason": None, "frames": frames}
    assert report["result"] == "agreed"


@pytest.mark.parametrize(
    ("edges", "overlap", "result"),
    [
        # Moved by 19 px: 41 x 80 in common of 2 x 4800 - 3280.
        ({"left": 0.295, "right": 0.595}, 3280 / 6320, "agreed"),
        # Moved by 21 px: 39 x 80 of 2 x 4800 - 3120.
        ({"left": 0.305, "right": 0.605}, 3120 / 6480, "disputed"),
        # Another person beside, 10 px further on; one who begins where the first one ends.
        ({"left": 0.55, "right": 0.85}, 0, "disputed"),
        ({"left": 0.5, "right": 0.8}, 0, "disputed"),
        # Another person above: the sides are the same and nothing is shared.
        ({"top": 0, "bottom": 0.05}, 0, "disputed"),
        # The upper half of the same person: 60 x 40 of 60 x 80; and less than that.
        ({"bottom": 0.52}, 0.525, "agreed"),
        ({"bottom": 0.48}, 0.475, "disputed"),
    ],
)
def test_two_boxes_are_held_against_the_stated_overlap(
    edges: Json, overlap: float, result: str
) -> None:
    a, b = _marked("annotator-a", _seen(3)), _marked("annotator-b", _seen(3, **edges))
    report = _both_ways(a, b)
    row = _row(report, "performer@120ms.overlap")
    assert row["overlap"] == pytest.approx(overlap, abs=1e-12) and row["result"] == result
    assert report["performer"]["result"] == report["result"] == result
    if overlap == 0:
        assert _both_ways(a, b, 1e-300)["performer"]["result"] == "disputed"


def test_an_overlap_of_exactly_the_limit_agrees() -> None:
    # Half of the width in common, all of it covered by one or the other. With the heights 0.1
    # to 0.9, floating point makes it 0.49999999999999994.
    a = _marked("annotator-a", _seen(3, left=0, right=0.75))
    b = _marked("annotator-b", _seen(3, left=0.25, right=1))
    assert _row(_both_ways(a, b, 0.5), "performer@120ms.overlap")["result"] == "agreed"
    assert _row(_both_ways(a, b, 0.500001), "performer@120ms.overlap")["result"] == "disputed"


def test_a_portrait_picture_gives_the_same_overlap_in_pixels_and_in_shares() -> None:
    tall = clip(width=100, height=200, rotation_degrees=90)
    # In pixels: 20 to 60 by 20 to 180, and 30 to 70 by 20 to 180. 30 x 160 of 2 x 6400 - 4800.
    first, second = {"left": 0.2, "right": 0.6}, {"left": 0.3, "right": 0.7}
    a = _marked("annotator-a", _seen(3, **first), facts=tall)
    b = _marked("annotator-b", _seen(3, **second), facts=tall)
    assert (a["display_width"], a["display_height"]) == (100, 200)
    assert _row(_both_ways(a, b), "performer@120ms.overlap")["overlap"] == 4800 / 8000
    # The same shares of a wide picture: 60 to 140 by 10 to 90 of 40 to 120 by 10 to 90.
    a, b = _marked("annotator-a", _seen(3, **first)), _marked("annotator-b", _seen(3, **second))
    assert _row(_both_ways(a, b), "performer@120ms.overlap")["overlap"] == 4800 / 8000


@pytest.mark.parametrize(
    ("ours", "theirs", "result", "reason", "frames"),
    [  # frames: marked by A, by B, by both, compared, not compared
        ([_seen(3)], [], "insufficient_data", "only_one_person", (1, 0, 0, 0, 1)),
        ([_not_seen(3, "unknown")], [], "insufficient_data", "only_one_person", (1, 0, 0, 0, 1)),
        # The next frame, 40 ms on, is another moment even with the same box.
        ([_seen(3)], [_seen(4)], "insufficient_data", "no_common_frame", (1, 1, 0, 0, 2)),
        (
            [_seen(3)], [_not_seen(3, "unknown")],
            "insufficient_data", "cannot_tell", (1, 1, 1, 0, 1),
        ),
        (
            [_not_seen(3, "unknown")], [_not_seen(3, "unknown")],
            "insufficient_data", "cannot_tell", (1, 1, 1, 0, 1),
        ),
        (
            [_not_seen(3, "hidden")], [_not_seen(3, "hidden")],
            "insufficient_data", "never_seen_by_both", (1, 1, 1, 1, 0),
        ),
        (
            [_not_seen(3, "outside"), _seen(5)], [_not_seen(3, "outside"), _seen(6)],
            "insufficient_data", "never_seen_by_both", (2, 2, 1, 1, 2),
        ),
        ([_seen(3)], [_not_seen(3, "hidden")], "disputed", None, (1, 1, 1, 1, 0)),
        ([_seen(3)], [_not_seen(3, "outside")], "disputed", None, (1, 1, 1, 1, 0)),
        (
            [_not_seen(3, "hidden")], [_not_seen(3, "outside")],
            "disputed", None, (1, 1, 1, 1, 0),
        ),
        # One frame both saw is enough to agree; the rest is counted beside it, not hidden.
        (
            [_seen(3), _seen(5), _not_seen(9, "unknown"), _not_seen(11, "hidden")],
            [_seen(3), _seen(6), _seen(9), _not_seen(11, "hidden")],
            "agreed", None, (4, 4, 3, 2, 3),
        ),
        # Agreeing on one frame does not make up for another one.
        (
            [_seen(3), _seen(5)], [_seen(3), _not_seen(5, "outside")],
            "disputed", None, (2, 2, 2, 2, 0),
        ),
        ([], [], "not_labelled", "nobody_marked", (0, 0, 0, 0, 0)),
    ],
)  # fmt: skip
def test_what_can_be_said_about_the_performer(
    ours: list[Any], theirs: list[Any], result: str, reason: str | None, frames: tuple[int, ...]
) -> None:
    """Both said the same action and contact, so without the performer the whole would be agreed."""
    report = _both_ways(_marked("annotator-a", *ours), _marked("annotator-b", *theirs))
    names = ("a", "b", "both", "compared", "not_compared")
    counted = dict(zip(names, frames, strict=True))
    assert report["performer"] == {"result": result, "reason": reason, "frames": counted}
    assert report["result"] == ("agreed" if result == "not_labelled" else result)
    states = [r for r in report["rows"] if r["what"].endswith("ms.state")]
    assert len(states) == frames[3] + frames[4]
    assert sum(r["result"] == "not_compared" for r in states) == frames[4]
    overlaps = [r["what"] for r in report["rows"] if r["what"].endswith(".overlap")]
    assert len(overlaps) <= frames[2]


def test_the_rows_of_two_neighbouring_frames_stay_apart() -> None:
    report = _both_ways(_marked("annotator-a", _seen(3)), _marked("annotator-b", _seen(4)))
    who = [row for row in report["rows"] if row["what"].startswith("performer@")]
    assert who == [
        {"what": "performer@120ms.state", "a": "visible", "b": None, "result": "not_compared"},
        {"what": "performer@160ms.state", "a": None, "b": "visible", "result": "not_compared"},
    ]


@pytest.mark.parametrize("question", ["occluded", "overlapped"])
def test_another_answer_about_the_same_box_is_disputed(question: str) -> None:
    a = _marked("annotator-a", _seen(3, said={question: True}))
    report = _both_ways(a, _marked("annotator-b", _seen(3)), 1)
    row = _row(report, f"performer@120ms.{question}")
    assert (row["a"], row["b"], row["result"]) == (True, False, "disputed")
    assert _row(report, "performer@120ms.overlap")["result"] == "agreed"
    assert report["counts"]["disputed"] == 1
    assert report["performer"]["result"] == report["result"] == "disputed"


def test_a_dispute_elsewhere_stays_one_when_the_performer_cannot_be_compared() -> None:
    a = _marked("annotator-a", _seen(3))
    b = _marked("annotator-b", {"type": "set_contact", "state": "marked", "frame": 19})
    report = _both_ways(a, b)
    assert (report["result"], report["performer"]["result"]) == ("disputed", "insufficient_data")


def test_nothing_else_judged_and_no_common_frame_is_insufficient_data() -> None:
    unsure: Json = {"type": "set_action", "value": "unknown"}
    a = _export("annotator-a", unsure, *_seen(3))
    b = _export("annotator-b", unsure, *_seen(4))
    assert _both_ways(a, b)["result"] == "insufficient_data"


OVERLAP = ("--max-mark-ms", "40", "--max-angle-degrees", "10", "--min-performer-overlap")


def test_the_overlap_is_needed_as_soon_as_somebody_marked_the_performer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    a, b = _marked("annotator-a", _seen(3)), _marked("annotator-b", _seen(3))
    silent = _marked("annotator-b")
    unsure = _marked("annotator-b", _not_seen(3, "unknown"))
    for other in (b, silent, unsure):
        assert _refusal(tmp_path, a, other, capsys) == "performer_limit_missing"
    for bad in ("nan", "0", "-0.5", "1.0001", "inf"):
        for other in (b, silent):
            assert _run(tmp_path, a, other, *OVERLAP, bad) == 2
            assert capsys.readouterr().err.strip() == "invalid_limit"
    assert _run(tmp_path, _marked("annotator-a"), silent, *OVERLAP, "nan") == 2
    assert not (tmp_path / "out").exists()
    assert _run(tmp_path, a, b, *OVERLAP, "1") == 0
    kept = _as_the_owner(monkeypatch, tmp_path)
    assert _refusal(kept, _version_1(), unsure, capsys) == "performer_limit_missing"


@pytest.mark.parametrize(
    ("theirs", "code", "line"),
    [  # Both the action, the contact and no occlusion; nobody the side and the four phases.
        ([_seen(3)], 0, "agreed: 0 disputed, 8 agreed, 5 not_compared (experimental limits); "
            "performer: agreed, 1 of 1 marked frames compared"),
        ([_seen(3, left=0.6, right=0.9)], 1, "disputed: 1 disputed, 7 agreed, 5 not_compared "
            "(experimental limits); performer: disputed, 1 of 1 marked frames compared"),
        ([_seen(4)], 1, "insufficient_data: 0 disputed, 3 agreed, 7 not_compared "
            "(experimental limits); performer: insufficient_data (no_common_frame), "
            "0 of 2 marked frames compared"),
    ],
)  # fmt: skip
def test_the_printed_line_and_the_exit_code_name_the_performer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], theirs: list[Any], code: int, line: str
) -> None:
    a, b = _marked("annotator-a", _seen(3)), _marked("annotator-b", *theirs)
    assert _run(tmp_path, a, b, *OVERLAP, "0.5") == code
    out, err = capsys.readouterr()
    assert (out.strip(), err) == (line, "")
    disputed = list((tmp_path / "out").glob("*.disputed.dataset.json"))
    assert len(disputed) == (0 if line.startswith("agreed") else 2)


def test_nobody_marked_the_performer_and_the_command_is_the_old_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, _marked("annotator-a"), _marked("annotator-b")) == 0
    assert capsys.readouterr().out.endswith("performer: not_labelled (nobody_marked)\n")
    (only,) = (tmp_path / "out").glob("*.comparison.json")
    report = json.loads(only.read_bytes())
    assert report["limits"]["min_performer_overlap"] is None
    assert not [row for row in report["rows"] if row["what"].startswith("performer")]


def test_disputed_marks_stay_their_own_and_no_folder_of_a_person_is_written(tmp_path: Path) -> None:
    people = {
        "annotator-a": _marked("annotator-a", _seen(3), _seen(12)),
        "annotator-b": _marked("annotator-b", _seen(3, left=0.6, right=0.9), _seen(12)),
    }
    paths: list[Path] = []
    for name, said in people.items():
        path = tmp_path / name / "exports" / f"syn-clip.{name}.v1.annotation.json"
        path.parent.mkdir(parents=True)
        path.write_bytes(encoded(said))
        paths.append(path)
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    out = tmp_path / "compare"
    assert main([*map(str, paths), *OVERLAP, "0.5", "--out", str(out)]) == 1
    after = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    assert {path: after[path] for path in before} == before
    assert {path.parent for path in after.keys() - before.keys()} == {out}
    for name, said in people.items():
        written = out / f"syn-clip.{name}.v1.disputed.dataset.json"
        (own,) = json.loads(written.read_bytes())["items"]
        kept = said["dataset_item"]
        assert own == kept | {"annotation": kept["annotation"] | {"status": "disputed"}}
        report = evaluate(Dataset.model_validate_json(written.read_bytes()), {})
        assert [entry["reason"] for entry in report["excluded"]] == ["disputed"]


def test_old_exports_have_nothing_to_say_about_the_performer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = _version_1()
    other = json.loads(json.dumps(old).replace(old["annotator"], "annotator-c"))
    report = _both_ways(old, other, None)
    assert report["performer"]["result"] == "not_labelled"
    assert report["result"] == "agreed" and report["counts"]["disputed"] == 0
    second = _version_1("export_without_item")
    assert _both_ways(old, second, None)["performer"]["result"] == "not_labelled"
    new = _export("annotator-b", *ONE_KICK, *LEG)
    marked = _export("annotator-b", *ONE_KICK, *LEG, *PERFORMER)
    assert _both_ways(old, new, None)["performer"]["result"] == "not_labelled"
    report = _both_ways(old, marked)
    assert report["performer"] == {
        "result": "insufficient_data",
        "reason": "only_one_person",
        "frames": {"a": 0, "b": 4, "both": 0, "compared": 0, "not_compared": 4},
    }
    assert report["result"] == "insufficient_data"
    kept = _as_the_owner(monkeypatch, tmp_path)
    assert _run(kept, old, marked, *OVERLAP, "0.5") == 1


def test_performer_marks_that_cannot_be_compared_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a, b = _marked("annotator-a", *PERFORMER), _marked("annotator-b", *PERFORMER)
    for facts in (
        clip(width=100, height=200),
        clip(width=400, height=200),
        clip(fixture_id="syn-other"),
        clip(video_sha256="cd" * 32),
        _late_clock({"pts_ms": 281, "source_pts_ms": 781}, 7),  # only the performer is marked on it
    ):
        other = _marked("annotator-b", *PERFORMER, facts=facts)
        assert _refusal(tmp_path, a, other, capsys) == "different_video"
    for version in (0, 3, None):
        assert _refusal(tmp_path, a, b | {"schema_version": version}, capsys) == NO_EXPORT
    # The same frame twice, with the same box or with another one, in both places alike.
    for edges in ({}, {"left": 0.3}):
        twice = copy.deepcopy(b)
        for where in ("labels.performer", f"{WHO}.marks"):
            marks = _place(twice, _path(where))
            marks.insert(1, marks[0] | {"box": marks[0]["box"] | edges})
        assert _refusal(tmp_path, a, twice, capsys) in (NO_EXPORT, CONTRADICTION)
    moved = _with(b, _path("labels.performer.0.box.left"), 0.25)
    assert _refusal(tmp_path, a, moved, capsys) == CONTRADICTION


def _boxes(rng: random.Random, count: int) -> dict[int, Json]:
    """A person's marks on whole pixels of the 200 x 100 picture, by frame."""
    said: dict[int, Json] = {}
    for frame in rng.sample(range(count), rng.randrange(5)):
        state = rng.choice(("visible", "visible", "visible", "hidden", "outside", "unknown"))
        across, down = sorted(rng.sample(range(201), 2)), sorted(rng.sample(range(101), 2))
        said[frame] = {
            "state": state,
            "pixels": (*across, *down),
            "error": rng.choice((0.5, 2, 7.25)),
            "occluded": rng.random() < 0.2,
            "overlapped": rng.random() < 0.2,
        }
    return said


def _by_hand(said: dict[int, Json]) -> Iterator[Json]:
    for frame, mark in said.items():
        if mark["state"] != "visible":
            yield _not_seen(frame, mark["state"])
            continue
        left, right, top, bottom = mark["pixels"]
        edges = {"left": left / 200, "right": right / 200, "top": top / 100, "bottom": bottom / 100}
        questions = {q: mark[q] for q in ("occluded", "overlapped")}
        yield from _seen(frame, mark["error"], said=questions, **edges)


def _covered(mark: Json) -> set[tuple[int, int]]:
    left, right, top, bottom = mark["pixels"]
    return {(x, y) for x in range(left, right) for y in range(top, bottom)}


def test_any_two_people_can_change_places_and_the_overlap_is_the_counted_pixels() -> None:
    rng = random.Random(1605)  # noqa: S311 - repeatable test data
    results: set[tuple[str, str]] = set()
    counted = 0
    for _ in range(250):
        ours = _boxes(rng, 8)
        # Half of the time the second one marks nearly what the first one did.
        near = {frame: mark | {"error": 1} for frame, mark in ours.items() if rng.random() < 0.9}
        theirs = near if rng.random() < 0.5 else _boxes(rng, 8)
        a = _marked("annotator-a", *_by_hand(ours))
        b = _marked("annotator-b", *_by_hand(theirs))
        report = _both_ways(a, b, 0.3)
        overlaps = {r["what"]: r for r in report["rows"] if r["what"].endswith(".overlap")}
        expected = {
            f"performer@{frame * 40}ms.overlap": (_covered(ours[frame]), _covered(theirs[frame]))
            for frame in ours.keys() & theirs.keys()
            if ours[frame]["state"] == theirs[frame]["state"] == "visible"
        }
        assert overlaps.keys() == expected.keys()
        for what, (first, second) in expected.items():
            counted += 1
            common, whole = len(first & second), len(first | second)
            assert overlaps[what]["overlap"] == common / whole
            assert (overlaps[what]["result"] == "agreed") == (10 * common >= 3 * whole)
        assert report["performer"]["frames"]["a"] == len(ours)
        results.add((report["result"], report["performer"]["result"]))
    assert counted > 100
    assert results == {
        (result, result) for result in ("agreed", "disputed", "insufficient_data")
    } | {("agreed", "not_labelled")}


def test_a_person_agrees_fully_with_a_copy_of_themselves() -> None:
    rng = random.Random(1606)  # noqa: S311 - repeatable test data
    results: set[str] = set()
    for _ in range(150):
        said = _boxes(rng, 25)
        a, b = (_marked(name, *_by_hand(said)) for name in ("annotator-a", "annotator-b"))
        report = _both_ways(a, b, 1)
        states = [mark["state"] for mark in said.values()]
        assert report["counts"]["disputed"] == 0
        assert all(row.get("overlap", 1) == 1 for row in report["rows"])
        assert report["performer"]["frames"]["not_compared"] == states.count("unknown")
        expected = "agreed" if "visible" in states else "insufficient_data"
        assert report["performer"]["result"] == (expected if said else "not_labelled")
        results.add(report["performer"]["result"])
    assert results == {"agreed", "insufficient_data", "not_labelled"}
