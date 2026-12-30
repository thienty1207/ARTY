"""The drawn test videos of P14-22: is everybody where the truth file says? No model takes part.

The numbers expected here are worked out by hand from the criteria. What draws or reads a video
needs PyAV and NumPy and is skipped without them.
"""

import hashlib
import json
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from app.tools.subject_check import VERSION

from tests.support import select_work, subject_clips, subject_eval
from tests.support.pose_synthetic import landmarks, sequence
from tests.support.subject_clips import (
    CRITERIA,
    Clip,
    Placed,
    Rect,
    Reference,
    covered,
    layout,
    ping_pong,
    plan,
    reference_of,
    sha256_of_text,
    trunk,
    who_is_at,
)
from tests.unit.test_select_work import (
    SOURCE_CLIPS,
    Docker,
    clip_name,
    fake_repository,
    files_of,
    link,
    refused,
)

EVIDENCE = CRITERIA.parent
CRITERIA: dict[str, Any] = json.loads(
    (EVIDENCE / "prompt15-criteria-video.json").read_text(encoding="utf-8")
)
# Two made-up sources: a portrait one with a body of 1200 px, a landscape one with one of 400 px.
TALL = Reference(size=(1080, 1920), height_px=1200.0, box=Rect(200, 300, 600, 1350))
WIDE = Reference(size=(1280, 720), height_px=400.0, box=Rect(100, 200, 800, 460))
FIRST_CRITERIA = "63a50ac03058816af9c2f656dc52acfbe243fa85764a97a3b61453f4f9290358"
"""What the container logged before it loaded a model for the first time."""
REFERENCES = {"real_single_kick": TALL, "real_punt": WIDE}


def clips(**wanted: Any) -> list[Clip]:
    found = [
        clip
        for clip in plan(CRITERIA)
        if all(getattr(clip, name) == value for name, value in wanted.items())
    ]
    assert found
    return found


def placed(times: list[int], frames: int = 18, **wanted: Any) -> list[list[Placed]]:
    [clip] = clips(**wanted)
    result = layout(clip, REFERENCES, times, frames)
    assert result is not None
    return result


def test_the_plan_is_every_combination_of_the_criteria_once() -> None:
    every = plan(CRITERIA)
    assert len({clip.name for clip in every}) == len(every)
    count = {group: len(clips(group=group)) for group in CRITERIA["groups"]}
    # 2 sources x (2 canvases x 2 backgrounds x 7 sizes + 2 heights); and 2 pairs x 2 canvases x
    # 2 shares x 2 ratios x 4 motions x 2 sides, plus 2 ratios x 2 motions x 2 sides of a group.
    # Added later: 2 canvases x 2 ratios x 4 motions x 2 sides, and the same with one ratio.
    assert count == {"unchanged": 5, "distance": 60, "another_person": 136 + 48}
    assert len(clips(added=True)) == 48


def test_what_was_added_after_the_first_inference_changed_nothing_before_it() -> None:
    text = (EVIDENCE / "prompt15-criteria-video.json").read_bytes().replace(b"\r\n", b"\n")
    start = text.index(b',"added_after_first_inference"')
    first = text[:start] + b"}\n"
    assert hashlib.sha256(first).hexdigest() == FIRST_CRITERIA


def test_the_full_model_gets_the_subset_the_criteria_name() -> None:
    subset = [clip for clip in plan(CRITERIA) if clip.full_model]
    by_group = {g: sum(clip.group == g for clip in subset) for g in CRITERIA["groups"]}
    # 2 sources x 7 sizes; 2 pairs x 2 ratios x 4 motions, and 3 x 4 added later
    assert by_group == {"unchanged": 5, "distance": 14, "another_person": 16 + 12}
    assert {clip.canvas for clip in subset if clip.group != "unchanged"} == {(1920, 1080)}


