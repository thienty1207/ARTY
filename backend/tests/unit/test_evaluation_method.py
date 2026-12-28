"""P16C-QA-1: evaluation method 2 of ``evaluate``, one rule at a time (W30-W32).

Written from ``tests/evidence/SPEC-003/subject/prompt16c-evaluation.md`` and, for what it extends,
sections 3-5 of ``prompt16-performer-contract.md``. The expected numbers are worked out by hand.
Everything here is made up; no number says anything about real video.

Where the page leaves a shape open, these tests pin one:
- ``report["evaluation_method"]`` is ``{"method": ..., "version": 2}``, as the subject block says
  which method it used.
- ``angle_labels`` counts an angle label that was not paired for doubt under ``ambiguous_frame``.
- the four ``samples`` groups are always there, with zeros where nothing is labelled.
- a part with performer labels has ``all.subject.coverage`` even when nothing could be compared.
- an ``unknown`` label of a clip without a prediction stays ``unknown``.
"""

# The builders of test_dataset.py are shared with this file on purpose.
# pyright: reportPrivateUsage=false

import json
from collections.abc import Iterator, Sequence
from typing import Any, cast

import pytest
from app.tools.dataset import Dataset, Prediction, evaluate, inventory, load
from pydantic import ValidationError

from tests.unit.test_dataset import (
    BY_THE_GENERATOR,
    COMPOSED,
    FOLDER,
    TIMES,
    _angle,
    _beside,
    _boxes,
    _dataset,
    _followed,
    _mark,
    _on,
    _performer,
    _phases,
    _reference,
    _video,
)

COVERAGE = (
    "frame_match_coverage",
    "missing_frame",
    "ambiguous_frame",
    "missing_prediction",
    "judgement_coverage",
    "conditional_subject_coverage",
    "end_to_end_subject_coverage",
)
GROUPS = ("angles", "phases", "kicking_side", "subject")
EIGHT = list(range(100, 900, 100))  # eight labelled times


def _sha(number: int) -> str:
    return f"{number + 1:064x}"


def _item(
    number: int = 0,
    marks: Sequence[dict[str, Any]] = (),
    angles: Sequence[dict[str, Any]] = (),
    **changes: Any,
) -> dict[str, Any]:
    """A clip ``c<number>`` with a person's labels: performer marks, angles, or both."""
    if marks and not angles:
        note = _boxes(*marks)
    elif marks:
        note = {"reference": _reference(angles=list(angles), performer=_performer(*marks))}
    else:
        note = {"reference": _reference(angles=list(angles))}
    note = note | changes.pop("annotation", {})
    return _video(f"c{number}", _sha(number), annotation=note, **changes)


def _angled(number: int, **changes: Any) -> dict[str, Any]:
    return _item(number, angles=[_angle(100, 170.0)], **changes)


def _marked(number: int, time_ms: int = 100, **changes: Any) -> dict[str, Any]:
    return _item(number, [_on(time_ms)], **changes)


def _report(
    items: Sequence[dict[str, Any]],
    found: Any = None,
    unpredicted: Sequence[int] = (),
) -> dict[str, Any]:
    """Every item gets the same result of the engine, but those numbered in ``unpredicted``."""
    given = _followed() if found is None else found
    predictions = {
        item["fixture_id"]: Prediction(item["sha256"], given)
        for number, item in enumerate(items)
        if number not in unpredicted
    }
    return evaluate(_dataset(*items), predictions)


def _all(
    frames: list[int],
    *marks: dict[str, Any],
    angles: Sequence[dict[str, Any]] = (),
    people: dict[int, int] | None = None,
) -> dict[str, Any]:
    """One clip whose engine result has frames exactly at ``frames``; every body is at ON."""
    item = _item(0, marks, angles, duration_ms=frames[-1])
    return _report([item], _followed(frames, people=people))["human"]["all"]


def _subject(frames: list[int], *marks: dict[str, Any], **more: Any) -> dict[str, Any]:
    return _all(frames, *marks, **more)["subject"]


def _said(block: dict[str, Any]) -> dict[str, int]:
    """The outcomes that happened."""
    return {name: count for name, count in block["outcomes"].items() if count}


def _share(found: dict[str, Any]) -> tuple[int, int]:
    return found["numerator"], found["denominator"]


def _coverage(block: dict[str, Any]) -> dict[str, tuple[int, int]]:
    assert "coverage" in block, f"no coverage block, only {sorted(block)}"
    return {name: _share(block["coverage"][name]) for name in COVERAGE}


