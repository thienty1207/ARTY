"""``app.tools.subject_check``: whether a pose sequence can be of one performer (P14-22).

Synthetic skeletons only. They show that the rules do what the criteria file says, never that a
model followed the right person. The limits were written down before the tool existed
(tests/evidence/SPEC-003/subject/prompt15-criteria.json).
"""

import ast
import hashlib
import json
import math
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence
from app.modules.pose.extract import extract_pose
from app.modules.pose.ports import RawLandmark
from app.tools.subject_check import CONSISTENT, LIMITS, VERDICTS, VERSION, check_clip, main

from tests.support import subject_eval
from tests.support.pose_synthetic import (
    Body,
    clip,
    exactly,
    kick,
    landmarks,
    sequence,
    standing,
    walking,
)

EVIDENCE = Path(
    os.environ.get("ARTY_EVIDENCE", Path(__file__).resolve().parents[3] / "tests/evidence/SPEC-003")
)
CRITERIA_TEXT = (EVIDENCE / "subject/prompt15-criteria.json").read_text(encoding="utf-8")
CRITERIA: dict[str, Any] = json.loads(CRITERIA_TEXT)
MATRIX: dict[str, dict[str, Any]] = {item["item"]: item for item in CRITERIA["matrix"]}
VERSION_0_CRITERIA = "c5196b4074b30afbaf6b7a04ff578f9278fa28c8cf4f28420d3dcb104a6e3e64"
WIDTH, HEIGHT = 1920, 1080


def figure(x: float = 960.0, y: float = 540.0, height: float = 500.0) -> Body:
    """Standing upright, the middle of the trunk at (x, y). The parts are the shares of the
    standing height the criteria state, so ``height`` is the size the check should find."""
    hip = y + 0.144 * height
    levels = {
        "shoulder": y - 0.144 * height,
        "hip": hip,
        "knee": hip + 0.245 * height,
        "ankle": hip + (0.245 + 0.246) * height,
    }
    return {
        f"{side}_{joint}": (x + offset, level)
        for side, offset in (("left", 5.0), ("right", -5.0))
        for joint, level in levels.items()
    }


Person = list[RawLandmark]


def person(body: Body, hidden: Sequence[str] = ()) -> Person:
    return landmarks(body, WIDTH, HEIGHT, hidden=hidden)


def film(
    frames: Sequence[Body | None], times: Sequence[int], hidden: Sequence[Sequence[str]] = ()
) -> PoseSequence:
    """One body or nobody per frame, with the points exactly as given."""
    people = [
        [] if body is None else [person(body, hidden[i] if hidden else ())]
        for i, body in enumerate(frames)
    ]
    return exactly(sequence(people, times, width=WIDTH, height=HEIGHT), people)


def every(ms: int, count: int) -> list[int]:
    return [i * ms for i in range(count)]


def reasons(pose: PoseSequence) -> list[str]:
    return check_clip(pose)["reasons"]


# --- the report ---------------------------------------------------------------------------------


@pytest.mark.parametrize("motion", [kick, standing, walking])
def test_one_body_is_all_it_can_say(motion: Callable[[float], Body]) -> None:
    report = check_clip(clip(motion))

    assert (report["verdict"], report["reasons"], report["withhold"]) == (
        "one_consistent_body",
        [],
        False,
    )
    assert report["identity"] == "not_checked"


def test_every_signal_has_a_unit_and_a_count_and_the_size_is_right() -> None:
    report = check_clip(film([figure(height=500)] * 20, every(40, 20)))

    signals = report["signals"]
    for name, signal in signals.items():
        assert set(signal) >= {"value", "unit", "frames", "of_frames"}, name
    assert signals["body_height"]["value"] == pytest.approx(500, abs=0.01)
    assert (signals["body_height"]["frames"], signals["body_height"]["of_frames"]) == (20, 20)
    assert signals["body_share_of_long_side"]["value"] == pytest.approx(500 / 1920, abs=1e-4)


def test_it_never_names_an_angle_a_phase_a_kicking_side_or_a_score() -> None:
    text = json.dumps(check_clip(clip(kick))).lower()

    for word in ("angle", "degree", "swing", "phase", "kicking", "dominant", "score"):
        assert word not in text


