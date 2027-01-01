"""The evaluation dataset: what it may claim as ground truth, and the numbers it allows (W19).

Except for the committed synthetic items, the expected numbers are worked out by hand from small
motions written here, not taken from the engine.
"""

import copy
import hashlib
import json
import math
import os
import random
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.domain import METRICS, PHASE_METHOD_VERSION, PHASE_ORDER, ClipMotion
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT
from app.tools.annotation.labels import AFTER_LIMIT
from app.tools.dataset import (
    Dataset,
    Prediction,
    PredictionSet,
    Reference,
    combine,
    evaluate,
    independent_sources,
    inventory,
    load,
    load_predictions,
    main,
    newer_export,
    orientation,
    part_of,
    pose_checksum,
    schema,
    with_result,
)
from app.tools.private_data import agent_session
from pydantic import ValidationError

from tests.support import dataset_build
from tests.support.motion_document import coverage, summaries
from tests.support.pose_synthetic import clip, kick, standing

# The test stack mounts tests/fixtures at /fixtures (compose.test.yaml).
FIXTURES = Path(
    os.environ.get("ARTY_FIXTURES", str(Path(__file__).resolve().parents[3] / "tests" / "fixtures"))
)
FOLDER = FIXTURES / "football"
SOURCES = FIXTURES / "pose" / "sources.json"
A, B = "a" * 64, "b" * 64
TIMES = [0, 100, 200, 300, 400, 500, 600, 700, 800]


def _committed() -> Dataset:
    return load(FOLDER / "dataset.json")


def _item(fixture_id: str) -> dict[str, Any]:
    return next(i for i in _committed().model_dump()["items"] if i["fixture_id"] == fixture_id)


def _dataset(*items: dict[str, Any], version: int = 3) -> Dataset:
    return Dataset.model_validate(
        {"schema_name": "arty.evaluation_dataset", "schema_version": version, "items": list(items)}
    )


def _angle(time_ms: int, degrees: float, metric: str = "left_knee_angle", **more: Any) -> Any:
    label = {"metric_id": metric, "time_ms": time_ms, "degrees": degrees}
    return label | {"uncertainty_degrees": 1.0} | more


def _phases(scope: str, labelled: list[str] | None, **intervals: tuple[Any, Any]) -> Any:
    listed = [
        {"phase_id": k, "start_ms": a, "end_ms": b, "uncertainty_ms": 10}
        for k, (a, b) in intervals.items()
    ]
    return {"scope": scope, "labelled_phase_ids": labelled, "intervals": listed}


def _reference(**said: Any) -> dict[str, Any]:
    nothing = {"phases": None, "angles": [], "contact_ms": None, "contact_uncertainty_ms": None}
    return nothing | {"kicking_side": None} | said


def _box(left: float, top: float, right: float, bottom: float) -> dict[str, float]:
    return {"left": left, "top": top, "right": right, "bottom": bottom}


def _mark(time_ms: int, state: str = "visible", **more: Any) -> dict[str, Any]:
    """Of a picture of 1280 x 720: a visible person stands free in the middle, 2 px either way."""
    names = ("box", "uncertainty_px", "occluded", "truncated", "overlapped")
    seen = (_box(0.25, 0.25, 0.5, 0.75), 2.0, False, False, False)
    said = dict(zip(names, seen, strict=True)) if state == "visible" else dict.fromkeys(names)
    return {"time_ms": time_ms, "state": state} | said | more


def _performer(*marks: dict[str, Any]) -> dict[str, Any]:
    return {"method_version": 1, "marks": list(marks)}


def _boxes(*marks: dict[str, Any], **more: Any) -> dict[str, Any]:
    """An annotation that only says where the performer is."""
    return {"method": "manual_boxes", "reference": _reference(performer=_performer(*marks))} | more


def _video(name: str = "clip-a", sha: str = A, **changes: Any) -> dict[str, Any]:
    """A video item of 800 ms with a label made by a person."""
    note = {
        "status": "human",
        "method": "manual_points",
        "annotator": "annotator-a",
        "version": "1",
        "subject": {"fixture_id": name, "sha256": sha},
        "coordinate_space": "display_normalized",
        "time_origin": "first_frame",
        "reference": _reference(angles=[_angle(100, 90.0)]),
    }
    item = _item("lic-punt") | {
        "fixture_id": name,
        "sha256": sha,
        "shot_group": name,
        "duration_ms": 800,
        "conditions": ["good_light"],
    }
    return item | changes | {"annotation": note | changes.get("annotation", {})}


def _of_version_2(item: dict[str, Any]) -> dict[str, Any]:
    """Without the field that version 2 does not have, not even as an empty list."""
    return {name: value for name, value in item.items() if name != "made_from"}


def _body(knees: Mapping[str, float], lean: float | None) -> list[list[float | None]]:
    """The 33 rows of a body that shows these angles; the joints they do not need are missing.

    Hips at one point, thighs straight down, shanks and trunk turned by hand-made angles.
    """
    rows: list[list[float | None]] = [[None] * 5 for _ in range(LANDMARK_COUNT)]

    def put(name: str, x: float, y: float) -> None:
        rows[INDEX[name]] = [x / 1280, y / 720, 0.0, 0.9, 0.9]

    for side in ("left", "right"):
        if side in knees or lean is not None:
            put(f"{side}_hip", 400, 300)
        if side in knees:
            turned = math.radians(knees[side])
            put(f"{side}_knee", 400, 410)
            put(f"{side}_ankle", 400 + 100 * math.sin(turned), 410 - 100 * math.cos(turned))
        if lean is not None:
            turned = math.radians(lean)
            put(f"{side}_shoulder", 400 + 150 * math.sin(turned), 300 - 150 * math.cos(turned))
    return rows


def _clip(
    times: list[int] = TIMES,
    series: Mapping[str, list[float | None]] | None = None,
    phases: Mapping[str, tuple[int, int]] | None = None,
    *,
    side: str | None = None,
    foot: str | None = None,
    contact: int | None = None,
    source: str = "python_reference",
    people: Mapping[int, int] | None = None,
    withheld: Sequence[int] = (),
) -> ClipAnalysis:
    """A result written by hand: only the numbers that are given are known.

    ``people`` says by time where nobody or more than one person was found. At the times of
    ``withheld`` the hips are missing, and without them the other joints give no angle.

    A phase starts and ends at a time of ``times``, and so does a mark. The pose shows the knee
    angles and the lean of ``series``, and a straight kicking leg on the other frames of a phase.
    """
    spans = phases or {}
    known = foot or side or ("right" if spans else None)
    given = {k: list((series or {}).get(k, [None] * len(times))) for k in METRICS}
    assert set(series or {}) <= {"left_knee_angle", "right_knee_angle", "trunk_lean_image_plane"}
    found = {times.index(time): count for time, count in (people or {}).items()}
    drawn = clip(kick, pts_ms=times, people=lambda i: found.get(i, 1))
    document = drawn.model_dump(mode="json") | {"source": source}
    for i, (time, frame) in enumerate(zip(times, document["frames"], strict=True)):
        if i in found:
            for values in given.values():
                values[i] = None
            continue
        if any(start <= time <= end for start, end in spans.values()):
            kicking = given[f"{known}_knee_angle"]
            kicking[i] = 180.0 if kicking[i] is None else kicking[i]
        sides = {s: given[f"{s}_knee_angle"][i] for s in ("left", "right")}
        knees = {s: angle for s, angle in sides.items() if angle is not None}
        lean = given["trunk_lean_image_plane"][i]
        frame.update(landmarks=_body(knees, lean), unusable={})
        for s in knees if lean is not None else ():  # the thigh points straight down
            given[f"{s}_hip_angle"][i] = 180.0 - abs(lean or 0.0)
        if time in withheld:
            for hip in ("left_hip", "right_hip"):
                frame["landmarks"][INDEX[hip]] = [None] * 5
            for values in given.values():
                values[i] = None
    pose = PoseSequence.model_validate(document)

    def phase(phase_id: str) -> dict[str, Any]:
        base = {"phase_id": phase_id, "clip_id": pose.clip_id, "method": "kick_leg_speed"}
        base |= {"method_version": PHASE_METHOD_VERSION}
        if phase_id not in spans:
            empty = dict.fromkeys(
                ("start_pts_ms", "end_pts_ms", "start_event", "end_event", "coverage")
            )
            return base | empty | {"status": "unknown", "validity": "unknown", "reason": "none"}
        start, end = spans[phase_id]
        inside = sum(start <= t <= end for t in times)
        return base | {
            "status": "observed",
            "start_pts_ms": start,
            "end_pts_ms": end,
            "start_event": "user_contact_mark" if start == contact else "event",
            "end_event": "user_contact_mark" if end == contact else "event",
            "validity": "experimental_not_coach_validated",
            "coverage": coverage(inside, inside),
            "reason": None,
        }

    scopes = [(None, "median", 0, pose.duration_ms)]
    scopes += [(p, "median", *spans[p]) for p in PHASE_ORDER if p in spans]
    if contact is not None:
        scopes.append((None, "at_mark", contact, contact))
    motion = {
        "clip_id": pose.clip_id,
        "kicking_side": {
            "dominant_foot": foot,
            "side": known,
            "source": "user_dominant_foot" if foot else "motion_inference" if known else None,
            "image_side": None,
            "reason": None if known else "not_seen",
        },
        "contact": {"status": "unknown" if contact is None else "user_marked", "pts_ms": contact},
        "series": [
            {"metric_id": k, "unit": "deg", "method": METRICS[k][0], "method_version": 1}
            | {"values": values}
            for k, values in given.items()
        ],
        "observations": summaries(document, given, scopes),
        "phases": [phase(p) for p in PHASE_ORDER],
    }
    return ClipAnalysis(pose=pose, motion=ClipMotion.model_validate(motion))


def _knee(*values: float | None) -> dict[str, list[float | None]]:
    """The left knee, one value per frame of ``TIMES``; the rest is missing."""
    return {"left_knee_angle": [*values, *[None] * (len(TIMES) - len(values))]}


def _from(sources: int) -> dict[str, Any]:
    """What stands beside every rate and every spread of errors."""
    return {"sources": sources, "few_sources": sources < 20}


def _human(item: dict[str, Any], found: ClipAnalysis) -> dict[str, Any]:
    prediction = Prediction(item["sha256"], found)
    return evaluate(_dataset(item), {item["fixture_id"]: prediction})["human"]


def _refused(match: str, *items: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match=match):
        _dataset(*items)


# The committed manifest


def test_the_committed_manifest_and_schema_are_what_the_builder_writes() -> None:
    assert _committed() == dataset_build.build_dataset(SOURCES)
    assert json.loads((FOLDER / "dataset.schema.json").read_text(encoding="utf-8")) == schema()


def _marks(fixture_id: str) -> dict[int, dict[str, Any]]:
    performer = _item(fixture_id)["annotation"]["reference"]["performer"]
    return {mark["time_ms"]: mark for mark in performer["marks"]}


def test_the_generator_marks_the_person_it_drew() -> None:
    """Worked out by hand. At 0 ms the hips are at x 204 and 196, y 400; the shoulders 150 px above;
    the front wrist 60 px ahead; the left knee 110 px below, bent by 4 degrees, and the left ankle
    100 px from it: x 196 - 100 sin 4, y 510 + 100 cos 4. The picture is 1280 x 720."""
    first = _marks("syn-kick-30fps")[0]
    assert first["box"] == {
        "left": pytest.approx(0.147675, abs=1e-6),
        "top": pytest.approx(0.347222, abs=1e-6),
        "right": pytest.approx(0.20625, abs=1e-6),
        "bottom": pytest.approx(0.846884, abs=1e-6),
    }
    assert first["uncertainty_px"] == 0
    assert (first["occluded"], first["truncated"], first["overlapped"]) == (False, False, False)

    # 650 px further, at the end: the left hip at x 1246, the kicking leg level and past the edge.
    marks = _marks("syn-kick-out-of-frame")
    last = marks[max(marks)]
    assert last["box"] == {
        "left": pytest.approx(0.967988, abs=1e-6),  # (1246 - 100 sin 4) / 1280
        "top": pytest.approx(0.347222, abs=1e-6),
        "right": 1.0,
        "bottom": pytest.approx(0.846884, abs=1e-6),
    }
    assert last["truncated"] and not marks[0]["truncated"]


