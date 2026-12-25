"""A PoseSequence must not contradict itself (P13-01): the engine trusts its coverage and times.

The sequences come from the synthetic skeletons; each test then changes one stated fact the way a
faulty producer or an edited file could.
"""

from typing import Any

import pytest
from app.modules.pose.domain import PoseSequence
from pydantic import ValidationError

from tests.support.pose_synthetic import clip, kick


def _data(people: int = 1) -> dict[str, Any]:
    return clip(kick, seconds=1.0, people=lambda i: people if i % 2 else 1).model_dump()


def _refused(data: dict[str, Any], needle: str) -> None:
    with pytest.raises(ValidationError, match=needle):
        PoseSequence.model_validate(data)


def test_an_untouched_sequence_is_accepted() -> None:
    PoseSequence.model_validate(_data(people=2))


def test_coverage_that_hides_the_crowded_frames_is_refused() -> None:
    data = _data(people=2)
    coverage = data["coverage"]
    coverage["frames_with_one_pose"] += coverage["frames_multiple_people"]
    coverage["frames_multiple_people"] = 0
    coverage["pose_ratio"] = 1.0
    _refused(data, "coverage does not match the frames")


def test_the_crowded_clip_cannot_be_measured_through_false_coverage() -> None:
    pytest.importorskip("numpy")
    from app.modules.motion.analyze import analyze_clip

    data = _data(people=2)
    data["coverage"].update(frames_with_one_pose=30, frames_multiple_people=0, pose_ratio=1.0)
    with pytest.raises(ValidationError):
        analyze_clip(PoseSequence.model_validate(data), dominant_foot="right")


def test_frames_out_of_order_are_refused() -> None:
    data = _data()
    data["frames"][3]["index"] = 4
    _refused(data, "frame indexes")


def test_analysed_times_must_increase_from_zero() -> None:
    data = _data()
    data["frames"][5]["pts_ms"] = data["frames"][4]["pts_ms"]
    _refused(data, "times of analysed frames")


def test_a_refused_frame_has_no_time_of_its_own() -> None:
    data = _data()
    data["frames"][5].update(status="bad_timestamp", poses_detected=None)
    data["frames"][5].pop("landmarks")
    data["frames"][5].pop("unusable", None)
    data["coverage"].update(
        frames_analyzed=29, frames_with_one_pose=29, frames_without_usable_timestamp=1,
        pose_ratio=round(29 / 30, 4),
    )  # fmt: skip
    _refused(data, "a frame without a usable time")


def test_the_duration_is_the_last_analysed_time() -> None:
    data = _data()
    data["duration_ms"] += 1000
    _refused(data, "duration_ms")


def test_a_pose_ratio_rounded_half_up_is_still_the_same_ratio() -> None:
    """Android rounds 1/32 to 0.0313 and Python to 0.0312; both state the same ratio."""
    data = clip(kick, seconds=1.0, fps=32, people=lambda i: 1 if i == 0 else 2).model_dump()
    assert data["coverage"]["frames_decoded"] == 32
    for rounded in (0.0312, 0.0313):
        data["coverage"]["pose_ratio"] = rounded
        PoseSequence.model_validate(data)
    data["coverage"]["pose_ratio"] = 0.0314
    _refused(data, "coverage does not match the frames")


@pytest.mark.parametrize(
    ("place", "field", "value"),
    [
        (None, "schema_version", 1.0),
        (None, "schema_version", True),
        ("decoder", "rotation_degrees", 0.0),
        ("decoder", "rotation_degrees", False),
    ],
)
def test_a_fixed_integer_is_not_coerced(place: str | None, field: str, value: Any) -> None:
    """Contracts README: an integer is never read from ``true`` or ``1.0``."""
    data = _data()
    (data if place is None else data[place])[field] = value
    _refused(data, field)


def test_an_error_names_the_place_and_echoes_no_landmark() -> None:
    data = _data()
    data["frames"][7]["landmarks"][26] = (0.123456, 0.654321, 0.0, 0.0, 0.0)
    with pytest.raises(ValidationError) as caught:
        PoseSequence.model_validate(data)
    text = str(caught.value)
    assert "unusable_mismatch: frame 7, landmark 26" in text
    assert "0.123456" not in text and "input_value" not in text
