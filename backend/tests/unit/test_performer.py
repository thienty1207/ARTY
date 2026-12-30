"""The match of one pose to one mark and the counts of sections 4 and 5 of
prompt16-performer-contract.md. Expected numbers are counted by hand from the points and the marks
that each test writes down. Standard library and Pydantic only, without NumPy."""

import json
import os
import random
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.domain import PoseFrame
from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT
from app.tools import performer
from app.tools.performer import Clip, Judged, match, measure, outcome, report

from tests.support import performer_eval

EVIDENCE = (
    Path(
        os.environ.get(
            "ARTY_EVIDENCE", Path(__file__).resolve().parents[3] / "tests/evidence/SPEC-003"
        )
    )
    / "subject"
)
SQUARE = (1000, 1000)
SIDES = [f"{side}_{j}" for j in ("shoulder", "hip", "knee", "ankle") for side in ("left", "right")]
JOINTS = [*SIDES, "left_elbow", "right_elbow", "left_wrist", "right_wrist"]
OTHERS = [name for name in INDEX if name not in JOINTS]


@dataclass(frozen=True)
class Box:
    left: float
    top: float
    right: float
    bottom: float


@dataclass(frozen=True)
class Mark:
    state: str = "visible"
    box: Box | None = None
    uncertainty_px: float | None = 0.0
    overlapped: bool | None = False
    time_ms: int = 0


BOX = Box(0.25, 0.25, 0.5, 0.75)  # of 1000 x 1000: x 250 to 500, y 250 to 750


def _frame(points: dict[str, tuple[float, float]], unusable: tuple[str, ...] = ()) -> PoseFrame:
    """Points in shares of the picture; every other landmark is missing."""
    rows: list[list[float | None]] = [[None] * 5 for _ in range(LANDMARK_COUNT)]
    for name, (x, y) in points.items():
        rows[INDEX[name]] = [x, y, 0.0, 0.9, 0.9]
    flagged = {"low_visibility": [INDEX[name] for name in unusable]} if unusable else {}
    return PoseFrame.model_validate(
        {"index": 0, "source_pts_ms": 0, "pts_ms": 0, "status": "pose", "poses_detected": 1}
        | {"landmarks": rows, "unusable": flagged}
    )


def _empty(status: str, count: int) -> PoseFrame:
    return PoseFrame.model_validate(
        {"index": 0, "source_pts_ms": 0, "pts_ms": 0, "status": status, "poses_detected": count}
    )


def _column(names: list[str], x: float, top: float, bottom: float) -> dict[str, Any]:
    """The landmarks one below the other, evenly from ``top`` to ``bottom``."""
    step = (bottom - top) / (len(names) - 1)
    return {name: (x, top + i * step) for i, name in enumerate(names)}


INSIDE = _column(JOINTS, 0.4, 0.3, 0.7)  # 12 joints, 400 of the 500 px of the box
AWAY = _column(JOINTS, 0.8, 0.3, 0.7)


def _outcome(points: dict[str, Any], mark: Mark | None = None, **more: Any) -> str:
    return outcome(mark or Mark(box=BOX), _frame(points, **more), SQUARE)


# One frame


def test_what_the_label_and_the_engine_say_gives_the_outcome() -> None:
    """The table of section 4, line by line."""
    one, none, two = _frame(AWAY), _empty("no_pose", 0), _empty("multiple_people", 2)
    seen = Mark(box=BOX)
    table = [
        (Mark("unknown"), one, "unknown"),
        (Mark("unknown"), None, "unknown"),
        (seen, None, "without_frame"),
        (Mark("hidden"), None, "without_frame"),
        (seen, none, "lost"),
        (seen, two, "several"),
        (seen, _frame(INSIDE), "correct"),
        (seen, one, "wrong"),
        (Mark("hidden"), none, "rightly_empty"),
        (Mark("outside"), none, "rightly_empty"),
        (Mark("hidden"), two, "several"),
        (Mark("outside"), two, "several"),
        (Mark("hidden"), one, "wrong_while_absent"),
        (Mark("outside"), one, "wrong_while_absent"),
    ]
    for mark, frame, expected in table:
        assert outcome(mark, frame, SQUARE) == expected, (mark.state, frame and frame.status)