def test_the_generator_says_when_an_arm_is_covered_or_somebody_else_is_there() -> None:
    covered = {t for t, m in _marks("syn-kick-arm-occluded").items() if m["occluded"]}
    assert covered and all(1_067 <= t <= 1_433 for t in covered)  # frames 32 to 43 at 30 a second
    others = [t for t, m in _marks("syn-kick-second-person").items() if m["overlapped"]]
    assert others == [1_467]  # frame 44


def test_only_a_drawn_person_is_marked() -> None:
    marked = {
        item.fixture_id: len(said.performer.marks)
        for item in _committed().items
        if (said := item.annotation.reference) and said.performer
    }
    drawn = {i.fixture_id for i in _committed().items if i.media == "pose_document"}
    assert set(marked) == drawn - {"syn-nobody"}
    assert all(5 <= count <= 6 for count in marked.values())
    assert inventory(_committed())["items_with_performer_marks"] == {
        "drawn": 12,
        "composed": 0,
        "real": 0,
    }


# A file of version 2


def test_a_file_of_version_2_is_read_and_scored_as_before() -> None:
    """Four items of tests/fixtures/football/dataset.json as it was at commit 57a4216, the last one
    of version 2, copied as text. The numbers are what the tool of that commit said about it."""
    sample = load(FOLDER / "dataset-v2-sample.json")
    assert sample.schema_version == 2
    names = ["syn-kick-30fps", "syn-nobody", "lic-punt", "lic-single-kick"]
    assert [i.fixture_id for i in sample.items] == names
    assert (
        inventory(sample).items()
        >= {
            "items": 4,
            "by_status": {"synthetic": 2, "unlabeled": 2},
            "synthetic": 2,
            "licensed_or_owned_video": 2,
            "football_video": 1,
            "video_shot_groups": 2,
            "video_labelled_by_people": 0,
        }.items()
    )
    whole = combine([sample])
    assert whole.schema_version == 3
    assert whole.items == sorted(sample.items, key=lambda i: i.fixture_id)

    pytest.importorskip("numpy")
    found = {k: v for k, v in _predictions().items() if k in names}
    report = evaluate(sample, found)
    assert report["dataset"] == "arty.evaluation_dataset 2"
    assert [e["fixture_id"] for e in report["excluded"]] == names[2:]
    overall = report["synthetic"]["all"]
    assert overall["note"].startswith("fewer than 20 independent sources")
    assert overall["angle_labels"] == {
        "total": 91,
        "measured": 91,
        "unknown": 0,
        "without_frame": 0,
        "ambiguous_frame": 0,
    }
    assert overall["angle_error_degrees"]["max"] == 0.009
    assert overall["phase_boundary_error_ms"]["mae"] == 9.571  # 19.0 with phase method 1
    assert overall["phases_that_should_not_exist"]["denominator"] == 4
    assert overall["pose_coverage"] == {
        "numerator": 78, "denominator": 156, "rate": 0.5, **_from(2),
    }  # fmt: skip


def test_the_inventory_names_the_gaps() -> None:
    found = inventory(_committed())
    assert found["by_status"] == {"synthetic": 13, "unlabeled": 5}
    assert found["video_labelled_by_people"] == 0
    assert found["football_video"] == 2
    assert "low_light" in found["conditions_without_any_labelled_item"]
    assert "multiple_people" in found["conditions_without_labelled_video"]


def test_the_three_punt_clips_are_one_recorded_action() -> None:
    groups = {i.fixture_id: i.shot_group for i in _committed().items if i.media == "video"}
    punts = {groups.pop(name) for name in ("lic-punt", "lic-punt-vfr", "lic-punt-rotated")}
    assert len(punts) == 1
    assert len(punts | set(groups.values())) == 3 and len(groups) == 2


def test_the_clips_that_may_show_children_say_so() -> None:
    said = {i.fixture_id for i in _committed().items if "possibly children" in i.limits}
    assert said == {"lic-punt", "lic-punt-vfr", "lic-punt-rotated"}


def _predictions() -> dict[str, Prediction]:
    from app.modules.motion.analyze import analyze_clip  # needs numpy
    from app.modules.motion.phases import PhaseConfig

    results: dict[str, Prediction] = {}
    for fixture_id, pose, facts in dataset_build.synthetic():
        foot = facts["foot"] if facts["foot"] != "unknown" else None
        motion = analyze_clip(pose, dominant_foot=foot, config=PhaseConfig(guess_without_mark=True))
        results[fixture_id] = Prediction(
            pose_checksum(pose), ClipAnalysis(pose=pose, motion=motion)
        )
    return results


def test_the_engine_matches_the_independent_synthetic_angles() -> None:
    pytest.importorskip("numpy")
    report = evaluate(_committed(), _predictions())
    for people in ("human", "coach"):
        assert report[people]["status"] == "NOT EVALUATED"
        assert report[people]["reason"] == "no_labelled_item"
    assert [e["reason"] for e in report["excluded"]] == ["unlabeled"] * 5
    synthetic = report["synthetic"]
    assert synthetic["status"] == "EVALUATED" and not synthetic["without_prediction"]
    overall = synthetic["all"]
    # One person was drawn, so nobody else can have been followed.
    # 12 clips have five marks each; one clip has a sixth, where a second person was drawn.
    outcomes = overall["subject"]["outcomes"]
    assert {k: v for k, v in outcomes.items() if v} == {"correct": 60, "several": 1}
    assert (overall["items"], overall["shot_groups"]) == (13, 4)
    assert "fewer than 20 independent sources" in overall["note"]
    assert overall["angle_error_degrees"]["max"] <= 0.1
    assert overall["angle_error_degrees"]["count"] > 500
    assert overall["angle_labels"]["without_frame"] == 0
    # Nobody, walking and standing: no phase of the four exists in any of them.
    assert overall["phases_that_should_not_exist"] == {
        "numerator": 0, "denominator": 12, "rate": 0, **_from(3),
    }  # fmt: skip


def test_the_checksum_of_a_pose_survives_a_file() -> None:
    fixture_id, pose, _ = dataset_build.synthetic()[0]
    again = PoseSequence.model_validate_json(pose.model_dump_json())
    assert pose_checksum(again) == _item(fixture_id)["sha256"]


# Which label may stand on which item


BY_THE_GENERATOR = {"annotation": {"status": "synthetic", "method": "generator_formula"}}
DRAWN = {"type": "synthetic_generator", "description": "drawn", "url": None, "author": "ARTY"}
COMPOSED = DRAWN | {"type": "composed_footage", "description": "licensed scenes put together"}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"source": {"url": "https://www.youtube.com/watch?v=x"}}, "social video"),
        ({"source": {"url": "https://m.tiktok.com/v/1"}}, "social video"),
        ({"license": {"url": None}}, "licence"),
        ({"sha256": "ABC"}, "sha256"),
        ({"width": 0}, "invalid_dimensions"),
        ({"fps": 0.0}, "invalid_dimensions"),
        ({"coordinate_space": "pixels"}, "coordinate_space"),
        ({"time_origin": "container_start"}, "time_origin"),
        ({"annotation": {"status": "model_prediction", "method": "model"}}, "no ground truth"),
        ({"annotation": {"status": "model_prediction", "reference": None}}, "no ground truth"),
        ({"annotation": {"status": "unlabeled"}}, "carries no label"),
        ({"annotation": {"annotator": None}}, "label_incomplete"),
        ({"annotation": {"version": None}}, "label_incomplete"),
        ({"annotation": {"method": None}}, "label_incomplete"),
        ({"annotation": {"subject": None}}, "label_incomplete"),
        ({"annotation": {"reference": None}}, "needs a reference"),
        ({"annotation": {"reference": _reference()}}, "needs a reference"),
        ({"annotation": {"method": "manual_times"}}, "marked points"),
        ({"annotation": {"method": "model"}}, "label_from_a_model"),
        ({"annotation": {"method": "ai_generated"}}, "label_from_a_model"),
        ({"annotation": {"status": "coach_reviewed", "method": "model"}}, "label_from_a_model"),
        ({"annotation": {"method": "generator_formula"}}, "synthetic_mismatch"),
        ({"annotation": {"status": "synthetic"}}, "synthetic_mismatch"),
        ({"media": "pose_document"}, "synthetic_mismatch"),
        ({"source": {"type": "synthetic_generator"}, "media": "pose_document"}, "_mismatch"),
        ({"source": {"type": "owner_recording"}} | BY_THE_GENERATOR, "synthetic_mismatch"),
        (BY_THE_GENERATOR, "synthetic_mismatch"),
        ({"source": {"type": "composed_footage"}, "media": "pose_document"}, "_mismatch"),
        (
            {"source": {"type": "composed_footage"}, "media": "pose_document"} | BY_THE_GENERATOR,
            "synthetic_mismatch",
        ),
        ({"source": {"type": "composed_footage"}, "license": {"url": None}}, "licence"),
        ({"source": {"type": "composed_footage"}, "made_from": ["clip-a"]}, "made_from"),
        ({"source": {"type": "composed_footage"}, "made_from": ["g", "h", "g"]}, "made_from"),
        ({"source": {"type": "composed_footage"}, "made_from": [""]}, "made_from"),
        ({"made_from": ["another"]}, "made_from"),
        ({"source": {"type": "synthetic_generator"}, "made_from": ["another"]}, "made_from"),
        ({"annotation": {"coordinate_space": "pixels"}}, "coordinate_space"),
        ({"annotation": {"coordinate_space": None}}, "label_incomplete"),
        ({"annotation": {"time_origin": "container_start"}}, "time_origin"),
        ({"annotation": {"time_origin": None}}, "label_incomplete"),
        ({"annotation": {"subject": {"fixture_id": "clip-b", "sha256": A}}}, "another_file"),
        ({"annotation": {"subject": {"fixture_id": "clip-a", "sha256": B}}}, "another_file"),
    ],
)
def test_a_claim_it_cannot_back_is_refused(change: dict[str, Any], message: str) -> None:
    item = _video()
    _dataset(item)  # as it is, it is fine
    for key, value in change.items():
        item[key] = {**item[key], **value} if isinstance(value, dict) else value
    _refused(message, item)


@pytest.mark.parametrize("source", [DRAWN, COMPOSED], ids=["drawn", "composed"])
def test_a_made_video_takes_a_label_of_its_generator_or_of_a_person(source: dict[str, Any]) -> None:
    """The owner's decision on ``synthetic_mismatch`` (28/12/2026): a person may label it too."""
    for note in (
        BY_THE_GENERATOR["annotation"],
        {"status": "human"},
        {"status": "coach_reviewed"},
        {"status": "disputed"},
        {"status": "model_prediction", "method": "model", "reference": None},
        _item("lic-punt")["annotation"],
    ):
        _dataset(_video(source=source, annotation=note))


def test_version_2_takes_a_person_s_label_on_a_drawn_video() -> None:
    """The labelling tool already wrote such files."""
    _dataset(_of_version_2(_video(source=DRAWN)), version=2)


@pytest.mark.parametrize(
    ("change", "name"),
    [
        ({"source": COMPOSED}, "composed_footage"),
        ({"source": COMPOSED, "made_from": ["another"]}, "composed_footage"),
        ({"annotation": _boxes(_mark(100))}, "manual_boxes"),
        (
            {
                "annotation": {
                    "reference": _reference(
                        angles=[_angle(100, 90.0)], performer=_performer(_mark(100, "unknown"))
                    )
                }
            },
            "performer",
        ),
    ],
)
def test_version_2_holds_nothing_of_version_3(change: dict[str, Any], name: str) -> None:
    item = _video(**change)
    _dataset(item)
    with pytest.raises(ValidationError, match=f"version_mismatch: .*{name}.*version 3"):
        _dataset(item, version=2)