def _expected(*shares: tuple[int, int]) -> dict[str, tuple[int, int]]:
    """In the order of the table of section 2."""
    return dict(zip(COVERAGE, shares, strict=True))


def _part(report: dict[str, Any], part: str = "human") -> dict[str, Any]:
    block = report[part]
    assert "all" in block, f"a part with labels reports no numbers at all: {block}"
    return block["all"]


def _sample(block: dict[str, Any], group: str = "subject") -> tuple[int, int, int, int]:
    """(in the dataset, labelled, predicted, eligible) of one group of metrics."""
    assert "samples" in block, f"no samples, only {sorted(block)}"
    found = block["samples"][group]
    names = ("in_dataset", "labelled", "predicted", "eligible")
    assert set(found) == {f"sources_{name}" for name in names}
    return tuple(found[f"sources_{name}"] for name in names)  # type: ignore[return-value]


def _ratios(value: Any, where: str = "") -> Iterator[tuple[str, dict[str, Any]]]:
    """Every ratio and every error distribution of a block."""
    if isinstance(value, dict):
        block = cast("dict[str, Any]", value)
        if {"numerator", "denominator"} <= set(block) or "mae" in block:
            yield where, block
        for name, inner in block.items():
            yield from _ratios(inner, f"{where}.{name}")


def test_the_report_names_the_method_that_counted_it() -> None:
    report = _report([_marked(0)])
    assert report.get("evaluation_method") == {"method": "arty.dataset_evaluation", "version": 2}
    block = report["human"]["all"]["subject"]
    assert (block["method"], block["version"]) == ("arty.performer_match", 1)


# 1. Which frame a label takes (W30)


def test_a_label_at_the_time_of_a_frame_takes_it() -> None:
    block = _subject([0, 100, 200], _on(100), _beside(200))
    assert _said(block) == {"correct": 1, "wrong": 1}


@pytest.mark.parametrize(
    ("times", "said"),
    [
        ((99, 201), {"correct": 3}),
        ((101, 199), {"correct": 3}),
        ((98, 202), {"correct": 1, "without_frame": 2}),
    ],
)
def test_a_label_one_millisecond_off_takes_the_frame_and_two_does_not(
    times: tuple[int, int], said: dict[str, int]
) -> None:
    block = _subject([0, 100, 200, 300], *(_on(t) for t in (*times, 300)))
    assert _said(block) == said


def test_w30_the_exact_label_takes_the_frame_and_the_two_beside_it_are_ambiguous() -> None:
    """As reported: one frame at 100 ms met three labels, for 2 correct, 1 wrong, 2 switches."""
    block = _subject([0, 100, 200], _on(99), _beside(100), _on(101))
    assert _said(block) == {"wrong": 1, "ambiguous_frame": 2}
    switches = block["clips"]["subject_switches"]
    assert (switches["count"], switches["reason"]) == (None, "no_judged_pair")
    assert _share(block["clips"]["tracking_consistency"]) == (0, 0)


def test_the_exact_label_wins_although_it_is_listed_after_an_approximate_one() -> None:
    block = _subject([0, 100, 200], _beside(99), _on(100), _beside(101))
    assert _said(block) == {"correct": 1, "ambiguous_frame": 2}


def test_two_labels_beside_one_frame_and_none_on_it_are_both_ambiguous() -> None:
    block = _subject([0, 100, 200], _on(99), _beside(101))
    assert _said(block) == {"ambiguous_frame": 2}
    assert block["status"] == "NOT EVALUATED"
    assert block["reason"] == "no_label_met_a_frame"


def test_two_frames_equally_far_from_one_label_are_ambiguous() -> None:
    """Nobody at 99 and two people at 101: taking either one would invent the outcome."""
    block = _subject([0, 99, 101], _on(100), people={99: 0, 101: 2})
    assert _said(block) == {"ambiguous_frame": 1}


@pytest.mark.parametrize(
    ("marks", "nobody_at"),
    [((99, 100), 101), ((100, 101), 99)],
    ids=["the earlier frame is taken", "the later frame is taken"],
)
def test_a_label_whose_other_frame_was_taken_exactly_gets_the_free_one(
    marks: tuple[int, int], nobody_at: int
) -> None:
    block = _subject([0, 99, 101], *(_on(t) for t in marks), people={nobody_at: 0})
    assert _said(block) == {"correct": 1, "lost": 1}


