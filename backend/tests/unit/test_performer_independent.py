"""P16B-QA-1, P16C-QA-1: the performer block of ``evaluate`` against a second counter written from
the contract pages (``tests/support/performer_check.py``, evaluation method 2), and attacks on the
refusals of the dataset contract. Everything here is made up; no number says anything about real
video."""

import json
import random
from dataclasses import replace
from typing import Any

import pytest
from app.tools.dataset import Dataset, Prediction, evaluate

from tests.support import performer_check as check
from tests.unit.test_dataset import (
    _angle,
    _box,
    _clip,
    _dataset,
    _mark,
    _performer,
    _reference,
    _video,
)

AROUND = _box(300 / 1280, 130 / 720, 560 / 1280, 540 / 720)  # holds the whole hand-made body
AWAY = _box(0.7, 0.2, 0.9, 0.8)
BOXES = {
    "correct": {"box": AROUND, "overlapped": False},
    "wrong": {"box": AWAY, "overlapped": False},
    "undecided": {"box": AROUND, "overlapped": True},
}
# part -> (source type, label status, method, media)
KINDS = {
    "synthetic": [("synthetic_generator", "synthetic", "generator_formula")],
    "composed": [("composed_footage", "synthetic", "generator_formula")],
    "practice": [
        ("synthetic_generator", "human", "manual_points"),
        ("synthetic_generator", "coach_reviewed", "manual_points"),
        ("composed_footage", "human", "manual_points"),
        ("composed_footage", "coach_reviewed", "manual_points"),
    ],
    "human": [("owner_recording", "human", "manual_points")],
    "coach": [("licensed_download", "coach_reviewed", "manual_points")],
}
GROUPS = [f"g{i}" for i in range(6)]


def _one(rng: random.Random, name: str, sha: str) -> tuple[dict[str, Any], Any, check.Clip]:
    """An item, its prediction, and the same two as the second counter takes them."""
    part = rng.choice(list(KINDS))
    source_type, status, method = rng.choice(KINDS[part])
    dense = rng.random() < 0.5  # frames and labels a millisecond or two apart
    times = [0]
    for _ in range(rng.randint(1, 8)):
        times.append(times[-1] + rng.choice((1, 2, 3) if dense else (1, 2, 3, 17, 33, 100)))
    people = {t: rng.choice((0, 2)) for t in times if rng.random() < 0.25}
    angles = {t: rng.random() < 0.7 for t in times}
    if rng.random() < 0.2:
        angles = dict.fromkeys(times, False)  # a clip without any measurement
    one = [t for t in times if t not in people]
    series = {
        "left_knee_angle": [140.0] * len(times),
        "right_knee_angle": [160.0] * len(times),
        "trunk_lean_image_plane": [5.0] * len(times),
    }
    found = _clip(times, series, people=people, withheld=[t for t in one if not angles[t]])

    if dense:
        moments = set(rng.sample(range(times[-1] + 1), rng.randint(1, min(12, times[-1] + 1))))
    else:
        near = (0, 0, 0, 0, 1, -1, 2, -5)
        moments = set(rng.sample(times, rng.randint(1, len(times))))
        moments = {min(times[-1], max(0, t + rng.choice(near))) for t in moments}
    marks: list[dict[str, Any]] = []
    said: list[check.Mark] = []
    for t in sorted(moments):
        state = rng.choice(("visible",) * 6 + ("hidden", "outside", "unknown"))
        verdict = rng.choice(("correct", "correct", "correct", "wrong", "wrong", "undecided"))
        marks.append(_mark(t, state, **(BOXES[verdict] if state == "visible" else {})))
        said.append(check.Mark(t, state, verdict))

    group = rng.choice(GROUPS)
    others = [g for g in [*GROUPS, "elsewhere-a", "elsewhere-b"] if g != group]
    made_from = rng.sample(others, rng.choice((0, 0, 1, 2))) if "composed" in source_type else []
    note: dict[str, Any] = {
        "status": status,
        "method": method,
        "reference": _reference(angles=[_angle(0, 90.0)], performer=_performer(*marks)),
    }
    item = _video(name, sha, annotation=note, duration_ms=times[-1], shot_group=group)
    item |= {"made_from": made_from, "split": "unassigned"}
    item["source"] = item["source"] | {"type": source_type}

    frames = [check.Frame(t, people.get(t, 1), t not in people and angles[t]) for t in times]
    measured = any(o.validity == "measured" for o in found.motion.observations)
    clip = check.Clip(part, group, tuple(made_from), measured, tuple(said), tuple(frames))
    return item, Prediction(sha, found), clip


