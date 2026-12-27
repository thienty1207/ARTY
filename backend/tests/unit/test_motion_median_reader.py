"""P14-20: a reader measures the summary of the trunk lean by the version that the document names.

Version 1 is the ordinary median, wrong round straight down but the rule those documents were
written by; version 2 is the median direction. The documents here are written by hand: nothing in
this file needs NumPy or an engine.
"""

import json
import os
from pathlib import Path
from statistics import median
from typing import Any

import pytest
from app.modules.analysis.result import ClipAnalysis
from app.modules.motion.domain import PHASE_ORDER
from pydantic import ValidationError

from tests.support.motion_document import summaries
from tests.support.pose_synthetic import leaning

# The same place as the other contracts: the test stack mounts tests/contract at /contract.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
SHARED = json.loads((CONTRACT_DIR / "motion_median_cases.v1.json").read_text(encoding="utf-8"))
LEAN = "trunk_lean_image_plane"
JOINTS = [
    f"{side}_{joint}_angle" for side in ("left", "right") for joint in ("knee", "hip", "elbow")
]
NO_MEDIAN = "no_unique_median_direction"


def _document(
    leans: list[float | None], version: int, value: float | None, *, mark: int | None = None
) -> dict[str, Any]:
    """A clip in which only the trunk is seen, whose summary says ``value`` by ``version``."""
    # A lean is written as -180 when it is a little less far: exactly straight down is +180.
    pose = leaning([-179.9999 if v == -180 else v for v in leans]).model_dump(mode="json")
    written = [None if lean is None else round(lean, 3) for lean in leans]
    series: dict[str, list[float | None]] = {name: [None] * len(leans) for name in JOINTS}
    series[LEAN] = written
    scopes: list[Any] = [(None, "median", 0, pose["duration_ms"])]
    if mark is not None:
        scopes.append((None, "at_mark", mark, mark))
    observations = summaries(pose, series, scopes)
    for o in observations:
        if o["metric_id"] == LEAN:
            o["method_version"] = version
            if o["statistic"] == "median":
                o["value"] = value
                o["validity"] = "unknown" if value is None else "measured"
                o["uncertainty_reason"] = NO_MEDIAN if value is None else None
    motion = {
        "clip_id": pose["clip_id"],
        "kicking_side": {
            "dominant_foot": None, "side": None, "source": None, "image_side": None,
            "mirrored": "not_detectable", "reason": "no_kick",
        },
        "contact": {"status": "unknown" if mark is None else "user_marked", "pts_ms": mark},
        "series": [
            {
                "metric_id": name, "unit": "deg",
                "method": LEAN if name == LEAN else "angle_2d_display_pixels",
                "method_version": version if name == LEAN else 1, "values": values,
            }
            for name, values in series.items()
        ],
        "observations": observations,
        "phases": [
            {
                "phase_id": phase, "clip_id": pose["clip_id"], "status": "unknown",
                "start_pts_ms": None, "end_pts_ms": None, "start_event": None, "end_event": None,
                "method": "kick_leg_speed", "method_version": 0, "validity": "unknown",
                "coverage": None, "reason": "no_kick",
            }
            for phase in PHASE_ORDER
        ],
    }  # fmt: skip
    return {"pose": pose, "motion": motion}


def _refused(document: dict[str, Any], code: str = "value_mismatch") -> None:
    with pytest.raises(ValidationError) as error:
        ClipAnalysis.model_validate(document)
    assert code in str(error.value)


UNIQUE = [c for c in SHARED["values"] if c["median"] is not None]
AMBIGUOUS = [c for c in SHARED["values"] if c["reason"] == NO_MEDIAN]


@pytest.mark.parametrize("case", UNIQUE, ids=[c["name"] for c in UNIQUE])
def test_each_version_is_read_by_its_own_rule(case: dict[str, Any]) -> None:
    leans, direction = case["leans"], case["median"]
    linear = median(round(lean, 3) for lean in leans if lean is not None)
    ClipAnalysis.model_validate(_document(leans, 1, linear))
    ClipAnalysis.model_validate(_document(leans, 2, direction))
    if abs(linear - direction) > 0.002:
        _refused(_document(leans, 1, direction))
        if abs(linear - direction) < 359.998:
            _refused(_document(leans, 2, linear))


def test_enough_cases_tell_the_two_rules_apart() -> None:
    differ = [
        case["name"]
        for case in UNIQUE
        if abs(median(round(v, 3) for v in case["leans"] if v is not None) - case["median"]) > 0.002
    ]
    assert len(differ) >= 8


@pytest.mark.parametrize("case", AMBIGUOUS, ids=[c["name"] for c in AMBIGUOUS])
def test_no_unique_direction_is_unknown_and_never_a_number(case: dict[str, Any]) -> None:
    leans = case["leans"]
    ClipAnalysis.model_validate(_document(leans, 2, None))
    linear = median(round(lean, 3) for lean in leans)
    ClipAnalysis.model_validate(_document(leans, 1, linear))
    for value in {linear, leans[0], 0.0}:
        _refused(_document(leans, 2, round(value, 3)))


def test_minus_180_and_180_are_one_direction_in_version_2_only() -> None:
    leans: list[float | None] = [-179.9999, 180.0, -179.9998]
    for value in (180.0, -180.0, 179.999, -179.999):
        ClipAnalysis.model_validate(_document(leans, 2, value))
    for value in (179.998, -179.998, 0.0):
        _refused(_document(leans, 2, value))
    ClipAnalysis.model_validate(_document(leans, 1, -180.0))
    _refused(_document(leans, 1, 180.0))

    # The series and the value at a mark too: straight down is written either way.
    data = _document(leans, 2, 180.0, mark=33)
    for sign in (1, -1):
        data["motion"]["series"][-1]["values"] = [180.0 * sign] * 3
        ClipAnalysis.model_validate(data)
    old = _document(leans, 1, -180.0, mark=33)
    old["motion"]["series"][-1]["values"][1] = -180.0
    _refused(old)


@pytest.mark.parametrize("version", [-1, 0, 3, 99])
def test_a_version_without_a_rule_is_refused(version: int) -> None:
    _refused(_document([179.0, -179.0], version, 180.0), "unknown_metric")


def test_one_metric_changed_its_version_and_no_other() -> None:
    data = _document([1.0, 2.0, 3.0], 2, 2.0)
    for one in (*data["motion"]["series"], *data["motion"]["observations"]):
        if one["metric_id"] == "left_knee_angle":
            one["method_version"] = 2
    _refused(data, "unknown_metric")


def test_the_series_and_its_summary_are_of_one_version() -> None:
    data = _document([1.0, 2.0, 3.0], 2, 2.0)
    data["motion"]["series"][-1]["method_version"] = 1
    _refused(data, "unknown_metric")
