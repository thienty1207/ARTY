"""P14-ANNOTATE: angles of hand-placed points and clicks -> picture coordinates.

Expected values are worked out by hand from the drawing in each test.
"""

import math
import random

import pytest
from app.modules.motion.domain import METRICS
from app.modules.pose.landmarks import INDEX
from app.tools.annotation.geometry import (
    LANDMARKS,
    LEAN_METHOD,
    METHOD_VERSION,
    METRIC_POINTS,
    Box,
    Point,
    click_to_picture,
    joint_angle,
    measure,
    method_of,
    picture_to_stage,
)


def _p(x: float, y: float, error: float = 0.0) -> Point:
    return Point(x, y, error)


def _lean(hips: tuple[Point, Point], shoulders: tuple[Point, Point]) -> tuple[float, float] | None:
    names = METRIC_POINTS[LEAN_METHOD]
    return measure(LEAN_METHOD, dict(zip(names, (*hips, *shoulders), strict=True)))


@pytest.mark.parametrize(
    ("a", "b", "c", "degrees"),
    [
        ((0, 0), (0, 10), (0, 20), 180.0),  # a straight leg
        ((0, 0), (0, 10), (10, 10), 90.0),
        ((0, 0), (0, 10), (10, 0), 45.0),
        ((0, 0), (0, 10), (0, 5), 0.0),
        ((10, 0), (0, 0), (-1, math.sqrt(3)), 120.0),
    ],
)
def test_a_joint_angle_is_the_drawn_one(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], degrees: float
) -> None:
    found = joint_angle(_p(*a), _p(*b), _p(*c))
    assert found is not None
    assert found[0] == pytest.approx(degrees, abs=1e-9)
    assert found[1] == 0.0


def test_the_trunk_leans_to_the_right_of_the_image_with_a_plus() -> None:
    hips = (_p(90, 200), _p(110, 200))
    upright = _lean(hips, (_p(80, 100), _p(120, 100)))
    right = _lean(hips, (_p(180, 100), _p(220, 100)))
    left = _lean(hips, (_p(-20, 100), _p(20, 100)))
    assert upright is not None and right is not None and left is not None
    assert upright[0] == 0.0
    assert right[0] == pytest.approx(45.0)
    assert left[0] == pytest.approx(-45.0)


def test_coincident_points_have_no_angle() -> None:
    assert joint_angle(_p(5, 5), _p(5, 5), _p(9, 9)) is None
    assert joint_angle(_p(1, 1), _p(5, 5), _p(5, 5)) is None
    hips = (_p(90, 200), _p(110, 200))
    assert _lean(hips, (_p(110, 200), _p(90, 200))) is None  # both middles are (100, 200)


def test_the_uncertainty_covers_every_point_within_its_error() -> None:
    # Arms of 100 px, 1 px at each end: asin(2/100) per arm.
    found = joint_angle(_p(0, 0, 1), _p(0, 100, 1), _p(100, 100, 1))
    assert found is not None
    assert found[1] == pytest.approx(2 * math.degrees(math.asin(0.02)))
    rng = random.Random(14)  # noqa: S311 - a repeatable test, not a secret
    for _ in range(300):
        exact = [_p(rng.uniform(0, 300), rng.uniform(0, 300), rng.uniform(0.5, 8)) for _ in "abc"]
        given = joint_angle(*exact)
        turns = [rng.uniform(0, 2 * math.pi) for _ in exact]
        moved = [
            _p(p.x + p.error * math.cos(t), p.y + p.error * math.sin(t))
            for p, t in zip(exact, turns, strict=True)
        ]
        other = joint_angle(*moved)
        assert given is not None and other is not None
        assert abs(given[0] - other[0]) <= given[1] + 1e-9


def test_an_error_as_long_as_the_arm_says_nothing_about_the_angle() -> None:
    found = joint_angle(_p(0, 0, 5), _p(0, 10, 5), _p(100, 10, 1))
    assert found is not None and found[1] == 180.0


def test_the_metrics_are_the_ones_of_the_engine() -> None:
    assert set(METRIC_POINTS) == set(METRICS)
    assert set(LANDMARKS) <= set(INDEX)
    assert {name for needed in METRIC_POINTS.values() for name in needed} == set(LANDMARKS)


