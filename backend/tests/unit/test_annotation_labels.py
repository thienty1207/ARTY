"""P14-ANNOTATE: what a draft takes, what stops an export, and what the export says."""

import contextlib
import itertools
import json
import random
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
from app.tools.annotation import labels
from app.tools.annotation.geometry import LANDMARKS
from app.tools.annotation.labels import LabelError, angles, apply, export, new_draft, problems
from app.tools.annotation.session import Session, encoded
from app.tools.dataset import Dataset, evaluate, inventory, main

from tests.support.annotation import (
    JPEG,
    ONE_KICK,
    SHA,
    Json,
    boundary,
    clip,
    item,
    point,
    prepared,
)

CLIP = clip()


def _draft(*edits: Json, facts: Json = CLIP) -> Json:
    draft = new_draft(facts, "annotator-a")
    for edit in edits:
        draft = apply(draft, facts, edit)
    return draft


def _codes(draft: Json, facts: Json = CLIP) -> list[tuple[str, str]]:
    return [(p["code"], p["where"]) for p in problems(draft, facts)]


def _refused(edit: Json, facts: Json = CLIP, after: Iterable[Json] = ()) -> str:
    with pytest.raises(LabelError) as caught:
        apply(_draft(*after, facts=facts), facts, edit)
    return caught.value.code


# Marks and time


def test_a_mark_takes_the_time_of_its_own_frame_also_at_a_variable_rate() -> None:
    facts = clip([0, 33, 100, 133, 300, None, 333])
    draft = _draft(
        {"type": "set_action", "value": "one_kick"},
        {"type": "set_contact", "state": "marked", "frame": 4},
        facts=facts,
    )
    said = export(draft, facts, item(facts), 1)
    # Frame 4 is at 300 ms; the frame before it is 167 ms away, so the mark is no better than that.
    where = {"frame_index": 4, "time_ms": 300, "source_pts_ms": 800, "uncertainty_ms": 167}
    assert said["labels"]["contact"] == {"state": "marked", "mark": where}
    truth = said["dataset_item"]["annotation"]["reference"]
    assert (truth["contact_ms"], truth["contact_uncertainty_ms"]) == (300, 167)
    contact: Json = {"type": "set_contact", "state": "marked"}
    assert _refused(contact | {"frame": 5}, facts) == "frame_without_time"
    assert _refused(contact | {"frame": 7}, facts) == "invalid_frame"
    assert _refused(contact | {"frame": 4, "uncertainty_ms": 100}, facts) == "invalid_uncertainty"


@pytest.mark.parametrize("frame", [-1, 25, 1.0, "3", None, True])
def test_a_frame_is_a_number_of_this_clip(frame: Any) -> None:
    assert _refused(boundary("swing", "start", frame)) == "invalid_frame"


@pytest.mark.parametrize("value", [39, 961, 40.0, "40", float("nan"), True])
def test_a_mark_is_never_better_than_a_frame_nor_worse_than_the_clip(value: Any) -> None:
    assert _refused(boundary("swing", "start", 3, uncertainty_ms=value)) == "invalid_uncertainty"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"x": 1.01}, "outside_picture"),
        ({"y": float("nan")}, "outside_picture"),
        ({"x": "0.5"}, "outside_picture"),
        ({"landmark": "nose"}, "unknown_landmark"),
        ({"landmark": ["left_knee"]}, "unknown_landmark"),
        ({"uncertainty_px": 0}, "invalid_uncertainty"),
        ({"uncertainty_px": None}, "invalid_uncertainty"),
        ({"uncertainty_px": float("inf")}, "invalid_uncertainty"),
    ],
)
def test_a_point_lies_in_the_picture_and_says_how_sure_it_is(change: Json, code: str) -> None:
    assert _refused(point(0, "left_knee", 0.5, 0.5) | change) == code


def test_an_edit_leaves_the_earlier_draft_alone() -> None:
    before = _draft(point(0, "left_knee", 0.5, 0.5))
    kept = json.dumps(before)
    apply(before, CLIP, point(0, "left_knee", 0.1, 0.1))
    assert json.dumps(before) == kept
    assert _refused({"type": "delete_everything"}) == "unknown_edit"
    assert _refused({}) == "unknown_edit"


