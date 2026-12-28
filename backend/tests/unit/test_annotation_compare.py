"""P14-ANNOTATE: where two people disagree, stated and kept, never settled by the tool.

Both "people" here are test data on a drawn clip.
"""

import copy
import json
import os
import random
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from app.tools.annotation.compare import compare, main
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
    boundary,
    clip,
    item,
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


def _export(annotator: str, *edits: Json, facts: Json = CLIP) -> Json:
    draft = new_draft(facts, annotator)
    for edit in edits:
        draft = apply(draft, facts, edit)
    return json.loads(encoded(export(draft, facts, item(facts), 1)))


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


def test_agreement_writes_no_label_and_promotes_nothing(tmp_path: Path) -> None:
    a, b = (_export(name, *ONE_KICK) for name in ("annotator-a", "annotator-b"))
    assert _run(tmp_path, a, b) == 0
    (only,) = (tmp_path / "out").iterdir()
    assert only.name.endswith(".comparison.json") and "coach" not in only.read_text()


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
        # Action, swing.state and swing.start; the fourth not compared is the kicking side.
        assert report["counts"] == {"disputed": 0, "agreed": 3, "not_compared": 4}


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


def test_an_old_and_a_new_export_of_one_clip_are_compared(tmp_path: Path) -> None:
    old, new = _version_1(), _export("annotator-b", *ONE_KICK, *LEG)
    here, there = compare(old, new, 40, 10), compare(new, old, 40, 10)
    assert here["result"] == there["result"] == "agreed"
    late = _export("annotator-b", *ONE_KICK, boundary("approach", "start", 5))
    assert _run(tmp_path, old, late) == 1
    for name in ("a", "b"):
        written = tmp_path / "out" / f"syn-clip.annotator-{name}.v1.disputed.dataset.json"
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
