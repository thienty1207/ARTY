"""The evaluation dataset: what it may claim as ground truth, and the committed manifest."""

import json
import os
from pathlib import Path
from typing import Any

import pytest
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.tools.dataset import Dataset, evaluate, inventory, load, schema
from pydantic import ValidationError

from tests.support import dataset_build

# The test stack mounts tests/fixtures at /fixtures (compose.test.yaml).
FIXTURES = Path(
    os.environ.get("ARTY_FIXTURES", str(Path(__file__).resolve().parents[3] / "tests" / "fixtures"))
)
FOLDER = FIXTURES / "football"
SOURCES = FIXTURES / "pose" / "sources.json"


def _committed() -> Dataset:
    return load(FOLDER / "dataset.json")


def _item(fixture_id: str) -> dict[str, Any]:
    return next(i for i in _committed().model_dump()["items"] if i["fixture_id"] == fixture_id)


def test_the_committed_manifest_and_schema_are_what_the_builder_writes() -> None:
    assert _committed() == dataset_build.build_dataset(SOURCES)
    assert json.loads((FOLDER / "dataset.schema.json").read_text(encoding="utf-8")) == schema()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"source": {"url": "https://www.youtube.com/watch?v=x"}}, "social video"),
        ({"source": {"url": "https://m.tiktok.com/v/1"}}, "social video"),
        ({"sha256": "ABC"}, "sha256"),
        ({"annotation": {"status": "model_prediction"}}, "no ground truth"),
        ({"annotation": {"status": "unlabeled"}}, "no ground truth"),
        ({"annotation": {"status": "human", "annotator": None}}, "needs a reference"),
    ],
)
def test_a_claim_it_cannot_back_is_refused(change: dict[str, Any], message: str) -> None:
    item = _item("syn-kick-30fps")
    for key, value in change.items():
        item[key] = {**item[key], **value} if isinstance(value, dict) else value
    with pytest.raises(ValidationError, match=message):
        Dataset.model_validate({"items": [item]})


def test_references_outside_the_clip_overlapping_phases_and_repeated_ids_are_refused() -> None:
    item = _item("syn-kick-30fps")
    late = json.loads(json.dumps(item))
    late["annotation"]["reference"]["angles"][0]["time_ms"] = 10_000
    overlapping = json.loads(json.dumps(item))
    overlapping["annotation"]["reference"]["phases"][1]["start_ms"] = 500
    cases = (([late], "outside"), ([overlapping], "overlap"), ([item, item], "unique"))
    for items, message in cases:
        with pytest.raises(ValidationError, match=message):
            Dataset.model_validate({"items": items})


def test_the_inventory_names_the_gaps() -> None:
    found = inventory(_committed())
    assert found["video_labelled_by_people"] == 0
    assert found["football_video"] == 2
    assert "low_light" in found["conditions_without_any_labelled_item"]
    assert "multiple_people" in found["conditions_without_labelled_video"]


def _predictions() -> dict[str, PoseMotionResult]:
    from app.modules.motion.analyze import analyze_clip  # needs numpy

    results: dict[str, PoseMotionResult] = {}
    for fixture_id, pose, facts in dataset_build.synthetic():
        foot = facts["foot"] if facts["foot"] != "unknown" else None
        motion = analyze_clip(pose, dominant_foot=foot)
        results[fixture_id] = PoseMotionResult(
            session_id=None, clips=[ClipAnalysis(pose=pose, motion=motion)]
        )
    return results


def test_the_engine_matches_the_independent_synthetic_angles() -> None:
    pytest.importorskip("numpy")
    report = evaluate(_committed(), _predictions())
    assert report["video"] == {"status": "NOT EVALUATED", "labelled_items": 0}
    synthetic = report["synthetic"]
    assert synthetic["status"] == "EVALUATED" and not synthetic["missing_predictions"]
    overall = synthetic["all"]
    assert overall["angle_error_degrees"]["max"] <= 0.1
    assert overall["angle_error_degrees"]["count"] > 500
    assert overall["phases_that_should_not_exist"] == 0


def test_a_disputed_label_is_kept_but_not_scored() -> None:
    item = _item("syn-kick-30fps")
    item["annotation"]["status"] = "disputed"
    report = evaluate(Dataset.model_validate({"items": [item]}), {})
    assert report["synthetic"] == {"status": "NOT EVALUATED", "labelled_items": 0}
