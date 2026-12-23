"""S003-T01: the arithmetic of the 2D angles on synthetic geometry (error ≤ 0.1°).

These check the computation only. They say nothing about how accurate a pose model is on video.
"""

import json
import math

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.geometry import angle_at, lean_from_vertical, np
from app.modules.motion.metrics import ANGLES, TRUNK_LEAN
from app.modules.pose.domain import PoseSequence

from tests.support.pose_synthetic import Body, landmarks, sequence

TOLERANCE = 0.1  # S003-T01


def _angle(vertex: tuple[float, float], a_deg: float, b_deg: float, length: float = 120.0) -> Body:
    """Three points with an interior angle of |a_deg - b_deg| at ``vertex``."""
    a = math.radians(a_deg)
    b = math.radians(b_deg)
    return {
        "a": (vertex[0] + length * math.cos(a), vertex[1] + length * math.sin(a)),
        "vertex": vertex,
        "c": (vertex[0] + length * math.cos(b), vertex[1] + length * math.sin(b)),
    }


def _single_joint(metric_id: str, angle: float, width: int, height: int) -> float:
    metric = next(m for m in ANGLES if m.metric_id == metric_id)
    shape = _angle((width / 2, height / 2), -90, -90 + angle, length=min(width, height) / 4)
    only = dict(zip(metric.points, (shape["a"], shape["vertex"], shape["c"]), strict=True))
    seq = sequence([[landmarks(only, width, height)]] * 3, [0, 33, 66], width=width, height=height)
    motion = analyze_clip(seq, dominant_foot=None)
    observed = next(
        o for o in motion.observations if o.metric_id == metric_id and o.phase_id is None
    )
    assert observed.value is not None
    assert observed.validity == "measured"
    return observed.value


@pytest.mark.parametrize("metric_id", [m.metric_id for m in ANGLES])
@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1080, 1920), (640, 640)])
@pytest.mark.parametrize("angle", [1.0, 45.0, 90.0, 135.0, 179.0, 180.0])
def test_s003_t01_joint_angles_are_exact_on_synthetic_geometry(
    metric_id: str, width: int, height: int, angle: float
) -> None:
    assert _single_joint(metric_id, angle, width, height) == pytest.approx(angle, abs=TOLERANCE)


def test_angle_formula_at_the_edges() -> None:
    zero = angle_at((1.0, 0.0), (0.0, 0.0), (2.0, 0.0))
    straight = angle_at((-1.0, 0.0), (0.0, 0.0), (1.0, 0.0))
    right = angle_at((0.0, 1.0), (0.0, 0.0), (1.0, 0.0))
    assert float(zero) == pytest.approx(0.0, abs=1e-9)
    assert float(straight) == pytest.approx(180.0, abs=1e-9)
    assert float(right) == pytest.approx(90.0, abs=1e-9)