def test_a_frame_two_labels_can_reach_goes_to_neither() -> None:
    """98 reaches only the frame at 99; 100 reaches 99 and 101. Neither has a frame of its own."""
    block = _subject([0, 99, 101], _on(98), _on(100))
    assert _said(block) == {"ambiguous_frame": 2}


def test_a_variable_frame_rate_is_paired_by_time_not_by_position() -> None:
    block = _subject([0, 17, 50, 51, 151], *(_on(t) for t in (16, 34, 52, 150)))
    assert _said(block) == {"correct": 3, "without_frame": 1}


def test_a_gap_in_the_timestamps_is_not_bridged() -> None:
    block = _subject([0, 100, 1000, 1100], *(_on(t) for t in (100, 500, 999, 1099)))
    assert _said(block) == {"correct": 3, "without_frame": 1}


@pytest.mark.parametrize("times", [(0, 200), (1, 199)], ids=["exact", "one off"])
def test_the_first_and_the_last_label_meet_the_first_and_the_last_frame(
    times: tuple[int, int],
) -> None:
    assert _said(_subject([0, 100, 200], *(_on(t) for t in times))) == {"correct": 2}


def test_a_label_after_the_last_frame_of_the_result_is_without_a_frame() -> None:
    """The result stops at 200 ms of a clip of 800 ms."""
    short = _followed([0, 100, 200])
    short = short.model_copy(update={"pose": short.pose.model_copy(update={"duration_ms": 800})})
    report = _report([_item(0, [_on(100), _on(201), _on(800)])], short)
    assert _said(report["human"]["all"]["subject"]) == {"correct": 2, "without_frame": 1}


def test_an_unknown_label_on_the_exact_frame_keeps_it_from_the_label_beside_it() -> None:
    block = _subject([0, 100, 200], _mark(100, "unknown"), _on(101))
    assert _said(block) == {"unknown": 1, "ambiguous_frame": 1}


def test_an_unknown_label_competes_for_a_frame_like_any_other() -> None:
    block = _subject([0, 100, 200], _mark(99, "unknown"), _on(101))
    assert _said(block) == {"unknown": 1, "ambiguous_frame": 1}


def test_an_ambiguous_label_adds_no_switch_of_subject() -> None:
    block = _subject([0, 100, 200, 300], _on(100), _beside(199), _on(200), _on(300))
    assert _said(block) == {"correct": 3, "ambiguous_frame": 1}
    assert block["clips"]["subject_switches"]["count"] == 0
    assert _share(block["clips"]["tracking_consistency"]) == (2, 2)


def test_an_ambiguous_visible_label_is_not_a_loss() -> None:
    """Nobody at 200 ms, but the two labels around it cannot be given that frame."""
    block = _subject([0, 100, 200, 300], *(_on(t) for t in (100, 199, 201, 300)), people={200: 0})
    assert _said(block) == {"correct": 2, "ambiguous_frame": 2}
    assert _share(block["clips"]["reacquisition"]) == (0, 0)
    assert _share(block["clips"]["tracking_consistency"]) == (1, 1)


def test_an_ambiguous_hidden_label_still_ends_the_following() -> None:
    hidden = (_mark(199, "hidden"), _mark(201, "hidden"))
    block = _subject([0, 100, 200, 300], _on(100), *hidden, _on(300))
    assert _said(block) == {"correct": 2, "ambiguous_frame": 2}
    assert _share(block["clips"]["reacquisition"]) == (1, 1)


def test_two_angles_of_one_frame_both_stay() -> None:
    both = [_angle(100, 170.0), _angle(100, 170.0, "right_knee_angle")]
    found = _all([0, 100, 200], _on(99), angles=both)
    counted = found["angle_labels"]
    assert (counted["total"], counted["measured"]) == (2, 2)
    assert (found["angle_error_degrees"]["count"], found["angle_error_degrees"]["mae"]) == (2, 0.0)
    assert _said(found["subject"]) == {"correct": 1}  # a third question takes the same frame