def test_a_point_can_be_moved_and_removed() -> None:
    remove = {"type": "remove_point", "frame": 0, "landmark": "left_knee"}
    moved = (point(0, "left_knee", 0.5, 0.5), point(0, "left_knee", 0.25, 0.75, 2))
    assert _draft(*moved)["points"] == {
        "0": {"left_knee": {"x": 0.25, "y": 0.75, "uncertainty_px": 2}}
    }
    assert _draft(*moved, remove)["points"] == {}
    assert _refused(remove) == "nothing_there"


# Angles

LEG = (
    point(3, "left_hip", 0.25, 0.1),
    point(3, "left_knee", 0.25, 0.5),
    point(3, "left_ankle", 0.45, 0.5),
)


def test_an_angle_is_measured_in_display_pixels_not_in_the_unit_square() -> None:
    # 200x100: hip (50, 10), knee (50, 50), ankle (90, 50): a right angle, arms of 40 px.
    knee, hip, lean = angles(_draft(*LEG), CLIP)
    assert knee["metric_id"] == "left_knee_angle" and knee["degrees"] == pytest.approx(90)
    assert (knee["frame_index"], knee["time_ms"], knee["reason"]) == (3, 120, None)
    assert (knee["method"], knee["method_version"]) == ("angle_2d_display_pixels", 1)
    assert knee["uncertainty_degrees"] == pytest.approx(2 * 2.866, abs=1e-3)  # asin(2/40) each
    assert hip["metric_id"] == "left_hip_angle"
    assert (hip["degrees"], hip["reason"]) == (None, "point_missing")
    assert lean["metric_id"] == "trunk_lean_image_plane" and lean["degrees"] is None
    # A diagonal: hip (0, 0), knee (100, 100), ankle (200, 0) is 90 in pixels, 53 in the square.
    wide = [("left_hip", 0, 0), ("left_knee", 0.5, 1), ("left_ankle", 1, 0)]
    knee, *_ = angles(_draft(*(point(0, *p) for p in wide)), CLIP)
    assert knee["degrees"] == pytest.approx(90)


def test_what_is_not_visible_or_coincides_has_no_angle_and_a_reason() -> None:
    hidden: Json = {"type": "mark_not_visible", "frame": 3, "landmark": "left_ankle"}
    knee = angles(_draft(*LEG, hidden), CLIP)[0]
    assert (knee["degrees"], knee["reason"]) == (None, "landmark_not_visible")
    assert knee["uncertainty_degrees"] is None
    knee = angles(_draft(*LEG, point(3, "left_ankle", 0.25, 0.5)), CLIP)[0]
    assert (knee["degrees"], knee["reason"]) == (None, "points_coincide")
    # A null angle stays in the record and never reaches the dataset.
    said = export(_draft(*LEG, hidden, *ONE_KICK), CLIP, item(CLIP), 1)
    assert {a["reason"] for a in said["labels"]["angles"]} >= {"landmark_not_visible"}
    assert said["dataset_item"]["annotation"]["reference"]["angles"] == []


# What stops an export


@pytest.mark.parametrize(
    ("edits", "expected"),
    [
        ((), [("action_not_stated", "action"), ("nothing_labelled", "action")]),
        (ONE_KICK[1:], [("action_not_stated", "action")]),
        (({"type": "set_action", "value": "one_kick"},), [("nothing_labelled", "action")]),
        (
            (boundary("swing", "start", 3), {"type": "set_action", "value": "no_action"}),
            [("marks_without_one_kick", "phase:swing")],
        ),
        ((*ONE_KICK, boundary("swing", "start", 12)), [("phase_overlap", "phase:swing")]),
        ((*ONE_KICK, boundary("swing", "end", 14)), [("phase_overlap", "phase:swing")]),
        (
            (*ONE_KICK, {"type": "set_contact", "state": "marked", "frame": 13}),
            [("contact_before_swing", "contact")],
        ),
        (
            (*ONE_KICK, {"type": "set_phase", "phase": "swing", "state": "absent"}),
            [("contact_without_swing", "contact"), ("contact_without_swing", "kicking_side")],
        ),
        (ONE_KICK, []),
    ],
)
def test_every_problem_is_listed_and_stops_the_export(
    edits: tuple[Json, ...], expected: list[tuple[str, str]]
) -> None:
    draft = _draft(*edits)
    assert _codes(draft) == expected
    if expected:
        with pytest.raises(LabelError, match="not_valid"):
            export(draft, CLIP, item(CLIP), 1)
    else:
        export(draft, CLIP, item(CLIP), 1)