def test_nearly_all_landmarks_have_to_agree() -> None:
    def out(count: int) -> dict[str, Any]:
        return INSIDE | {name: AWAY[name] for name in JOINTS[-count:]}

    assert _outcome(out(1)) == "correct"  # 11 of 12 inside: 0.917
    assert _outcome(out(2)) == "undecided"  # 10 of 12: 0.833
    assert _outcome(out(11)) == "undecided"  # 1 of 12: 0.083
    assert _outcome(AWAY) == "wrong"
    all_away = AWAY | dict.fromkeys(OTHERS, (0.8, 0.5))
    assert _outcome(all_away | {OTHERS[0]: (0.4, 0.5)}) == "wrong"  # 1 of 33: 0.03
    assert _outcome(all_away | {n: (0.4, 0.5) for n in OTHERS[:2]}) == "undecided"  # 0.06


def test_somebody_else_in_the_box_rules_out_correct_but_not_wrong() -> None:
    shared = Mark(box=BOX, overlapped=True)
    assert _outcome(INSIDE, shared) == "undecided"
    assert _outcome(AWAY, shared) == "wrong"


def test_a_small_person_in_the_box_is_not_taken_for_the_performer() -> None:
    """The box is 500 px high; the landmarks have to span 0.45 of it, which is 225 px."""
    assert _outcome(_column(JOINTS, 0.4, 0.3, 0.526)) == "correct"
    assert _outcome(_column(JOINTS, 0.4, 0.3, 0.524)) == "undecided"
    # A body that lies is measured along the box too: 500 px wide and 100 px high.
    lying = Mark(box=Box(0.25, 0.4, 0.75, 0.5))
    flat = {name: (y, x + 0.05) for name, (x, y) in INSIDE.items()}
    assert _outcome(flat, lying) == "correct"


def _person(stature: float, *, arms_up: bool = False) -> dict[str, tuple[float, float]]:
    """A standing body, ``stature`` px of the 1000 x 1000 picture, soles at y 780. Ankles are 0.04
    and shoulders 0.82 of it above the soles, raised wrists 1.12."""
    high = {"ankle": 0.04, "knee": 0.285, "hip": 0.53, "shoulder": 0.82}
    high |= {"elbow": 1.0, "wrist": 1.12} if arms_up else {"elbow": 0.63, "wrist": 0.485}
    return {
        f"{side}_{joint}": (0.5 + way * stature / 20_000, (780 - share * stature) / 1000)
        for joint, share in high.items()
        for side, way in (("left", 1), ("right", -1))
    }


def test_how_small_another_person_passes_depends_on_the_box_and_on_the_posture() -> None:
    """A known limit and no wish: the span is held against the box, whoever fills it."""
    standing = Mark(box=Box(0.4, 0.3, 0.6, 0.8), uncertainty_px=2)  # 500 px high
    crouched = Mark(box=Box(0.4, 0.5, 0.6, 0.8), uncertainty_px=2)  # 300 px high
    assert _outcome(_person(250), standing) == "undecided"  # 0.78 x 250 = 195 of 500 px
    assert _outcome(_person(210), standing) == "undecided"
    assert _outcome(_person(210, arms_up=True), standing) == "correct"  # 1.08 x 210 = 227 px
    assert _outcome(_person(180), standing) == "undecided"
    assert _outcome(_person(180), crouched) == "correct"  # 0.78 x 180 = 140 of 300 px
    limits = {d["metric"]: d["limit"] for d in performer.DEFINITIONS[2:]}
    said = limits["correct_subject_tracking"]
    assert "longer side of the box" in said and "posture" in said


def test_too_few_joints_decide_nothing() -> None:
    six, five = (_column(SIDES[:n], 0.4, 0.3, 0.7) for n in (6, 5))
    assert _outcome(six) == "correct"
    assert _outcome(five) == "undecided"
    assert _outcome({n: (0.8, y) for n, (_, y) in five.items()}) == "undecided"
    # A face, fingers and toes are many landmarks, but no body.
    assert _outcome(five | dict.fromkeys(OTHERS, (0.4, 0.5))) == "undecided"
    assert _outcome({}) == "undecided"