def test_nobody_gives_null_and_never_zero() -> None:
    report = check_clip(film([None] * 10, every(40, 10)))

    assert report["verdict"] == "not_enough_landmarks"
    assert report["reasons"] == ["no_person"]
    assert report["withhold"] is True
    signals = report["signals"]
    for name in (
        "body_height",
        "body_share_of_long_side",
        "body_height_range",
        "largest_move",
        "largest_size_change",
        "longest_gap",
        "left_leg_usable",
        "right_leg_usable",
        "left_leg_longest_hidden",
        "right_leg_longest_hidden",
        "no_single_pose_at_start",
        "no_single_pose_at_end",
        "at_the_edge",
    ):
        assert signals[name]["value"] is None, name
    assert signals["one_pose"]["value"] == 0  # counted, so a true zero
    assert signals["no_pose"]["value"] == 1


def test_without_times_nothing_is_known() -> None:
    poses = sequence([[person(figure())]] * 10, [None] * 10, width=WIDTH, height=HEIGHT)

    report = check_clip(poses)

    assert (report["verdict"], report["reasons"]) == (
        "not_enough_evidence",
        ["no_usable_timestamp"],
    )


# --- each limit, at it and just beyond it --------------------------------------------------------


def crowded(several: int, total: int) -> PoseSequence:
    people = [[person(figure())] * (2 if i < several else 1) for i in range(total)]
    return sequence(people, every(20, total), width=WIDTH, height=HEIGHT)


def test_several_people_in_more_than_a_tenth_of_the_frames() -> None:
    assert reasons(crowded(10, 100)) == []
    assert reasons(crowded(11, 100)) == ["multiple_people"]


def test_a_body_seen_in_less_than_six_tenths_of_the_frames() -> None:
    def lost(also: set[int]) -> PoseSequence:  # spread out, so that no gap is long
        bodies = [None if i % 5 in (1, 3) or i in also else figure() for i in range(100)]
        return film(bodies, every(20, 100))

    assert reasons(lost(set())) == []
    report = check_clip(lost({50}))
    assert (report["verdict"], report["reasons"]) == (
        "not_enough_landmarks",
        ["insufficient_coverage"],
    )
    assert report["signals"]["readable"]["value"] == 0.59


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("joint", ["knee", "ankle"])
def test_either_leg_unusable_in_more_than_four_tenths(side: str, joint: str) -> None:
    def hiding(count: int) -> PoseSequence:
        hidden = [(f"{side}_{joint}",) if i < count else () for i in range(100)]
        return film([figure()] * 100, every(20, 100), hidden)

    assert reasons(hiding(40)) == []
    report = check_clip(hiding(41))
    assert (report["verdict"], report["reasons"], report["withhold"]) == (
        "hidden",
        ["leg_hidden"],
        True,
    )
    assert report["signals"][f"{side}_leg_usable"]["value"] == 0.59
    assert report["signals"][f"{side}_leg_longest_hidden"]["value"] == 41 * 20


def test_a_body_too_small_in_pixels() -> None:
    def small(height: float) -> PoseSequence:
        people = [[landmarks(figure(320, 240, height), 640, 480)]] * 20
        return exactly(sequence(people, every(40, 20), width=640, height=480), people)

    assert reasons(small(186.1)) == []
    report = check_clip(small(185.9))
    assert (report["verdict"], report["reasons"]) == ("too_small", ["body_too_small"])


def test_a_body_too_small_for_the_picture() -> None:
    assert reasons(film([figure(height=0.14 * 1920 + 0.1)] * 20, every(40, 20))) == []
    assert reasons(film([figure(height=0.14 * 1920 - 0.1)] * 20, every(40, 20))) == [
        "body_too_small"
    ]


@pytest.mark.parametrize("ms", [8, 17, 33, 42, 100])
@pytest.mark.parametrize("direction", [(1, 0), (0, 1), (-0.6, 0.8)])
def test_a_move_is_judged_by_its_time_and_not_by_its_frames(
    ms: int, direction: tuple[float, float]
) -> None:
    height = 280.0

    def moved(body_lengths: float) -> PoseSequence:
        x, y = (d * body_lengths * height for d in direction)
        bodies = [figure(960, 480, height)] * 45 + [figure(960 + x, 480 + y, height)] * 45
        return film(bodies, every(ms, 90))

    allowed = 0.25 + 7.2 * ms / 1000
    assert reasons(moved(allowed - 0.005)) == []
    report = check_clip(moved(allowed + 0.005))
    assert (report["verdict"], report["reasons"]) == ("not_enough_evidence", ["unexplained_jump"])
    [jump] = report["jumps"]
    assert (jump["from_pts_ms"], jump["to_pts_ms"]) == (44 * ms, 45 * ms)
    assert jump["body_lengths"] == pytest.approx(allowed + 0.005, abs=1e-3)