def test_all_problems_come_at_once() -> None:
    draft = _draft(
        *ONE_KICK[1:],
        boundary("swing", "start", 9),
        {"type": "set_contact", "state": "marked", "frame": 2},
    )
    assert _codes(draft) == [
        ("action_not_stated", "action"),
        ("phase_overlap", "phase:swing"),
        ("contact_before_swing", "contact"),
    ]


# What the export says


def _reference(*edits: Json) -> Json:
    exported = export(_draft(*edits), CLIP, item(CLIP), 1)["dataset_item"]
    Dataset.model_validate(labels.dataset_file(exported))
    return exported["annotation"]["reference"]


def test_four_judged_phases_are_a_complete_label() -> None:
    truth = _reference(*ONE_KICK)
    assert truth["phases"] == {
        "scope": "complete",
        "labelled_phase_ids": None,
        "intervals": [
            {"phase_id": "approach", "start_ms": 0, "end_ms": 400, "uncertainty_ms": 40},
            {"phase_id": "preparation", "start_ms": 400, "end_ms": 560, "uncertainty_ms": 40},
            {"phase_id": "swing", "start_ms": 560, "end_ms": 720, "uncertainty_ms": 80},
            {"phase_id": "follow_through", "start_ms": 720, "end_ms": None, "uncertainty_ms": 40},
        ],
    }
    assert (truth["contact_ms"], truth["contact_uncertainty_ms"]) == (680, 40)
    assert truth["kicking_side"] == "right" and truth["angles"] == []


def test_unknown_is_not_absent_and_absent_is_not_unlabelled() -> None:
    truth = _reference(
        {"type": "set_action", "value": "one_kick"},
        {"type": "set_phase", "phase": "approach", "state": "absent"},
        {"type": "set_phase", "phase": "preparation", "state": "unknown"},
        boundary("swing", "start", 14),
        {"type": "set_kicking_side", "value": "unknown"},
    )
    assert truth["phases"]["scope"] == "partial"
    assert truth["phases"]["labelled_phase_ids"] == ["approach", "swing"]
    assert [i["phase_id"] for i in truth["phases"]["intervals"]] == ["swing"]
    assert truth["kicking_side"] is None and truth["contact_ms"] is None


def test_no_action_confirms_that_there_is_no_kick() -> None:
    truth = _reference({"type": "set_action", "value": "no_action"})
    assert truth["phases"] == {"scope": "complete", "labelled_phase_ids": None, "intervals": []}


def test_several_actions_are_recorded_and_leave_the_phases_unlabelled() -> None:
    several: Json = {"type": "set_action", "value": "multiple_actions"}
    only = export(_draft(several), CLIP, item(CLIP), 1)
    # The dataset has no field for it alone, so there is nothing for the evaluator.
    assert only["dataset_item"] is None and only["labels"]["action"] == "multiple_actions"
    with_angle = export(_draft(several, *LEG), CLIP, item(CLIP), 1)["dataset_item"]
    assert with_angle["annotation"]["reference"]["phases"] is None
    assert with_angle["conditions"] == ["multiple_shots"]
    assert "Several actions" in with_angle["limits"]