def test_the_synthetic_label_of_another_fixture_never_stands_on_a_video() -> None:
    """The report that found W19: licensed metadata, a synthetic label, a synthetic prediction."""
    licensed, synthetic = _item("lic-punt"), _item("syn-kick-30fps")
    mixed = licensed | {"annotation": synthetic["annotation"]}
    _refused("synthetic_mismatch", mixed)
    posing = {"status": "human", "method": "manual_points"}
    _refused("another_file", licensed | {"annotation": synthetic["annotation"] | posing})


def test_the_evaluator_asks_again_when_the_validator_was_passed_by() -> None:
    synthetic = _committed().items[0]
    video = next(i for i in _committed().items if i.fixture_id == "lic-punt")
    unchecked = _committed().model_copy(
        update={"items": [video.model_copy(update={"annotation": synthetic.annotation})]}
    )
    report = evaluate(unchecked, {})
    assert report["synthetic"]["labelled_items"] == 0
    assert "synthetic_mismatch" in report["excluded"][0]["reason"]


@pytest.mark.parametrize("part", ["shot_group", "split", "media", "coordinate_space", "license"])
def test_missing_metadata_is_refused(part: str) -> None:
    item = _video()
    del item[part]
    _refused(part, item)


@pytest.mark.parametrize("part", ["method", "subject", "coordinate_space", "time_origin"])
def test_missing_annotation_metadata_is_refused(part: str) -> None:
    item = _video()
    del item["annotation"][part]
    _refused(part, item)


def test_version_1_is_no_longer_read() -> None:
    whole = _committed().model_dump()
    for change in ({"schema_version": 1}, {"schema_name": "arty.other"}):
        with pytest.raises(ValidationError):
            Dataset.model_validate(whole | change)
    with pytest.raises(ValidationError):
        Dataset.model_validate({"items": []})


def test_only_versions_2_and_3_are_read() -> None:
    for version in (2, 3):
        item = _of_version_2(_video())
        assert _dataset(item, version=version).schema_version == version
    for version in (1, 4, "3", None, 2.0, 3.0, True):
        with pytest.raises(ValidationError, match="schema_version"):
            _dataset(_video(), version=version)  # pyright: ignore[reportArgumentType]


def test_one_recorded_action_stays_on_one_side_of_the_split() -> None:
    tuning = _video("clip-a", A, shot_group="kick", split="tuning")
    holdout = _video("clip-b", B, shot_group="kick", split="holdout")
    _refused("split_leak", tuning, holdout)
    _dataset(tuning, holdout | {"shot_group": "another"})
    _dataset(tuning, holdout | {"split": "unassigned"})
    composed = {"source": COMPOSED, "shot_group": "composed"}
    _refused("split_leak", tuning, holdout | composed | {"made_from": ["kick"]})
    _dataset(tuning, holdout | composed | {"made_from": ["another"]})
    # Linked by a third clip, whatever its own side is.
    link = _video("clip-c", "c" * 64, **composed, made_from=["kick", "another"])
    other = holdout | {"shot_group": "another"}
    for items in ((tuning, other, link), (link, other, tuning)):
        _refused("split_leak", *items)
    same_file = _video("clip-b", A, shot_group="another", split="holdout")
    _refused("shot_group_mismatch", tuning, same_file)
    _refused("unique", tuning, tuning)


@pytest.mark.parametrize("other", ["Scene-X", "scene-x ", "\tSCENE-X"])
def test_one_shot_group_has_one_spelling(other: str) -> None:
    """Two spellings would count as two recorded actions and hide a leak between the splits."""
    tuning = _video("clip-a", A, shot_group="scene-x", split="tuning")
    holdout = _video("clip-b", B, shot_group=other, split="holdout")
    composed = {"source": COMPOSED, "shot_group": "composed"}
    for items in (
        (tuning, holdout),
        (holdout, tuning),
        (tuning, holdout | {"split": "tuning"}),
        (tuning, holdout | composed | {"made_from": [other]}),
        (holdout | composed | {"made_from": ["scene-x", other]},),
    ):
        _refused("shot_group_name", *items)
    _dataset(tuning, holdout | {"shot_group": "scene-y"})
    _dataset(tuning, holdout | {"shot_group": "scene x"})


@pytest.mark.parametrize(
    "other",
    [
        *("s\u00fat  1", "s\u00fat\t1", "s\u00fat\u00a01", "S\u00daT 1"),  # how it is spaced
        *("su\u0301t 1", "\uff53\u00fat 1"),  # the same letters, written as other characters
        *("s\u00fat\u200b 1", "\ufeffs\u00fat 1", "s\u00ad\u00fat 1", "s\u00fat 1\x00"),  # unseen
    ],
)
def test_two_shot_group_names_that_look_alike_are_one(other: str) -> None:
    """P16-19: a keyboard may write one Vietnamese letter as one character or as two."""
    tuning = _video("clip-a", A, shot_group="s\u00fat 1", split="tuning")
    _refused("shot_group_name", tuning, _video("clip-b", B, shot_group=other, split="holdout"))


def test_an_independent_source_is_what_shares_no_recorded_action() -> None:
    def made(name: str, group: str, *of: str) -> dict[str, Any]:
        sha = hashlib.sha256(name.encode()).hexdigest()
        kind = {"source": COMPOSED, "made_from": list(of)} if of else {}
        return _video(name, sha, shot_group=group, **kind)

    items = [
        made("cut-1", "kick-a"),
        made("cut-2", "kick-a"),
        made("alone", "kick-b"),
        made("two-people", "mix-1", "kick-c", "kick-a"),
        made("again", "mix-2", "mix-1"),
        # Made of one scene that is no item itself.
        made("small", "mix-3", "kick-z"),
        made("smaller", "mix-4", "kick-z"),
    ]
    expected = {
        **dict.fromkeys(("cut-1", "cut-2", "two-people", "again"), "kick-a"),
        "alone": "kick-b",
        **dict.fromkeys(("small", "smaller"), "kick-z"),
    }
    rng = random.Random(16)  # noqa: S311 - a repeatable order, not a secret
    for _ in range(20):
        dataset = _dataset(*items)
        assert independent_sources(dataset.items) == expected
        assert inventory(dataset)["independent_sources"] == 3
        rng.shuffle(items)
    assert independent_sources([]) == {}


# What a reference may say


@pytest.mark.parametrize(
    ("said", "message"),
    [
        ({"phases": _phases("complete", None, swing=(0, 100), approach=(100, 200))}, "phase_order"),
        ({"phases": _phases("complete", None, approach=(0, 200), swing=(100, 300))}, "overlap"),
        ({"phases": _phases("complete", None, approach=(0, None), swing=(0, 300))}, "overlap"),
        ({"phases": _phases("complete", None, approach=(0, 200), swing=(None, 200))}, "overlap"),
        ({"phases": _phases("complete", None, swing=(200, 200))}, "overlap"),
        ({"phases": _phases("complete", None, swing=(None, None))}, "phase_interval"),
        ({"phases": _phases("complete", None, swing=(0, 900))}, "outside"),
        ({"phases": _phases("complete", None, swing=(-5, 100))}, "overlap|outside"),
        ({"phases": _phases("complete", ["swing"], swing=(0, 100))}, "phase_scope"),
        ({"phases": _phases("partial", None, swing=(0, 100))}, "phase_scope"),
        ({"phases": _phases("partial", [])}, "phase_scope"),
        ({"phases": _phases("partial", ["approach"], swing=(0, 100))}, "phase_scope"),
        ({"phases": _phases("partial", ["swing", "approach"])}, "phase_order"),
        ({"phases": _phases("partial", ["swing", "swing"])}, "phase_order"),
        ({"phases": _phases("partial", ["run_up"])}, "labelled_phase_ids"),
        ({"angles": [_angle(900, 90.0)]}, "outside"),
        ({"angles": [_angle(100, 90.0), _angle(100, 91.0)]}, "angle_duplicate"),
        ({"angles": [_angle(100, 180.5)]}, "value_out_of_range"),
        ({"angles": [_angle(100, -1.0)]}, "value_out_of_range"),
        ({"angles": [_angle(100, -181.0, "trunk_lean_image_plane")]}, "value_out_of_range"),
        ({"angles": [_angle(100, 90.0, "ball_speed")]}, "unknown_metric"),
        ({"angles": [_angle(100, 90.0, uncertainty_degrees=-1.0)]}, "value_out_of_range"),
        ({"angles": [_angle(100, 90.0, uncertainty_degrees=float("nan"))]}, "finite"),
        ({"angles": [_angle(100, float("inf"))]}, "finite"),
        ({"contact_ms": 100}, "contact_inconsistent"),
        ({"contact_uncertainty_ms": 5}, "contact_inconsistent"),
        ({"contact_ms": 100, "contact_uncertainty_ms": -5}, "contact_inconsistent"),
        ({"contact_ms": 900, "contact_uncertainty_ms": 5}, "outside"),
        (
            {
                "phases": _phases("complete", None, swing=(200, 300)),
                "contact_ms": 199,
                "contact_uncertainty_ms": 5,
            },
            "before the swing",
        ),
        (
            {"phases": _phases("complete", None), "contact_ms": 9, "contact_uncertainty_ms": 5},
            "no swing",
        ),
        ({"phases": _phases("partial", ["swing"]), "kicking_side": "left"}, "no swing"),
    ],
)
def test_a_reference_that_contradicts_itself_is_refused(said: dict[str, Any], message: str) -> None:
    _refused(message, _video(annotation={"reference": _reference(**said)}))


def test_a_phase_listed_twice_is_refused() -> None:
    phases = _phases("complete", None, swing=(0, 100))
    phases["intervals"].append(phases["intervals"][0] | {"start_ms": 100, "end_ms": 200})
    _refused("phase_order", _video(annotation={"reference": _reference(phases=phases)}))
    phases = _phases("complete", None, swing=(0, 100))
    phases["intervals"][0]["uncertainty_ms"] = -1
    _refused("phase_interval", _video(annotation={"reference": _reference(phases=phases)}))


def test_what_a_person_can_say_is_read() -> None:
    for said in (
        {"phases": _phases("complete", None)},
        {"phases": _phases("partial", ["swing"])},
        {"phases": _phases("partial", ["approach", "swing"], swing=(None, 300))},
        {"phases": _phases("complete", None, approach=(0, 200), swing=(200, None))},
        {"angles": [_angle(100, -30.0, "trunk_lean_image_plane")]},
        {
            "phases": _phases("complete", None, swing=(200, 300)),
            "contact_ms": 200,
            "contact_uncertainty_ms": 0,
            "kicking_side": "left",
        },
    ):
        _dataset(_video(annotation={"reference": _reference(**said)}))


# Who the performer is


def test_a_performer_label_is_read_as_it_was_written() -> None:
    marks = [
        _mark(0, "outside"),
        _mark(100),
        _mark(200, box=_box(0.0, 0.0, 1.0, 1.0), occluded=True, truncated=True, overlapped=True),
        _mark(300, "hidden"),
        _mark(800, "unknown"),
    ]
    dataset = _dataset(_video(annotation=_boxes(*marks)))
    assert dataset.items[0].annotation.reference == Reference.model_validate(
        _reference(performer=_performer(*marks))
    )
    written = json.loads(dataset.model_dump_json())["items"][0]["annotation"]["reference"]
    assert written["performer"] == _performer(*marks)


def test_a_reference_without_a_performer_says_so() -> None:
    reference = _dataset(_video()).items[0].annotation.reference
    assert reference is not None and reference.performer is None