def test_what_is_unusable_or_out_of_the_picture_is_no_evidence() -> None:
    joints = JOINTS[:7]
    away = {name: (0.8, 0.5) for name in JOINTS[7:]}
    seven = _column(joints, 0.4, 0.3, 0.7)
    assert _outcome(seven | away) == "undecided"
    assert _outcome(seven | away, unusable=tuple(away)) == "correct"
    assert _outcome(seven | dict.fromkeys(away, (1.02, 0.5))) == "correct"
    beyond = {name: (-0.01, 0.5) for name in JOINTS}
    assert _outcome(beyond) == "undecided"  # not wrong: nothing was seen


def test_the_uncertainty_counts_in_pixels_on_every_side() -> None:
    """2000 x 1000: 20 px are 0.01 of the width and 0.02 of the height."""
    size = (2000, 1000)
    for unsure, expected in ((21.0, 1.0), (19.0, 0.0)):
        for x, y in ((0.24, 0.5), (0.51, 0.5), (0.4, 0.23), (0.4, 0.77)):
            frame = _frame(dict.fromkeys(JOINTS, (x, y)))
            assert measure(frame, BOX, unsure, size).inside == expected, (unsure, x, y)


def test_a_box_that_is_too_unsure_proves_nothing() -> None:
    """The neighbour at x 510 to 530 is outside the box, but within its 100 px of uncertainty."""
    neighbour = _column(JOINTS, 0.52, 0.3, 0.7)
    assert _outcome(neighbour, Mark(box=BOX, uncertainty_px=10)) == "wrong"
    assert _outcome(neighbour, Mark(box=BOX, uncertainty_px=100)) == "undecided"
    assert _outcome(INSIDE, Mark(box=BOX, uncertainty_px=90)) == "correct"
    assert _outcome(INSIDE, Mark(box=BOX, uncertainty_px=130)) == "undecided"


def test_the_three_measures_by_hand() -> None:
    """The landmarks span x 300 to 500 and y 300 to 700, the box x 250 to 500 and y 250 to 750:
    common 200 x 400, together 250 x 500. The centres are (400, 500) and (375, 500)."""
    corners = {"left_shoulder": (0.3, 0.3), "right_ankle": (0.5, 0.7)}
    found = measure(_frame(corners), BOX, 0, SQUARE)
    assert (found.joints, found.inside) == (2, 1.0)
    assert found.extent == pytest.approx(0.8)
    assert found.iou == pytest.approx(0.64)
    assert found.centre_distance == pytest.approx(0.05)


@pytest.mark.parametrize("seed", range(50))
def test_the_place_the_size_and_the_side_of_the_picture_change_nothing(seed: int) -> None:
    """The same scene mirrored, moved or in a larger picture gives the same answer."""
    rng = random.Random(seed)  # noqa: S311 - repeatable test data
    spread = rng.choice((0.05, 0.2))
    middle = rng.uniform(0.3, 0.6)
    points = {n: (rng.gauss(middle, spread), rng.gauss(0.5, spread)) for n in JOINTS}
    points = {n: p for n, p in points.items() if 0.1 < p[0] < 0.9 and 0.1 < p[1] < 0.9}
    mark = Mark(box=BOX, uncertainty_px=rng.uniform(0, 30))
    plain = outcome(mark, _frame(points), SQUARE)

    mirrored = {n: (1 - x, y) for n, (x, y) in points.items()}
    other_side = Mark(box=Box(0.5, 0.25, 0.75, 0.75), uncertainty_px=mark.uncertainty_px)
    assert outcome(other_side, _frame(mirrored), SQUARE) == plain
    moved = {n: (x + 0.05, y - 0.05) for n, (x, y) in points.items()}
    there = Mark(box=Box(0.3, 0.2, 0.55, 0.7), uncertainty_px=mark.uncertainty_px)
    assert outcome(there, _frame(moved), SQUARE) == plain
    tripled = Mark(box=BOX, uncertainty_px=3 * (mark.uncertainty_px or 0))
    assert outcome(tripled, _frame(points), (3000, 3000)) == plain


# The drawn scenes, whose answers were written before the limits


CRITERIA = json.loads((EVIDENCE / "prompt16-match-criteria.json").read_text(encoding="utf-8"))