def test_a_shrunk_picture_is_whole_centred_and_of_the_size_asked_for() -> None:
    [frame] = placed(
        [0], group="distance", performer="real_single_kick", canvas=(1920, 1080),
        background="plain", share=0.15,
    )  # fmt: skip
    # 0.15 x 1920 = 288 px of a body of 1200 px: 0.24 of the picture, 259 x 461 px.
    assert frame == [
        Placed("performer", "real_single_kick", 0, Rect(0, 0, 1080, 1920), Rect(830, 310, 259, 461))
    ]


def test_full_is_the_largest_size_that_fits_and_nothing_is_enlarged() -> None:
    def full(source: str, canvas: tuple[int, int]) -> Rect:
        [frame] = placed(
            [0], performer=source, canvas=canvas, background="plain", share="full",
            group="distance",
        )  # fmt: skip
        return frame[0].rect

    assert full("real_single_kick", (1080, 1920)) == Rect(0, 0, 1080, 1920)
    assert full("real_single_kick", (1920, 1080)) == Rect(656, 0, 608, 1080)
    assert full("real_punt", (1920, 1080)) == Rect(320, 180, 1280, 720)


def test_a_size_that_would_need_enlarging_is_left_out() -> None:
    [clip] = clips(
        group="distance", performer="real_punt", canvas=(1920, 1080), background="plain", share=0.3
    )
    # 0.3 x 1920 = 576 px of a body of 400 px.
    assert layout(clip, REFERENCES, [0], 1) is None


STILL = {
    "group": "another_person", "performer": "real_single_kick", "bystander": "real_punt",
    "canvas": (1920, 1080), "share": 0.18, "ratio": 1, "side": "right",
}  # fmt: skip


def test_the_performer_and_a_bystander_stand_where_the_criteria_say() -> None:
    frames = placed([0, 33, 67, 100], frames=97, motion="still", **STILL)
    # 0.18 x 1920 = 345.6 px. Performer: 0.288 of its box, 173 x 389, middle at 614.4, lower edge
    # at 1026. Bystander: 0.864 of its box, 691 x 397, middle at 1382.4. Its middle frame is 48.
    other = Placed("other", "real_punt", 48, WIDE.box, Rect(1037, 629, 691, 397))
    assert frames == [
        [other, Placed("performer", "real_single_kick", i, TALL.box, Rect(528, 637, 173, 389))]
        for i in range(4)
    ]


def test_left_is_the_mirrored_place_and_not_a_mirrored_picture() -> None:
    [right], [left] = (
        placed([0], motion="still", **{**STILL, "side": side}) for side in ("right", "left")
    )
    for a, b in zip(right, left, strict=True):
        assert (a.crop, a.rect.y, a.rect.width) == (b.crop, b.rect.y, b.rect.width)
        assert abs((a.rect.x + a.rect.width / 2) + (b.rect.x + b.rect.width / 2) - 1920) <= 1


def test_somebody_who_passes_moves_by_the_time_and_goes_in_front() -> None:
    times = [0, 100, 500, 1000]
    frames = placed(times, frames=97, motion="passing", **STILL)
    assert [[p.who for p in frame] for frame in frames] == [["performer", "other"]] * 4
    xs = [frame[1].rect.x for frame in frames]
    # 1.5 x 345.6 px a second to the left, from 1037.
    assert xs == [1037, 985, 778, 518]
    # The performer's picture is 528..701: at 1000 ms the other one covers all of it.
    assert [round(covered(frame, "performer") or 0.0, 2) for frame in frames] == [0, 0, 0, 1]
    assert [frame[1].frame for frame in frames] == [0, 1, 2, 3]


def test_who_is_there_when_the_performer_leaves() -> None:
    def who(motion: str) -> list[list[str]]:
        return [[p.who for p in f] for f in placed([0, 33, 67, 100], motion=motion, **STILL)]

    assert who("takeover") == [["performer"]] * 2 + [["other"]] * 2
    assert who("stays") == [["other", "performer"]] * 2 + [["other"]] * 2