@pytest.mark.parametrize(
    ("a", "b", "c"),
    [
        ((0.0, 0.0), (0.0, 0.0), (1.0, 0.0)),  # zero length
        ((1.0, 1.0), (1.0, 1.0), (1.0, 1.0)),  # all coincide
        ((math.nan, 0.0), (0.0, 0.0), (1.0, 0.0)),  # missing
        ((math.inf, 0.0), (0.0, 0.0), (1.0, 0.0)),  # not finite
    ],
)
def test_degenerate_or_missing_points_give_no_angle(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> None:
    assert not np.isfinite(float(angle_at(a, b, c)))


@pytest.mark.parametrize("shift", [(0.0, 0.0), (137.0, -53.0)])
@pytest.mark.parametrize("scale", [0.5, 1.0, 2.0])
@pytest.mark.parametrize("turn", [0.0, 30.0, 90.0, 200.0])
def test_angles_do_not_change_with_position_scale_or_rotation(
    shift: tuple[float, float], scale: float, turn: float
) -> None:
    shape = _angle((700.0, 520.0), -90 + turn, -90 + turn + 73.0)
    moved = {
        name: (640 + (x - 640) * scale + shift[0], 540 + (y - 540) * scale + shift[1])
        for name, (x, y) in shape.items()
    }
    only = dict(zip(("right_hip", "right_knee", "right_ankle"), moved.values(), strict=True))
    seq = sequence([[landmarks(only, 1920, 1080)]] * 2, [0, 40], width=1920, height=1080)
    motion = analyze_clip(seq, dominant_foot=None)
    series = next(s for s in motion.series if s.metric_id == "right_knee_angle")
    assert series.values == pytest.approx([73.0, 73.0], abs=TOLERANCE)


def test_aspect_ratio_is_corrected_before_measuring() -> None:
    # 45° in pixels of a 16:9 frame; in normalised coordinates it would read about 29°.
    value = _single_joint("right_knee_angle", 45.0, 1920, 1080)
    assert value == pytest.approx(45.0, abs=TOLERANCE)


@pytest.mark.parametrize("lean", [-30.0, 0.0, 15.0])
def test_trunk_lean_is_signed_from_the_image_vertical(lean: float) -> None:
    top = (math.sin(math.radians(lean)) * 100, -math.cos(math.radians(lean)) * 100)
    assert float(lean_from_vertical((0.0, 0.0), top)) == pytest.approx(lean, abs=1e-9)
    body: Body = {}
    for side, dx in (("left", -10.0), ("right", 10.0)):
        body[f"{side}_hip"] = (600 + dx, 700.0)
        body[f"{side}_shoulder"] = (600 + dx + top[0] * 3, 700 + top[1] * 3)
    seq = sequence([[landmarks(body, 1080, 1920)]] * 2, [0, 40], width=1080, height=1920)
    motion = analyze_clip(seq, dominant_foot=None)
    observed = next(
        o for o in motion.observations if o.metric_id == TRUNK_LEAN and o.phase_id is None
    )
    assert observed.value == pytest.approx(lean, abs=TOLERANCE)


def _knee_sequence(visible: list[bool]) -> PoseSequence:
    body = {
        "right_hip": (500.0, 300.0),
        "right_knee": (500.0, 500.0),
        "right_ankle": (700.0, 500.0),
    }
    bodies = [
        [landmarks(body, 1280, 720, hidden=() if seen else ("right_knee",))] for seen in visible
    ]
    return sequence(bodies, [i * 40 for i in range(len(visible))])


def test_s003_t02_missing_landmarks_keep_gaps_and_lower_coverage() -> None:
    seq = _knee_sequence([True, False, False, True, True, True, True, True, False, True])
    motion = analyze_clip(seq, dominant_foot="right")
    series = next(s for s in motion.series if s.metric_id == "right_knee_angle")
    assert [v is None for v in series.values] == [
        False,
        True,
        True,
        False,
        False,
        False,
        False,
        False,
        True,
        False,
    ]
    observed = next(
        o for o in motion.observations if o.metric_id == "right_knee_angle" and o.phase_id is None
    )
    assert observed.value == pytest.approx(90.0, abs=TOLERANCE)
    assert (observed.coverage.numerator, observed.coverage.denominator) == (7, 10)
    assert observed.coverage.ratio == pytest.approx(0.7)


def test_s003_t02_mostly_missing_is_unknown_with_a_reason_never_zero() -> None:
    motion = analyze_clip(_knee_sequence([True] * 3 + [False] * 7), dominant_foot="right")
    observed = next(
        o for o in motion.observations if o.metric_id == "right_knee_angle" and o.phase_id is None
    )
    assert observed.value is None
    assert observed.validity == "unknown"
    assert observed.uncertainty_reason == "insufficient_coverage"
    elbow = next(o for o in motion.observations if o.metric_id == "left_elbow_angle")
    assert (elbow.value, elbow.uncertainty_reason) == (None, "landmarks_unusable")


def test_s003_t02_no_person_measures_nothing_and_does_not_crash() -> None:
    seq = sequence([[]] * 5, [0, 33, 66, 100, 133])
    motion = analyze_clip(seq, dominant_foot="right")
    assert all(o.value is None for o in motion.observations)
    assert all(v is None for s in motion.series for v in s.values)
    assert {p.status for p in motion.phases} == {"unknown"}
    assert {p.reason for p in motion.phases} == {"no_person"}


def test_results_are_json_safe() -> None:
    seq = _knee_sequence([True, False, True])
    motion = analyze_clip(seq, dominant_foot="right")
    for model in (seq, motion):
        json.dumps(model.model_dump(mode="json"), allow_nan=False)