def test_the_export_carries_identity_method_space_rights_and_limits() -> None:
    occluded: Json = {"type": "add_occlusion", "first": 4, "last": 6}
    said = export(_draft(*ONE_KICK, *LEG, occluded), CLIP, item(CLIP), 3)
    assert (said["schema_name"], said["schema_version"]) == ("arty.annotation_export", 1)
    assert (said["fixture_id"], said["video_sha256"]) == ("syn-clip", SHA)
    assert (said["annotator"], said["annotation_version"]) == ("annotator-a", 3)
    assert (said["status"], said["method"]) == ("human", "manual_points")
    assert (said["coordinate_space"], said["time_origin"]) == ("display_normalized", "first_frame")
    assert said["license"]["name"] == "ARTY project"
    note = said["dataset_item"]["annotation"]
    assert (note["version"], note["annotator"]) == ("3", "annotator-a")
    assert said["dataset_item"]["conditions"] == ["occlusion"]
    assert said["limits"].startswith("Labelled by one annotator") and "Drawn." in said["limits"]
    assert "No human annotation" not in said["limits"]
    # The points are kept as they were placed, so that the angle can be worked out again.
    (placed,) = said["labels"]["points"]
    assert (placed["frame_index"], placed["time_ms"], placed["source_pts_ms"]) == (3, 120, 620)
    assert placed["landmarks"]["left_knee"] == {"x": 0.25, "y": 0.5, "uncertainty_px": 1.0}
    assert export(_draft(*ONE_KICK), CLIP, item(CLIP), 1)["method"] == "manual_times"


def _any_edit(rng: random.Random) -> Json:
    frame = rng.randrange(25)
    phase, end = rng.choice(labels.PHASES), rng.choice(("start", "end"))
    unsure = {"uncertainty_ms": rng.choice((40, 80, 400))} if rng.random() < 0.3 else {}
    states = ("unlabelled", "marked", "not_visible")
    return rng.choice(
        [
            point(frame, rng.choice(LANDMARKS), rng.random(), rng.random(), rng.uniform(0.5, 9)),
            {"type": "mark_not_visible", "frame": frame, "landmark": rng.choice(LANDMARKS)},
            boundary(phase, end, rng.randrange(25), **unsure),
            boundary(phase, end, labels.PHASES.index(phase) * 6 + (5 if end == "end" else 0)),
            {"type": "clear_boundary", "phase": phase, "boundary": end},
            {
                "type": "set_phase",
                "phase": phase,
                "state": rng.choice(("absent", "unknown", "unlabelled")),
            },
            {"type": "set_contact", "state": rng.choice(states), "frame": frame},
            {"type": "set_action", "value": rng.choice(labels.ACTIONS)},
            {"type": "set_action", "value": "one_kick"},
            {"type": "set_kicking_side", "value": rng.choice((None, "left", "right", "unknown"))},
            {"type": "set_deepest_knee_bend", "frame": rng.choice((None, frame))},
            {"type": "add_occlusion", "first": frame, "last": rng.randrange(25)},
        ]
    )


def test_a_draft_without_problems_is_always_a_valid_dataset() -> None:
    """The dataset contract is the independent judge of these rules, over random work."""
    rng = random.Random(1411)  # noqa: S311 - repeatable test data
    exported = refused = 0
    for _ in range(3000):
        draft = new_draft(CLIP, "annotator-a")
        for _ in range(rng.randrange(1, 14)):
            try:
                draft = apply(draft, CLIP, _any_edit(rng))
            except LabelError as error:
                assert error.code in labels.EDIT_ERRORS
        again = labels.read_draft(json.loads(encoded(draft)), CLIP, "annotator-a")
        assert again == draft
        if problems(draft, CLIP):
            refused += 1
            continue
        found = export(draft, CLIP, item(CLIP), 1)
        assert json.loads(encoded(found))
        if found["dataset_item"] is not None:
            Dataset.model_validate(labels.dataset_file(found["dataset_item"]))
            exported += 1
    assert exported > 300 and refused > 300  # both sides were really tried


# Saving