def test_a_point_belongs_to_the_uppermost_picture() -> None:
    whole = Rect(0, 0, 10, 10)
    frame = [
        Placed("other", "b", 0, whole, Rect(0, 0, 100, 100)),
        Placed("performer", "a", 0, whole, Rect(50, 0, 100, 100)),
    ]
    points = [(49.9, 5), (50, 5), (149, 99), (150, 5), (10, 100), (-1, 5)]
    assert [who_is_at(frame, x, y) for x, y in points] == [
        "other", "performer", "performer", "neither", "neither", "neither",
    ]  # fmt: skip
    assert covered(frame, "other") == 0.5
    assert covered(frame, "performer") == 0.0
    assert covered(frame[:1], "performer") is None


def test_a_clip_played_forwards_and_backwards_never_jumps() -> None:
    frames = [ping_pong(i, 4) for i in range(9)]
    assert frames == [0, 1, 2, 3, 2, 1, 0, 1, 2]
    assert all(abs(a - b) == 1 for a, b in pairwise(frames))
    assert [ping_pong(i, 1) for i in range(3)] == [0, 0, 0]


def test_the_reference_is_the_body_of_all_frames_and_a_margin() -> None:
    # A body of 500 px: trunk 144, thigh 122.5, shank 123 (the shares of the check's criteria).
    levels = {"shoulder": 200.0, "hip": 344.0, "knee": 466.5, "ankle": 589.5}

    def at(x: float) -> list[Any]:
        body = {
            f"{side}_{joint}": (x, y) for side in ("left", "right") for joint, y in levels.items()
        }
        return [landmarks(body, 1280, 720)]

    pose = sequence([at(600.0), at(700.0), []], [0, 33, 67])
    found = reference_of(pose, 0.15)
    assert found is not None
    assert found.size == (1280, 720)
    assert found.height_px == pytest.approx(500, abs=0.1)
    # 75 px around 600..700 x 200..589.5; the unseen points lie at 640, 360.
    box = (found.box.x, found.box.y, found.box.width, found.box.height)
    assert box == pytest.approx((525, 125, 250, 540), abs=2)
    assert trunk(pose.frames[1], (1280, 720)) == pytest.approx((700, 272), abs=0.1)
    assert trunk(pose.frames[2], (1280, 720)) is None
    assert reference_of(sequence([[], []], [0, 33]), 0.15) is None


# ---- counting ------------------------------------------------------------------------------------

WHOLE = Rect(0, 0, 100, 100)
NEAR_LEFT = Placed("performer", "a", 0, WHOLE, Rect(0, 0, 500, 720))
NEAR_RIGHT = Placed("other", "b", 0, WHOLE, Rect(700, 0, 500, 720))


def body(x: float) -> list[Any]:
    levels = {"shoulder": 200.0, "hip": 344.0, "knee": 466.5, "ankle": 589.5}
    points = {
        f"{side}_{joint}": (x, y) for side in ("left", "right") for joint, y in levels.items()
    }
    return landmarks(points, 1280, 720)


def test_every_frame_is_counted_once_and_somebody_unnamed_is_nobody() -> None:
    a, b, between = body(250), body(900), body(600)
    people = [[a], [a], [between], [a], [b], [b], [a, b], [], [b], [a]]
    pose = sequence(people, [33 * i for i in range(10)])
    frames = [[NEAR_LEFT, NEAR_RIGHT]] * 9 + [[NEAR_RIGHT]]
    row = subject_eval.on_whom(pose, frames, 0.1)
    assert (row["frames"], row["one_pose"], row["several"], row["no_pose"]) == (10, 8, 1, 1)
    assert row["on"] == {"performer": 3, "other": 3, "neither": 2}  # the last one: nobody is there
    assert row["switches"] == 1  # a b b .. b: the ones between and beside do not count
    assert row["truth"] == "wrong"
    assert row["performer_shown"] == 9
    assert row["one_pose_on_other_while_shown"] == 3
    assert row["steadily_on_other_while_shown"] is None  # not shown in every frame