@pytest.mark.parametrize("order", [1, -1], ids=["approximate first", "approximate last"])
def test_one_metric_takes_one_frame_once(order: int) -> None:
    """Left knee at 99, 100 and 101 ms: only the exact one is scored. The right knee at 101 ms is
    another question and may use the same frame."""
    left = [_angle(99, 100.0), _angle(100, 170.0), _angle(101, 100.0)][::order]
    found = _all([0, 100, 200], angles=[*left, _angle(101, 170.0, "right_knee_angle")])
    counted = found["angle_labels"]
    assert (counted["total"], counted["measured"]) == (4, 2)
    assert counted.get("ambiguous_frame") == 2
    assert (found["angle_error_degrees"]["count"], found["angle_error_degrees"]["mae"]) == (2, 0.0)


def test_two_labels_of_one_metric_beside_a_frame_are_both_ambiguous() -> None:
    found = _all([0, 100, 200], angles=[_angle(99, 100.0), _angle(101, 100.0)])
    counted = found["angle_labels"]
    assert (counted["measured"], counted.get("ambiguous_frame")) == (0, 2)
    assert found["angle_error_degrees"]["count"] == 0


# 2. How far the labels were covered (W31)


def test_w31_one_frame_of_eight_is_one_in_one_and_one_in_eight() -> None:
    """As reported: subject coverage said 100 % and nothing showed the other seven labels."""
    block = _subject([0, 100, 805], *(_on(t) for t in EIGHT))
    assert _coverage(block) == _expected((1, 8), (7, 8), (0, 8), (0, 8), (1, 8), (1, 1), (1, 8))
    rates = {name: block["coverage"][name]["rate"] for name in COVERAGE}
    assert rates["conditional_subject_coverage"] == 1.0
    assert rates["end_to_end_subject_coverage"] == 0.125
    assert "subject_coverage" not in block["frames"], "the old name is still there"


def test_eight_frames_of_eight() -> None:
    block = _subject([0, *EIGHT], *(_on(t) for t in EIGHT))
    assert _coverage(block) == _expected((8, 8), (0, 8), (0, 8), (0, 8), (8, 8), (8, 8), (8, 8))


def test_no_frame_of_eight_still_says_how_much_is_missing() -> None:
    part = _report([_item(0, [_on(t) for t in EIGHT], duration_ms=805)], _followed([0, 805]))
    block = _part(part)["subject"]
    assert (block["status"], block["reason"]) == ("NOT EVALUATED", "no_label_met_a_frame")
    assert _coverage(block) == _expected((0, 8), (8, 8), (0, 8), (0, 8), (0, 8), (0, 0), (0, 8))
    conditional = block["coverage"]["conditional_subject_coverage"]
    assert conditional["rate"] is None and conditional["reason"]
    assert block["coverage"]["end_to_end_subject_coverage"]["rate"] == 0.0


def test_the_pairing_counts_in_the_coverage() -> None:
    block = _subject([0, 100, 200], _on(99), _on(100), _on(101))
    assert _coverage(block) == _expected((1, 3), (0, 3), (2, 3), (0, 3), (1, 3), (1, 1), (1, 3))


def test_a_clip_without_a_result_stays_in_the_denominators() -> None:
    first = _item(0, [_on(t) for t in (100, 200, 300, 400)])
    rest = [_on(100), _on(200), _on(300), _mark(400, "hidden"), _mark(500, "unknown")]
    block = _report([first, _item(1, rest)], unpredicted=(1,))["human"]["all"]["subject"]
    assert _said(block) == {"correct": 4, "without_prediction": 4, "unknown": 1}
    assert _coverage(block) == _expected((4, 8), (0, 8), (0, 8), (4, 8), (4, 7), (4, 4), (4, 7))


def test_labels_and_no_result_at_all() -> None:
    report = _report([_item(0, [_on(100), _on(200)])], unpredicted=(0,))
    block = _part(report)["subject"]
    assert (block["status"], block["reason"]) == ("NOT EVALUATED", "no_prediction")
    assert _coverage(block) == _expected((0, 2), (0, 2), (0, 2), (2, 2), (0, 2), (0, 0), (0, 2))


def test_part_of_a_clip_without_frames() -> None:
    block = _subject([0, 100, 200, 300, 400, 805], *(_on(t) for t in EIGHT))
    assert _coverage(block) == _expected((4, 8), (4, 8), (0, 8), (0, 8), (4, 8), (4, 4), (4, 8))