def test_a_draft_is_there_after_a_restart_and_undo_goes_back(tmp_path: Path) -> None:
    folder = prepared(tmp_path)
    work = Session(folder, "annotator-a")
    seen = [work.draft]
    for step in range(60):
        work.edit(point(step % 25, LANDMARKS[step % 12], step / 60, 0.5))
        seen.append(work.draft)
    assert Session(folder, "annotator-a").draft == seen[-1]
    for step in range(1, 61):
        work.undo()
        assert work.draft == seen[-1 - step]
    assert Session(folder, "annotator-a").draft == new_draft(CLIP, "annotator-a")
    with pytest.raises(LabelError, match="nothing_to_undo"):
        work.undo()


def test_an_edit_that_changes_nothing_is_no_step(tmp_path: Path) -> None:
    work = Session(prepared(tmp_path), "annotator-a")
    work.edit({"type": "set_action", "value": "one_kick"})
    work.edit({"type": "set_action", "value": "one_kick"})
    assert work.state()["can_undo"] == 1


def test_a_draft_that_changed_elsewhere_is_not_overwritten(tmp_path: Path) -> None:
    folder = prepared(tmp_path)
    one, two = Session(folder, "annotator-a"), Session(folder, "annotator-a")
    one.edit({"type": "set_action", "value": "one_kick"})
    with pytest.raises(LabelError, match="draft_changed_elsewhere"):
        two.edit({"type": "set_action", "value": "no_action"})
    assert Session(folder, "annotator-a").draft["action"] == "one_kick"
    assert two.draft["action"] == "not_stated"


def test_a_failed_save_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = prepared(tmp_path)
    work = Session(folder, "annotator-a")
    work.edit({"type": "set_action", "value": "one_kick"})

    def full(_source: Any, _target: Any) -> None:
        raise OSError("no space left")

    monkeypatch.setattr("app.tools.annotation.session.os.replace", full)
    with pytest.raises(OSError, match="no space"):
        work.edit({"type": "set_action", "value": "no_action"})
    monkeypatch.undo()
    assert work.draft["action"] == "one_kick"
    assert Session(folder, "annotator-a").draft["action"] == "one_kick"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"video_sha256": "cd" * 32}, "draft_of_another_clip"),
        ({"fixture_id": "other"}, "draft_of_another_clip"),
        ({"annotator": "annotator-b"}, "draft_of_another_clip"),
        ({"schema_version": 2}, "draft_invalid"),
        ({"points": {"0": {"nose": {"x": 0, "y": 0, "uncertainty_px": 1}}}}, "draft_invalid"),
        ({"points": {"99": {"left_knee": {"not_visible": True}}}}, "draft_invalid"),
        ({"points": {"00": {"left_knee": {"not_visible": True}}}}, "draft_invalid"),
        ({"points": []}, "draft_invalid"),
        ({"contact": {"state": "unlabelled", "mark": {"frame": 1}}}, "draft_invalid"),
        ({"model_prediction": {}}, "draft_invalid"),
    ],
)
def test_a_draft_that_no_edit_could_make_is_refused(
    tmp_path: Path, change: Json, code: str
) -> None:
    folder = prepared(tmp_path)
    saved = tmp_path / "syn-clip" / "annotator-a" / "draft.json"
    saved.parent.mkdir()
    saved.write_bytes(encoded(new_draft(CLIP, "annotator-a") | change))
    with pytest.raises(LabelError, match=code):
        Session(folder, "annotator-a")
    saved.write_bytes(b"[" * 100_000)
    with pytest.raises(LabelError, match="unreadable"):
        Session(folder, "annotator-a")


@pytest.mark.parametrize("name", ["Anna", "annotator-", "annotator-anna", "coach-1", "../x", ""])
def test_an_annotator_is_a_role_not_a_name(tmp_path: Path, name: str) -> None:
    with pytest.raises(LabelError, match="annotator_id"):
        Session(prepared(tmp_path), name)
    assert [p.name for p in (tmp_path / "syn-clip").iterdir()] == ["clip"]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"sha256": "cd" * 32}, "clip_of_another_item"),
        ({"width": 201}, "clip_of_another_item"),
        ({"rotation_degrees": 90}, "clip_of_another_item"),
        ({"duration_ms": 1}, "clip_of_another_item"),
        ({"annotation": {"status": "human"}}, "item_shows_an_answer"),
    ],
)
def test_frames_of_another_file_and_other_answers_are_refused(
    tmp_path: Path, change: Json, code: str
) -> None:
    folder = prepared(tmp_path)
    (folder / "item.json").write_bytes(encoded(item(CLIP, **change)))
    with pytest.raises(LabelError, match=code):
        Session(folder, "annotator-a")


