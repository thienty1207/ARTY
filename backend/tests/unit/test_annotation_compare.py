"""P14-ANNOTATE: where two people disagree, stated and kept, never settled by the tool.

Both "people" here are test data on a drawn clip.
"""

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from app.tools.annotation.compare import compare, main
from app.tools.annotation.labels import LabelError, apply, export, new_draft
from app.tools.annotation.session import encoded
from app.tools.dataset import Dataset, evaluate

from tests.support.annotation import ONE_KICK, Json, boundary, clip, item, point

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
        ({"schema_version": 2}, "not_an_annotation_export"),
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
