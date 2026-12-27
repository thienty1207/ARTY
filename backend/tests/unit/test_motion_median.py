"""P14-20: the summary of the trunk lean is a direction on a circle, method version 2.

The median direction has the smallest sum of distances, round the circle, to the values of its
scope; where several separate directions are equally near there is none, and that is said. The
shared cases (tests/contract/motion_median_cases.v1.json) are worked out by hand, for every engine.
"""

import json
import math
import os
import random
import time
from pathlib import Path
from statistics import median
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis
from app.modules.motion import domain
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, MetricObservation, MetricSeries
from app.modules.pose.domain import PoseSequence

from tests.support import motion_cases
from tests.support.pose_synthetic import clip, direction_by_search, kick, leaning

# The same place as the other contracts: the test stack mounts tests/contract at /contract.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
SHARED = json.loads((CONTRACT_DIR / "motion_median_cases.v1.json").read_text(encoding="utf-8"))
LEAN = "trunk_lean_image_plane"


def _trunk(motion: ClipMotion) -> tuple[list[float | None], MetricObservation]:
    """The series and the summary of the whole clip."""
    series = next(s for s in motion.series if s.metric_id == LEAN)
    whole = next(
        o
        for o in motion.observations
        if (o.metric_id, o.phase_id, o.statistic) == (LEAN, None, "median")
    )
    return series.values, whole


def _of_the_trunk(motion: ClipMotion) -> list[MetricSeries | MetricObservation]:
    return [o for o in (*motion.series, *motion.observations) if o.metric_id == LEAN]


def _read(pose: PoseSequence, motion: ClipMotion) -> None:
    """The reader takes what the engine writes, from the text of the document."""
    ClipAnalysis.model_validate_json(ClipAnalysis(pose=pose, motion=motion).model_dump_json())


def _thousandths(values: list[float | None]) -> list[int]:
    return [round(v * 1000) for v in values if v is not None]


def _apart(a: float, b: float) -> float:
    return abs(math.remainder(a - b, 360))


@pytest.mark.parametrize("case", SHARED["values"], ids=[c["name"] for c in SHARED["values"]])
def test_the_trunk_summary_is_the_median_direction(case: dict[str, Any]) -> None:
    pose = leaning(case["leans"])
    motion = analyze_clip(pose, dominant_foot="right")
    values, whole = _trunk(motion)
    assert (whole.value, whole.uncertainty_reason) == (case["median"], case["reason"])
    assert whole.validity == ("unknown" if case["median"] is None else "measured")
    assert {o.method_version for o in _of_the_trunk(motion)} == {2}
    usable = [lean for lean in case["leans"] if lean is not None]
    assert (whole.coverage.numerator, whole.coverage.denominator) == (
        len(usable),
        len(case["leans"]),
    )
    assert whole.min_visibility == 0.99
    if case["reason"] != "insufficient_coverage":
        assert direction_by_search(_thousandths(values)) == case["median"]
    _read(pose, motion)


@pytest.mark.parametrize("case", SHARED["clips"], ids=[c["name"] for c in SHARED["clips"]])
def test_every_summary_of_the_trunk_in_a_whole_clip(case: dict[str, Any]) -> None:
    pose = PoseSequence.model_validate(case["pose"])
    motion = analyze_clip(
        pose, dominant_foot=case["dominant_foot"], contact_pts_ms=case["contact_pts_ms"]
    )
    values, _ = _trunk(motion)
    assert values == case["leans"]
    found = [o.model_dump(mode="json") for o in motion.observations if o.metric_id == LEAN]
    assert found == case["expected_trunk"]
    _read(pose, motion)


def test_the_shared_file_is_what_the_generator_builds() -> None:
    assert json.loads(json.dumps(motion_cases.median_document())) == SHARED


def test_the_expected_medians_are_those_of_an_exhaustive_search() -> None:
    """The hand-made answers of the whole clips, scope by scope."""
    checked = 0
    for case in SHARED["clips"]:
        times = [f["pts_ms"] for f in case["pose"]["frames"]]
        for o in case["expected_trunk"]:
            if o["statistic"] == "median":
                inside = [
                    lean
                    for t, lean in zip(times, case["leans"], strict=True)
                    if o["phase_id"] is None or o["start_pts_ms"] <= t <= o["end_pts_ms"]
                ]
                assert direction_by_search(_thousandths(inside)) == o["value"]
                checked += 1
    assert checked == 7


def test_minus_180_and_180_are_one_direction() -> None:
    """A lean of exactly -180 has the same median as 180, written as 180."""
    assert domain.median_direction([-180.0]) == 180.0
    assert domain.median_direction([-180.0, 180.0, -180.0]) == 180.0
    assert domain.median_direction([-180.0, 179.0]) == 179.5
    assert domain.median_direction([-180.0, -179.0]) == -179.5
    assert domain.median_direction([-180.0, 0.0]) is None


def test_the_middle_of_two_values_is_written_like_in_dart() -> None:
    """The middles are 0.0625, -0.0625 and 0.1875: exact ties, which go to the even digit."""
    assert domain.median_direction([0.062, 0.063]) == 0.062
    assert domain.median_direction([-0.062, -0.063]) == -0.062
    assert domain.median_direction([0.187, 0.188]) == 0.188