def test_two_annotators_do_not_see_each_other(tmp_path: Path) -> None:
    folder = prepared(tmp_path)
    first = Session(folder, "annotator-a")
    for edit in ONE_KICK:
        first.edit(edit)
    first.export()
    second = Session(folder, "annotator-b")
    assert second.draft == new_draft(CLIP, "annotator-b")
    assert "annotator-a" not in json.dumps(second.state())


def test_a_changed_label_is_a_new_version_and_the_old_file_stays(tmp_path: Path) -> None:
    folder = prepared(tmp_path)
    work = Session(folder, "annotator-a")
    for edit in ONE_KICK:
        work.edit(edit)
    first = work.export()
    assert (first["version"], first["new"]) == (1, True)
    exports = tmp_path / "syn-clip" / "annotator-a" / "exports"
    kept = {p.name: p.read_bytes() for p in exports.iterdir()}
    assert set(kept) == set(first["files"].values())
    assert (work.export()["version"], work.export()["new"]) == (1, False)
    work.edit({"type": "set_contact", "state": "marked", "frame": 16})
    assert work.export()["version"] == 2
    assert {name: (exports / name).read_bytes() for name in kept} == kept
    work.edit({"type": "set_action", "value": "not_stated"})
    with pytest.raises(LabelError, match="not_valid"):
        work.export()
    assert len(list(exports.iterdir())) == 4