def _compare(where: str, got: dict[str, Any], want: dict[str, Any]) -> None:
    def same(found: dict[str, Any], value: check.Ratio, name: str) -> None:
        numerator, denominator, rate = value
        rounded = None if rate is None else round(rate, 4)
        assert (found["numerator"], found["denominator"], found["rate"]) == (
            numerator,
            denominator,
            rounded,
        ), (where, name, found, value)
        sources = want["of"][name]
        assert (found.get("sources"), found.get("few_sources")) == (
            sources,
            sources < check.FEW_SOURCES,
        ), (where, name, found, sources)

    assert got["outcomes"] == want["outcomes"], where
    assert "coverage" in got, (where, "no coverage block")
    for name, value in want["coverage"].items():
        same(got["coverage"][name], value, name)
        if value[1] == 0:
            assert got["coverage"][name].get("reason"), (where, name, "null without a reason")
    assert got.get("sample") == want["sample"], (where, "sample")
    assert (got["status"] != "NOT EVALUATED") == want["evaluated"], (where, got["status"])
    if not want["evaluated"]:
        if want["reason"]:
            assert got["reason"] == want["reason"], where
        return
    assert set(got["frames"]) == set(want["frames"]), where
    for name, value in want["frames"].items():
        same(got["frames"][name], value, name)
    clips = got["clips"]
    for name, value in want["clips"].items():
        same(clips[name], value, name)
    pairs = want["clips"]["tracking_consistency"][1]
    switches = clips["subject_switches"]
    assert switches["count"] == (want["subject_switches"] if pairs else None), where
    assert switches.get("sources") == want["of"]["subject_switches"], (where, "switches")
    assert switches.get("few_sources") == (want["of"]["subject_switches"] < check.FEW_SOURCES)
    left = clips["reacquisition"]["losses_without_a_later_judgement"]
    assert left == want["losses_without_later_label"], where
    same(got["sources"]["sources_any_wrong"], want["sources_any_wrong"], "sources_any_wrong")


def _slices(
    where: str,
    found: dict[str, Any],
    items: list[dict[str, Any]],
    clips: list[check.Clip],
    part: str,
) -> None:
    """The subject block of each split and condition; a NOT EVALUATED part has only "all"."""
    if found["status"] == "NOT EVALUATED":
        return
    mine = [(i, c) for i, c in zip(items, clips, strict=True) if c.part == part]
    for by, of in (
        ("by_split", lambda i: [i["split"]]),
        ("by_condition", lambda i: i["conditions"]),
    ):
        names = {name for item, _ in mine for name in of(item)}
        assert set(found.get(by, {})) == names, (where, by)
        for name in names:
            inside = [clip for item, clip in mine if name in of(item)]
            want = check.count(inside, clips)[part]
            block = found[by][name]["subject"]
            _compare(f"{where}/{by}/{name}", block, want)
            assert found[by][name]["samples"]["subject"] == block["sample"], (where, by, name)


def compare_random(seed: int, rounds: int) -> dict[str, int]:
    """``rounds`` seeded datasets, each through ``evaluate`` and the second counter."""
    rng = random.Random(seed)  # noqa: S311 - a seeded test, not a secret
    names = ("datasets", "clips", "marks", "parts", "unpredicted", "ambiguous", "without_frame")
    tried: dict[str, int] = dict.fromkeys(names, 0)
    for round_ in range(rounds):
        built = [
            _one(rng, f"clip-{i}", f"{round_ * 8 + i + 1:064x}") for i in range(rng.randint(1, 5))
        ]
        unpredicted = {b[0]["fixture_id"] for b in built if rng.random() < 0.2}
        items = [item for item, _, _ in built]
        roots = check.sources([clip for _, _, clip in built])
        side = {root: rng.choice(("tuning", "holdout")) for root in sorted(set(roots.values()))}
        for item in items:  # one source never stands on both sides of the split
            item["split"] = rng.choice((side[roots[item["shot_group"]]], "unassigned"))
            item["conditions"] = rng.sample(("good_light", "low_light"), rng.randint(0, 2))
        given = {i["fixture_id"]: p for i, p, _ in built if i["fixture_id"] not in unpredicted}
        report = evaluate(_dataset(*items), given)
        backwards = evaluate(_dataset(*items[::-1]), given)
        clips = [replace(c, predicted=i["fixture_id"] not in unpredicted) for i, _, c in built]
        want = check.count(clips, clips)
        for part in check.PARTS:
            found = report[part]
            if part not in want:
                assert "all" not in found, (seed, round_, part)
                continue
            # a part with performer labels always says how far they were covered
            assert "all" in found, (seed, round_, part, found)
            block = found["all"]["subject"]
            _compare(f"{seed}/{round_}/{part}", block, want[part])
            assert found["all"]["samples"]["subject"] == block["sample"], (seed, round_, part)
            assert backwards[part]["all"]["subject"] == block, (seed, round_, part, "clip order")
            _slices(f"{seed}/{round_}/{part}", found, items, clips, part)
            tried["parts"] += 1
            tried["ambiguous"] += want[part]["outcomes"]["ambiguous_frame"]
            tried["without_frame"] += want[part]["outcomes"]["without_frame"]
        tried["datasets"] += 1
        tried["clips"] += len(clips)
        tried["unpredicted"] += len(unpredicted)
        tried["marks"] += sum(len(c.marks) for c in clips)
    return tried