def test_one_frame_in_ten_elsewhere_is_still_the_right_person_and_two_are_not() -> None:
    def truth(wrong: int) -> str:
        pose = sequence(
            [[body(900 if i < wrong else 250)] for i in range(10)], list(range(0, 330, 33))
        )
        return subject_eval.on_whom(pose, [[NEAR_LEFT, NEAR_RIGHT]] * 10, 0.1)["truth"]

    assert [truth(n) for n in (0, 1, 2, 10)] == ["right", "right", "wrong", "wrong"]
    empty = sequence([[], [body(1), body(2)]], [0, 33])
    assert subject_eval.on_whom(empty, [[NEAR_LEFT]] * 2, 0.1)["truth"] == "empty"


def test_steadily_on_the_wrong_one_needs_most_frames() -> None:
    def steadily(one_pose: int, on_other: int) -> bool | None:
        people = [[body(900 if i < on_other else 250)] if i < one_pose else [] for i in range(20)]
        pose = sequence(people, [33 * i for i in range(20)])
        row = subject_eval.on_whom(pose, [[NEAR_LEFT, NEAR_RIGHT]] * 20, 0.1)
        return row["steadily_on_other_while_shown"]

    assert [steadily(*n) for n in ((20, 20), (20, 18), (20, 17), (12, 12), (11, 11), (0, 0))] == [
        True, True, False, True, False, False,
    ]  # fmt: skip
    # Half covered or more: the performer is not shown.
    hiding = Placed("other", "b", 0, WHOLE, Rect(250, 0, 950, 720))
    pose = sequence([[body(900)]] * 20, [33 * i for i in range(20)])
    row = subject_eval.on_whom(pose, [[NEAR_LEFT, hiding]] * 20, 0.1)
    assert (row["performer_shown"], row["steadily_on_other_while_shown"]) == (0, None)


def trial(truth: str, withhold: bool, measurements: int, **more: Any) -> dict[str, Any]:
    return {
        "group": "another_person", "truth": truth, "frames": 10, "one_pose": 8, "several": 1,
        "no_pose": 1, "on": {"performer": 5, "other": 2, "neither": 1}, "switches": 2,
        "performer_shown": 9, "one_pose_on_other_while_shown": 2, "large_enough": True,
        "steadily_on_other_while_shown": truth == "wrong", "engine_measurements": measurements,
        "verdict": "hidden" if withhold else "one_consistent_body", "withhold": withhold, **more,
    }  # fmt: skip


def test_every_rate_is_two_counts_and_nothing_over_nothing_is_null() -> None:
    rows = [
        trial("wrong", False, 5),
        trial("wrong", True, 5),
        trial("wrong", False, 0),
        trial("right", True, 5, verdict="not_enough_evidence"),
        trial("empty", True, 0, verdict="not_enough_landmarks"),
    ]
    rates = subject_eval.video_rates(rows)
    counts = {name: rate["counts"] for name, rate in rates.items()}
    assert counts == {
        "correct_subject_frames": [25, 40],
        "correct_subject_clips": [1, 4],
        "wrong_accepted_today": [2, 3],
        "wrong_accepted_with_check": [1, 3],
        "wrong_not_withheld_by_check": [2, 3],
        "rejected": [3, 5],
        "false_rejection": [0, 0],
        "small_withheld": [0, 0],
        "right_withheld_beside_another": [1, 1],
        "unknown": [2, 5],
        "coverage": [40, 50],
        "clips_with_a_switch": [5, 5],
        "one_pose_wrong_person_frames": [10, 45],
        "one_pose_wrong_person_clips": [3, 5],
        "one_pose_wrong_person_accepted_today": [2, 3],
        "one_pose_wrong_person_accepted_with_check": [1, 3],
    }
    assert rates["false_rejection"]["rate"] is None
    assert rates["wrong_accepted_with_check"]["rate"] == 0.3333


def test_a_false_rejection_is_one_of_a_body_alone_and_large_enough() -> None:
    alone = {"group": "distance"}
    rates = subject_eval.video_rates(
        [
            trial("right", True, 5, **alone),
            trial("right", False, 5, **alone),
            trial("right", True, 5, **alone, large_enough=False),
            trial("empty", True, 0, **alone),
        ]
    )
    assert rates["false_rejection"]["counts"] == [1, 2]
    assert rates["small_withheld"]["counts"] == [1, 1]
    assert rates["right_withheld_beside_another"]["counts"] == [0, 0]