def test_the_match_makes_no_error_on_the_drawn_scenes() -> None:
    found = list(performer_eval.rows(CRITERIA))
    assert {row.scene["id"] for row in found} == {s["id"] for s in CRITERIA["scenes"]}
    unexpected = [
        (row.scene["id"], row.variant)
        for row in found
        if match(row.measures, overlapped=row.overlapped) != row.scene["expected"]
    ]
    assert unexpected == []


def test_the_evidence_is_what_the_runner_finds() -> None:
    written = json.loads((EVIDENCE / "prompt16-match.json").read_text(encoding="utf-8"))
    assert performer_eval.evaluate(CRITERIA) == written
    assert written["limits"] == performer.LIMITS
    assert written["status"] == "experimental_not_approved"


# The counts. One letter is one mark, 100 ms apart; a capital C, W or A has an angle of the engine.

LETTERS = {
    "c": ("visible", "correct"),
    "w": ("visible", "wrong"),
    "u": ("visible", "undecided"),
    "l": ("visible", "lost"),
    "s": ("visible", "several"),
    "x": ("visible", "without_frame"),
    "z": ("visible", "ambiguous_frame"),
    "n": ("visible", "without_prediction"),
    "g": ("hidden", "without_prediction"),
    "h": ("hidden", "rightly_empty"),
    "a": ("outside", "wrong_while_absent"),
    "m": ("hidden", "several"),
    "?": ("unknown", "unknown"),
}


def _clip(marks: str, source: str = "one", *, measured: bool = True) -> Clip:
    said = [(i * 100, *LETTERS[c.lower()], c.isupper()) for i, c in enumerate(marks)]
    judged = tuple(Judged(t, s, o, has_angle=angle) for t, s, o, angle in said)  # pyright: ignore[reportArgumentType]
    return Clip(source, measured=measured, marks=judged)


def _share(numerator: int, denominator: int, sources: int = 1) -> dict[str, Any]:
    rate = round(numerator / denominator, 4)
    found = {"numerator": numerator, "denominator": denominator, "rate": rate}
    return found | {"sources": sources, "few_sources": True}


def _nothing(reason: str) -> dict[str, Any]:
    found = {"numerator": 0, "denominator": 0, "rate": None, "reason": reason}
    return found | {"sources": 0, "few_sources": True}


def test_the_metrics_of_the_frames() -> None:
    """Visible with a frame: 3 c, 2 w, u, l, s = 8. Hidden or outside with a frame: h, a, m = 3."""
    found = report([_clip("CCcWwulshAm?x")])
    assert (found["status"], found["reason"]) == ("EVALUATED", None)
    assert (found["labels"], found["labelled_clips"]) == (13, 1)
    assert found["outcomes"] == {
        "correct": 3,
        "wrong": 2,
        "undecided": 1,
        "lost": 1,
        "several": 2,
        "wrong_while_absent": 1,
        "rightly_empty": 1,
        "without_frame": 1,
        "ambiguous_frame": 0,
        "without_prediction": 0,
        "unknown": 1,
    }
    assert found["frames"] == {
        "correct_subject_tracking": _share(3, 5),
        "wrong_subject_tracking": _share(2, 5),
        "wrong_while_absent": _share(1, 3),
        "wrong_subject_accepted": _share(2, 3),
        "wrong_subject_withheld": _share(1, 3),
        "correct_subject_rejected": _share(1, 3),
        "lost_tracking": _share(1, 8),
        "abstention": _share(1, 8),
        "undecided": _share(1, 8),
    }


def test_the_coverage_also_counts_what_met_no_frame() -> None:
    """Source one: c, w, u, h met a frame, x and z did not, ? says nothing. Source two has no
    result of the engine: n, n, g. Labels that say something: 6 + 3 = 9, of which in sight 5 + 2."""
    found = report([_clip("cwuhxz?"), _clip("nng", "two", measured=False)])
    assert found["coverage"] == {
        "frame_match_coverage": _share(4, 9, 2),
        "missing_frame": _share(1, 9, 2),
        "ambiguous_frame": _share(1, 9, 2),
        "missing_prediction": _share(3, 9, 2),
        "judgement_coverage": _share(2, 7, 2),
        "conditional_subject_coverage": _share(1, 3),
        "end_to_end_subject_coverage": _share(1, 7, 2),
    }
    # The clip without a result changes no other number.
    alone = report([_clip("cwuhxz?")])
    assert all(found[part] == alone[part] for part in ("frames", "clips", "sources"))


