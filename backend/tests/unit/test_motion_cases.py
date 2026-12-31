"""The shared motion cases (tests/contract/motion_cases.v1.json.gz) hold for the Python engine;
the Dart engine runs the same file (frontend/test/motion/motion_parity_test.dart)."""

import math
import os
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.reliability import assess
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import InputError

from tests.support import motion_cases

# The same place as the other contracts: the test stack mounts tests/contract at /contract.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
PATH = CONTRACT_DIR / "motion_cases.v1.json.gz"
DOCUMENT = motion_cases.read(PATH)
CASES = DOCUMENT["cases"]


def _same(actual: Any, expected: Any, where: str) -> None:
    """Equal in everything; floats to within 1e-6 (the last bit of trigonometry differs)."""
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        assert math.isclose(actual, expected, abs_tol=1e-6, rel_tol=1e-9), where
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), where
        for key, value in expected.items():
            _same(actual[key], value, f"{where}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), where
        for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
            _same(a, e, f"{where}[{i}]")
    else:
        assert actual == expected, where


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_python_engine_gives_the_recorded_answer(case: dict[str, Any]) -> None:
    pose = PoseSequence.model_validate(case["pose"])
    config = motion_cases.config_of(case)
    motion = analyze_clip(
        pose,
        dominant_foot=case["dominant_foot"],
        contact_pts_ms=case["contact_pts_ms"],
        config=config,
    )
    if case["kind"] == "geometry":
        knee = next(s for s in motion.series if s.metric_id == "right_knee_angle")
        truth = case["right_knee_angle_degrees"]
        if truth is None:
            assert knee.values == [None, None, None]
        else:
            assert knee.values == pytest.approx([truth] * 3, abs=0.01)
        return
    assert case["recorded_with"] == motion_cases.RECORDED_WITH
    _same(motion.model_dump(mode="json"), case["expected"], case["name"])
    if "expected_reliability" in case:
        verdicts = [
            {name: getattr(v, name) for name in case["expected_reliability"][0]}
            for v in assess(pose, motion, config=config)
        ]
        for verdict in verdicts:
            verdict["reasons"] = list(verdict["reasons"])
        _same(verdicts, case["expected_reliability"], f"{case['name']}.reliability")


@pytest.mark.parametrize(
    "case", DOCUMENT["refusals"], ids=[r["name"] for r in DOCUMENT["refusals"]]
)
def test_refused_requests_keep_their_code(case: dict[str, Any]) -> None:
    pose = PoseSequence.model_validate(case["pose"])
    with pytest.raises(InputError) as error:
        analyze_clip(pose, dominant_foot="right", contact_pts_ms=case["contact_pts_ms"])
    assert error.value.code == case["code"]


def test_the_synthetic_part_is_what_the_generator_builds() -> None:
    built = motion_cases.build({})
    synthetic = [c for c in CASES if c["kind"] != "licensed"]
    _same(built["cases"], synthetic, "cases")
    _same(built["sessions"], DOCUMENT["sessions"], "sessions")
    _same(built["refusals"], DOCUMENT["refusals"], "refusals")
    assert {c["name"] for c in CASES if c["kind"] == "licensed"} == {
        "punt_lite_python",
        "single_kick_lite_python",
        "two_people_lite_python",
        "punt_vfr_lite_libyuv",
        "punt_rotated_lite_libyuv",
    }