def test_all_labels_unknown_beside_an_angle_label() -> None:
    unknown = [_mark(100, "unknown"), _mark(200, "unknown")]
    block = _subject(TIMES, *unknown, angles=[_angle(100, 170.0)])
    assert (block["status"], block["reason"]) == ("NOT EVALUATED", "only_unknown_labels")
    assert _coverage(block) == _expected(*[(0, 0)] * 7)
    for name in COVERAGE:
        assert block["coverage"][name]["rate"] is None and block["coverage"][name]["reason"], name


def test_without_a_performer_label() -> None:
    block = _all(TIMES, angles=[_angle(100, 170.0)])["subject"]
    assert (block["status"], block["reason"]) == ("NOT EVALUATED", "no_performer_label")


def test_all_undecided_is_judged_nowhere() -> None:
    marks = [_mark(t, overlapped=True, box=_on(t)["box"]) for t in EIGHT]
    block = _subject([0, *EIGHT], *marks)
    assert _said(block) == {"undecided": 8}
    assert _coverage(block) == _expected((8, 8), (0, 8), (0, 8), (0, 8), (0, 8), (0, 8), (0, 8))


def test_all_lost() -> None:
    block = _subject([0, *EIGHT], *(_on(t) for t in EIGHT), people=dict.fromkeys(EIGHT, 0))
    assert _said(block) == {"lost": 8}
    assert _coverage(block) == _expected((8, 8), (0, 8), (0, 8), (0, 8), (0, 8), (0, 8), (0, 8))


def test_the_four_states_each_count_where_they_belong() -> None:
    """C is visible, hidden and outside; S is visible only; unknown is in neither."""
    block = _subject(
        [0, 100, 200, 300, 400, 500, 600, 700],
        _on(100),
        _beside(200),
        _mark(300, "hidden"),
        _mark(400, "outside"),
        _mark(500, "unknown"),
        _on(650),
        people={400: 0},
    )
    assert _coverage(block) == _expected((4, 5), (1, 5), (0, 5), (0, 5), (2, 3), (1, 2), (1, 3))
    four = list(_coverage(block).values())[:4]
    assert sum(numerator for numerator, _ in four) == 5


def test_clips_with_different_numbers_of_labels_are_pooled_not_averaged() -> None:
    one = _item(0, [_on(100)])
    five = _item(1, [_beside(100), *(_on(t) for t in (150, 250, 350, 450))])
    block = _report([one, five])["human"]["all"]["subject"]
    assert _coverage(block) == _expected((2, 6), (4, 6), (0, 6), (0, 6), (2, 6), (1, 2), (1, 6))


# 3. On how many independent sources a number rests (W32)


def test_w32_nineteen_angle_sources_do_not_vouch_for_one_performer_source() -> None:
    """As reported: with 19 angle-only sources beside 1 performer source the note was gone."""
    found = _report([_marked(0), *(_angled(n) for n in range(1, 20))])["human"]["all"]
    note = found["note"] or ""
    assert "subject" in note and "angles" in note, found["note"]
    assert "phases" not in note and "kicking_side" not in note, note
    assert _sample(found, "subject") == (20, 1, 1, 1)
    assert _sample(found, "angles") == (20, 19, 19, 19)
    assert _sample(found, "phases") == (20, 0, 0, 0)
    assert _sample(found, "kicking_side") == (20, 0, 0, 0)
    block = found["subject"]
    assert block["sample"] == found["samples"]["subject"]
    for name in ("correct_subject_tracking", "lost_tracking"):
        ratio = block["frames"][name]
        assert (ratio.get("sources"), ratio.get("few_sources")) == (1, True), name
    assert found["angle_error_degrees"].get("sources") == 19
    assert found["angle_error_degrees"].get("few_sources") is True
    assert found["angle_error_degrees_per_clip"].get("sources") == 19
    assert found["pose_coverage"].get("sources") == 20  # needs no label
    assert found["pose_coverage"].get("few_sources") is False
    assert found["observations_measured"].get("sources") == 20


def test_every_ratio_and_every_distribution_says_its_sources() -> None:
    phases = {"approach": (0, 100), "preparation": (100, 200), "swing": (200, 300)}
    reference = _reference(
        angles=[_angle(100, 170.0)],
        performer=_performer(_on(100), _on(200)),
        phases=_phases("complete", None, **phases),
        kicking_side="right",
    )
    item = _video("c0", _sha(0), annotation={"reference": reference})
    found = _report([item], _followed(phases=phases))["human"]["all"]
    every = dict(_ratios(found))
    assert len(every) > 25, sorted(every)  # the walk found them
    without = [
        name
        for name, ratio in every.items()
        if ratio.get("sources") not in (0, 1) or ratio.get("few_sources") is not True
    ]
    assert not without, without