def test_twenty_sources_are_not_few() -> None:
    def tracked(count: int) -> dict[str, Any]:
        clips = [_clip("c", str(n)) for n in range(count)]
        return report([*clips, _clip("l", "lost")])["frames"]["correct_subject_tracking"]

    assert [(f["sources"], f["few_sources"]) for f in map(tracked, (19, 20))] == [
        (19, True),
        (20, False),
    ]


def test_the_metrics_of_the_clips_and_the_sources() -> None:
    clips = [
        _clip("ccc", "one"),
        _clip("cw", "one"),
        _clip("ww", "two", measured=False),
        _clip("ah", "three"),
        _clip("lu", "four"),  # nothing was judged
        _clip("cu", "five", measured=False),
    ]
    found = report(clips)
    assert found["labelled_clips"] == 6
    clip = found["clips"]
    # Five clips were judged, of the sources one (twice), two, three and five.
    assert clip["clips_all_correct"] == _share(2, 5, 4)
    assert clip["clips_any_wrong"] == _share(3, 5, 4)
    assert clip["clips_all_wrong"] == _share(2, 5, 4)
    assert clip["wrong_clips_accepted"] == _share(2, 3, 3)
    assert clip["correct_clips_rejected"] == _share(1, 2, 2)
    # Pairs of judged frames in one clip: cc, cc, cw, ww; of one, one, one and two.
    assert clip["tracking_consistency"] == _share(2, 4, 2)
    assert clip["subject_switches"] == {
        "count": 1, "lower_bound": True, "sources": 2, "few_sources": True,
    }  # fmt: skip
    # Two cuts of one shot are one source, and it has a wrong clip.
    assert found["sources"] == {"sources_any_wrong": _share(3, 4, 4)}
    assert all(report(mixed) == found for mixed in permutations(clips))


def test_a_clip_that_switches_twice() -> None:
    clip = report([_clip("ccwwc")])["clips"]
    assert clip["subject_switches"]["count"] == 2
    assert clip["tracking_consistency"] == _share(1, 4)
    # What was not judged lies between two judged frames without being one.
    clip = report([_clip("cu?w")])["clips"]
    assert clip["subject_switches"]["count"] == 1
    assert clip["tracking_consistency"] == _share(0, 1)


@pytest.mark.parametrize(
    ("marks", "regained", "delays"),
    [
        ("chhc", (1, 1), [100]),  # in sight after 200 ms at the earliest, right at 300 ms
        ("cllc", (1, 1), [300]),  # in sight all the time: since the last right frame
        ("chlc", (1, 1), [200]),
        ("cuhuc", (1, 1), [200]),
        ("cac", (1, 1), [100]),
        ("csc", (1, 1), [200]),
        ("chwc", (0, 1), []),  # the first judged frame after it is the wrong person
        ("chcl?cwhc", (2, 2), [100, 300]),
        ("chcw", (1, 1), [100]),
    ],
)
def test_the_performer_is_regained(
    marks: str, regained: tuple[int, int], delays: list[int]
) -> None:
    found = report([_clip(marks)])["clips"]["reacquisition"]
    upper = (
        {"count": len(delays), "median": sum(delays) / len(delays), "max": max(delays)}
        | {"sources": 1, "few_sources": True}
        if (delays)
        else None
    )
    expected = _share(*regained) | {"losses_without_a_later_judgement": 0}
    assert found == expected | {"delay_ms_upper_bound": upper}


def test_the_delay_rests_on_the_clips_that_came_back() -> None:
    """25 sources lost the performer and one of them came back: its median is about that one."""
    clips = [_clip("chc" if number == 0 else "chw", f"g{number}") for number in range(25)]
    found = report(clips)["clips"]["reacquisition"]
    assert (found["denominator"], found["sources"], found["few_sources"]) == (25, 25, False)
    delay = {"count": 1, "median": 100, "max": 100, "sources": 1, "few_sources": True}
    assert found["delay_ms_upper_bound"] == delay
    # Two delays of one source are still one source; 20 sources are enough.
    twice = report([_clip("chcllc", "g")])["clips"]["reacquisition"]["delay_ms_upper_bound"]
    assert (twice["count"], twice["sources"], twice["few_sources"]) == (2, 1, True)
    many = report([_clip("chc", f"g{n}") for n in range(20)])["clips"]["reacquisition"]
    assert many["delay_ms_upper_bound"]["sources"] == 20
    assert many["delay_ms_upper_bound"]["few_sources"] is False