def test_the_angles_agree_with_the_engine_but_do_not_come_from_it() -> None:
    np = pytest.importorskip("numpy")
    from app.modules.motion import geometry as engine
    from app.modules.motion import metrics as engine_metrics

    assert method_of("left_knee_angle") == engine_metrics.ANGLE_METHOD
    assert method_of(LEAN_METHOD) == engine_metrics.LEAN_METHOD
    # The tool measures one frame, and that rule has not changed since version 1. Version 2 of the
    # engine's trunk lean only summarises the frames of a phase in another way (P14-20).
    assert METHOD_VERSION == 1
    assert engine_metrics.METHOD_VERSIONS == {
        engine_metrics.ANGLE_METHOD: METHOD_VERSION,
        engine_metrics.LEAN_METHOD: 2,
    }
    rng = random.Random(3)  # noqa: S311
    for _ in range(500):
        points = {n: _p(rng.uniform(0, 1920), rng.uniform(0, 1080)) for n in LANDMARKS}
        for metric, needed in METRIC_POINTS.items():
            at = [np.array(points[name][:2]) for name in needed]
            theirs = (
                engine.lean_from_vertical(engine.midpoint(*at[:2]), engine.midpoint(*at[2:]))
                if metric == LEAN_METHOD
                else engine.angle_at(*at)
            )
            ours = measure(metric, points)
            assert ours is not None and ours[0] == pytest.approx(float(theirs), abs=1e-6)


FULL_HD = (1920, 1080)
ALL = Box(0, 0, 1920, 1080)


def test_a_click_skips_the_bars_beside_the_picture() -> None:
    # 1920x1080 in 1000x1000: scale 1000/1920, 562.5 px high, bars of 218.75 px above and below.
    stage = (1000.0, 1000.0)
    assert click_to_picture((500, 500), stage, ALL, FULL_HD) == (0.5, 0.5)
    corner = click_to_picture((0, 218.75), stage, ALL, FULL_HD)
    assert corner == pytest.approx((0.0, 0.0), abs=1e-12)
    assert click_to_picture((250, 359.375), stage, ALL, FULL_HD) == pytest.approx((0.25, 0.25))
    assert click_to_picture((500, 218), stage, ALL, FULL_HD) is None
    assert click_to_picture((500, 782), stage, ALL, FULL_HD) is None
    # An upright phone clip has its bars left and right: 1080x1920 in 1000x960 is 540 px wide.
    phone = (1080, 1920)
    assert click_to_picture((230, 0), (1000, 960), Box(0, 0, *phone), phone) == (0.0, 0.0)
    assert click_to_picture((229, 10), (1000, 960), Box(0, 0, *phone), phone) is None


def test_a_click_in_a_zoomed_part_counts_from_the_whole_picture() -> None:
    # A quarter of the picture from (960, 540), filling 960x540 exactly: 1 px is 1 px.
    view = Box(960, 540, 960, 540)
    assert click_to_picture((0, 0), (960, 540), view, FULL_HD) == (0.5, 0.5)
    assert click_to_picture((480, 270), (960, 540), view, FULL_HD) == (0.75, 0.75)
    # A view that hangs over the edge: beside the picture there is no point.
    assert click_to_picture((900, 100), (960, 540), Box(1500, 0, 960, 540), FULL_HD) is None


def test_there_and_back_is_the_same_point() -> None:
    rng = random.Random(5)  # noqa: S311
    for _ in range(500):
        size = rng.choice([(1920, 1080), (1080, 1920), (640, 480), (333, 777)])
        stage = (rng.uniform(100, 3000), rng.uniform(100, 3000))
        zoom = rng.uniform(1, 20)
        view = Box(
            rng.uniform(0, size[0] * (1 - 1 / zoom)),
            rng.uniform(0, size[1] * (1 - 1 / zoom)),
            size[0] / zoom,
            size[1] / zoom,
        )
        point = (
            (view.x + rng.uniform(0.01, 0.99) * view.width) / size[0],
            (view.y + rng.uniform(0.01, 0.99) * view.height) / size[1],
        )
        back = click_to_picture(picture_to_stage(point, stage, view, size), stage, view, size)
        assert back == pytest.approx(point, abs=1e-9)