@pytest.mark.parametrize(
    ("marks", "message"),
    [
        ([], "performer_marks"),
        ([_mark(100), _mark(100)], "performer_marks"),
        ([_mark(200), _mark(100)], "performer_marks"),
        ([_mark(-1)], "label_outside_clip"),
        ([_mark(801)], "label_outside_clip"),
        ([_mark(801, "unknown"), _mark(900, "hidden")], "label_outside_clip"),
        ([_mark(100, "gone")], "state"),
        ([_mark(100) | {"time_ms": 100.0}], "time_ms"),
        *(
            ([_mark(100, box=_box(*corners))], message)
            for corners, message in (
                ((-0.01, 0.25, 0.5, 0.75), "performer_box:"),
                ((0.25, -0.01, 0.5, 0.75), "performer_box:"),
                ((0.25, 0.25, 1.01, 0.75), "performer_box:"),
                ((0.25, 0.25, 0.5, 1.01), "performer_box:"),
                ((0.5, 0.25, 0.25, 0.75), "performer_box:"),
                ((0.25, 0.75, 0.5, 0.25), "performer_box:"),
                ((0.25, 0.25, 0.25, 0.75), "performer_box:"),
                ((float("nan"), 0.25, 0.5, 0.75), "finite"),
                ((0.25, 0.25, float("inf"), 0.75), "finite"),
                # 1280 x 720: one pixel is 0.00078125 wide and 0.001388... high.
                ((0.25, 0.25, 0.2507, 0.75), "performer_box_too_small"),
                ((0.25, 0.25, 0.5, 0.2513), "performer_box_too_small"),
            )
        ),
        ([_mark(100, uncertainty_px=-1.0)], "performer_uncertainty"),
        ([_mark(100, uncertainty_px=0.49)], "performer_uncertainty"),
        ([_mark(100, uncertainty_px=0.0)], "performer_uncertainty"),
        ([_mark(100, uncertainty_px=float("nan"))], "finite"),
        ([_mark(100, uncertainty_px=1280.5)], "performer_uncertainty"),
        *(
            ([_mark(100, **{name: None})], "performer_state")
            for name in ("box", "uncertainty_px", "occluded", "truncated", "overlapped")
        ),
        *(
            ([_mark(100), _mark(200, state, **{name: value})], "performer_state")
            for state in ("hidden", "outside", "unknown")
            for name, value in (
                ("box", _box(0.25, 0.25, 0.5, 0.75)),
                ("uncertainty_px", 2.0),
                ("occluded", True),
                ("truncated", False),
                ("overlapped", False),
            )
        ),
        ([_mark(100, occluded=1)], "occluded"),
        ([_mark(100, overlapped="no")], "overlapped"),
        # The nearest edge is 3 px away (left: 3 / 1280), and the edges are good to 2 px.
        ([_mark(100, box=_box(3 / 1280, 0.25, 0.5, 0.75), truncated=True)], "performer_truncated"),
        ([_mark(100, box=_box(0.25, 3 / 720, 0.5, 0.75), truncated=True)], "performer_truncated"),
        ([_mark(100, box=_box(0.25, 0.25, 1277 / 1280, 0.75), truncated=True)], "_truncated"),
        ([_mark(100, box=_box(0.25, 0.25, 0.5, 717 / 720), truncated=True)], "_truncated"),
    ],
)
def test_a_performer_label_that_cannot_be_is_refused(
    marks: list[dict[str, Any]], message: str
) -> None:
    _refused(message, _video(annotation=_boxes(*marks)))


def test_only_a_generator_may_be_certain() -> None:
    def drawn(error: float) -> dict[str, Any]:
        said = _reference(performer=_performer(_mark(100, uncertainty_px=error)))
        return _video(source=DRAWN, annotation=BY_THE_GENERATOR["annotation"] | {"reference": said})

    _dataset(drawn(0.0))
    _refused("performer_uncertainty", drawn(-0.1))
    _refused("performer_uncertainty", drawn(1280.5))


def test_the_limits_of_a_performer_label_are_allowed() -> None:
    for more in (
        {"box": _box(0.25, 0.25, 0.25 + 1 / 1280, 0.25 + 1 / 720)},  # one pixel
        {"uncertainty_px": 0.5},
        {"uncertainty_px": 1280.0},  # the longer side of the picture
        # 2 px from an edge that may be 2 px off; a box at the edge may still hold the whole person
        {"box": _box(2 / 1280, 0.25, 0.5, 0.75), "truncated": True},
        {"box": _box(0.25, 2 / 720, 0.5, 0.75), "truncated": True},
        {"box": _box(0.25, 0.25, 1278 / 1280, 0.75), "truncated": True},
        {"box": _box(0.25, 0.25, 0.5, 718 / 720), "truncated": True},
        {"box": _box(0, 0, 1, 1)},
    ):
        _dataset(_video(annotation=_boxes(_mark(0, **more), _mark(800, **more))))


@pytest.mark.parametrize("part", ["box", "uncertainty_px", "occluded", "truncated", "overlapped"])
def test_a_mark_that_leaves_a_question_out_is_refused(part: str) -> None:
    mark = _mark(100)
    del mark[part]
    _refused(part, _video(annotation=_boxes(mark)))


def test_marks_that_say_nothing_are_not_a_label() -> None:
    unknown = [_mark(100, "unknown"), _mark(200, "unknown")]
    _refused("needs a reference", _video(annotation=_boxes(*unknown)))
    _refused("needs a reference", _video(annotation=_boxes(*unknown, status="disputed")))
    _dataset(_video(annotation=_boxes(*unknown, _mark(300, "hidden"))))
    # Beside another answer they are kept: somebody looked at those frames and could not tell.
    said = _reference(angles=[_angle(100, 90.0)], performer=_performer(*unknown))
    _dataset(_video(annotation={"reference": said}))


def test_boxes_alone_carry_nothing_else() -> None:
    marks = {"performer": _performer(_mark(100))}
    _dataset(_video(annotation=_boxes(_mark(100))))
    for more in (
        {"angles": [_angle(100, 90.0)]},
        {"phases": _phases("complete", None)},
        {"contact_ms": 100, "contact_uncertainty_ms": 5},
        {"kicking_side": "left"},
    ):
        reference = _reference(**marks, **more)
        _refused("label_inconsistent", _video(annotation=_boxes() | {"reference": reference}))
        _dataset(_video(annotation={"reference": reference}))  # with marked points it may


def _any_performer(rng: random.Random) -> list[dict[str, Any]]:
    """Valid marks of a clip of 1280 x 720 and 800 ms."""

    def side(size: int) -> tuple[float, float]:
        low = rng.choice([0.0, rng.uniform(0, 1 - 2 / size)])
        return low, rng.choice([1.0, rng.uniform(low + 1.5 / size, 1)])

    def mark(time: int) -> dict[str, Any]:
        state = rng.choice(["visible", "visible", "hidden", "outside", "unknown"])
        if state != "visible":
            return _mark(time, state)
        (left, right), (top, bottom) = side(1280), side(720)
        return _mark(
            time,
            box=_box(left, top, right, bottom),
            uncertainty_px=rng.choice([0.5, rng.uniform(0.5, 40)]),
            occluded=rng.random() < 0.5,
            truncated=0.0 in (left, top) or 1.0 in (right, bottom),
            overlapped=rng.random() < 0.5,
        )

    times = sorted(rng.sample(range(801), rng.randint(1, 12)))
    return [_mark(times[0], "outside"), *(mark(t) for t in times[1:])]


@pytest.mark.parametrize("seed", range(100))
def test_any_valid_performer_label_survives_a_file(seed: int) -> None:
    marks = _any_performer(random.Random(seed))  # noqa: S311 - a repeatable case, not a secret
    dataset = _dataset(_video(annotation=_boxes(*marks)))
    text = dataset.model_dump_json()
    assert json.loads(text)["items"][0]["annotation"]["reference"]["performer"]["marks"] == marks
    again = Dataset.model_validate_json(text)
    assert again == dataset and again.model_dump_json() == text


@pytest.mark.parametrize(
    ("phases", "contact", "listed"),
    [
        # 10 ms of error on each side: the swing closes by 310, the follow-through by 510.
        (_phases("complete", None, swing=(100, 300)), 100, False),
        (_phases("complete", None, swing=(100, 300)), 300, False),
        (_phases("complete", None, swing=(100, 300)), 320, False),  # 310: they touch
        (_phases("complete", None, swing=(100, 300)), 321, True),
        (_phases("complete", None, swing=(None, 300), follow_through=(300, 500)), 321, True),
        (_phases("complete", None, swing=(100, None), follow_through=(300, 500)), 320, False),
        (_phases("complete", None, swing=(100, None), follow_through=(300, 500)), 321, True),
        (_phases("complete", None, swing=(100, None), follow_through=(300, None)), 321, True),
        (_phases("complete", None, swing=(100, None), follow_through=(None, 500)), 520, False),
        (_phases("complete", None, swing=(100, None), follow_through=(None, 500)), 521, True),
        (_phases("complete", None, swing=(100, None)), 800, False),
        (_phases("partial", ["approach"], approach=(0, 100)), 800, False),
        (_phases("partial", ["follow_through"], follow_through=(300, 500)), 321, True),
        (_phases("partial", ["follow_through"]), 800, False),
        (None, 800, False),
    ],
)
def test_a_contact_clearly_after_the_swing_is_listed_for_review(
    phases: Any, contact: int, listed: bool
) -> None:
    """Also when the item does not say so itself, and whatever became of the label."""
    said = _reference(phases=phases, contact_ms=contact, contact_uncertainty_ms=10)
    code = {"code": "contact_after_swing"}
    for status in ("human", "coach_reviewed", "disputed"):
        dataset = _dataset(
            _video("clip-b", B), _video(annotation={"reference": said, "status": status})
        )
        expected = [{"fixture_id": "clip-a"} | code] if listed else []
        assert inventory(dataset)["review"] == expected
        assert evaluate(dataset, {})["review"] == expected


def test_an_item_that_says_it_itself_is_listed_too() -> None:
    """An interval has one error, the wider of its two ends: with 200 ms at the start of the swing
    a contact the annotator had to explain is not late by the item's own numbers."""
    phases = _phases("complete", None, swing=(100, 300))
    phases["intervals"][0]["uncertainty_ms"] = 200
    said = _reference(phases=phases, contact_ms=400, contact_uncertainty_ms=10)
    plain = _dataset(_video(annotation={"reference": said}))
    assert inventory(plain)["review"] == []
    asked = _dataset(_video(annotation={"reference": said}, limits=f"One person. {AFTER_LIMIT}"))
    listed = [{"fixture_id": "clip-a", "code": "contact_after_swing"}]
    assert inventory(asked)["review"] == evaluate(asked, {})["review"] == listed


