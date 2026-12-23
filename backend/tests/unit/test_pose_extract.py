"""S003-T02/T03 for extraction: gaps, people, timestamps, cancellation and cleanup, with fakes."""

import json
import math

import pytest
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence
from app.modules.pose.extract import extract_pose
from app.modules.pose.landmarks import INDEX, POSE_LANDMARKS
from app.modules.pose.ports import AnalysisCancelled, InputError, RawLandmark
from pydantic import ValidationError


def _person(**changes: RawLandmark) -> list[RawLandmark]:
    pose = [RawLandmark(0.5, 0.5, 0.0, 0.9, 0.9) for _ in POSE_LANDMARKS]
    for name, value in changes.items():
        pose[INDEX[name]] = value
    return pose


def _extract(
    pts: list[int | None],
    people: list[list[list[RawLandmark]]] | None = None,
    **options: object,
) -> tuple[PoseSequence, FakeEstimator, FakeFrameSource]:
    source = FakeFrameSource(pts)
    estimator = FakeEstimator(lambda i: people[i] if people is not None else [_person()])
    sequence, _ = extract_pose(
        clip_id="clip-a",
        role="single",
        source_kind="fake",
        source=source,
        estimator=estimator,
        **options,  # type: ignore[arg-type]
    )
    return sequence, estimator, source


def test_the_landmark_order_is_fixed_and_complete() -> None:
    assert len(POSE_LANDMARKS) == 33
    assert len(set(POSE_LANDMARKS)) == 33
    assert [INDEX[n] for n in ("nose", "left_shoulder", "left_knee", "right_foot_index")] == [
        0,
        11,
        25,
        32,
    ]


def test_s003_t03_times_start_at_zero_keep_the_source_and_need_no_frame_rate() -> None:
    sequence, estimator, _ = _extract([5000, 5040, 5120, 5160, 5400])
    assert [f.pts_ms for f in sequence.frames] == [0, 40, 120, 160, 400]
    assert [f.source_pts_ms for f in sequence.frames] == [5000, 5040, 5120, 5160, 5400]
    assert estimator.timestamps == [0, 40, 120, 160, 400]
    assert sequence.start_source_pts_ms == 5000
    assert sequence.duration_ms == 400


def test_s003_t03_missing_duplicate_and_backward_times_are_counted_not_analysed() -> None:
    sequence, estimator, _ = _extract([None, 0, 33, 33, 20, None, 66])
    assert [f.status for f in sequence.frames] == [
        "no_timestamp",
        "pose",
        "pose",
        "bad_timestamp",
        "bad_timestamp",
        "no_timestamp",
        "pose",
    ]
    assert estimator.timestamps == [0, 33, 66]
    coverage = sequence.coverage
    assert (coverage.frames_decoded, coverage.frames_analyzed) == (7, 3)
    assert coverage.frames_without_usable_timestamp == 4
    assert coverage.pose_ratio == pytest.approx(3 / 7, abs=1e-4)


def test_no_person_and_several_people_are_marked_and_nobody_is_chosen() -> None:
    crowd = [[_person(), _person()], [], [_person()]]
    sequence, _, _ = _extract([0, 33, 66], crowd)
    assert [f.status for f in sequence.frames] == ["multiple_people", "no_pose", "pose"]
    assert [f.poses_detected for f in sequence.frames] == [2, 0, 1]
    assert sequence.frames[0].landmarks is None
    assert sequence.coverage.frames_multiple_people == 1
    assert sequence.coverage.frames_no_pose == 1
    assert sequence.coverage.pose_ratio == pytest.approx(1 / 3, abs=1e-4)


def test_unusable_landmarks_keep_raw_values_and_say_why() -> None:
    pose = _person(
        left_knee=RawLandmark(0.4, 0.6, 0.0, 0.2, 0.9),  # hidden
        left_ankle=RawLandmark(0.4, 0.7, 0.0, 0.9, 0.1),  # not present
        right_wrist=RawLandmark(1.3, 0.5, 0.0, 0.9, 0.9),  # outside the picture
        nose=RawLandmark(math.nan, 0.5, 0.0, 0.9, 0.9),
    )
    sequence, _, _ = _extract([0], [[pose]])
    frame = sequence.frames[0]
    assert frame.unusable == {
        "non_finite": [INDEX["nose"]],
        "low_visibility": [INDEX["left_knee"]],
        "low_presence": [INDEX["left_ankle"]],
        "out_of_frame": [INDEX["right_wrist"]],
    }
    assert frame.landmarks is not None
    assert frame.landmarks[INDEX["left_knee"]][:2] == [0.4, 0.6]  # raw, not (0, 0)
    assert frame.landmarks[INDEX["nose"]][0] is None
    json.dumps(sequence.model_dump(mode="json"), allow_nan=False)


def test_a_sequence_survives_a_json_round_trip_and_refuses_extra_fields() -> None:
    sequence, _, _ = _extract([0, 40, 90], [[_person()], [], [_person()]])
    again = PoseSequence.model_validate_json(sequence.model_dump_json())
    assert again == sequence
    data = sequence.model_dump(mode="json")
    data["video_path"] = "C:/private/video.mp4"
    with pytest.raises(ValidationError):
        PoseSequence.model_validate(data)


def test_cancellation_stops_between_frames_and_keeps_nothing() -> None:
    seen: list[int] = []

    def cancel() -> bool:
        return len(seen) >= 2

    source = FakeFrameSource(list(range(0, 330, 33)))

    def poses(i: int) -> list[list[RawLandmark]]:
        seen.append(i)
        return [_person()]

    estimator = FakeEstimator(poses)
    with pytest.raises(AnalysisCancelled):
        extract_pose(
            clip_id="clip-a",
            role="single",
            source_kind="fake",
            source=source,
            estimator=estimator,
            should_cancel=cancel,
        )
    assert seen == [0, 1]


@pytest.mark.parametrize(
    ("pts", "code"),
    [([], "no_frames"), ([0, 61_500], "clip_too_long")],
)
def test_impossible_clips_are_refused(pts: list[int | None], code: str) -> None:
    with pytest.raises(InputError) as caught:
        _extract(pts)
    assert caught.value.code == code


def test_a_clip_of_untimed_frames_is_reported_as_such() -> None:
    sequence, estimator, _ = _extract([None, None])
    assert estimator.timestamps == []
    assert sequence.duration_ms == 0
    assert sequence.coverage.frames_without_usable_timestamp == 2
