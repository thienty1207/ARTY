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


# --- P17-19: a pose whose hips lie above its shoulders is not measured

SHOULDERS, HIPS = ("left_shoulder", "right_shoulder"), ("left_hip", "right_hip")
EVERY = list(range(33))


def _at(y: float, visibility: float = 0.9) -> RawLandmark:
    return RawLandmark(0.5, y, 0.0, visibility, 0.9)


def _trunk(shoulders: tuple[float, float], hips: tuple[float, float]) -> dict[str, RawLandmark]:
    """The heights of the left and right shoulder and hip; y grows downwards."""
    return {name: _at(y) for name, y in zip((*SHOULDERS, *HIPS), (*shoulders, *hips), strict=True)}


def _flags(pose: list[RawLandmark], **options: object) -> dict[str, list[int]] | None:
    """What the extractor writes, after its own reader has taken it back."""
    sequence, _, _ = _extract([0], [[pose]], **options)
    again = PoseSequence.model_validate_json(sequence.model_dump_json())
    assert again == sequence
    frame = again.frames[0]
    assert (frame.status, sequence.coverage.pose_ratio) == ("pose", 1.0)
    return None if frame.unusable is None else dict(frame.unusable)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("hips", "flags"),
    [
        ((0.39999, 0.39999), {"upside_down": EVERY}),  # one unit of the file above
        ((0.4, 0.4), None),  # level
        ((0.40001, 0.40001), None),  # one unit below
        ((0.3, 0.49), {"upside_down": EVERY}),  # the mean decides, not one side
        ((0.3, 0.51), None),
    ],
)
def test_hips_above_the_shoulders_make_the_whole_pose_unusable(
    hips: tuple[float, float], flags: dict[str, list[int]] | None
) -> None:
    pose = _person(**_trunk((0.4, 0.4), hips))
    assert _flags(pose) == flags


def test_an_upside_down_pose_keeps_its_values() -> None:
    sequence, _, _ = _extract([0], [[_person(**_trunk((0.7, 0.7), (0.3, 0.3)))]])
    rows = sequence.frames[0].landmarks
    assert rows is not None
    assert [rows[INDEX[n]][1] for n in (*SHOULDERS, *HIPS)] == [0.7, 0.7, 0.3, 0.3]
    assert sequence.frames[0].usable_landmarks() == []


def test_one_hip_and_one_shoulder_are_enough_and_a_hidden_one_has_no_say() -> None:
    pose = _person(**_trunk((0.4, 0.4), (0.3, 0.3)))
    # Were they counted, the hidden points would put the hips far below the shoulders.
    pose[INDEX["left_shoulder"]] = _at(0.0, visibility=0.2)
    pose[INDEX["right_hip"]] = _at(1.0, visibility=0.2)
    hidden = [INDEX["left_shoulder"], INDEX["right_hip"]]
    assert _flags(pose) == {
        "low_visibility": hidden,
        "upside_down": [i for i in EVERY if i not in hidden],
    }


@pytest.mark.parametrize("lost", [HIPS, SHOULDERS])
def test_without_a_usable_hip_or_shoulder_nothing_is_said(lost: tuple[str, str]) -> None:
    pose = _person(**_trunk((0.7, 0.7), (0.3, 0.3)))
    for name in lost:
        pose[INDEX[name]] = _at(pose[INDEX[name]].y, visibility=0.2)
    assert _flags(pose) == {"low_visibility": [INDEX[name] for name in lost]}


def test_a_landmark_with_another_reason_keeps_it() -> None:
    pose = _person(
        **_trunk((0.7, 0.7), (0.3, 0.3)),
        nose=RawLandmark(math.nan, 0.5, 0.0, 0.9, 0.9),
        left_ankle=RawLandmark(0.4, 0.1, 0.0, 0.9, 0.1),
        left_knee=RawLandmark(0.4, 0.2, 0.0, 0.2, 0.9),
        right_wrist=RawLandmark(1.3, 0.5, 0.0, 0.9, 0.9),
    )
    named = ("nose", "left_ankle", "left_knee", "right_wrist")
    others = [INDEX[name] for name in named]
    assert _flags(pose) == {
        "non_finite": others[:1],
        "low_presence": others[1:2],
        "low_visibility": others[2:3],
        "out_of_frame": others[3:],
        "upside_down": [i for i in EVERY if i not in others],
    }