def _some_leans(rng: random.Random) -> list[float]:
    """Few or many directions, close to each other or anywhere, often equal, and often with the
    same ones on the other side or a third of the circle away, give or take a thousandth."""
    step = rng.choice([1, 500, 1000, 15_000, 30_000, 60_000, 90_000])
    width = rng.choice([3, 10, 360_000 // step])
    centre = rng.choice([0, 180_000, rng.randrange(360_000)])
    values = [centre + step * rng.randint(-width, width) for _ in range(rng.randint(1, 12))]
    around = rng.choice([[], [], [180_000], [120_000, 240_000]])
    values += [v + by + rng.choice([0] * 20 + [-1, 1]) for by in around for v in values]
    return [((v + 180_000) % 360_000 - 180_000) / 1000 for v in values]


def test_random_directions_agree_with_an_exhaustive_search() -> None:
    rng = random.Random(1520)  # noqa: S311
    unknown = 0
    for _ in range(3000):
        values = _some_leans(rng)
        found = domain.median_direction(values)
        expected = direction_by_search(_thousandths(list(values)))
        if expected is None or found is None:
            assert found is expected, values
            unknown += 1
        else:
            assert -180 < found <= 180
            # The middle of two values may end in half a thousandth: written with three decimals.
            assert _apart(found, expected) <= 0.0005 + 1e-9, values
        rng.shuffle(values)
        assert domain.median_direction(values) == found, "the order does not matter"
    assert 200 < unknown < 2000


def test_turning_every_value_turns_the_median() -> None:
    rng = random.Random(1521)  # noqa: S311
    for _ in range(1000):
        values = _some_leans(rng)
        by = rng.randint(-359_999, 359_999) / 1000
        turned = [round(math.remainder(v + by, 360), 3) for v in values]
        before, after = domain.median_direction(values), domain.median_direction(turned)
        if before is None or after is None:
            assert before is after, (values, by)
        else:
            assert _apart(after, before + by) <= 0.001 + 1e-9, (values, by)


def test_values_on_less_than_half_a_circle_keep_their_ordinary_median() -> None:
    """Also before rounding to three decimals: a usual clip keeps the number it had."""
    rng = random.Random(1522)  # noqa: S311
    for _ in range(2000):
        low = rng.uniform(-179.9, 0)
        width = rng.choice([0.002, 1, 179.8])
        values = [rng.uniform(low, low + width) for _ in range(rng.randint(1, 40))]
        assert domain.median_direction(values) == round(median(values), 3), values


def test_the_reader_takes_every_near_tie_the_engine_writes() -> None:
    """Uniqueness is decided on the thousandths that are written, so both decide alike."""
    rng = random.Random(1523)  # noqa: S311
    unknown = 0
    for _ in range(250):
        values: list[float | None] = [
            # Bodies that lean a fraction of the last decimal to either side of a tie.
            math.remainder(v + rng.choice([0, 0, 1]) * rng.uniform(-0.0011, 0.0011), 360)
            for v in _some_leans(rng)
        ]
        pose = leaning(values)
        motion = analyze_clip(pose, dominant_foot=None, contact_pts_ms=0)
        written, whole = _trunk(motion)
        expected = direction_by_search(_thousandths(written))
        assert (whole.value is None) == (expected is None), values
        if whole.value is not None and expected is not None:
            assert _apart(whole.value, expected) <= 0.001 + 1e-9, values
        unknown += expected is None
        _read(pose, motion)
    assert 10 < unknown < 200


def test_a_joint_angle_keeps_its_ordinary_median_and_version_1() -> None:
    """0 and 180 degrees are a closed and a straight knee, not two opposite directions."""
    straight, closed = (motion_cases.geometry_pose(degrees) for degrees in (180, 0))
    data = straight.model_dump(mode="json")
    data["frames"][1]["landmarks"] = closed.model_dump(mode="json")["frames"][1]["landmarks"]
    data["frames"] = data["frames"][:2]
    data["coverage"] |= {"frames_decoded": 2, "frames_analyzed": 2, "frames_with_one_pose": 2}
    data["duration_ms"] = data["frames"][-1]["pts_ms"]
    motion = analyze_clip(PoseSequence.model_validate(data), dominant_foot="right")
    knee = next(o for o in motion.observations if o.metric_id == "right_knee_angle")
    assert (knee.value, knee.method_version) == (90.0, 1)

    kicked = analyze_clip(clip(kick), dominant_foot="right")
    joints = [o for o in kicked.observations if o.metric_id != LEAN]
    assert {o.method_version for o in joints} == {1}
    assert {s.method_version for s in kicked.series if s.metric_id != LEAN} == {1}


def test_ten_thousand_frames_take_well_under_a_second() -> None:
    rng = random.Random(1524)  # noqa: S311
    values = [rng.uniform(-180, 180) for _ in range(10_000)]
    started = time.perf_counter()
    assert domain.median_direction(values) is not None
    assert time.perf_counter() - started < 0.5