@pytest.mark.parametrize("eligible", [0, 1, 19, 20, 21])
def test_the_warning_is_about_the_sources_that_met_an_answer(eligible: int) -> None:
    """21 sources are labelled and predicted; only ``eligible`` of them have a label on a frame."""
    items = [_marked(n, 100 if n < eligible else 150) for n in range(21)]
    found = _part(_report(items))
    assert _sample(found) == (21, 21, 21, eligible)
    assert ("subject" in (found["note"] or "")) is (eligible < 20), found["note"]
    covered = found["subject"]["coverage"]["frame_match_coverage"]
    assert (covered["sources"], covered["few_sources"]) == (21, False)
    if eligible:
        ratio = found["subject"]["frames"]["correct_subject_tracking"]
        assert (ratio["sources"], ratio["few_sources"]) == (eligible, eligible < 20)


def test_twenty_labelled_sources_and_one_result() -> None:
    items = [_marked(n) for n in range(20)]
    found = _report(items, unpredicted=range(1, 20))["human"]["all"]
    assert _sample(found) == (20, 20, 1, 1)
    assert "subject" in (found["note"] or "")
    block = found["subject"]
    assert block["coverage"]["end_to_end_subject_coverage"]["sources"] == 20
    assert block["coverage"]["conditional_subject_coverage"]["sources"] == 1
    assert block["frames"]["correct_subject_tracking"]["sources"] == 1
    assert block["clips"]["clips_any_wrong"]["sources"] == 1


def _one_source(found: dict[str, Any], sample: tuple[int, int, int, int]) -> None:
    assert _sample(found) == sample
    ratio = found["subject"]["frames"]["correct_subject_tracking"]
    assert (ratio["sources"], ratio["few_sources"]) == (1, True)
    assert "subject" in (found["note"] or "")


def test_several_clips_of_one_shot_group_are_one_source() -> None:
    items = [_marked(n, shot_group="one-shot") for n in range(20)]
    _one_source(_part(_report(items)), (1, 1, 1, 1))


def _composed(number: int, of: list[str], **changes: Any) -> dict[str, Any]:
    note = dict(BY_THE_GENERATOR["annotation"])
    return _marked(number, source=COMPOSED, made_from=of, annotation=note, **changes)


def test_composed_clips_that_share_a_scene_are_one_source() -> None:
    items = [_composed(n, ["scene"]) for n in range(20)]
    _one_source(_part(_report(items), "composed"), (1, 1, 1, 1))


def test_a_chain_through_made_from_is_one_source() -> None:
    """c0 - x - c1 - y - c2, and the real recording y; one clip of its own beside them."""
    items = [
        _composed(0, ["x"]),
        _composed(1, ["x", "y"]),
        _composed(2, ["y"]),
        _marked(3, shot_group="y"),
        _marked(4),
    ]
    report = _report(items)
    assert _sample(_part(report, "composed")) == (2, 1, 1, 1)
    assert _sample(_part(report)) == (2, 2, 2, 2)


def test_the_sample_of_a_split_and_of_a_condition_is_its_own() -> None:
    holdout = [_marked(n, split="holdout") for n in range(20)]
    tuning = [_marked(n, split="tuning", conditions=["low_light"]) for n in range(20, 23)]
    report = _report([*holdout, *tuning, _angled(23), _angled(24)])["human"]
    assert _sample(report["all"]) == (25, 23, 23, 23)
    assert _sample(report["by_split"]["holdout"]) == (25, 20, 20, 20)
    assert _sample(report["by_split"]["tuning"]) == (25, 3, 3, 3)
    assert _sample(report["by_condition"]["low_light"]) == (25, 3, 3, 3)
    assert "subject" not in (report["by_split"]["holdout"]["note"] or "")
    assert "subject" in report["by_split"]["tuning"]["note"]
    assert report["by_split"]["holdout"]["subject"]["sample"]["sources_eligible"] == 20


def test_an_angle_label_off_every_frame_is_not_eligible() -> None:
    items = [_item(n, angles=[_angle(150, 170.0)]) for n in range(20)]
    found = _part(_report(items))
    assert _sample(found, "angles") == (20, 20, 20, 0)
    assert "angles" in (found["note"] or "")