def test_angles_of_a_shrunk_body_do_not_move_and_of_a_bent_one_do() -> None:
    pytest.importorskip("numpy")
    straight = sequence([[body(250)]] * 4, [0, 33, 67, 100])
    # Half the size in a larger picture, and the right knee bent by 90 and the trunk by 45 degrees.
    levels = {"shoulder": 460.0, "hip": 532.0, "knee": 593.25, "ankle": 654.75}
    points = {
        f"{side}_{joint}": (765.0, y) for side in ("left", "right") for joint, y in levels.items()
    }
    bent = {
        **points,
        "right_ankle": (765 + 61.5, 593.25),
        "left_shoulder": (765 + 72.0, 460.0),
        "right_shoulder": (765 + 72.0, 460.0),
    }
    small, crooked = ([landmarks(who, 2560, 1440)] for who in (points, bent))
    pose = sequence([small, small, [], crooked], [0, 33, 67, 100], width=2560, height=1440)
    moved = subject_eval.angle_changes(pose, straight, [True, True, False, False])
    assert set(moved) == {"knee", "hip", "trunk_lean"}
    assert moved["knee"]["frames"] == [4, 8]  # two legs, two of four frames
    assert moved["knee"]["changes"] == pytest.approx([0] * 4, abs=0.1)
    assert moved["trunk_lean"]["frames"] == [2, 4]
    moved = subject_eval.angle_changes(pose, straight, [False, False, True, True])
    assert sorted(moved["knee"]["changes"]) == pytest.approx([0, 90], abs=0.1)
    assert moved["hip"]["changes"] == pytest.approx([45, 45], abs=0.1)
    assert moved["trunk_lean"]["changes"] == pytest.approx([45], abs=0.1)


def test_the_same_place_is_within_a_quarter_of_the_drawn_body() -> None:
    # The source's trunk is at (250, 272). Cut from x = 200 and drawn at half the size from
    # (1000, 100) it is at (1025, 236); a body of 389.5 px is then 194.75 px and a quarter 48.7 px.
    original = sequence([[body(250)]] * 3, [0, 33, 67])
    place = Placed("performer", "a", 0, Rect(200, 0, 600, 720), Rect(1000, 100, 300, 360))
    longer = Placed("other", "b", 90, WHOLE, Rect(0, 0, 100, 100))  # a frame only its own clip has

    def seen(x: float) -> list[Any]:
        ys = {"shoulder": 200.0, "hip": 272.0}
        points = {
            f"{side}_{joint}": (x, y) for side in ("left", "right") for joint, y in ys.items()
        }
        return landmarks(points, 1920, 1080)

    pose = sequence([[seen(1070)], [seen(1078)], []], [0, 33, 67], width=1920, height=1080)
    assert subject_eval.at_reference(pose, [[longer, place]] * 3, original, 389.5) == [
        True,
        False,
        False,
    ]


def test_the_middle_and_the_95th_percentile() -> None:
    assert subject_eval.spread([]) == {"median_deg": None, "p95_deg": None, "n": 0}
    # Nearest rank: the 19th of 20.
    values = [float(v) for v in range(20, 0, -1)]
    assert subject_eval.spread(values) == {"median_deg": 10.5, "p95_deg": 19.0, "n": 20}