def test_the_evaluator_takes_the_export_and_a_path_never_leaves(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work = Session(prepared(tmp_path), "annotator-a")
    for edit in (*ONE_KICK, *LEG):
        work.edit(edit)
    names = work.export()["files"]
    exports = tmp_path / "syn-clip" / "annotator-a" / "exports"
    manifest = exports / names["dataset"]
    assert main(["check", str(manifest)]) == 0
    assert json.loads(capsys.readouterr().out)["video_labelled_by_people"] == 1
    report = evaluate(Dataset.model_validate_json(manifest.read_bytes()), {})
    assert report["human"]["labelled_items"] == 1
    assert (report["human"]["status"], report["human"]["reason"]) == (
        "NOT EVALUATED",
        "no_prediction",
    )
    assert report["coach"]["labelled_items"] == 0
    for path in exports.iterdir():
        assert tmp_path.name not in path.read_text() and "\\\\" not in path.read_text()


def test_a_picture_is_found_by_its_number_only(tmp_path: Path) -> None:
    work = Session(prepared(tmp_path), "annotator-a")
    assert work.frame(3) == JPEG + b"3"
    assert work.frame(25) is None and work.frame(-1) is None


def test_the_longer_gap_next_to_a_frame_is_its_least_error() -> None:
    facts = clip([0, 10, 40, None, 100])
    assert [labels.frame_interval(facts, i) for i in (0, 1, 2, 4)] == [10, 30, 60, 60]
    assert labels.frame_interval(clip([0]), 0) == 1
    assert list(itertools.chain(labels.EDITS))  # the page and the tests name the same edits


# A contact clearly after the swing (W28): a sign to look at, not a rule about bodies

ACTION: Json = {"type": "set_action", "value": "one_kick"}
AFTER = ("contact_after_swing", "contact")
AFTER_SENTENCE = (
    "The contact is marked clearly after the swing; the annotator's note is in the export."
)
WHY: Json = {"type": "set_note", "text": "The ball bounced back to the foot."}


def _contact(frame: int, **more: Any) -> Json:
    return {"type": "set_contact", "state": "marked", "frame": frame} | more


@pytest.mark.parametrize(
    ("contact", "expected"),
    [
        # The swing of ONE_KICK is 560 to 720 ms and its end is +-80, so it closes by 800 ms.
        (_contact(13), [("contact_before_swing", "contact")]),
        (_contact(14), []),  # at its start
        (_contact(16), []),
        (_contact(18), []),  # at its end
        (_contact(20), []),  # 800 -40 = 760
        (_contact(21), []),  # 840 -40 = 800: they touch
        (_contact(22), [AFTER]),  # 880 -40 = 840
        (_contact(23), [AFTER]),  # the case of the review, 920 -40 = 880
        (_contact(23, uncertainty_ms=119), [AFTER]),
        (_contact(23, uncertainty_ms=120), []),  # as unsure as that, it touches again
        ({"type": "set_contact", "state": "not_visible"}, []),
        ({"type": "set_contact", "state": "unlabelled"}, []),
    ],
)
def test_a_contact_clearly_after_the_swing_asks_for_a_reason(
    contact: Json, expected: list[tuple[str, str]]
) -> None:
    assert _codes(_draft(*ONE_KICK, contact)) == expected


def _open(phase: str, end: str = "end") -> Json:
    return {"type": "clear_boundary", "phase": phase, "boundary": end}


def _state(phase: str, state: str) -> Json:
    return {"type": "set_phase", "phase": phase, "state": state}


FOLLOWED = boundary("follow_through", "end", 20)  # 800 +-40


@pytest.mark.parametrize(
    ("edits", "expected"),
    [
        # Without the end of the swing, the start of the follow-through closes it: 720 +-40.
        ((_open("swing"), _contact(20)), []),  # 800 -40 = 760: they touch
        ((_open("swing"), _contact(21)), [AFTER]),
        ((_open("swing"), FOLLOWED, _contact(21)), [AFTER]),
        # Without that start too, its end: 800 +-40.
        ((_open("swing"), _open("follow_through", "start"), FOLLOWED, _contact(22)), []),
        ((_open("swing"), _open("follow_through", "start"), FOLLOWED, _contact(23)), [AFTER]),
        ((_open("swing"), _open("follow_through", "start"), _contact(24)), []),
        # A stated end of the swing goes first.
        ((boundary("follow_through", "end", 24), _contact(22)), [AFTER]),
        ((boundary("follow_through", "end", 24), _contact(21)), []),
        # Not judged, or looked at without an answer: only the marks that are there count.
        ((_state("swing", "unlabelled"), _contact(20)), []),
        ((_state("swing", "unlabelled"), _contact(21)), [AFTER]),
        ((_state("swing", "unknown"), _contact(20)), []),
        ((_state("swing", "unknown"), _contact(21)), [AFTER]),
        ((_state("swing", "unknown"), _state("follow_through", "unlabelled"), _contact(24)), []),
        ((_open("swing"), _state("follow_through", "unknown"), _contact(24)), []),
        ((_open("swing"), _state("follow_through", "absent"), _contact(24)), []),
        ((_state("follow_through", "absent"), _contact(22)), [AFTER]),
        # Without a swing the contact is wrong already.
        (
            (_state("swing", "absent"), FOLLOWED, _contact(24)),
            [("contact_without_swing", "contact"), ("contact_without_swing", "kicking_side")],
        ),
    ],
)
def test_only_a_stated_mark_can_close_the_swing(
    edits: tuple[Json, ...], expected: list[tuple[str, str]]
) -> None:
    assert _codes(_draft(*ONE_KICK, *edits)) == expected


@pytest.mark.parametrize(
    ("contact", "expected"),
    [
        (4, []),  # 160 ms, one frame after the end
        (5, []),  # 1000 ms and 5 is 840 ms from frame 4, so its least error reaches back to 160
        (6, [AFTER]),  # 1040 -40 = 1000
    ],
)
def test_at_a_variable_rate_the_times_of_the_frames_decide(
    contact: int, expected: list[tuple[str, str]]
) -> None:
    facts = clip([0, 40, 80, 120, 160, 1000, 1040, 1080])
    swing = (boundary("swing", "start", 1), boundary("swing", "end", 3))
    assert _codes(_draft(ACTION, *swing, _contact(contact), facts=facts), facts) == expected


@pytest.mark.parametrize("note", [None, "", " \n\t\u00a0"])
def test_without_a_reason_it_is_not_exported(note: str | None) -> None:
    said = () if note is None else ({"type": "set_note", "text": note},)
    draft = _draft(*ONE_KICK, _contact(23), *said)
    assert _codes(draft) == [AFTER]
    with pytest.raises(LabelError, match="not_valid"):
        export(draft, CLIP, item(CLIP), 1)


def test_with_a_reason_it_goes_out_as_entered_and_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft = _draft(*ONE_KICK, _contact(23), WHY)
    assert _codes(draft) == []
    said = export(draft, CLIP, item(CLIP), 1)
    where = {"frame_index": 23, "time_ms": 920, "source_pts_ms": 1420, "uncertainty_ms": 40}
    assert said["labels"]["contact"] == {"state": "marked", "mark": where}
    assert said["labels"]["phases"]["swing"]["end"]["time_ms"] == 720
    assert said["labels"]["note"] == WHY["text"]
    truth = said["dataset_item"]["annotation"]["reference"]
    assert (truth["contact_ms"], truth["contact_uncertainty_ms"]) == (920, 40)
    for limits in (said["limits"], said["dataset_item"]["limits"]):
        assert limits.endswith(f"Drawn. {AFTER_SENTENCE}")
    manifest = tmp_path / "dataset.json"
    manifest.write_bytes(encoded(labels.dataset_file(said["dataset_item"])))
    assert main(["check", str(manifest)]) == 0
    review = [{"fixture_id": "syn-clip", "code": "contact_after_swing"}]
    assert json.loads(capsys.readouterr().out)["review"] == review
    # A note on any other label changes nothing but the note.
    assert AFTER_SENTENCE not in export(_draft(*ONE_KICK, WHY), CLIP, item(CLIP), 1)["limits"]


def test_what_an_earlier_label_said_of_the_contact_does_not_stay() -> None:
    """The item given to the next person may come from an export that had it."""
    before = item(CLIP, limits=f"Drawn. {AFTER_SENTENCE} Filmed twice.")
    for draft, late in ((_draft(*ONE_KICK), 0), (_draft(*ONE_KICK, _contact(23), WHY), 1)):
        said = export(draft, CLIP, before, 1)
        assert said["limits"].count(AFTER_SENTENCE) == late
        assert "Drawn." in said["limits"] and "Filmed twice." in said["limits"]
        dataset = Dataset.model_validate(labels.dataset_file(said["dataset_item"]))
        assert len(inventory(dataset)["review"]) == late


def test_the_dataset_lists_exactly_the_items_whose_export_says_so() -> None:
    """Over random work. The dataset keeps the wider error of the two ends of a phase, so by its
    numbers alone it would list fewer than the annotator was asked about, never more."""
    rng = random.Random(2812)  # noqa: S311 - repeatable test data
    late = asked = 0
    for _ in range(3000):
        start = boundary("swing", "start", 2, uncertainty_ms=rng.choice((40, 200)))
        end = boundary("swing", "end", rng.randrange(3, 9))
        draft = _draft(ACTION, WHY, start, end, _contact(rng.randrange(25)))
        for _ in range(rng.randrange(6)):
            with contextlib.suppress(LabelError):
                draft = apply(draft, CLIP, _any_edit(rng))
        if problems(draft, CLIP):
            continue
        found = export(draft, CLIP, item(CLIP), 1)
        says_so = found["limits"].endswith(AFTER_SENTENCE)
        unexplained = _codes(apply(draft, CLIP, {"type": "set_note", "text": ""}))
        assert unexplained == ([AFTER] if says_so else [])
        asked += says_so
        if found["dataset_item"] is not None:
            dataset = Dataset.model_validate(labels.dataset_file(found["dataset_item"]))
            assert bool(inventory(dataset)["review"]) == says_so
            silent = found["dataset_item"] | {"limits": "Drawn."}
            numbers = Dataset.model_validate(labels.dataset_file(silent))
            listed = inventory(numbers)["review"]
            assert says_so or not listed
            late += bool(listed)
    assert asked > late > 300  # both really happened, and the numbers alone did list fewer