def test_a_review_changes_no_score_and_no_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The committed items have none; of the two below only the listed one is late."""
    assert inventory(_committed())["review"] == []
    late = _phases("complete", None, swing=(100, 300))
    said = [
        _reference(phases=late, contact_ms=contact, contact_uncertainty_ms=10)
        for contact in (300, 700)
    ]
    reports: list[dict[str, Any]] = []
    for number, reference in enumerate(said):
        manifest = tmp_path / f"{number}.json"
        dataset = _dataset(_video(annotation={"reference": reference}))
        manifest.write_text(dataset.model_dump_json(), encoding="utf-8")
        capsys.readouterr()
        assert main(["check", str(manifest)]) == 0
        reports.append(json.loads(capsys.readouterr().out))
    fine, listed = reports
    assert [fine.pop("review"), listed.pop("review")] == [
        [],
        [{"fixture_id": "clip-a", "code": "contact_after_swing"}],
    ]
    assert fine == listed


# A prediction belongs to an item by content


def _folder(folder: Path, answers: Mapping[str, tuple[str, str, ClipAnalysis]]) -> Path:
    """``answers``: result file -> (fixture id, input checksum, clip)."""
    folder.mkdir(exist_ok=True)
    listed: PredictionSet | None = None
    for name, (fixture_id, sha, found) in answers.items():
        content = PoseMotionResult(session_id=None, clips=[found]).model_dump_json().encode()
        (folder / name).write_bytes(content)
        facts = {found.pose.clip_id: {"fixture_id": fixture_id, "input_sha256": sha}}
        listed = with_result(listed, name, content, facts)
    assert listed is not None
    (folder / "predictions.json").write_text(listed.model_dump_json(), encoding="utf-8")
    return folder


def _edit(folder: Path, change: Callable[[list[dict[str, Any]]], object]) -> None:
    path = folder / "predictions.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document["entries"])
    path.write_text(json.dumps(document), encoding="utf-8")


def test_the_right_prediction_is_scored_whatever_its_file_is_called(tmp_path: Path) -> None:
    folder = _folder(tmp_path / "p", {"clip-b.json": ("clip-a", A, _clip(series=_knee(None, 92)))})
    report = evaluate(_dataset(_video()), load_predictions(folder))
    assert report["human"]["all"]["angle_error_degrees"]["mae"] == 2.0


def test_the_prediction_of_one_clip_is_not_scored_as_another(tmp_path: Path) -> None:
    both = _dataset(_video("clip-a", A), _video("clip-b", B))
    folder = _folder(tmp_path / "p", {"clip-a.json": ("clip-a", A, _clip())})
    (folder / "clip-a.json").rename(folder / "clip-b.json")
    with pytest.raises(ValueError, match="prediction_files"):
        load_predictions(folder)
    _edit(folder, lambda e: e[0].update(result_file="clip-b.json", fixture_id="clip-b"))
    with pytest.raises(ValueError, match="input_checksum: clip-b"):
        evaluate(both, load_predictions(folder))


def test_the_pose_itself_is_compared_with_a_pose_document() -> None:
    pose = clip(standing)
    motion = _clip(TIMES).motion
    other = ClipAnalysis.model_construct(pose=pose, motion=motion)
    item = _item("syn-kick-30fps")
    with pytest.raises(ValueError, match="holds another pose"):
        evaluate(_dataset(item), {"syn-kick-30fps": Prediction(item["sha256"], other)})


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda e: e.append(dict(e[0])), "prediction_duplicate"),
        (lambda e: e.append(e[0] | {"fixture_id": "clip-b"}), "prediction_reused"),
        (lambda e: e[0].update(result_sha256=B), "result_checksum"),
        (lambda e: e[0].update(clip_id="other"), "clip_missing"),
        (lambda e: e[0].update(result_file="gone.json"), "prediction_files"),
        (lambda e: e.clear(), "prediction_files"),
        (lambda e: e[0].update(result_file="../r.json"), "result_file"),
        (lambda e: e[0].update(result_file="sub/r.json"), "result_file"),
        (lambda e: e[0].update(result_file="C:r.json"), "result_file"),
        (lambda e: e[0].update(result_file="Predictions.json"), "result_file"),
        (lambda e: e[0].pop("input_sha256"), "input_sha256"),
    ],
)
def test_a_prediction_list_that_does_not_fit_its_folder_is_an_error(
    tmp_path: Path, change: Callable[[list[dict[str, Any]]], object], message: str
) -> None:
    folder = _folder(tmp_path / "p", {"r.json": ("clip-a", A, _clip())})
    assert set(load_predictions(folder)) == {"clip-a"}
    _edit(folder, change)
    with pytest.raises(ValueError, match=message):
        load_predictions(folder)


def test_a_folder_without_a_list_or_with_an_extra_file_is_an_error(tmp_path: Path) -> None:
    folder = _folder(tmp_path / "p", {"r.json": ("clip-a", A, _clip())})
    (folder / "timings.json").write_text("{}")
    with pytest.raises(ValueError, match=r"not listed \['timings.json'\]"):
        load_predictions(folder)
    (folder / "timings.json").unlink()
    (folder / "predictions.json").unlink()
    with pytest.raises(ValueError, match="prediction_set_missing"):
        load_predictions(folder)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"sha256": B}, "input_checksum"),
        ({"width": 720, "height": 1280}, "size_mismatch"),
        ({"rotation_degrees": 90}, "rotation_mismatch"),
        ({"duration_ms": 901}, "duration_mismatch"),
        ({"duration_ms": 699}, "duration_mismatch"),
    ],
)
def test_a_prediction_that_disagrees_with_the_item_is_refused(
    change: dict[str, Any], message: str
) -> None:
    item = _video(**change)
    item["annotation"]["subject"]["sha256"] = item["sha256"]
    with pytest.raises(ValueError, match=message):
        evaluate(_dataset(item), {"clip-a": Prediction(A, _clip())})


def test_the_duration_may_differ_by_the_last_frame_gap_only() -> None:
    # The last gap is 40 ms although the mean step is 120 ms.
    times = [0, 200, 400, 560, 600]
    for duration, fits in ((640, True), (560, True), (641, False), (559, False)):
        item = _dataset(_video(duration_ms=duration))
        found = {"clip-a": Prediction(A, _clip(times))}
        if fits:
            evaluate(item, found)
        else:
            with pytest.raises(ValueError, match="duration_mismatch"):
                evaluate(item, found)


def test_a_fake_pose_never_scores_video_and_a_model_never_a_pose_document() -> None:
    with pytest.raises(ValueError, match="media_mismatch"):
        evaluate(_dataset(_video()), {"clip-a": Prediction(A, _clip(source="fake"))})
    item = _item("syn-kick-30fps")
    model = _clip(source="android_native")
    with pytest.raises(ValueError, match="media_mismatch"):
        evaluate(_dataset(item), {"syn-kick-30fps": Prediction(item["sha256"], model)})
    with pytest.raises(ValueError, match="unknown_fixture"):
        evaluate(_dataset(item), {"clip-a": Prediction(A, model)})


def test_a_new_result_replaces_what_its_file_said_and_nothing_else() -> None:
    def facts(fixture_id: str, sha: str) -> dict[str, dict[str, str]]:
        return {"single": {"fixture_id": fixture_id, "input_sha256": sha}}

    first = with_result(None, "one.json", b"1", facts("clip-a", A))
    second = with_result(first, "two.json", b"2", facts("clip-b", B))
    again = with_result(second, "one.json", b"3", facts("clip-a", A))
    digests = {e.fixture_id: e.result_sha256 for e in again.entries}
    assert digests == {
        k: hashlib.sha256(v).hexdigest() for k, v in (("clip-a", b"3"), ("clip-b", b"2"))
    }
    with pytest.raises(ValidationError, match="prediction_duplicate"):
        with_result(again, "three.json", b"4", facts("clip-a", A))


# The numbers


def test_a_label_belongs_to_a_frame_and_not_to_the_nearest_one() -> None:
    right = "right_knee_angle"
    labels = [_angle(t, 90.0) for t in (99, 102, 150, 200, 300)] + [_angle(101, 90.0, right)]
    item = _video(annotation={"reference": _reference(angles=labels)})
    knees = _knee(None, 95.0, None, 110.0)
    overall = _human(item, _clip(series=knees | {right: knees["left_knee_angle"]}))["all"]
    # 99 and 101 are the frame at 100 (rounding), each for another knee; 102 and 150 no frame; 200 a
    # frame without a value.
    assert overall["angle_labels"] == {
        "total": 6, "measured": 3, "unknown": 1, "without_frame": 2, "ambiguous_frame": 0,
    }  # fmt: skip
    assert overall["angle_error_degrees"] == {
        "count": 3, "mae": 10.0, "median": 5.0, "p90": 17.0, "p95": 18.5, "max": 20.0,
        **_from(1),
    }  # fmt: skip
    assert overall["false_rejection"] == {"numerator": 1, "denominator": 4, "rate": 0.25} | _from(1)
    assert overall["false_acceptance"] == {
        "numerator": 1,
        "denominator": 3,
        "rate": 0.3333,
    } | _from(1)


def test_a_dropped_frame_of_a_variable_rate_clip_is_counted_apart() -> None:
    times = [0, 33, 100, 133, 200, 233]  # 67 and 167 were dropped
    labels = [_angle(t, 90.0) for t in (0, 33, 67, 100, 167)]
    reference = _reference(angles=labels)
    item = _video(duration_ms=233, timing="variable", fps=None, annotation={"reference": reference})
    found = _clip(times, {"left_knee_angle": [90.0] * 6})
    overall = _human(item, found)["all"]
    assert overall["angle_labels"] == {
        "total": 5, "measured": 3, "unknown": 0, "without_frame": 2, "ambiguous_frame": 0,
    }  # fmt: skip


def test_labels_that_meet_no_frame_evaluate_nothing() -> None:
    item = _video(annotation={"reference": _reference(angles=[_angle(150, 90.0)])})
    report = _human(item, _clip(series=_knee(90.0, 90.0, 90.0)))
    assert (report["status"], report["reason"]) == ("NOT EVALUATED", "no_label_compared")
    missing = evaluate(_dataset(_video()), {})["human"]
    assert (missing["status"], missing["reason"]) == ("NOT EVALUATED", "no_prediction")
    assert missing["without_prediction"] == ["clip-a"]


def test_a_wide_label_and_a_directed_angle_are_judged_by_their_own_measure() -> None:
    labels = [
        _angle(0, 90.0, uncertainty_degrees=15.0),
        _angle(100, 90.0),
        _angle(0, 179.0, "trunk_lean_image_plane"),
    ]
    item = _video(annotation={"reference": _reference(angles=labels)})
    series = _knee(104.0, 100.0) | {"trunk_lean_image_plane": [-179.0, *[None] * 8]}
    overall = _human(item, _clip(series=series))["all"]
    assert overall["angle_error_degrees"]["max"] == 14.0
    assert overall["angle_error_degrees"]["median"] == 10.0
    assert overall["false_acceptance"]["numerator"] == 0  # 14 of 15, 10 of 10, 2 around the turn


def test_a_long_clip_does_not_outweigh_a_short_one() -> None:
    long = _reference(angles=[_angle(t, 90.0) for t in (0, 100, 200, 300)])
    items = _dataset(
        _video("clip-a", A, annotation={"reference": long}, shot_group="same"),
        _video("clip-b", B, shot_group="same"),
        _video("clip-c", "c" * 64),
    )
    found = {
        "clip-a": Prediction(A, _clip(series=_knee(92, 92, 92, 92))),
        "clip-b": Prediction(B, _clip(series=_knee(None, 100))),
        "clip-c": Prediction("c" * 64, _clip()),  # nothing measured
    }
    overall = evaluate(items, found)["human"]["all"]
    assert overall["angle_error_degrees"]["mae"] == 3.6  # (4 * 2 + 10) / 5
    assert overall["angle_error_degrees_per_clip"] == {
        "count": 2, "mae": 6.0, "median": 6.0, "p90": 9.2, "p95": 9.6, "max": 10.0,
        "shot_groups": 1, **_from(1),
    }  # fmt: skip


SHOT = {"approach": (0, 200), "preparation": (200, 400), "swing": (400, 600)}


def test_an_extra_phase_beside_a_labelled_one_is_counted() -> None:
    phases = _phases("complete", None, swing=(410, 590))
    item = _video(annotation={"reference": _reference(phases=phases)})
    overall = _human(item, _clip(phases=SHOT))["all"]
    assert overall["phases_that_should_not_exist"] == {
        "numerator": 2,
        "denominator": 3,
        "rate": 0.6667,
        **_from(1),
    }
    assert overall["phases_missed"] == {"numerator": 0, "denominator": 1, "rate": 0} | _from(1)
    assert overall["phase_boundary_error_ms"]["count"] == 2
    assert overall["phase_boundary_error_ms"]["mae"] == 10.0


def test_a_confirmed_empty_clip_expects_no_phase() -> None:
    item = _video(annotation={"reference": _reference(phases=_phases("complete", None))})
    overall = _human(item, _clip(phases=SHOT))["all"]
    assert overall["phases_that_should_not_exist"] == {
        "numerator": 3,
        "denominator": 4,
        "rate": 0.75,
        **_from(1),
    }
    assert overall["phases_missed"] == {
        "numerator": 0, "denominator": 0, "rate": None, "reason": "no_labelled_phase", **_from(0),
    }  # fmt: skip


def test_a_partial_list_only_judges_what_it_names() -> None:
    phases = _phases("partial", ["preparation", "follow_through"], follow_through=(600, None))
    item = _video(annotation={"reference": _reference(phases=phases)})
    overall = _human(item, _clip(phases=SHOT))["all"]
    # Preparation is confirmed absent, yet observed; approach and swing were never looked at.
    assert overall["phases_that_should_not_exist"] == {
        "numerator": 1,
        "denominator": 1,
        "rate": 1.0,
        **_from(1),
    }
    assert overall["phases_observed_without_label"] == 2
    assert overall["phases_missed"] == {"numerator": 1, "denominator": 1, "rate": 1.0} | _from(1)


def test_unlabelled_phases_are_not_judged_and_not_zero() -> None:
    overall = _human(_video(), _clip(series=_knee(None, 90.0), phases=SHOT))["all"]
    assert overall["phases_that_should_not_exist"] == "not judged"
    assert overall["phases_missed"]["rate"] is None
    assert overall["phase_boundary_error_ms"]["mae"] is None


def test_the_kicking_side_is_an_answer_only_when_the_motion_gave_it() -> None:
    item = _video(annotation={"reference": _reference(kicking_side="right")})
    for given, answer in (
        ({"side": "right"}, "correct"),
        ({"side": "left"}, "wrong"),
        ({}, "unknown"),
    ):
        sides = _human(item, _clip(**given))["all"]["kicking_side"]
        assert sides["labels"] == 1 and sides[answer] == 1
        assert sum(sides.values()) == 2
    echo = _human(item, _clip(foot="right"))
    assert echo["status"] == "NOT EVALUATED"  # the user's own answer came back
    # Since version 2 of the document the foot is recorded and the motion still gives the leg.
    found = _clip(side="left")
    side = found.motion.kicking_side.model_copy(update={"dominant_foot": "right"})
    motion = found.motion.model_copy(update={"kicking_side": side})
    named = _human(item, found.model_copy(update={"motion": motion}))["all"]["kicking_side"]
    assert (named["wrong"], named["given_by_user"]) == (1, 0)


def test_a_contact_mark_of_the_user_is_an_input_and_not_a_prediction() -> None:
    reference = _reference(
        phases=_phases("complete", None, swing=(400, 600), follow_through=(600, 800)),
        contact_ms=600,
        contact_uncertainty_ms=10,
    )
    item = _video(annotation={"reference": reference})
    spans = {"swing": (420, 600), "follow_through": (600, 790)}
    times = [0, 100, 200, 300, 420, 500, 600, 700, 790, 800]
    overall = _human(item, _clip(times, phases=spans, contact=600))["all"]
    assert overall["contact"]["score"] is None
    assert (overall["contact"]["labels"], overall["contact"]["marked_by_user"]) == (1, 1)
    # Two of the four boundaries are the mark itself: only 20 and 10 ms are errors of the engine.
    assert overall["phase_boundaries_from_user_mark"] == 2
    assert overall["phase_boundary_error_ms"]["count"] == 2
    assert overall["phase_boundary_error_ms"]["max"] == 20.0


def test_only_a_contact_label_evaluates_nothing() -> None:
    item = _video(annotation={"reference": _reference(contact_ms=600, contact_uncertainty_ms=9)})
    assert _human(item, _clip(contact=600))["status"] == "NOT EVALUATED"


def test_every_legal_kind_together_stays_apart() -> None:
    pose = clip(kick)
    note = {"status": "coach_reviewed", "annotator": "coach-1"}
    guessed = {"status": "model_prediction", "method": "model", "reference": None}
    items = _dataset(
        _item("syn-kick-30fps"),
        _item("lic-punt") | {"shot_group": "punt"},
        _video("by-a-person", A, split="tuning", conditions=["occlusion"]),
        _video("by-a-coach", B, annotation=note, split="holdout"),
        _video("argued", "c" * 64, annotation={"status": "disputed"}),
        _video("guessed", "d" * 64, annotation=guessed),
    )
    # Nothing measured on a pose that shows everything: no reader takes that, the numbers here do.
    synthetic = ClipAnalysis.model_construct(
        pose=pose, motion=_clip([round(i * 1000 / 30) for i in range(78)]).motion
    )
    found = {
        "syn-kick-30fps": Prediction(pose_checksum(pose), synthetic),
        "by-a-person": Prediction(A, _clip(series=_knee(None, 91))),
        "by-a-coach": Prediction(B, _clip(series=_knee(None, 95))),
        "argued": Prediction("c" * 64, _clip(series=_knee(None, 0))),
        "guessed": Prediction("d" * 64, _clip(series=_knee(None, 0))),
    }
    report = evaluate(items, found)
    assert report["human"]["all"]["angle_error_degrees"]["max"] == 1.0
    assert report["coach"]["all"]["angle_error_degrees"]["max"] == 5.0
    assert report["synthetic"]["all"]["angle_labels"]["measured"] == 0
    assert set(report["human"]["by_condition"]) == {"occlusion"}
    assert set(report["human"]["by_split"]) == {"tuning"}
    assert set(report["coach"]["by_split"]) == {"holdout"}
    assert {e["fixture_id"]: e["reason"] for e in report["excluded"]} == {
        "lic-punt": "unlabeled",
        "argued": "disputed",
        "guessed": "model_prediction",
    }
    assert evaluate(items, dict(reversed(found.items()))) == report


def test_each_label_is_scored_in_the_part_its_footage_and_its_maker_allow() -> None:
    """One angle label of 90 degrees per clip; the answer is off by another number of degrees each,
    so that a clip in the wrong part shows."""
    generated = BY_THE_GENERATOR["annotation"]
    coach = {"status": "coach_reviewed"}
    owner = _video()["source"] | {"type": "owner_recording"}
    clips: dict[str, tuple[str, dict[str, Any]]] = {
        "drawn-generated": ("synthetic", {"source": DRAWN, "annotation": generated}),
        "composed-generated": ("composed", {"source": COMPOSED, "annotation": generated}),
        "drawn-human": ("practice", {"source": DRAWN}),
        "drawn-coach": ("practice", {"source": DRAWN, "annotation": coach}),
        "composed-human": ("practice", {"source": COMPOSED}),
        "composed-coach": ("practice", {"source": COMPOSED, "annotation": coach}),
        "licensed-human": ("human", {}),
        "own-human": ("human", {"source": owner}),
        "licensed-coach": ("coach", {"annotation": coach}),
        "own-coach": ("coach", {"source": owner, "annotation": coach}),
    }
    items: list[dict[str, Any]] = []
    found: dict[str, Prediction] = {}
    errors: dict[str, list[float]] = {}
    for degrees, (name, (part, changes)) in enumerate(clips.items(), start=1):
        sha = hashlib.sha256(name.encode()).hexdigest()
        items.append(_video(name, sha, **changes))
        found[name] = Prediction(sha, _clip(series=_knee(None, 90 + degrees)))
        errors.setdefault(part, []).append(degrees)
    dataset = _dataset(*items)
    report = evaluate(dataset, found)
    assert report["excluded"] == []
    for part, off in errors.items():
        overall = report[part]["all"]
        assert overall["items"] == overall["independent_sources"] == len(off), part
        assert overall["angle_error_degrees"]["mae"] == sum(off) / len(off), part
    blocks = {k for k, v in report.items() if isinstance(v, dict)}
    assert blocks == {*errors, "evaluation_method"}
    assert [part_of(item) for item in dataset.items] == [part for part, _ in clips.values()]


def test_labels_that_are_not_scored_have_no_part() -> None:
    guessed = {"status": "model_prediction", "method": "model", "reference": None}
    for source in (DRAWN, COMPOSED, _video()["source"]):
        for note in ({"status": "disputed"}, guessed, _item("lic-punt")["annotation"]):
            assert part_of(_dataset(_video(source=source, annotation=note)).items[0]) is None


def test_the_reminder_counts_independent_sources_and_not_shot_groups() -> None:
    """20 shot groups, but the last two share the scene ``kick-0``: 19 sources."""

    def noted(linked: bool) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        for n in range(20):
            sha = f"{n:064x}"
            made = {"source": COMPOSED, "made_from": ["scene" if linked else f"scene-{n}"]}
            more = made if n >= 18 else {"source": COMPOSED, "made_from": [f"other-{n}"]}
            items.append(_video(f"clip-{n}", sha, **more))
        found = {
            i["fixture_id"]: Prediction(i["sha256"], _clip(series=_knee(None, 90))) for i in items
        }
        return evaluate(_dataset(*items), found)["practice"]["all"]

    linked, apart = noted(True), noted(False)
    assert (linked["shot_groups"], linked["independent_sources"]) == (20, 19)
    assert "fewer than 20 independent sources" in linked["note"]
    assert (apart["shot_groups"], apart["independent_sources"]) == (20, 20)
    assert apart["note"] is None


def test_the_inventory_never_takes_a_made_clip_for_real_video() -> None:
    marks = _boxes(_mark(100))
    light = {"conditions": ["low_light"], "camera_view": "side", "sport": "football"}
    made = [
        _video("drawn", "1" * 64, source=DRAWN, annotation=marks, **light),
        _video("drawn-coach", "2" * 64, source=DRAWN, **light)
        | {
            "annotation": _video("drawn-coach", "2" * 64)["annotation"]
            | {"status": "coach_reviewed"}
        },
        _video(
            "composed", "3" * 64, source=COMPOSED, made_from=["real"], annotation=marks, **light
        ),
        _item("syn-standing"),
    ]
    found = inventory(_dataset(*made))
    for name in (
        "licensed_or_owned_video",
        "football_video",
        "video_shot_groups",
        "video_labelled_by_people",
        "video_shot_groups_labelled_by_people",
        "video_coach_reviewed",
    ):
        assert found[name] == 0, name
    assert {"low_light", "good_light"} <= set(found["conditions_without_labelled_video"])
    assert "low_light" not in found["conditions_without_any_labelled_item"]
    assert "side" in found["views_without_labelled_video"]
    assert found["synthetic"] == 3
    assert found["by_footage"] == {"drawn": 3, "composed": 1, "real": 0}
    assert found["independent_sources"] == 4
    assert found["composed_without_made_from"] == []

    silent = _reference(angles=[_angle(100, 90.0)], performer=_performer(_mark(100, "unknown")))
    real = [
        _video("real", "4" * 64, annotation=marks, **light),
        _video("real-silent", "5" * 64, annotation={"reference": silent}),
        _video("real-disputed", "6" * 64, annotation=marks | {"status": "disputed"}),
    ]
    found = inventory(_dataset(*made, *real))
    assert found["by_footage"] == {"drawn": 3, "composed": 1, "real": 3}
    assert found["independent_sources"] == 6  # the composed clip shows the action of "real"
    assert (found["licensed_or_owned_video"], found["video_labelled_by_people"]) == (3, 2)
    assert found["football_video"] == 1 and found["video_coach_reviewed"] == 0
    assert "low_light" not in found["conditions_without_labelled_video"]
    assert "side" not in found["views_without_labelled_video"]
    # Not the one that cannot tell, nor the disputed one. The committed drawing has marks too.
    assert found["items_with_performer_marks"] == {"drawn": 2, "composed": 1, "real": 1}


def test_a_composed_clip_that_names_no_recording_is_listed() -> None:
    """It may show one scene only, but somebody has to look: a source may be missing."""
    found = inventory(
        _dataset(
            _video("silent-b", "1" * 64, source=COMPOSED),
            _video("silent-a", "2" * 64, source=COMPOSED, annotation={"status": "disputed"}),
            _video("linked", "3" * 64, source=COMPOSED, made_from=["real"]),
            _video("drawn", "4" * 64, source=DRAWN),
            _video("real", "5" * 64),
        )
    )
    assert found["composed_without_made_from"] == ["silent-a", "silent-b"]


def test_the_numbers_are_split_by_rate_and_by_orientation() -> None:
    clips = {
        "a": (A, {"fps": 29.851}, 91),
        "b": (B, {"fps": 30.0}, 93),
        "slow": ("e" * 64, {"fps": 12.4}, 99),
        "c": ("c" * 64, {"fps": None, "timing": "variable"}, 95),
        "d": ("d" * 64, {"fps": None}, 97),
    }
    items = [_video(name, sha, **said) for name, (sha, said, _) in clips.items()]
    found = {
        name: Prediction(sha, _clip(series=_knee(None, value)))
        for name, (sha, _, value) in clips.items()
    }
    report = evaluate(_dataset(*items), found)["human"]
    errors = {k: v["angle_error_degrees"]["mae"] for k, v in report["by_fps"].items()}
    assert errors == {"12": 9.0, "30": 2.0, "not_stated": 7.0, "variable": 5.0}
    width, height = items[0]["width"], items[0]["height"]
    shape = "landscape" if width > height else "portrait"
    assert {k: v["items"] for k, v in report["by_orientation"].items()} == {shape: 5}
    for size, name in (((1080, 1920), "portrait"), ((1920, 1080), "landscape"), ((9, 9), "square")):
        assert orientation(*size) == name


# Whether the right person was followed. Counting and limits: test_performer.py.

ON = _box(0.28, 0.2, 0.36, 0.72)
"""Around the body of ``_followed``: x 400 to 417 and y 150 to 508 of 1280 x 720."""
BESIDE = _box(0.6, 0.2, 0.68, 0.72)


def _followed(times: list[int] = TIMES, **more: Any) -> ClipAnalysis:
    """Legs bent by ten degrees and a straight trunk on every frame: 8 joints, 5 angles."""
    names = {"left_knee_angle": 170.0, "right_knee_angle": 170.0, "trunk_lean_image_plane": 0.0}
    return _clip(times, {name: [value] * len(times) for name, value in names.items()}, **more)


def _on(time_ms: int) -> dict[str, Any]:
    return _mark(time_ms, box=ON)


def _beside(time_ms: int) -> dict[str, Any]:
    return _mark(time_ms, box=BESIDE)


def _subject(found: ClipAnalysis, *marks: dict[str, Any]) -> dict[str, Any]:
    return _human(_video(annotation=_boxes(*marks)), found)["all"]["subject"]


def _shares(block: dict[str, Any], *names: str) -> list[tuple[int, int]]:
    return [(block[name]["numerator"], block[name]["denominator"]) for name in names]


def test_without_a_performer_label_the_subject_is_not_evaluated() -> None:
    """The other numbers are what they were."""
    plain = _human(_video(), _clip(series=_knee(None, 91)))["all"]
    assert plain["subject"]["status"] == "NOT EVALUATED"
    assert plain["subject"]["reason"] == "no_performer_label"
    assert plain["subject"]["labels"] == 0
    assert plain["angle_error_degrees"]["mae"] == 1.0

    silent = _reference(
        angles=[_angle(100, 90.0)], performer=_performer(_mark(0, "unknown"), _mark(100, "unknown"))
    )
    report = _human(_video(annotation={"reference": silent}), _clip(series=_knee(None, 91)))["all"]
    assert report["subject"]["reason"] == "only_unknown_labels"
    assert report["subject"]["outcomes"]["unknown"] == 2
    assert {k: v for k, v in report.items() if k != "subject"} == {
        k: v for k, v in plain.items() if k != "subject"
    }


def test_the_right_and_the_wrong_person_are_told_apart() -> None:
    """The clip shows one body all the time; the label says who it should have been."""
    marks = [_on(0), _on(100), _beside(200), _beside(300), _on(400), _mark(500, "hidden")]
    marks += [_mark(600, "outside"), _mark(700), _mark(750, "hidden"), _mark(800, "unknown")]
    found = _subject(_followed(people={600: 0}, withheld=[100, 300]), *marks)
    assert (found["status"], found["labels"]) == ("EVALUATED", 10)
    # 700 ms: the box of _mark is y 180 to 540, x 320 to 640; two shoulders of 8 joints are above.
    # 750 ms: the prediction has no frame there.
    assert {k: v for k, v in found["outcomes"].items() if v} == {
        "correct": 3,
        "wrong": 2,
        "undecided": 1,
        "wrong_while_absent": 1,
        "rightly_empty": 1,
        "without_frame": 1,
        "unknown": 1,
    }
    frames = found["frames"]
    assert _shares(frames, "correct_subject_tracking", "wrong_subject_tracking") == [(3, 5), (2, 5)]
    assert _shares(frames, "wrong_subject_accepted", "wrong_subject_withheld") == [(2, 3), (1, 3)]
    assert _shares(frames, "correct_subject_rejected", "wrong_while_absent") == [(1, 3), (1, 2)]
    clips = found["clips"]
    assert clips["subject_switches"]["count"] == 2
    assert _shares(clips, "clips_any_wrong", "wrong_clips_accepted") == [(1, 1), (1, 1)]
    assert clips["reacquisition"]["losses_without_a_later_judgement"] == 1


def test_a_loss_of_the_performer_is_counted() -> None:
    engine = _followed(people={200: 0, 300: 2, 600: 0})
    marks = [_on(100), _on(200), _on(300), _on(400), _mark(600, "hidden"), _on(700)]
    found = _subject(engine, *marks)
    assert _shares(found["frames"], "lost_tracking", "abstention") == [(1, 5), (1, 5)]
    assert _shares(found["clips"], "reacquisition") == [(2, 2)]
    delay = found["clips"]["reacquisition"]["delay_ms_upper_bound"]
    # 400 - 100 and 700 - 600
    assert delay == {"count": 2, "median": 200, "max": 300, "sources": 1, "few_sources": True}
    never = _subject(engine, *marks[:3])["clips"]["reacquisition"]
    assert (never["denominator"], never["losses_without_a_later_judgement"]) == (0, 1)


def test_a_mark_meets_the_frame_of_its_time_and_not_of_its_number() -> None:
    """Variable frame rate. One frame has another person; a mark within 1 ms meets a frame, one
    that lies between two frames meets none."""
    times = [0, 17, 90, 101, 250, 800]
    engine = _followed(times, people={101: 0})
    marks = [_on(0), _on(18), _on(50), _on(89), _on(101), _on(248), _on(799)]
    outcomes = _subject(engine, *marks)["outcomes"]
    assert (outcomes["correct"], outcomes["lost"], outcomes["without_frame"]) == (4, 1, 2)


def test_the_uncertainty_is_in_pixels_of_the_picture() -> None:
    """The ankles are at x 417, the box starts at 460 and may be 30 px off: nobody is in it. Taken
    as shares of the height, 30 px would be 53 px of the width and reach the ankles."""
    beside = _mark(100, box=_box(460 / 1280, 0.2, 540 / 1280, 0.72), uncertainty_px=30.0)
    assert _subject(_followed(), beside)["outcomes"]["wrong"] == 1


def test_a_clip_without_any_measurement_accepted_nobody() -> None:
    held = _followed(withheld=TIMES)
    wrong = _subject(held, _beside(100))["clips"]
    assert _shares(wrong, "wrong_clips_accepted", "correct_clips_rejected") == [(0, 1), (0, 0)]
    right = _subject(held, _on(100))["clips"]
    assert _shares(right, "wrong_clips_accepted", "correct_clips_rejected") == [(0, 0), (1, 1)]


def test_a_label_of_the_performer_alone_is_an_evaluation() -> None:
    report = _human(_video(annotation=_boxes(_on(100))), _followed())
    assert report["status"] == "EVALUATED"
    assert report["all"]["angle_error_degrees"]["count"] == 0
    assert report["all"]["false_acceptance"]["rate"] is None
    for apart in ("by_condition", "by_split", "by_fps", "by_orientation"):
        for block in report[apart].values():
            assert block["subject"]["frames"]["correct_subject_tracking"]["rate"] == 1.0
    # A mark that meets no frame is no comparison, and neither is one that cannot tell.
    missed = _boxes(_on(150), _mark(200, "unknown"))
    report = _human(_video(annotation=missed), _followed())
    assert (report["status"], report["reason"]) == ("NOT EVALUATED", "no_label_compared")


def test_the_subject_is_counted_per_clip_and_per_source_in_any_order() -> None:
    """Two cuts of one shot and one other clip; one cut and the other clip follow somebody else."""
    items = [
        _video("cut-b", "1" * 64, shot_group="kick", annotation=_boxes(_on(0), _on(100))),
        _video("cut-a", "2" * 64, shot_group="kick", annotation=_boxes(_beside(0), _on(100))),
        _video("other", "3" * 64, annotation=_boxes(_beside(0))),
        _video("disputed", "4" * 64, annotation=_boxes(_beside(0), status="disputed")),
        _video("away", "5" * 64, annotation=_boxes(_beside(0))),
        _video("absent", "6" * 64, annotation=_boxes(_beside(0))),
    ]
    given = {
        item["fixture_id"]: Prediction(item["sha256"], _followed())
        for item in items
        if item["fixture_id"] not in ("away", "absent")
    }
    report = evaluate(_dataset(*items), given)
    assert report["human"]["without_prediction"] == ["absent", "away"]
    found = report["human"]["all"]["subject"]
    assert (found["labelled_clips"], found["labels"]) == (5, 7)
    assert _shares(found["frames"], "wrong_subject_tracking") == [(2, 5)]
    assert _shares(found["clips"], "clips_any_wrong", "clips_all_wrong") == [(2, 3), (1, 3)]
    assert _shares(found["sources"], "sources_any_wrong") == [(2, 2)]
    text = json.dumps(report)
    assert json.dumps(evaluate(_dataset(*items[::-1]), given)) == text


def test_the_definitions_are_in_the_report_once() -> None:
    video = _video(annotation=_boxes(_on(100)))
    report = evaluate(_dataset(video), {"clip-a": Prediction(A, _followed())})
    assert report["definitions"][0]["status"] == "experimental_not_approved"
    metrics = {d["metric"] for d in report["definitions"][2:]}
    found = report["human"]["all"]["subject"]
    assert metrics == {*found["coverage"], *found["frames"], *found["clips"], *found["sources"]}
    text = json.dumps(report)
    assert text.count('"definitions"') == 1 and text.count('"left_out"') == len(metrics)
    assert "approved" not in text.replace("experimental_not_approved", "")


def test_items_of_several_files_become_one_dataset(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    parts: list[str] = []
    for name, sha in (("clip-b", B), ("clip-a", A)):
        path = tmp_path / f"{name}.dataset.json"
        old = name == "clip-b"
        item = _video(name, sha)
        dataset = _dataset(_of_version_2(item) if old else item, version=2 if old else 3)
        path.write_text(dataset.model_dump_json(exclude_unset=True), encoding="utf-8")
        parts.append(str(path))
    out = tmp_path / "pilot.json"
    assert main(["combine", *parts, "--out", str(out)]) == 0
    made = json.loads(out.read_text("utf-8"))
    assert [i["fixture_id"] for i in made["items"]] == ["clip-a", "clip-b"]
    assert json.loads(capsys.readouterr().out)["video_labelled_by_people"] == 2
    assert Dataset.model_validate(made) == _dataset(_video("clip-a", A), _video("clip-b", B))
    assert made["schema_version"] == 3
    assert main(["check", str(out)]) == 0

    before = out.read_bytes()
    again = _refusal_of(capsys, ["combine", *parts, "--out", str(out)])
    assert "report_path" in again  # nothing is overwritten, whatever it is
    assert out.read_bytes() == before
    new = tmp_path / "new.json"
    assert "unique" in _refusal_of(capsys, ["combine", parts[0], parts[0], "--out", str(new)])
    assert "needs --out" in _refusal_of(capsys, ["combine", *parts])
    assert "one manifest" in _refusal_of(capsys, ["check", *parts])
    assert not new.exists()


def test_an_export_that_was_corrected_later_is_not_combined(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The person exported again, so version 1 is not what they say any more."""
    parts = [tmp_path / f"clip-a.annotator-a.v{n}.dataset.json" for n in (1, 2, 10)]
    for path in parts:
        path.write_text(_dataset(_video()).model_dump_json(), encoding="utf-8")
    out = tmp_path / "pilot.json"
    for old in parts[:2]:
        said = _refusal_of(capsys, ["combine", str(old), "--out", str(out)])
        assert "newer_export_exists" in said and "v10" in said
    # Another person's, another clip's, and the copy a comparison wrote do not count.
    for name in (
        "clip-a.annotator-b.v11",
        "clip-b.annotator-a.v11",
        "clip-a.annotator-a.v11.disputed",
    ):
        (tmp_path / f"{name}.dataset.json").write_text("{}", encoding="utf-8")
    assert main(["combine", str(parts[2]), "--out", str(out)]) == 0


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("c.a.v1.disputed.dataset.json", "c.a.v2.disputed.dataset.json"),
        ("C.A.V9.Dataset.json", "c.a.v10.dataset.json"),
    ],
)
def test_a_disputed_copy_and_another_spelling_are_versions_too(
    tmp_path: Path, old: str, new: str
) -> None:
    (tmp_path / new).write_text("{}", encoding="utf-8")
    assert newer_export(tmp_path / old) in (2, 10)
    assert newer_export(tmp_path / new) is None


