"""The shared motion cases (tests/contract/motion_cases.v1.json.gz) hold for the Python engine;
the Dart engine runs the same file (frontend/test/motion/motion_parity_test.dart)."""

import copy
import math
import os
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import PHASE_METHOD, PHASE_METHOD_VERSION
from app.modules.motion.metrics import METHOD_VERSIONS
from app.modules.motion.reliability import assess
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import InputError

from tests.support import motion_cases

# The same place as the other contracts: the test stack mounts tests/contract at /contract.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
PATH = CONTRACT_DIR / "motion_cases.v1.json.gz"
DOCUMENT = motion_cases.read(PATH)
CASES = DOCUMENT["cases"]


# P14-20: the file keeps its answers of version 1 of the trunk lean, whose summary was the ordinary
# median. This engine writes version 2, the median direction round the circle. That may change the
# version on the trunk's rows and the values named here, and nothing else in the file:
# (case, phase, statistic) -> (recorded, version 2). None of the recorded trunks has values on both
# sides of straight down with a median that differs; motion_median_cases.v1.json has those.
TRUNK = "trunk_lean_image_plane"
TRUNK_VALUES: dict[tuple[str, str | None, str], tuple[float | None, float | None]] = {}
# How far a summary moves when the landmarks are nudged is measured with the same rule. Here the
# nudged leans lie on both sides of straight down. The verdict has no reasons, before and after.
TRUNK_PROBE_SHIFTS: dict[tuple[str, str | None, str], tuple[float, float]] = {
    ("upside_down_sway", None, "median"): (4.289, 1.14),
}
# P17-01: the file keeps its answers of version 0 of the phases as well. Version 1 may change the
# version on the phases, and the reason of these cases from "no kick motion" to "unclear": they have
# no mark and their fastest ankle makes 7.5, 8.0 and 7.9 torso lengths a second. Later cases name
# the versions they were recorded with, which are the ones of this engine.
UNCLEAR = {"single_kick_lite_python", "one_or_two_frames_per_phase", "leg_hidden_in_swing"}


def _in_version_2(motion: dict[str, Any], case: str) -> dict[str, Any]:
    """A recorded motion as this engine must give it."""
    motion = copy.deepcopy(motion)
    for phase in motion["phases"]:
        assert phase["method_version"] == 0
        phase["method_version"] = 1
        if case in UNCLEAR:
            assert phase["reason"] == "no_kick_motion"
            phase["reason"] = "unclear_kick_motion"
    side = motion["kicking_side"]
    if case in UNCLEAR and side["side"] is None:
        assert side["reason"] == "no_kick_motion"
        side["reason"] = "unclear_kick_motion"
    for row in (*motion["series"], *motion["observations"]):
        if row["metric_id"] == TRUNK:
            assert row["method_version"] == 1
            row["method_version"] = 2
    for row in motion["observations"]:
        named = (case, row["phase_id"], row["statistic"])
        if row["metric_id"] == TRUNK and named in TRUNK_VALUES:
            recorded, value = TRUNK_VALUES[named]
            assert row["value"] == recorded != value
            row["value"] = value
    return motion


def _verdicts_in_version_2(verdicts: list[dict[str, Any]], case: str) -> list[dict[str, Any]]:
    verdicts = copy.deepcopy(verdicts)
    changed = {key for key in TRUNK_PROBE_SHIFTS if key[0] == case}
    for row in verdicts:
        named = (case, row["phase_id"], row["statistic"])
        if row["metric_id"] == TRUNK and named in changed:
            recorded, shift = TRUNK_PROBE_SHIFTS[named]
            assert row["probe_shift_degrees"] == recorded != shift
            assert row["reasons"] == []
            row["probe_shift_degrees"] = shift
            changed.remove(named)
    assert not changed, "a named exception that is not in the file"
    return verdicts


# P17-12: the nudged copies of this case took the backswing for the strike, so its recorded probe
# shifts (99 degrees at most) are of two different swings. "turned_70_with_a_mark" is the same clip
# and holds today's. Everything else of the case still counts.
OLD_PROBE_SHIFTS = "front_kick_with_a_mark"


# P17-18: recorded in version 1 as "no kick motion" with ankles at 8 and 10 torso lengths a second,
# which was false. The reason is the only thing that changes.
NOW_UNCLEAR = "exactly_10_on_the_other_leg_with_a_mark"


def _now_unclear(case: dict[str, Any]) -> dict[str, Any]:
    if case["name"] != NOW_UNCLEAR:
        return case
    case = copy.deepcopy(case)
    side = case["expected"]["kicking_side"]
    for row in (*case["expected"]["phases"], *([side] if side["side"] is None else [])):
        assert row["reason"] == "no_kick_motion"
        row["reason"] = "unclear_kick_motion"
    return case


# P17-AI-7: recorded before two rules changed. The phases are unknown now, with these reasons, and
# have no observations; the rest of the case still counts. CONFLICT: no strike is near the mark, so
# no phase is known (approach and preparation were of a movement the mark does not point at).
# TOP_UNKNOWN: the picture before or after the top of the backswing is more than 100 ms away.
CONFLICT = dict.fromkeys(
    ("approach", "preparation", "swing", "follow_through"), "contact_mark_conflicts_with_motion"
)
TOP_UNKNOWN = {
    "approach": "no_approach_motion_observed",
    "preparation": "no_knee_flexion_observed",
    "swing": "no_backswing_observed",
}
AND_NO_MARK = {"follow_through": "no_backswing_observed"}
NOW_UNKNOWN = {
    "contact_before_backswing": CONFLICT,
    "contact_after_settling": CONFLICT,
    "exactly_6_mark_500_ms_before": CONFLICT,
    "exactly_6_mark_500_ms_after": CONFLICT,
    "step_then_slow_kick": CONFLICT,
    "duplicate_timestamps": TOP_UNKNOWN | AND_NO_MARK,
    "exactly_10_without_a_mark": TOP_UNKNOWN | AND_NO_MARK,
    "exactly_6_with_a_mark": TOP_UNKNOWN,
    "exactly_10_with_a_mark": TOP_UNKNOWN,
    "exactly_a_quarter_while_bent": TOP_UNKNOWN,
    "strike_then_deeper_bend": {"follow_through": "unclear_kick_motion"},  # P17-QA-6
}