@pytest.mark.parametrize(
    ("marks", "open_ended"), [("chhh", 1), ("chul", 1), ("hc", 0), ("whc", 0), ("wh", 0), ("uh", 0)]
)
def test_what_is_never_regained_has_no_rate(marks: str, open_ended: int) -> None:
    found = report([_clip(marks)])["clips"]["reacquisition"]
    assert found == _nothing("no_loss_with_a_later_judgement") | {
        "losses_without_a_later_judgement": open_ended,
        "delay_ms_upper_bound": None,
    }


def test_a_zero_below_the_line_is_not_a_rate() -> None:
    found = report([_clip("l")])
    assert found["status"] == "EVALUATED"
    judged, wrong, right = "no_judged_frame", "no_wrong_frame", "no_correct_frame"
    assert found["frames"] == {
        "correct_subject_tracking": _nothing(judged),
        "wrong_subject_tracking": _nothing(judged),
        "wrong_while_absent": _nothing("no_absent_frame"),
        "wrong_subject_accepted": _nothing(wrong),
        "wrong_subject_withheld": _nothing(wrong),
        "correct_subject_rejected": _nothing(right),
        "lost_tracking": _share(1, 1),
        "abstention": _share(0, 1),
        "undecided": _share(0, 1),
    }
    clip = found["clips"]
    for name in ("clips_all_correct", "clips_any_wrong", "clips_all_wrong"):
        assert clip[name] == _nothing("no_judged_clip")
    assert clip["wrong_clips_accepted"] == _nothing("no_wrong_clip")
    assert clip["correct_clips_rejected"] == _nothing("no_correct_clip")
    assert clip["tracking_consistency"] == _nothing("no_judged_pair")
    switches = {"count": None, "lower_bound": True, "reason": "no_judged_pair"}
    assert clip["subject_switches"] == switches | {"sources": 0, "few_sources": True}
    assert found["sources"] == {"sources_any_wrong": _nothing("no_judged_source")}
    hidden = report([_clip("h")])["frames"]
    assert hidden["lost_tracking"] == _nothing("no_visible_frame")
    assert hidden["wrong_while_absent"] == _share(0, 1)


@pytest.mark.parametrize(
    ("clips", "labels", "reason"),
    [
        ([], 0, "no_performer_label"),
        ([_clip("??")], 2, "only_unknown_labels"),
        ([_clip("n?g")], 3, "no_prediction"),
        ([_clip("ng"), _clip("x")], 3, "no_label_met_a_frame"),
        ([_clip("x?"), _clip("x")], 3, "no_label_met_a_frame"),
    ],
)
def test_without_a_label_that_meets_a_frame_nothing_is_evaluated(
    clips: list[Clip], labels: int, reason: str
) -> None:
    found = report(clips)
    assert (found["status"], found["reason"]) == ("NOT EVALUATED", reason)
    assert found["labels"] == sum(found["outcomes"].values()) == labels
    assert not {"frames", "clips", "sources"} & set(found)


PARTS = ("coverage", "frames", "clips", "sources")


def test_every_metric_is_defined_once_and_nothing_is_called_approved() -> None:
    found = report([_clip("c")])
    metrics = [name for part in PARTS for name in found[part]]
    [method, counting, *definitions] = performer.DEFINITIONS
    assert counting["fields"] == ["sources", "few_sources", "samples"]
    assert [d["metric"] for d in definitions] == metrics
    parts = {"metric", "unit", "numerator", "denominator", "applies", "left_out", "limit"}
    for definition in definitions:
        assert set(definition) == parts
        assert all(isinstance(text, str) and text for text in definition.values())
    assert method["method"] == found["method"] == "arty.performer_match"
    assert method["version"] == found["version"] == 1
    assert method["status"] == found["method_status"] == "experimental_not_approved"
    assert method["limits"] == performer.LIMITS
