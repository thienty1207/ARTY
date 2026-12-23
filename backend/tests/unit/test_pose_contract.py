"""The committed ``arty.pose_motion`` v1 schema and example (shared by every producer).

The example is synthetic (fake decoder and model). The Android spike's output is checked against
the same ``PoseSequence`` model.
"""

import json
import os
from pathlib import Path

from app.modules.analysis.result import PoseMotionResult
from app.tools.export_pose_contract import build_schema

CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent


def test_the_schema_matches_the_committed_contract() -> None:
    committed = json.loads((CONTRACT_DIR / "pose_motion.v1.schema.json").read_text("utf-8"))
    assert build_schema() == committed, (
        "PoseMotion contract changed. Changing it needs a decision (ADR); regenerate with: "
        "python -m app.tools.export_pose_contract ../tests/contract/pose_motion.v1.schema.json"
    )


def test_the_example_round_trips_and_says_it_is_synthetic() -> None:
    text = (CONTRACT_DIR / "pose_motion.v1.example.json").read_text("utf-8")
    result = PoseMotionResult.model_validate_json(text)
    assert result.model_dump(mode="json") == json.loads(text)
    assert [c.pose.role for c in result.clips] == ["personal", "reference"]
    assert all(c.pose.source == "fake" for c in result.clips)
    assert all(c.motion.contact.status == "unknown" for c in result.clips)
    lowered = text.lower()
    assert not any(word in lowered for word in ("path", ".mp4", ".mov", "file://", "content://"))