@pytest.mark.parametrize("ms", [8, 17, 33, 42])
@pytest.mark.parametrize("grows", [True, False])
def test_a_size_jump_about_the_middle_can_be_a_lens(ms: int, grows: bool) -> None:
    def scaled(log_ratio: float) -> PoseSequence:
        small, large = figure(height=300), figure(height=300 * math.exp(log_ratio))
        first, then = (small, large) if grows else (large, small)
        return film([first] * 45 + [then] * 45, every(ms, 90))

    allowed = 0.25 + 4.0 * ms / 1000
    assert reasons(scaled(allowed - 0.003)) == []
    report = check_clip(scaled(allowed + 0.003))
    assert (report["verdict"], report["reasons"]) == ("not_enough_evidence", ["unexplained_jump"])
    ratio = math.exp(allowed + 0.003)
    assert report["jumps"][0]["size_ratio"] == pytest.approx(
        ratio if grows else 1 / ratio, abs=1e-3
    )


def test_a_size_jump_that_no_lens_makes_is_another_body() -> None:
    first, other = figure(600, 540, 600), figure(1400, 540, 330)

    report = check_clip(film([first] * 20 + [other] * 20, every(33, 40)))

    assert (report["verdict"], report["reasons"], report["withhold"]) == (
        "changed_during_clip",
        ["body_changed"],
        True,
    )


def test_a_change_at_the_middle_of_an_off_centre_zoom_is_a_lens() -> None:
    # Twice as large about the middle of the picture: 300 px left of it becomes 600 px left.
    first, zoomed = figure(960 - 300, 540, 300), figure(960 - 600, 540, 600)

    assert reasons(film([first] * 20 + [zoomed] * 20, every(33, 40))) == ["unexplained_jump"]


def test_how_far_from_where_the_zoom_puts_it_a_body_may_be() -> None:
    def zoomed_and_off(px: float) -> PoseSequence:
        first, then = figure(960 - 300, 540, 300), figure(960 - 600 + px, 540, 600)
        return film([first] * 20 + [then] * 20, every(33, 40))

    allowed = (0.25 + 7.2 * 0.033) * 600  # in lengths of the larger body
    assert reasons(zoomed_and_off(allowed - 3)) == ["unexplained_jump"]
    assert reasons(zoomed_and_off(allowed + 3)) == ["body_changed"]


def test_a_gap_of_half_a_second_and_a_longer_one() -> None:
    def gap(ms: int) -> PoseSequence:
        first = every(20, 60)
        return film([figure()] * 120, first + [first[-1] + ms + t for t in first])

    assert reasons(gap(500)) == []
    report = check_clip(gap(501))
    assert (report["verdict"], report["reasons"]) == ("not_enough_evidence", ["long_gap"])
    assert report["signals"]["longest_gap"]["value"] == 501


def test_too_few_frames_and_too_short_a_time() -> None:
    assert reasons(film([figure()] * 6, every(60, 6))) == []  # 300 ms
    assert reasons(film([figure()] * 5, every(75, 5))) == ["too_short"]  # 300 ms, 5 frames
    assert reasons(film([figure()] * 14, [*every(23, 13), 299])) == ["too_short"]


def test_a_model_asked_for_one_person_cannot_show_that_there_is_one() -> None:
    pose, _ = extract_pose(
        clip_id="clip-one",
        role="single",
        source_kind="fake",
        source=FakeFrameSource(every(33, 40), width=WIDTH, height=HEIGHT),
        estimator=FakeEstimator(lambda _i: [person(figure())], num_poses=1),
    )

    report = check_clip(pose)

    assert (report["verdict"], report["reasons"]) == ("not_enough_evidence", ["one_person_asked"])


# --- jumps of one frame, missing points, entering and leaving -------------------------------------


@pytest.mark.parametrize("at", [0, 1, 20, 38, 39])
def test_one_frame_elsewhere_is_no_change_and_two_are(at: int) -> None:
    bodies = [figure(500)] * 40
    bodies[at] = figure(1500)
    assert reasons(film(bodies, every(33, 40))) == []
    if at in (1, 20):
        bodies[at + 1] = figure(1500)
        assert reasons(film(bodies, every(33, 40))) == ["unexplained_jump"]