@pytest.mark.parametrize("command", ["combine", "evaluate"])
def test_labels_of_private_clips_stay_in_the_private_folder(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    command: str,
) -> None:
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    for folder in ("repo/.git", "repo/.annotations", "repo/arty-private", "open", "arty-private"):
        (tmp_path / folder).mkdir(parents=True)
    private = {"name": "x", "url": "https://example.org/l", "redistribution": "not_allowed"}
    part = tmp_path / "arty-private" / "one.json"
    part.write_text(_dataset(_video(license=private)).model_dump_json(), encoding="utf-8")
    given = [command, str(part)]
    if command == "evaluate":
        given += ["--predictions", str(tmp_path / "none")]
    for place in ("repo", "repo/.annotations", "repo/arty-private", "open"):
        wrong = tmp_path / place / "pilot.json"
        assert "arty-private" in _refusal_of(capsys, [*given, "--out", str(wrong)])
        assert not wrong.exists()
    if command == "combine":
        assert main([*given, "--out", str(tmp_path / "arty-private" / "pilot.json")]) == 0
        wrong = tmp_path / "repo" / "pilot.json"
        public = tmp_path / "public.json"
        public.write_text(_dataset(_video()).model_dump_json(), encoding="utf-8")
        assert main([command, str(public), "--out", str(wrong)]) == 0