def test_two_means_may_change_places_by_rounding_and_are_still_read() -> None:
    """Before rounding the hips are 0.000003 higher; as written they are 0.000005 lower."""
    pose = _person(**_trunk((0.400004, 0.400014), (0.400006, 0.400006)))
    assert _flags(pose) == {"upside_down": EVERY}


# What the reader takes, on a pose written upside down: hips at 0.3, shoulders at 0.7.


def _written(**changes: RawLandmark) -> dict[str, object]:
    pose = _person(**{**_trunk((0.7, 0.7), (0.3, 0.3)), **changes})
    return _extract([0], [[pose]])[0].model_dump(mode="json")


def _heights(document: dict[str, object], shoulders: float, hips: float) -> None:
    rows = document["frames"][0]["landmarks"]  # type: ignore[index]
    for name in SHOULDERS:
        rows[INDEX[name]][1] = shoulders
    for name in HIPS:
        rows[INDEX[name]][1] = hips


@pytest.mark.parametrize("unusable", [None, {}, {"upside_down": []}])
def test_a_pose_written_before_the_rule_is_read(unusable: object) -> None:
    document = _written()
    document["frames"][0]["unusable"] = unusable  # type: ignore[index]
    assert len(PoseSequence.model_validate(document).frames[0].usable_landmarks()) == 33


@pytest.mark.parametrize(
    ("hips", "read"),
    [(0.3, True), (0.4, True), (0.40001, True), (0.40002, False), (0.6, False)],
)
def test_the_flag_on_an_upright_pose_is_refused(hips: float, read: bool) -> None:
    """Rounding moves each of the two heights by at most 0.000005."""
    document = _written()
    _heights(document, 0.4, hips)
    if read:
        PoseSequence.model_validate(document)
    else:
        with pytest.raises(ValidationError, match="unusable_mismatch"):
            PoseSequence.model_validate(document)


@pytest.mark.parametrize("flagged", [[11, 12, 23, 24], EVERY[1:], EVERY[:-1], [0]])
def test_the_flag_on_part_of_the_pose_is_refused(flagged: list[int]) -> None:
    document = _written()
    document["frames"][0]["unusable"] = {"upside_down": flagged}  # type: ignore[index]
    with pytest.raises(ValidationError, match="unusable_mismatch"):
        PoseSequence.model_validate(document)


def test_heights_whose_difference_is_no_number_do_not_carry_the_flag() -> None:
    """Two finite heights can add up to infinity, and infinity less infinity is no number."""
    document = _written()
    document["thresholds"]["edge_margin"] = 1.7e308  # type: ignore[index]
    _heights(document, 1.6e308, 1.6e308)
    document["frames"][0]["unusable"] = {"upside_down": EVERY}  # type: ignore[index]
    with pytest.raises(ValidationError, match="unusable_mismatch"):
        PoseSequence.model_validate(document)


def test_the_flag_needs_a_hip_and_a_shoulder_without_another_reason() -> None:
    document = _written(left_hip=_at(0.3, 0.2), right_hip=_at(0.3, 0.2))
    rest = [i for i in EVERY if i not in (23, 24)]
    unusable = {"low_visibility": [23, 24], "upside_down": rest}
    document["frames"][0]["unusable"] = unusable  # type: ignore[index]
    with pytest.raises(ValidationError, match="unusable_mismatch"):
        PoseSequence.model_validate(document)


def test_the_flag_does_not_stand_in_for_another_reason() -> None:
    for column, value in ((4, 0.1), (3, 0.1), (0, 1.9), (0, None)):
        document = _written()
        document["frames"][0]["landmarks"][25][column] = value  # type: ignore[index]
        with pytest.raises(ValidationError, match="unusable_mismatch"):
            PoseSequence.model_validate(document)


def test_a_missing_value_nobody_flagged_is_still_read_beside_the_flag() -> None:
    document = _written()
    document["frames"][0]["landmarks"][25][0] = None  # type: ignore[index]
    rest = [i for i in EVERY if i != 25]
    document["frames"][0]["unusable"] = {"upside_down": rest}  # type: ignore[index]
    PoseSequence.model_validate(document)