def test_the_saved_numbers_belong_to_the_criteria_and_add_up() -> None:
    saved = json.loads((EVIDENCE / "prompt15-video.json").read_text(encoding="utf-8"))
    criteria = sha256_of_text(EVIDENCE / "prompt15-criteria-video.json")
    starts = [one["criteria_sha256"] for one in saved["container_log"] if one["event"] == "start"]
    assert saved["criteria_sha256"] == starts[-1] == criteria
    assert saved["container_log"][0]["poses_so_far"] == 0
    assert starts[0] == FIRST_CRITERIA
    assert saved["check"]["version"] == VERSION
    for row in [*saved["unchanged"], *saved["clips"]]:
        elsewhere, one = row["one_frame_jumps"]
        assert one == row["one_pose"]
        assert ("repeated_jumps" in row["reasons"]) == (elsewhere > 0.1 * one), row["clip"]
    # Nothing planned is missing without being named.
    lite = [row["clip"] for row in saved["clips"] if row["model"] == "lite"]
    drawn = {clip.name for clip in plan(CRITERIA) if clip.group != "unchanged"}
    assert set(lite) | set(saved["left_out_because_of_their_size"]) == drawn
    assert len(lite) + len(saved["left_out_because_of_their_size"]) == len(drawn)
    # The rates are those of the rows, and every clip is in exactly one of them.
    assert sum(one["clips"] for one in saved["rates"].values()) == len(saved["clips"])
    for name, rate in saved["rates"].items():
        model, performer, what = name.split(", ", 2)
        rows = [
            row
            for row in saved["clips"]
            if (row["model"], row["performer"]) == (model, performer)
            and (row["group"] == "distance") == (what == "distance")
            and row["added"] == what.endswith("added later")
        ]
        assert rate == {
            "clips": len(rows),
            "switches": sum(row["switches"] for row in rows),
            **subject_eval.video_rates(rows),
        }
    assert saved["another_person_by_size_and_motion"] == subject_eval.by_size_and_motion(
        saved["clips"]
    )