def test_a_kicking_side_the_user_gave_is_not_the_engine_s_answer() -> None:
    reference = _reference(kicking_side="right")
    items = [
        _video(f"c{n}", _sha(n), annotation={"reference": reference}, dominant_foot=foot)
        for n, foot in enumerate(("unknown", "right"))
    ]
    predictions = {
        "c0": Prediction(_sha(0), _followed(side="right")),
        "c1": Prediction(_sha(1), _followed(foot="right")),
    }
    found = evaluate(_dataset(*items), predictions)["human"]["all"]
    assert _sample(found, "kicking_side") == (2, 2, 2, 1)


def test_a_source_in_tuning_and_holdout_is_still_refused() -> None:
    items = (
        _marked(0, split="tuning", shot_group="one"),
        _marked(1, split="holdout", shot_group="one"),
    )
    with pytest.raises(ValidationError, match="split_leak"):
        _dataset(*items)


# 4. What the reader of a dataset refuses


def _refused(match: str, item: dict[str, Any], version: int = 3) -> None:
    """Both as a mapping and as the text of a file."""
    document: dict[str, Any] = {"schema_name": "arty.evaluation_dataset", "schema_version": version}
    document["items"] = [item]
    with pytest.raises(ValidationError, match=match):
        Dataset.model_validate(document)
    with pytest.raises(ValidationError, match=match):
        Dataset.model_validate_json(json.dumps(document))


def _without_made_from(**changes: Any) -> dict[str, Any]:
    item = _video(**changes)
    if "made_from" not in changes:
        del item["made_from"]
    return item


def test_a_file_of_version_2_without_the_fields_of_version_3_is_read() -> None:
    _dataset(_without_made_from(), version=2)
    assert load(FOLDER / "dataset-v2-sample.json").schema_version == 2


@pytest.mark.parametrize("given", [[], None], ids=["empty list", "null"])
def test_a_file_of_version_2_with_made_from_is_refused(given: Any) -> None:
    _refused("version_mismatch", _video(made_from=given), version=2)


def test_a_file_of_version_2_with_a_null_performer_is_refused() -> None:
    reference = _reference(angles=[_angle(100, 90.0)], performer=None)
    _refused("version_mismatch", _without_made_from(annotation={"reference": reference}), version=2)


def test_a_file_of_version_2_with_performer_labels_is_refused() -> None:
    reference = _reference(angles=[_angle(100, 90.0)], performer=_performer(_on(100)))
    _refused("version_mismatch", _without_made_from(annotation={"reference": reference}), version=2)


INVISIBLE = {
    "space": " ",
    "spaces": "   ",
    "tab and newline": "\t\n",
    "no-break space": "\u00a0",
    "ideographic space": "\u3000",
    "zero width space": "\u200b",
    "zero width joiner": "\u200d",
    "byte order mark": "\ufeff",
    "word joiner": "\u2060",
    "soft hyphen": "\u00ad",
    "hangul filler": "\u3164",
}


@pytest.mark.parametrize("name", INVISIBLE.values(), ids=INVISIBLE)
def test_a_shot_group_nobody_can_see_is_refused(name: str) -> None:
    _refused("shot_group_name", _video(shot_group=name))


@pytest.mark.parametrize("name", INVISIBLE.values(), ids=INVISIBLE)
def test_a_scene_of_made_from_nobody_can_see_is_refused(name: str) -> None:
    _refused("shot_group_name", _video(source=COMPOSED, made_from=[name]))


@pytest.mark.parametrize("name", ["a", "a b", " kick ", "cú sút 1", "7"])
def test_a_shot_group_with_something_to_see_is_read(name: str) -> None:
    _dataset(_video(shot_group=name))


@pytest.mark.parametrize(
    "annotation",
    [BY_THE_GENERATOR["annotation"], {}],
    ids=["composed part", "practice part"],
)
def test_a_composed_clip_has_to_say_what_it_was_made_from(annotation: dict[str, Any]) -> None:
    item = _without_made_from(source=COMPOSED, annotation=annotation)
    _refused("made_from_missing", item)
    declared = _dataset(item | {"made_from": []})
    assert inventory(declared)["composed_without_made_from"] == ["clip-a"]


def test_null_is_no_declaration_of_what_a_composed_clip_was_made_from() -> None:
    _refused("made_from", _video(source=COMPOSED, made_from=None))


def test_only_composed_footage_needs_the_declaration() -> None:
    _dataset(_without_made_from())
