"""P14-14: the lag of a stabiliser is read from the ankle that kicks, and only where one kicks."""

from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.stabilize import Stabilizer
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

from tests.support import stabilization_eval
from tests.support.pose_synthetic import clip, kick, standing, upside_down
from tests.support.reliability_eval import _mirrored

STEP_MS = 40
DELAY = 2


def _scenario(**extra: Any) -> dict[str, Any]:
    times = [i * STEP_MS for i in range(65)]
    base = {"name": "delayed", "motion": kick, "times": times, "foot": "right"}
    return base | {"noise": 0.0, "seed": 1} | extra


def _delay(monkeypatch: pytest.MonkeyPatch, joint: str) -> None:
    """A stabiliser that only holds one joint back, by DELAY frames."""

    def delayed(sequence: PoseSequence, _: Stabilizer) -> PoseSequence:
        document = sequence.model_dump(mode="json")
        rows = [frame["landmarks"][INDEX[joint]] for frame in document["frames"]]
        for i, frame in enumerate(document["frames"]):
            frame["landmarks"][INDEX[joint]] = rows[max(0, i - DELAY)]
        return PoseSequence.model_validate(document)

    monkeypatch.setattr(stabilization_eval, "stabilize", delayed)


@pytest.mark.parametrize("foot", ["right", "left"])
@pytest.mark.parametrize("joint", ["right_ankle", "left_ankle"])
def test_the_lag_is_that_of_the_kicking_ankle(
    monkeypatch: pytest.MonkeyPatch, foot: str, joint: str
) -> None:
    _delay(monkeypatch, joint)
    motion = kick if foot == "right" else _mirrored(kick)
    result = stabilization_eval.measure(
        _scenario(motion=motion, foot=foot), Stabilizer("median", window=3)
    )
    assert result["lag_ms"] == (DELAY * STEP_MS if joint == f"{foot}_ankle" else 0)


def test_there_is_no_lag_without_a_kick(monkeypatch: pytest.MonkeyPatch) -> None:
    _delay(monkeypatch, "right_ankle")
    result = stabilization_eval.measure(
        _scenario(motion=standing, foot=None), Stabilizer("median", window=3)
    )
    assert result["lag_ms"] is None
    assert stabilization_eval._summary([result])["max_lag_ms"] is None


def test_angle_differences_and_jitter_wrap_at_180_degrees() -> None:
    """P14-18: the trunk of a body upside down reads 179 and -179 degrees, 2 apart."""
    turned = analyze_clip(clip(lambda t: upside_down(round(t * 30))), dominant_foot=None)
    later = analyze_clip(clip(lambda t: upside_down(round(t * 30) + 1)), dominant_foot=None)
    assert max(stabilization_eval._angle_errors(turned, later)) == pytest.approx(2.0, abs=0.01)
    assert max(stabilization_eval._jitter(turned)) == pytest.approx(2.0, abs=0.01)