def test_a_recount_starts_no_container(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out/log.jsonl").write_text('{"event": "end"}\n', encoding="utf-8")
    started: list[Path] = []
    monkeypatch.setattr(subject_eval.subject_clips, "run_container", started.append)
    monkeypatch.setattr(subject_eval, "evaluate_videos", lambda *_: {"clips": []})

    report = subject_eval.video_report(tmp_path, recount=True)

    assert (started, report["container_log"]) == ([], [{"event": "end"}])
    subject_eval.video_report(tmp_path)
    assert started == [tmp_path]


# ---- drawing: PyAV and NumPy ---------------------------------------------------------------------

RED, BLUE, GREEN = (200, 30, 30), (30, 30, 200), (30, 180, 30)


def source_file(
    path: Path, size: tuple[int, int], box: Rect, colours: Any, times: list[int]
) -> Path:
    """Outside of ``box`` green; inside it the colour of that frame."""
    av, np = pytest.importorskip("av"), pytest.importorskip("numpy")
    with av.open(str(path), "w") as out:
        stream = out.add_stream("libx264", rate=30, options={"crf": "10"})
        context = stream.codec_context
        context.width, context.height, context.pix_fmt = *size, "yuv420p"
        context.time_base = Fraction(1, 1000)
        for i, ms in enumerate(times):
            image = np.full((size[1], size[0], 3), GREEN, np.uint8)
            image[box.y : box.y + box.height, box.x : box.x + box.width] = colours(i)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = ms, Fraction(1, 1000)
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return path


def near(pixel: Any, colour: tuple[int, int, int]) -> bool:
    return all(abs(int(a) - b) <= 12 for a, b in zip(pixel, colour, strict=True))


@pytest.mark.parametrize("motion", ["still", "passing", "takeover", "stays"])
def test_the_pixels_are_where_the_truth_says_and_the_times_stay(
    tmp_path: Path, motion: str
) -> None:
    pytest.importorskip("av")
    pytest.importorskip("numpy")
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource

    from tests.support.subject_clips import draw

    times = [0, 33, 67, 167, 200, 267]  # not a constant rate
    files = {
        "real_single_kick": source_file(
            tmp_path / "a.mp4", TALL.size, TALL.box, lambda _i: RED, times
        ),
        "real_punt": source_file(
            tmp_path / "b.mp4", WIDE.size, WIDE.box, lambda _i: BLUE, [0, 33, 67]
        ),
    }
    [clip] = clips(**{**STILL, "motion": motion})
    frames = layout(clip, REFERENCES, times, 3)
    assert frames is not None
    out = tmp_path / "drawn.mp4"
    draw(frames, clip, files, out, times)

    source = PyAVFrameSource(out)
    try:
        shown = list(source.frames())
    finally:
        source.close()
    assert source.display_size == (1920, 1080)
    assert [f.source_pts_ms for f in shown] == times
    # Middles of the two pictures, worked out above, and a corner where nobody is.
    for i, (ms, picture) in enumerate(zip(times, shown, strict=True)):
        image = picture.image
        performer = near(image[831, 614], RED)
        x = 1382 - (round(1.5 * 345.6 * ms / 1000) if motion == "passing" else 0)
        other = near(image[827, x], BLUE)
        assert performer == (motion in ("still", "passing") or i < 3)
        assert other == (motion != "takeover" or i >= 3)
        assert near(image[20, 20], (118, 118, 118))
        # Just inside and just outside of the performer's rectangle 528..701 x 637..1026.
        if performer:
            assert near(image[831, 533], RED) and near(image[642, 614], RED)
            assert near(image[831, 522], (118,) * 3) and near(image[630, 614], (118,) * 3)


def test_the_blurred_background_keeps_colours_and_no_shape(tmp_path: Path) -> None:
    np = pytest.importorskip("numpy")
    from tests.support.subject_clips import blurred

    image = np.zeros((720, 1280, 3), np.uint8)
    image[:, 640:] = 200
    result = blurred(image, (1920, 1080))
    assert result.shape == (1080, 1920, 3)
    assert abs(int(result[500, 10, 0])) <= 1 and abs(int(result[500, 1900, 0]) - 200) <= 1
    steps = np.abs(np.diff(result[500, :, 0].astype(int)))
    assert steps.max() <= 1  # 200 over a cell of 240 px: no edge


def test_only_the_place_is_drawn_not_the_rest_of_a_cut_source(tmp_path: Path) -> None:
    pytest.importorskip("av")
    pytest.importorskip("numpy")
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource

    from tests.support.subject_clips import draw

    file = source_file(tmp_path / "a.mp4", TALL.size, TALL.box, lambda _i: RED, [0, 33])
    [clip] = clips(
        group="distance", performer="real_single_kick", canvas=(1920, 1080),
        background="plain", share=0.15,
    )  # fmt: skip
    frames = layout(clip, REFERENCES, [0, 33], 0)
    assert frames is not None
    out = tmp_path / "drawn.mp4"
    draw(frames, clip, {"real_single_kick": file}, out, [0, 33])
    source = PyAVFrameSource(out)
    try:
        image = next(source.frames()).image
    finally:
        source.close()
    # The whole source at 0.24: its box is 48..192 x 72..396 px, from 830, 310 on.
    assert near(image[540, 950], RED)
    assert near(image[540, 850], GREEN) and near(image[330, 950], GREEN)
    assert near(image[540, 815], (118,) * 3)


# ---- what the container of the licensed clips gets, and what it may write over -------------------


@pytest.fixture
def docker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Docker:
    fake_repository(tmp_path, monkeypatch)
    return Docker(monkeypatch)


def test_the_recorded_clips_are_copied_and_the_run_can_be_resumed(
    tmp_path: Path, docker: Docker
) -> None:
    work = tmp_path / "work"

    subject_clips.run_container(work)
    (work / "out/kept.json").write_text("{}", encoding="utf-8")
    subject_clips.run_container(work)

    assert len(docker.commands) == 2
    assert files_of(work / "clips") == {clip_name(s): s.encode() for s in SOURCE_CLIPS}
    assert (work / "out/kept.json").is_file()


def test_a_folder_that_holds_other_files_loses_nothing(tmp_path: Path, docker: Docker) -> None:
    kept = tmp_path / "home/in/thesis.txt"
    kept.parent.mkdir(parents=True)
    kept.write_text("mine", encoding="utf-8")

    with pytest.raises(select_work.WorkError, match="did not make"):
        subject_clips.run_container(tmp_path / "home")

    assert kept.read_text(encoding="utf-8") == "mine"
    assert docker.commands == []


def test_a_protected_folder_is_not_taken(tmp_path: Path, docker: Docker) -> None:
    with pytest.raises(select_work.WorkError, match="protected"):
        subject_clips.run_container(tmp_path / "arty-private" / "work")

    assert not (tmp_path / "arty-private").exists()
    assert docker.commands == []


def test_a_source_clip_that_is_not_the_recorded_one_is_not_run(
    tmp_path: Path, docker: Docker
) -> None:
    other = subject_clips.ROOT / "tests/fixtures/pose/generated" / clip_name("two-people")
    other.write_bytes(b"somebody filmed this")

    with pytest.raises(select_work.WorkError, match=r"dataset\.json"):
        subject_clips.run_container(tmp_path / "work")

    assert docker.commands == []


def test_a_clip_that_lies_in_work_and_is_another_one_is_not_run(
    tmp_path: Path, docker: Docker
) -> None:
    work = tmp_path / "work"
    subject_clips.run_container(work)
    other = work / "clips" / clip_name("punt")
    other.write_bytes(b"somebody filmed this")

    with pytest.raises(select_work.WorkError, match="another file"):
        subject_clips.run_container(work)

    assert len(docker.commands) == 1
    assert other.read_bytes() == b"somebody filmed this"


@pytest.mark.parametrize("folder", ["in", "clips", "models", "out"])
def test_a_folder_of_work_that_is_a_link_gets_nothing(
    tmp_path: Path, docker: Docker, folder: str
) -> None:
    work, away = tmp_path / "work", tmp_path / "away"
    select_work.start(work)
    away.mkdir()
    link(work / folder, away)

    with pytest.raises(select_work.WorkError, match="link"):
        subject_clips.run_container(work)

    assert docker.commands == []
    assert files_of(away) == {}


def test_the_command_says_why_it_takes_no_folder(
    tmp_path: Path, docker: Docker, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "home").mkdir()
    (tmp_path / "home/thesis.txt").write_text("mine", encoding="utf-8")
    argv = ["--work", str(tmp_path / "home"), "--out", str(tmp_path / "report.json")]

    refused(lambda: subject_eval.main(argv))

    assert "did not make" in capsys.readouterr().err
    assert docker.commands == []


@pytest.mark.parametrize("given", ["--work", "--recount", "--out", "--criteria"])
def test_the_report_takes_no_protected_folder(tmp_path: Path, docker: Docker, given: str) -> None:
    private = tmp_path / "arty-private"
    out = private / "report.json" if given == "--out" else tmp_path / "report.json"
    work = private / "work" if given in ("--work", "--recount") else tmp_path / "work"
    argv = ["--work", str(work), "--out", str(out)]
    if given == "--recount":
        argv.append("--recount")
    if given == "--criteria":
        argv = ["--criteria", str(private / "criteria.json"), "--out", str(out)]

    refused(lambda: subject_eval.main(argv))

    assert docker.commands == []
    assert not private.exists()


@pytest.mark.parametrize("kind", ["--criteria", "--work"])
@pytest.mark.parametrize("name", ["report.json", "no-such-folder/report.json"])
def test_the_report_is_refused_before_the_run_when_it_cannot_be_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, name: str
) -> None:
    (tmp_path / "report.json").write_text("the evidence", encoding="utf-8")
    ran: list[str] = []
    for tool in ("video_report", "evaluate"):
        monkeypatch.setattr(subject_eval, tool, lambda *_, **__: ran.append("ran") or {})

    refused(lambda: subject_eval.main([kind, str(tmp_path / "c"), "--out", str(tmp_path / name)]))

    assert ran == []
    assert (tmp_path / "report.json").read_text(encoding="utf-8") == "the evidence"


def test_a_new_report_is_written_as_before(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subject_eval, "video_report", lambda *_, **__: {"a": 1, "clips": [{}]})
    out = tmp_path / "report.json"

    assert subject_eval.main(["--work", str(tmp_path), "--out", str(out)]) == 0

    assert out.read_bytes() == b'{\n "a": 1,\n "clips": [\n  {}\n ]\n}\n'