OTHERS = {
    "elsewhere": figure(1500),
    "far smaller in the same place": figure(height=200),
    "smaller and elsewhere": figure(1400, 500, 250),
}


@pytest.mark.parametrize("other", OTHERS)
@pytest.mark.parametrize("period", [2, 3, 4, 5, 8])
@pytest.mark.parametrize("ms", [8, 17, 33, 42])
def test_somebody_else_again_and_again_for_one_frame_is_withheld(
    other: str, period: int, ms: int
) -> None:
    bodies = [OTHERS[other] if i % period == period - 1 else figure() for i in range(48)]

    report = check_clip(film(bodies, every(ms, 48)))

    assert report["withhold"]
    if period == 2:  # the median exchanges the two, so the jumps stay to be seen
        assert len(report["jumps"]) > 40
        return
    assert (report["verdict"], report["reasons"]) == ("not_enough_evidence", ["repeated_jumps"])
    signal = report["signals"]["one_frame_jumps"]
    assert (signal["frames"], signal["of_frames"]) == (48 // period, 48)
    away = [one["to_pts_ms"] for one in report["one_frame_jumps"]][::2]
    assert away == [i * ms for i in range(period - 1, 48, period)]


def test_a_tenth_of_the_frames_elsewhere_is_shown_and_more_is_withheld() -> None:
    def film_of(jumps: int) -> PoseSequence:
        at = range(3, 3 + 4 * jumps, 4)
        return film([figure(1500) if i in at else figure() for i in range(40)], every(33, 40))

    allowed, more = check_clip(film_of(4)), check_clip(film_of(5))

    assert (allowed["verdict"], allowed["reasons"]) == ("one_consistent_body", [])
    # 540 px of a body of 500 px.
    assert allowed["signals"]["one_frame_jumps"] == {
        "value": 0.1,
        "unit": "share of the one-pose frames",
        "frames": 4,
        "of_frames": 40,
        "largest_body_lengths": 1.08,
        "largest_size_factor": 1.0,
    }
    assert [(j["from_pts_ms"], j["to_pts_ms"]) for j in allowed["one_frame_jumps"][:2]] == [
        (66, 99),
        (99, 132),
    ]
    assert more["reasons"] == ["repeated_jumps"]
    assert more["signals"]["one_frame_jumps"]["value"] == 0.125


def test_a_flicker_too_small_for_a_jump_is_still_shown() -> None:
    # 200 px of a body of 500 px: 0.4 body lengths, and 33 ms allow 0.25 + 7.2 x 0.033 = 0.49.
    bodies = [figure(1160) if i % 3 == 2 else figure() for i in range(48)]

    report = check_clip(film(bodies, every(33, 48)))

    assert report["reasons"] == []
    signal = report["signals"]["one_frame_jumps"]
    assert (signal["frames"], signal["largest_body_lengths"]) == (0, 0.4)


def test_somebody_else_on_each_side_of_the_body_for_one_frame_is_two_jumps() -> None:
    bodies = [{3: figure(1500), 4: figure(400)}.get(i % 12, figure()) for i in range(48)]

    report = check_clip(film(bodies, every(33, 48)))

    assert report["reasons"] == ["repeated_jumps"]
    assert report["signals"]["one_frame_jumps"]["frames"] == 8


def test_a_jump_away_and_a_slow_way_back_is_not_lost() -> None:
    # Away in 33 ms (1.08 body lengths, allowed 0.49), back after 200 ms (allowed 1.69).
    times, bodies, now = list[int](), list[Body](), 0
    for i in range(48):
        bodies.append(figure(1500) if i % 3 == 2 else figure())
        times.append(now)
        now += 200 if i % 3 == 2 else 33

    report = check_clip(film(bodies, times))

    assert report["reasons"] == ["repeated_jumps"]
    assert report["signals"]["one_frame_jumps"]["frames"] == 16


def test_a_side_view_does_not_halve_the_jump_to_somebody_seen_from_the_front() -> None:
    # The median has no right side to compare with, so it puts the frame half-way: twice 0.4 body
    # lengths, each allowed, instead of 0.8.
    hidden = [[] if i % 3 == 2 else ["right_shoulder", "right_hip"] for i in range(48)]
    bodies = [figure(1360) if i % 3 == 2 else figure() for i in range(48)]

    report = check_clip(film(bodies, every(33, 48), hidden))

    assert "repeated_jumps" in report["reasons"]


def test_a_stretched_body_hides_its_jump_and_only_its_height_shows_it() -> None:
    """A limit that stays: a move is divided by the larger size, and one wild ankle makes it 8 times
    as large. 1.08 body lengths become 0.13."""
    wild = figure(1500) | {"left_ankle": (500.0, figure()["left_knee"][1])}
    bodies = [wild if i % 3 == 2 else figure() for i in range(48)]

    report = check_clip(film(bodies, every(33, 48)))

    assert report["reasons"] == []
    height = report["signals"]["body_height_range"]
    assert height["value"] == 1
    # The shank is 1000 to 1010 px long instead of 123.
    assert height["before_smoothing"] == pytest.approx(1005 / 123, abs=0.05)


def test_a_body_that_turns_back_at_once_is_no_jump() -> None:
    # Half a body length to and fro every 40 ms, then the same after 100 ms: allowed 0.54 and 0.97.
    for ms, step in ((40, 250), (100, 470)):
        bodies = [figure(700 + step * (i % 2)) for i in range(40)]
        report = check_clip(film(bodies, every(ms, 40)))
        assert (report["reasons"], report["one_frame_jumps"]) == ([], []), ms


def test_a_body_fallen_into_one_point_is_not_made_readable_by_its_neighbours() -> None:
    point = dict.fromkeys(figure(), (960.0, 540.0))
    bodies = [point if i % 3 == 2 else figure() for i in range(48)]

    assert check_clip(film(bodies, every(33, 48)))["signals"]["readable"]["frames"] == 32


def test_a_side_view_that_changes_the_side_it_sees_is_one_body() -> None:
    far = [f"right_{j}" for j in ("shoulder", "hip")]
    near = [f"left_{j}" for j in ("shoulder", "hip")]
    hidden = [far if i < 20 else near for i in range(40)]

    assert "unexplained_jump" not in reasons(film([figure()] * 40, every(33, 40), hidden))


def test_a_size_change_is_unknown_when_only_the_trunk_is_seen() -> None:
    legs = [f"{side}_{joint}" for side in ("left", "right") for joint in ("knee", "ankle")]

    report = check_clip(film([figure()] * 40, every(33, 40), [legs] * 40))

    assert report["signals"]["largest_size_change"]["value"] is None
    assert report["signals"]["largest_move"]["value"] == 0
    assert report["reasons"] == ["leg_hidden"]


def test_only_absence_after_the_edge_is_leaving() -> None:
    def ends(x: float, lost: int) -> PoseSequence:
        return film([figure(x)] * 60 + [None] * lost, every(20, 60 + lost))

    inside = check_clip(ends(960, 26))
    assert "left_frame" not in inside["reasons"]
    report = check_clip(ends(1919, 26))
    assert (report["verdict"], report["reasons"], report["withhold"]) == (
        "leaves_or_enters",
        ["left_frame"],
        False,
    )
    assert report["signals"]["no_single_pose_at_end"]["value"] == 520
    assert reasons(ends(1919, 25)) == []  # 500 ms: a short gap


def test_the_edge_is_the_margin_of_the_contract() -> None:
    def ends(outermost: float) -> PoseSequence:
        body = figure(outermost * WIDTH - 5)  # the left joints stand 5 px to the right
        return film([body] * 60 + [None] * 26, every(20, 86))

    assert reasons(ends(0.9805)) == ["left_frame"]
    assert reasons(ends(0.9795)) == []


def test_several_people_after_the_last_pose_are_not_somebody_who_left() -> None:
    alone, two = [person(figure(1919))], [person(figure(1919))] * 2
    pose = sequence([alone] * 91 + [two] * 9, every(60, 100), width=WIDTH, height=HEIGHT)

    report = check_clip(pose)

    assert report["signals"]["no_single_pose_at_end"]["value"] == 540
    assert report["reasons"] == []


def test_a_side_that_is_drawn_shorter_does_not_make_the_body_smaller() -> None:
    body = figure(height=500)
    hip = body["right_hip"][1]
    for joint in ("shoulder", "knee", "ankle"):
        x, y = body[f"right_{joint}"]
        body[f"right_{joint}"] = (x, hip + (y - hip) / 2)

    report = check_clip(film([body] * 20, every(40, 20)))

    assert report["signals"]["body_height"]["value"] == pytest.approx(500, abs=0.01)


def test_a_long_absence_after_leaving_is_not_counted_as_lost_frames() -> None:
    bodies = [figure(1919)] * 40 + [None] * 160
    assert reasons(film(bodies, every(20, 200))) == ["left_frame"]
    assert reasons(film(bodies[::-1], every(20, 200))) == ["entered_frame"]
    lost_inside = [figure(960)] * 40 + [None] * 160
    assert reasons(film(lost_inside, every(20, 200))) == ["insufficient_coverage"]


def test_somebody_who_comes_back_may_be_somebody_else() -> None:
    bodies = [figure(1919)] * 60 + [None] * 30 + [figure(1919)] * 60

    report = check_clip(film(bodies, every(20, 150)))

    assert (report["verdict"], report["reasons"], report["withhold"]) == (
        "not_enough_evidence",
        ["long_gap"],
        True,
    )


def test_the_first_reason_in_the_stated_order_gives_the_verdict_and_all_are_listed() -> None:
    first, other = figure(300, 540, 220), figure(900, 540, 100)
    knee = [("left_knee",)] * 80

    times = [t + (700 if i >= 40 else 0) for i, t in enumerate(every(33, 80))]
    report = check_clip(film([first] * 40 + [other] * 40, times, knee))

    assert report["reasons"] == ["body_too_small", "leg_hidden", "long_gap"]
    assert report["verdict"] == "too_small"


# --- what must not matter -------------------------------------------------------------------------


def changed(pose: PoseSequence, move: Callable[[list[float]], list[float]]) -> PoseSequence:
    data = pose.model_dump(mode="json")
    for frame in data["frames"]:
        frame["landmarks"] = frame["landmarks"] and [move(row) for row in frame["landmarks"]]
    return PoseSequence.model_validate(data)


SCENES: dict[str, Callable[[], PoseSequence]] = {
    "kick": lambda: clip(kick),
    "another body": lambda: film(
        [figure(600, 540, 600)] * 20 + [figure(1400, 540, 330)] * 20, every(33, 40)
    ),
    "jerk": lambda: film([figure(600)] * 20 + [figure(1100)] * 20, every(33, 40)),
    "somebody else in every third frame": lambda: film(
        [figure(1400) if i % 3 == 1 else figure(600) for i in range(40)], every(33, 40)
    ),
}


@pytest.mark.parametrize("scene", SCENES)
def test_mirrored_and_upside_down_pictures_give_the_same_answer(scene: str) -> None:
    pose = SCENES[scene]()
    expected = check_clip(pose)
    for flip in (
        lambda row: [1 - row[0], *row[1:]],
        lambda row: [row[0], 1 - row[1], *row[2:]],
    ):
        again = check_clip(changed(pose, flip))
        assert (again["verdict"], again["reasons"]) == (expected["verdict"], expected["reasons"])
        assert again["signals"]["body_height"]["value"] == pytest.approx(
            expected["signals"]["body_height"]["value"], abs=0.01
        )


@pytest.mark.parametrize("scene", SCENES)
def test_the_answer_is_the_same_twice_and_played_backwards(scene: str) -> None:
    pose = SCENES[scene]()
    assert check_clip(pose) == check_clip(pose)
    data = pose.model_dump(mode="json")
    times = [f["pts_ms"] for f in data["frames"]]
    frames = list(reversed(data["frames"]))
    for i, frame in enumerate(frames):
        frame.update(index=i, pts_ms=times[-1] - times[len(times) - 1 - i])
        frame["source_pts_ms"] = frame["pts_ms"]
    backwards = PoseSequence.model_validate(data | {"frames": frames})

    assert check_clip(backwards)["reasons"] == check_clip(pose)["reasons"]


def test_the_same_places_in_half_the_time_are_judged_by_the_times() -> None:
    bodies = [figure(300 + 60 * i, height=300) for i in range(20)]  # 0.2 body lengths a frame

    assert reasons(film(bodies, every(33, 20))) == []
    fast = [figure(300 + 110 * i, height=300) for i in range(12)]  # 0.37 a frame
    assert reasons(film(fast, every(33, 12))) == []  # allowed: 0.49
    held = [body for body in fast for _ in range(4)]  # the same steps within 8 ms: allowed 0.31
    assert reasons(film(held, every(8, 48))) == ["unexplained_jump"]


# --- boundaries -----------------------------------------------------------------------------------


def test_the_limits_are_the_ones_written_before_the_first_run_and_the_one_of_version_1() -> None:
    [change] = CRITERIA["changes_after_first_run"]
    written = CRITERIA["limits"] | change["limits"]
    assert {k: v["value"] for k, v in written.items()} == LIMITS.as_dict()
    assert VERSION == change["version"] == 1


def test_the_verdicts_are_the_ones_written_before_the_first_run_and_one_more_reason() -> None:
    added = CRITERIA["changes_after_first_run"][0]["verdict"]
    written = [
        (v["verdict"], tuple(v["for"]), v["withhold"])
        for v in CRITERIA["verdicts_in_order_of_priority"]
    ]
    now = [
        (verdict, tuple(r for r in reasons if r != added["reason"]), withhold)
        for verdict, reasons, withhold in VERDICTS
    ]
    assert written == [*now, (CONSISTENT, (), False)]
    [place] = [v for v in VERDICTS if added["reason"] in v[1]]
    assert (place[0], place[1][-1], place[2]) == (
        added["verdict"],
        added["reason"],
        added["withhold"],
    )


def test_the_text_of_version_0_is_unchanged() -> None:
    before, _ = CRITERIA_TEXT.split(' "changes_after_first_run": [')
    first = before + ' "changes_after_first_run": []\n}\n'
    assert hashlib.sha256(first.encode()).hexdigest() == VERSION_0_CRITERIA


def test_the_share_of_repeated_jumps_is_the_one_that_makes_a_clip_a_wrong_one() -> None:
    video = json.loads(
        (EVIDENCE / "subject/prompt15-criteria-video.json").read_text(encoding="utf-8")
    )
    assert LIMITS.max_one_frame_jump_ratio == video["clip_truth"]["max_wrong_share"]


def test_the_shared_limits_are_the_ones_of_the_engine() -> None:
    pytest.importorskip("numpy")
    from app.modules.motion.phases import PhaseConfig

    engine = PhaseConfig()
    assert LIMITS.max_multiple_ratio == engine.max_multiple_ratio
    assert LIMITS.min_seen_ratio == LIMITS.min_leg_ratio == engine.min_phase_coverage


def test_only_the_selection_experiment_uses_it_and_it_needs_no_worker_library() -> None:
    app = Path(__file__).resolve().parents[2] / "app"
    users = [
        path.relative_to(app).as_posix()
        for path in app.rglob("*.py")
        if path.name != "subject_check.py" and "subject_check" in path.read_text(encoding="utf-8")
    ]
    # Only the stand-alone experiment of ADR-031, for its limits; nothing outside app/tools uses
    # that one either (test_subject_select_independent.py).
    assert users == ["tools/subject_select.py"]
    imported: set[str] = set()
    for node in ast.walk(ast.parse((app / "tools/subject_check.py").read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert not imported & {"numpy", "av", "cv2", "mediapipe"}
    assert not {m for m in imported if m.startswith("app.modules.motion")} - {
        "app.modules.motion.domain"
    }


# --- the 18 cases ---------------------------------------------------------------------------------


def test_every_case_is_drawn_and_has_a_neighbour_that_must_stay_accepted() -> None:
    assert set(subject_eval.SCENES) == set(MATRIX)
    for case in range(1, 19):
        items = [item for item in MATRIX.values() if item["case"] == case]
        assert any(i["role"] == "case" for i in items), case
        assert any(i["role"] == "neighbour" and i["truth"] == "honest" for i in items), case


@pytest.mark.parametrize("name", MATRIX)
def test_the_verdict_written_beforehand_at_every_frame_rate_and_with_both_feet(name: str) -> None:
    item = MATRIX[name]
    saved = json.loads((EVIDENCE / "subject/prompt15-synthetic.json").read_text(encoding="utf-8"))
    [saved_item] = [i for i in saved["items"] if i["item"] == name]
    for run in saved_item["runs"]:
        pose = subject_eval.build(subject_eval.SCENES[name], run["fps"], run["foot"])
        report = check_clip(pose)

        assert subject_eval.as_expected(CRITERIA, item, report), (run["fps"], run["foot"])
        assert [report[k] for k in ("verdict", "reasons", "withhold")] == [
            run[k] for k in ("verdict", "reasons", "withhold")
        ]
    grid = {(fps, foot) for fps in CRITERIA["grid"]["fps"] for foot in CRITERIA["grid"]["foot"]}
    assert {(run["fps"], run["foot"]) for run in saved_item["runs"]} == grid


def test_a_steadily_followed_wrong_person_is_the_same_sequence_as_the_right_one() -> None:
    scenes = subject_eval.SCENES
    wrong = subject_eval.build(scenes["wrong_person_all_clip"], 30, "right")

    assert wrong == subject_eval.build(scenes["walking"], 30, "right")
    assert check_clip(wrong)["identity"] == "not_checked"


def test_the_saved_numbers_belong_to_these_criteria_and_count_what_they_must() -> None:
    saved = json.loads((EVIDENCE / "subject/prompt15-synthetic.json").read_text(encoding="utf-8"))

    digest = hashlib.sha256(CRITERIA_TEXT.encode()).hexdigest()
    assert saved["criteria_sha256"] == digest
    counted = saved["summary"]["counted_as"]
    assert set(counted) == {"accepted", "known_limit", "undecidable", "withheld"}
    assert saved["earlier_honest_clips_withheld"] == []


@pytest.mark.parametrize(
    ("truth", "withhold", "role", "counted"),
    [
        ("honest", True, "neighbour", "false_rejection"),
        ("honest", False, "case", "accepted"),
        ("unsafe", False, "case", "wrong_acceptance"),
        ("unsafe", False, "limit", "known_limit"),
        ("unsafe", True, "limit", "withheld"),
        ("undecidable", True, "case", "undecidable"),
        ("undecidable", False, "case", "undecidable"),
    ],
)
def test_how_a_run_is_counted(truth: str, withhold: bool, role: str, counted: str) -> None:
    assert subject_eval.outcome(truth, withhold, role) == counted


def test_no_honest_clip_of_the_earlier_experiments_is_withheld() -> None:
    pytest.importorskip("numpy")
    path = EVIDENCE / "reliability/prompt14-fps-criteria.json"
    clips = subject_eval.earlier_honest_clips(json.loads(path.read_text(encoding="utf-8")))
    withheld = {name: check_clip(pose)["withhold"] for name, pose in clips}

    assert len(withheld) == 134
    assert [name for name, stop in withheld.items() if stop] == []


# --- the command ----------------------------------------------------------------------------------


@pytest.fixture
def result_file(tmp_path: Path) -> Path:
    pytest.importorskip("numpy")
    from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
    from app.modules.motion.analyze import analyze_clip

    pose = clip(kick)
    result = PoseMotionResult(
        session_id=None,
        clips=[ClipAnalysis(pose=pose, motion=analyze_clip(pose, dominant_foot=None))],
    )
    path = tmp_path / "result.json"
    path.write_text(result.model_dump_json(), encoding="utf-8")
    return path


def test_the_command_writes_the_report_and_prints_it(
    result_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "report.json"

    assert main([str(result_file), "--out", str(out)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == json.loads(out.read_text(encoding="utf-8"))
    assert (report["schema"], report["version"]) == ("arty.subject_check", 1)
    assert report["status"] == "experimental_not_approved"
    assert report["identity"] == "not_checked"
    assert set(report["not_checked"]) == {"identity", "camera_movement", "background", "kick"}
    assert report["limits"] == LIMITS.as_dict()
    assert [c["verdict"] for c in report["clips"]] == ["one_consistent_body"]
    assert str(tmp_path) not in json.dumps(report)
    assert main([str(result_file), "--out", str(out)]) == 0  # its own report is replaced


def test_a_refused_input_leaves_no_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad, out = tmp_path / "bad.json", tmp_path / "report.json"
    bad.write_text('{"contract": "arty.pose_motion"}', encoding="utf-8")
    earlier: dict[str, Any] = {"identity": 0, "not_checked": 0, "clips": []}
    out.write_text(json.dumps(earlier), encoding="utf-8")

    assert main([str(bad), "--out", str(out)]) == 2
    assert capsys.readouterr().err.startswith("refused: ")
    assert not out.exists()
    assert main([str(tmp_path / "missing.json")]) == 2


def test_the_report_never_replaces_another_file(tmp_path: Path) -> None:
    bad = tmp_path / "result.json"
    bad.write_text("{}", encoding="utf-8")

    assert main([str(bad), "--out", str(bad)]) == 2
    assert bad.read_text(encoding="utf-8") == "{}"