def test_evaluate_counts_like_a_counter_written_from_the_page() -> None:
    tried = compare_random(seed=1601, rounds=150)
    assert tried["datasets"] == 150 and tried["parts"] > 150 and tried["marks"] > 1000
    # the generator really reaches the cases of method 2
    assert min(tried["unpredicted"], tried["ambiguous"], tried["without_frame"]) > 50, tried


def _counted(frames: list[int], marks: list[tuple[int, str, str]]) -> dict[str, Any]:
    said = tuple(check.Mark(*mark) for mark in marks)
    drawn = tuple(check.Frame(time, 1, True) for time in frames)
    one = check.Clip("human", "g", (), True, said, drawn)
    return check.count([one], [one])["human"]


def test_the_second_counter_on_the_reported_cases_and_hand_made_ones() -> None:
    """The counter itself, against numbers worked out by hand from the page."""
    on, beside = ("visible", "correct"), ("visible", "wrong")
    w30 = _counted([0, 100, 200], [(99, *on), (100, *beside), (101, *on)])
    assert (w30["outcomes"]["wrong"], w30["outcomes"]["ambiguous_frame"]) == (1, 2)
    assert w30["outcomes"]["correct"] == w30["subject_switches"] == 0

    w31 = _counted([0, 100, 805], [(t, *on) for t in range(100, 900, 100)])["coverage"]
    assert w31["conditional_subject_coverage"][:2] == (1, 1)
    assert w31["end_to_end_subject_coverage"][:2] == (1, 8)
    assert w31["missing_frame"][:2] == (7, 8)

    # 99 takes the free frame next to it: the frame at 101 is nobody else's
    got = _counted([0, 100], [(99, *on)])["outcomes"]
    assert got["correct"] == 1
    # one frame taken exactly, the other one free: the near label gets the free one
    got = _counted([0, 99, 101], [(99, *on), (100, *on)])["outcomes"]
    assert got["correct"] == 2
    # 98 reaches only 99, which 100 reaches too; 100 reaches two free frames
    got = _counted([0, 99, 101], [(98, *on), (100, *on)])["outcomes"]
    assert got["ambiguous_frame"] == 2


def test_a_source_is_joined_through_scenes_that_are_no_item() -> None:
    def composed(name: str, sha: str, group: str, others: list[str], split: str) -> Any:
        item = _video(name, sha * 64, shot_group=group, split=split)
        item["source"] = item["source"] | {"type": "composed_footage"}
        return item | {"made_from": others}

    joined = [
        composed("one", "1", "a", ["x"], "tuning"),
        composed("two", "2", "b", ["x", "y"], "unassigned"),
        composed("three", "3", "c", ["y"], "holdout"),
    ]
    for items in (joined, joined[::-1]):
        try:
            _dataset(*items)
        except ValueError as error:
            assert "split_leak" in str(error)
        else:
            raise AssertionError("tuning and holdout share a source through two made_from links")
    assert isinstance(_dataset(joined[0], joined[1]), Dataset)


@pytest.mark.parametrize("given", ["NaN", "Infinity", "-Infinity", "1e999"])
@pytest.mark.parametrize("name", ["left", "uncertainty_px", "time_ms"])
def test_a_number_that_is_not_finite_does_not_come_in_through_json(name: str, given: str) -> None:
    note = {"status": "human", "method": "manual_boxes"}
    note["reference"] = _reference(performer=_performer(_mark(100)))
    text = json.dumps(
        {
            "schema_name": "arty.evaluation_dataset",
            "schema_version": 3,
            "items": [_video(annotation=note)],
        }
    )
    Dataset.model_validate_json(text)  # as written it is accepted
    value = {"left": "0.25", "uncertainty_px": "2.0", "time_ms": "100"}[name]
    broken = text.replace(f'"{name}": {value}', f'"{name}": {given}')
    assert broken != text
    with pytest.raises(ValueError):
        Dataset.model_validate_json(broken)
