"""P16B-QA-1: the performer block of ``evaluate`` against a second counter written from the contract
page (``tests/support/performer_check.py``), and attacks on the refusals of the dataset contract.
Everything here is made up; no number says anything about real video."""

import json
import random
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
    times = [0]
    for _ in range(rng.randint(1, 8)):
        times.append(times[-1] + rng.choice((1, 2, 3, 17, 33, 100)))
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

    moments = set(rng.sample(times, rng.randint(1, len(times))))
    moments = {min(times[-1], max(0, t + rng.choice((0, 0, 0, 0, 1, -1, 2, -5)))) for t in moments}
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


def _compare(part: str, got: dict[str, Any], want: dict[str, Any]) -> None:
    def same(found: dict[str, Any], name: str) -> None:
        numerator, denominator, value = want[name]
        rounded = None if value is None else round(value, 4)
        assert (found["numerator"], found["denominator"], found["rate"]) == (
            numerator,
            denominator,
            rounded,
        ), (part, name, found, want[name])

    frames = dict(want["frames"])
    frames["unknown"] = frames.pop("not_scored")
    assert got["outcomes"] == frames, part
    if got["status"] == "NOT EVALUATED":
        assert want["correct_subject_tracking"][1] == want["subject_coverage"][1] == 0, part
        assert want["clips_any_wrong"][1] == want["wrong_while_absent"][1] == 0, part
        return
    for name, found in got["frames"].items():
        same(found, name)
    clips = got["clips"]
    for name in (
        "clips_all_correct",
        "clips_any_wrong",
        "clips_all_wrong",
        "wrong_clips_accepted",
        "correct_clips_rejected",
        "tracking_consistency",
        "reacquisition",
    ):
        same(clips[name], name)
    pairs = want["tracking_consistency"][1]
    assert clips["subject_switches"]["count"] == (want["subject_switches"] if pairs else None)
    left = clips["reacquisition"]["losses_without_a_later_judgement"]
    assert left == want["losses_without_later_label"], part
    same(got["sources"]["sources_any_wrong"], "sources_any_wrong")


def compare_random(seed: int, rounds: int) -> dict[str, int]:
    """``rounds`` seeded datasets, each through ``evaluate`` and the second counter."""
    rng = random.Random(seed)  # noqa: S311 - a seeded test, not a secret
    tried: dict[str, int] = dict.fromkeys(("datasets", "clips", "marks", "parts"), 0)
    for round_ in range(rounds):
        built = [
            _one(rng, f"clip-{i}", f"{round_ * 8 + i + 1:064x}") for i in range(rng.randint(1, 5))
        ]
        unpredicted = {b[0]["fixture_id"] for b in built if rng.random() < 0.1}
        dataset = _dataset(*(item for item, _, _ in built))
        report = evaluate(
            dataset,
            {i["fixture_id"]: p for i, p, _ in built if i["fixture_id"] not in unpredicted},
        )
        scored = [c for i, _, c in built if i["fixture_id"] not in unpredicted]
        want = check.count(scored, [c for _, _, c in built])
        for part in check.PARTS:
            found = report[part]
            if part not in want:
                assert "all" not in found, (seed, round_, part)
            elif "all" not in found:  # no label of this part met an answer of the engine
                assert found["status"] == "NOT EVALUATED"
                assert want[part]["subject_coverage"][1] == 0, (seed, round_, part)
                assert want[part]["wrong_while_absent"][1] == 0, (seed, round_, part)
            else:
                _compare(f"{seed}/{round_}/{part}", found["all"]["subject"], want[part])
                tried["parts"] += 1
        tried["datasets"] += 1
        tried["clips"] += len(scored)
        tried["marks"] += sum(len(c.marks) for c in scored)
    return tried


def test_evaluate_counts_like_a_counter_written_from_the_page() -> None:
    tried = compare_random(seed=1601, rounds=150)
    assert tried["datasets"] == 150 and tried["parts"] > 150 and tried["marks"] > 1000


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