def _now_unknown(case: dict[str, Any]) -> dict[str, Any]:
    reasons = NOW_UNKNOWN.get(case["name"])
    if reasons is None:
        return case
    assert "expected_reliability" not in case
    motion = dict(case["expected"])
    gone = {"status": "unknown", "validity": "unknown"} | dict.fromkeys(
        ("start_pts_ms", "end_pts_ms", "start_event", "end_event", "coverage")
    )
    phases = [
        {**row, **gone, "reason": reasons[row["phase_id"]]} if row["phase_id"] in reasons else row
        for row in motion["phases"]
    ]
    assert phases != motion["phases"], "a named exception that changes nothing"
    motion["phases"] = phases
    motion["observations"] = [o for o in motion["observations"] if o["phase_id"] not in reasons]
    return {**case, "expected": motion}


def _without_old_probe_shifts(case: dict[str, Any]) -> dict[str, Any]:
    if case["name"] != OLD_PROBE_SHIFTS:
        return case
    rows = [
        {k: v for k, v in row.items() if k != "probe_shift_degrees"}
        for row in case["expected_reliability"]
    ]
    return {**case, "expected_reliability": rows}


def _case_in_version_2(case: dict[str, Any]) -> dict[str, Any]:
    if "recorded_with" in case:
        assert case["recorded_with"] == {**METHOD_VERSIONS, PHASE_METHOD: PHASE_METHOD_VERSION}
        return _now_unknown(_now_unclear(_without_old_probe_shifts(case)))
    case = dict(case)
    if "expected" in case:
        case["expected"] = _in_version_2(case["expected"], case["name"])
    if "expected_reliability" in case:
        case["expected_reliability"] = _verdicts_in_version_2(
            case["expected_reliability"], case["name"]
        )
    return _now_unknown(case)


def _same(actual: Any, expected: Any, where: str) -> None:
    """Equal in everything; floats to within 1e-6 (the last bit of trigonometry differs)."""
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        assert math.isclose(actual, expected, abs_tol=1e-6, rel_tol=1e-9), where
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), where
        for key, value in expected.items():
            _same(actual[key], value, f"{where}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), where
        for i, (a, e) in enumerate(zip(actual, expected, strict=True)):
            _same(a, e, f"{where}[{i}]")
    else:
        assert actual == expected, where


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_the_python_engine_gives_the_recorded_answer(case: dict[str, Any]) -> None:
    pose = PoseSequence.model_validate(case["pose"])
    config = motion_cases.config_of(case)
    motion = analyze_clip(
        pose,
        dominant_foot=case["dominant_foot"],
        contact_pts_ms=case["contact_pts_ms"],
        config=config,
    )
    if case["kind"] == "geometry":
        knee = next(s for s in motion.series if s.metric_id == "right_knee_angle")
        truth = case["right_knee_angle_degrees"]
        if truth is None:
            assert knee.values == [None, None, None]
        else:
            assert knee.values == pytest.approx([truth] * 3, abs=0.01)
        return
    case = _case_in_version_2(case)
    _same(motion.model_dump(mode="json"), case["expected"], case["name"])
    if "expected_reliability" in case:
        verdicts = [
            {name: getattr(v, name) for name in case["expected_reliability"][0]}
            for v in assess(pose, motion, config=config)
        ]
        for verdict in verdicts:
            verdict["reasons"] = list(verdict["reasons"])
        _same(verdicts, case["expected_reliability"], f"{case['name']}.reliability")


@pytest.mark.parametrize(
    "case", DOCUMENT["refusals"], ids=[r["name"] for r in DOCUMENT["refusals"]]
)
def test_refused_requests_keep_their_code(case: dict[str, Any]) -> None:
    pose = PoseSequence.model_validate(case["pose"])
    with pytest.raises(InputError) as error:
        analyze_clip(pose, dominant_foot="right", contact_pts_ms=case["contact_pts_ms"])
    assert error.value.code == case["code"]


def test_the_synthetic_part_is_what_the_generator_builds() -> None:
    built = motion_cases.build({})
    committed = [_case_in_version_2(c) for c in CASES if c["kind"] != "licensed"]
    sessions = [
        {**s, "expected": [_in_version_2(motion, s["name"]) for motion in s["expected"]]}
        for s in DOCUMENT["sessions"]
    ]
    _same([_without_old_probe_shifts(c) for c in built["cases"]], committed, "cases")
    _same(built["sessions"], sessions, "sessions")
    _same(built["refusals"], DOCUMENT["refusals"], "refusals")
    assert {c["name"] for c in CASES if c["kind"] == "licensed"} == {
        "punt_lite_python",
        "single_kick_lite_python",
        "two_people_lite_python",
        "punt_vfr_lite_libyuv",
        "punt_rotated_lite_libyuv",
    }
