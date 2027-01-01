"""The committed ``arty.pose_motion`` schema and examples (shared by every producer).

Version 2 is written; version 1 is still read, and its two files stay as they were. The examples
are synthetic (fake decoder and model). The Android spike's output is checked against the same
``PoseSequence`` model.
"""

import json
import os
from pathlib import Path

import pytest
from app.modules.analysis.result import PoseMotionResult
from app.tools.export_pose_contract import build_schema

CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent


def _example(version: int) -> str:
    return (CONTRACT_DIR / f"pose_motion.v{version}.example.json").read_text("utf-8")


def test_the_schema_matches_the_committed_contract() -> None:
    committed = json.loads((CONTRACT_DIR / "pose_motion.v2.schema.json").read_text("utf-8"))
    assert build_schema() == committed, (
        "PoseMotion contract changed. Changing it needs a decision (ADR); regenerate with: "
        "python -m app.tools.export_pose_contract ../tests/contract/pose_motion.v2.schema.json"
    )


@pytest.mark.parametrize("version", [1, 2])
def test_the_example_round_trips_and_says_it_is_synthetic(version: int) -> None:
    text = _example(version)
    result = PoseMotionResult.model_validate_json(text)
    assert result.schema_version == version
    assert result.model_dump(mode="json") == json.loads(text)
    assert json.loads(result.model_dump_json()) == json.loads(text)
    assert [c.pose.role for c in result.clips] == ["personal", "reference"]
    assert all(c.pose.source == "fake" for c in result.clips)
    lowered = text.lower()
    assert not any(word in lowered for word in ("path", ".mp4", ".mov", "file://", "content://"))


def test_version_1_says_nothing_about_a_check_and_version_2_does() -> None:
    first, second = (
        [clip["motion"]["contact"] for clip in json.loads(_example(version))["clips"]]
        for version in (1, 2)
    )
    assert first == [{"status": "unknown", "pts_ms": None}] * 2
    assert second == [
        {
            "status": "user_marked",
            "pts_ms": 875,
            "motion_check": "supported",
            "motion_reason": None,
        },
        {
            "status": "user_marked",
            "pts_ms": 40,
            "motion_check": "not_supported",
            "motion_reason": "no_kick_motion",
        },
    ]


def test_the_engine_still_gives_the_example_of_version_2() -> None:
    pytest.importorskip("numpy")
    from tests.support import motion_cases

    made = motion_cases.example().model_dump(mode="json")["clips"]
    for ours, theirs in zip(made, json.loads(_example(2))["clips"], strict=True):
        for part in ("kicking_side", "contact", "phases"):
            assert ours["motion"][part] == theirs["motion"][part]