@pytest.mark.parametrize("command", ["check", "combine", "evaluate"])
def test_an_agent_gets_no_report_of_a_private_clip_wherever_it_lies(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    command: str,
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    private = {"name": "x", "url": "https://example.org/l", "redistribution": "not_allowed"}
    path = tmp_path / "open.json"
    path.write_text(_dataset(_video(license=private)).model_dump_json(), encoding="utf-8")
    more = {"combine": ["--out", "none.json"], "evaluate": ["--predictions", "none"]}
    argv = [command, str(path), *more.get(command, [])]
    assert "no agent opened" in _refusal_of(capsys, argv)


OWNER = _video()["source"] | {"type": "owner_recording"}


def _licence(redistribution: str | None) -> dict[str, Any]:
    return {"license": {"name": "x", "url": None, "redistribution": redistribution}}


@pytest.mark.parametrize(
    "change",
    [
        _licence("allowed"),
        _licence("numbers_only"),
        _licence("not_allowed"),
        _licence(None),
        {"license": None},
        # Refused by the dataset too, in words that name the item, its label or its split.
        {"duration_ms": 90},
        {"width": 0},
        {"split": "somewhere"},
        {"annotation": {"annotator": "somebody"}},
    ],
    ids=str,
)
@pytest.mark.parametrize(
    "argv",
    [
        ["check", "{own}"],
        ["combine", "{own}", "{open}"],
        ["combine", "{open}", "{own}"],
        ["evaluate", "{own}", "--predictions", "none"],
    ],
    ids=" ".join,
)
def test_an_agent_learns_nothing_from_a_recording_of_the_owner(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    change: dict[str, Any],
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.chdir(tmp_path)
    head = {"schema_name": "arty.evaluation_dataset", "schema_version": 3}
    item = json.loads(_dataset(_video("someone")).model_dump_json())["items"][0]
    own, public = tmp_path / "someone.v1.dataset.json", tmp_path / "public.json"
    own.write_text(json.dumps(head | {"items": [item | {"source": OWNER} | change]}), "utf-8")
    (tmp_path / "someone.v2.dataset.json").write_text("{}", encoding="utf-8")
    public.write_text(_dataset(_video("clip-b", B)).model_dump_json(), encoding="utf-8")
    before = sorted(tmp_path.iterdir())
    given = [part.format(own=own, open=public) for part in argv]
    said = _refusal_of(capsys, [*given, "--out", "made.json"])
    assert "no agent opened" in said
    for word in ("someone", "somebody", "somewhere", "label", tmp_path.name):
        assert word not in said
    assert sorted(tmp_path.iterdir()) == before


def test_a_run_that_may_not_see_the_data_leaves_the_owner_s_report_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, folder, out = _ready(tmp_path)
    before = out.read_bytes()
    manifest.write_text(_dataset(_video(source=OWNER)).model_dump_json(), encoding="utf-8")
    argv = ["evaluate", str(manifest), "--predictions", str(folder), "--out"]
    monkeypatch.setenv("CLAUDECODE", "1")
    assert "no agent opened" in _refusal_of(capsys, [*argv, str(out)])
    assert out.read_bytes() == before
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    assert "arty-private" in _refusal_of(capsys, [*argv, str(out)])
    assert out.read_bytes() == before
    private = tmp_path / "arty-private" / "report.json"
    private.parent.mkdir()
    assert main([*argv, str(private)]) == 0
    assert private.is_file()


def test_two_people_s_labels_of_one_clip_are_not_combined(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    parts: list[str] = []
    for person in ("annotator-a", "annotator-b"):
        path = tmp_path / f"{person}.dataset.json"
        dataset = _dataset(_video(annotation={"annotator": person}))
        path.write_text(dataset.model_dump_json(), encoding="utf-8")
        parts.append(str(path))
    argv = ["combine", *parts, "--out", str(tmp_path / "pilot.json")]
    assert "unique" in _refusal_of(capsys, argv)


def _refusal_of(capsys: pytest.CaptureFixture[str], argv: list[str]) -> str:
    capsys.readouterr()
    assert main(argv) == 2
    seen = capsys.readouterr()
    assert not seen.out and seen.err.startswith("refused: ")
    return seen.err


def test_a_disputed_label_is_kept_but_not_scored() -> None:
    item = _video(annotation={"status": "disputed"})
    dataset = _dataset(item)
    assert dataset.items[0].annotation.reference is not None
    report = evaluate(dataset, {"clip-a": Prediction(A, _clip(series=_knee(None, 90)))})
    assert all(report[g]["status"] == "NOT EVALUATED" for g in ("synthetic", "human", "coach"))
    assert report["excluded"] == [{"fixture_id": "clip-a", "reason": "disputed"}]


# The command


def test_the_command_reports_and_refuses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = tmp_path / "dataset.json"
    manifest.write_text(_dataset(_video()).model_dump_json(), encoding="utf-8")
    folder = _folder(tmp_path / "p", {"r.json": ("clip-a", A, _clip(series=_knee(None, 90)))})
    argv = ["evaluate", str(manifest), "--predictions", str(folder)]
    assert main([*argv, "--out", str(tmp_path / "report.json")]) == 0
    assert json.loads((tmp_path / "report.json").read_text())["human"]["status"] == "EVALUATED"
    assert main(["check", str(manifest)]) == 0
    capsys.readouterr()
    _edit(folder, lambda e: e[0].update(input_sha256=B))
    assert main(argv) == 2
    seen = capsys.readouterr()
    assert not seen.out and "input_checksum" in seen.err
    broken = copy.deepcopy(_video())
    broken["annotation"]["method"] = "model"
    document = json.loads(manifest.read_text()) | {"items": [broken]}
    manifest.write_text(json.dumps(document))
    assert main(["check", str(manifest)]) == 2


# P14-10, P14-11: one file is one item, and a refused run leaves no report


def test_one_file_is_one_item_and_is_counted_once() -> None:
    """Even in the same shot group: its labels would weigh twice."""
    _refused(
        "media_duplicate", _video("clip-a", A, shot_group="g"), _video("clip-b", A, shot_group="g")
    )
    _dataset(_video("clip-a", A, shot_group="g"), _video("clip-b", B, shot_group="g"))


def _ready(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A manifest, its predictions, and the report of an earlier run."""
    manifest, out = tmp_path / "dataset.json", tmp_path / "report.json"
    manifest.write_text(_dataset(_video()).model_dump_json(), encoding="utf-8")
    folder = _folder(tmp_path / "p", {"r.json": ("clip-a", A, _clip(series=_knee(None, 90)))})
    assert main(["evaluate", str(manifest), "--predictions", str(folder), "--out", str(out)]) == 0
    assert json.loads(out.read_text())["human"]["status"] == "EVALUATED"
    return manifest, folder, out


def _spoil_the_result(_manifest: Path, folder: Path) -> None:
    (folder / "r.json").write_text("{}")


def _result_is_a_folder(_manifest: Path, folder: Path) -> None:
    (folder / "r.json").unlink()
    (folder / "r.json").mkdir()


def _no_manifest(manifest: Path, _folder: Path) -> None:
    manifest.unlink()


def _manifest_is_a_folder(manifest: Path, _folder: Path) -> None:
    manifest.unlink()
    manifest.mkdir()


def _manifest_is_no_manifest(manifest: Path, _folder: Path) -> None:
    manifest.write_bytes(b"\xff[")


def _no_predictions(_manifest: Path, folder: Path) -> None:
    for path in folder.iterdir():
        path.unlink()
    folder.rmdir()


@pytest.mark.parametrize(
    "spoil",
    [
        _spoil_the_result,
        _result_is_a_folder,
        _no_manifest,
        _manifest_is_a_folder,
        _manifest_is_no_manifest,
        _no_predictions,
    ],
    ids=lambda spoil: spoil.__name__.strip("_"),
)
def test_a_refused_run_leaves_no_old_report(
    spoil: Callable[[Path, Path], None], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, folder, out = _ready(tmp_path)
    capsys.readouterr()
    spoil(manifest, folder)
    argv = ["evaluate", str(manifest), "--predictions", str(folder), "--out", str(out)]
    assert main(argv) == 2
    seen = capsys.readouterr()
    assert not seen.out and seen.err.startswith("refused: ")
    assert not out.exists()


def test_a_command_that_is_not_complete_leaves_no_old_report_either(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, folder, out = _ready(tmp_path)
    one, found, to = [str(manifest)], ["--predictions", str(folder)], ["--out", str(out)]
    for command, good, bad, code in (
        ("evaluate", one + found, one + one + found, "one manifest"),
        ("evaluate", one + found, one, "--predictions"),
        ("evaluate", one + found, one + one, "one manifest"),
        ("check", one, one + one, "one manifest"),
    ):
        out.unlink(missing_ok=True)
        assert main([command, *good, *to]) == 0
        capsys.readouterr()
        assert code in _refusal_of(capsys, [command, *bad, *to])
        assert not out.exists(), (command, bad)


def test_a_second_manifest_is_never_taken_for_the_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, folder, out = _ready(tmp_path)
    capsys.readouterr()
    before = out.read_bytes()
    argv = ["evaluate", str(manifest), str(out), "--predictions", str(folder), "--out", str(out)]
    assert "one of the inputs" in _refusal_of(capsys, argv)
    assert out.read_bytes() == before


def test_a_report_never_replaces_what_it_is_made_from(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest, folder, _ = _ready(tmp_path)
    inputs = (manifest, folder / "r.json", folder / "predictions.json")
    before = [path.read_bytes() for path in inputs]
    argv = ["evaluate", str(manifest), "--predictions", str(folder), "--out"]
    for out in (*inputs, folder / "report.json", folder, tmp_path / "no" / "report.json"):
        capsys.readouterr()
        assert main([*argv, str(out)]) == 2, out.name
        assert capsys.readouterr().err.startswith("refused: ")
    assert [path.read_bytes() for path in inputs] == before
    assert {path.name for path in folder.iterdir()} == {"r.json", "predictions.json"}


def test_a_mistyped_out_destroys_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--predictions`` forgotten, or a video given as the report."""
    manifest, folder, _ = _ready(tmp_path)
    predictions, video = tmp_path / "copy.json", tmp_path / "clip.mp4"
    predictions.write_bytes((folder / "predictions.json").read_bytes())
    video.write_bytes(b"\x00video")
    for command, out in (("evaluate", predictions), ("check", predictions), ("check", video)):
        before = out.read_bytes()
        capsys.readouterr()
        assert main([command, str(manifest), "--out", str(out)]) == 2
        assert "is not a report" in capsys.readouterr().err
        assert out.read_bytes() == before
