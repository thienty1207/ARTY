"""P14-ANNOTATE: angles of hand-placed points and clicks -> picture coordinates.

Expected values are worked out by hand from the drawing in each test.
"""

import math
import random
from typing import NamedTuple

import pytest
from app.modules.motion.domain import METRICS
from app.modules.pose.landmarks import INDEX
from app.tools.annotation.geometry import (
    LANDMARKS,
    LEAN_METHOD,
    METHOD_VERSION,
    METRIC_POINTS,
    Box,
    Edges,
    Point,
    click_to_picture,
    joint_angle,
    measure,
    method_of,
    moved_box,
    new_box,
    picture_to_stage,
    resized_box,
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


# The performer's box. By hand: a 200x100 picture in a 400x400 stage has scale 2 and bars of 100 px
# above and below, so the stage point (x, y) is (x / 400, (y - 100) / 200) of the picture.
SMALL, SQUARE = (200, 100), (400.0, 400.0)
WHOLE = Box(0, 0, 200, 100)
DRAWN = Edges(0.25, 0.25, 0.5, 0.75)  # on the stage: x 100 to 200, y 150 to 250
Spot = tuple[float, float]


def _drawn(start: Spot, end: Spot, view: Box = WHOLE) -> Edges | None:
    return new_box(start, end, SQUARE, view, SMALL)


@pytest.mark.parametrize("start", [(100, 150), (100, 250), (200, 150), (200, 250)])
def test_a_box_is_drawn_from_any_corner_to_the_opposite_one(start: Spot) -> None:
    assert _drawn(start, (300 - start[0], 400 - start[1])) == DRAWN


def test_a_drawn_box_stops_at_the_edge_of_the_picture() -> None:
    assert _drawn((100, 150), (900, 390)) == (0.25, 0.25, 1, 1)
    assert _drawn((200, 200), (-50, 20)) == (0, 0, 0.5, 0.5)
    # From one bar to the other: the person fills the height of the picture.
    assert _drawn((100, 10), (200, 390)) == (0.25, 0, 0.5, 1)


def test_a_drawn_box_stops_at_the_edge_of_the_visible_part() -> None:
    # The part from (50, 25), 100x50 px, at scale 4: 200 px high, bars of 100 px again.
    part = Box(50, 25, 100, 50)
    assert _drawn((100, 150), (200, 250), part) == (0.375, 0.375, 0.5, 0.625)
    assert _drawn((100, 150), (900, 390), part) == (0.375, 0.375, 0.75, 0.75)
    # A view that hangs over the edge shows the picture up to its edge only.
    assert _drawn((0, 100), (400, 300), Box(150, 25, 100, 50)) == (0.75, 0.25, 1, 0.75)


def test_a_drag_that_never_touches_the_picture_is_no_box() -> None:
    assert _drawn((10, 10), (390, 90)) is None  # all of it in the bar above
    assert _drawn((10, 310), (390, 390)) is None
    assert _drawn((-90, 110), (-10, 290)) is None
    assert _drawn((410, 110), (490, 290)) is None
    assert _drawn((0, 100), (400, 300), Box(300, 0, 200, 100)) is None  # nothing of it is visible


@pytest.mark.parametrize(
    ("handle", "expected"),
    [  # 40 px to the right and 20 px down on the stage: a tenth of the picture each
        ("n", (0.25, 0.35, 0.5, 0.75)),
        ("s", (0.25, 0.25, 0.5, 0.85)),
        ("w", (0.35, 0.25, 0.5, 0.75)),
        ("e", (0.25, 0.25, 0.6, 0.75)),
        ("nw", (0.35, 0.35, 0.5, 0.75)),
        ("ne", (0.25, 0.35, 0.6, 0.75)),
        ("sw", (0.35, 0.25, 0.5, 0.85)),
        ("se", (0.25, 0.25, 0.6, 0.85)),
    ],
)
def test_a_handle_moves_its_own_edges(handle: str, expected: tuple[float, ...]) -> None:
    # Where the handle was taken makes no difference, so the box does not jump under the pointer.
    for start in ((0, 0), (203, 247)):
        end = (start[0] + 40, start[1] + 20)
        found = resized_box(DRAWN, handle, start, end, SQUARE, WHOLE, SMALL)
        assert found == pytest.approx(expected, abs=1e-12)
        still = [i for i, edge in enumerate("wnes") if edge not in handle]
        assert [found[i] for i in still] == [DRAWN[i] for i in still]  # to the last bit


def test_a_dragged_edge_stops_at_the_edge_and_may_cross_the_other_one() -> None:
    def pulled(handle: str, end: Spot, view: Box = WHOLE) -> Edges:
        return resized_box(DRAWN, handle, (200, 250), end, SQUARE, view, SMALL)

    assert pulled("se", (9000, 9000)) == (0.25, 0.25, 1, 1)
    assert pulled("nw", (-9000, -9000)) == (0, 0, 0.5, 0.75)
    # Taken in the bar beside the picture and pulled further out: still at the edge.
    at_the_edge = Edges(0.25, 0.25, 1, 0.75)
    assert (
        resized_box(at_the_edge, "e", (405, 200), (409, 200), SQUARE, WHOLE, SMALL) == at_the_edge
    )
    # 80 px to the left of the left edge: that one is on the right now.
    assert pulled("e", (20, 250)) == pytest.approx((0.05, 0.25, 0.25, 0.75), abs=1e-12)
    # Seen from x 25 to 125 px and y 25 to 75 px, at scale 4: it stops at x 125, y 75.
    part = Box(25, 25, 100, 50)
    assert pulled("se", (9000, 9000), part) == (0.25, 0.25, 0.625, 0.75)


def test_an_edge_beyond_the_visible_part_is_not_pulled_into_it() -> None:
    part = Box(60, 30, 80, 40)  # scale 5; the box goes from 50 to 100 px
    assert resized_box(DRAWN, "w", (0, 200), (-5, 200), SQUARE, part, SMALL) == DRAWN
    inwards = resized_box(DRAWN, "w", (0, 200), (5, 200), SQUARE, part, SMALL)
    assert inwards == pytest.approx((0.255, 0.25, 0.5, 0.75), abs=1e-12)


def test_a_moved_box_keeps_its_size_and_stops_at_the_edge() -> None:
    def moved(end: Spot, view: Box = WHOLE) -> Edges:
        return moved_box(DRAWN, (150, 200), end, SQUARE, view, SMALL)

    assert moved((190, 220)) == pytest.approx((0.35, 0.35, 0.6, 0.85), abs=1e-12)
    assert moved((9000, 9000)) == (0.75, 0.5, 1, 1)
    assert moved((-9000, -9000)) == (0, 0, 0.25, 0.5)
    assert moved((9000, 200)) == (0.75, 0.25, 1, 0.75)
    # Zoomed in (scale 4), the spot that is held stays in sight: from (62.5, 50) to (125, 75) px.
    part = Box(25, 25, 100, 50)
    assert moved((9000, 9000), part) == pytest.approx((0.5625, 0.5, 0.8125, 1), abs=1e-12)


class _Scene(NamedTuple):
    stage: Spot
    view: Box
    size: tuple[int, int]

    def on_stage(self, x: float, y: float) -> Spot:
        return picture_to_stage((x, y), self.stage, self.view, self.size)

    def seen(self, rng: random.Random) -> Edges:
        """A box within the visible part, at least a hundredth of it wide and high."""
        spans: list[tuple[float, float]] = []
        for start, length, full in zip(self.view[:2], self.view[2:], self.size, strict=True):
            low = rng.uniform(0, 0.9)
            high = rng.uniform(low + 0.01, 1)
            spans.append(((start + low * length) / full, (start + high * length) / full))
        return Edges(spans[0][0], spans[1][0], spans[0][1], spans[1][1])


def _scenes() -> list[_Scene]:
    """Lying, upright and square pictures; stages of 2 to 100000 px with fractions, wider and
    narrower than the picture, so the bars are on both kinds of side; the whole and zoomed 40x."""
    rng = random.Random(16)  # noqa: S311 - a repeatable test, not a secret
    scenes: list[_Scene] = []
    for size in ((1920, 1080), (1080, 1920), (720, 720), (333, 777)):
        for span in ((2, 9), (300, 3000), (30_000, 100_000)):
            for zoom in (1, 1, rng.uniform(1, 40), 40):
                width, height = size[0] / zoom, size[1] / zoom
                left, top = rng.uniform(0, size[0] - width), rng.uniform(0, size[1] - height)
                for shape in (0.4, 1, 2.5):
                    stage = (rng.uniform(*span) * shape, rng.uniform(*span))
                    scenes.append(_Scene(stage, Box(left, top, width, height), size))
    return scenes


# Only the rounding of floating point numbers may differ between the two directions: a part in 1e9
# of the picture, two millionths of a pixel in full HD. How well a person hits the edge (one pixel
# of the stage may be several of the picture) is not in it; that is what uncertainty_px says.
ROUNDING = 1e-9


def test_a_box_goes_to_the_screen_and_back_unchanged() -> None:
    rng = random.Random(17)  # noqa: S311
    bars: set[str] = set()
    for scene in _scenes():
        first, wanted = scene.seen(rng), scene.seen(rng)
        corner, opposite = scene.on_stage(*wanted[:2]), scene.on_stage(*wanted[2:])
        assert new_box(corner, opposite, *scene) == pytest.approx(wanted, abs=ROUNDING)
        # Each corner of the first box is taken to the same corner of the wanted one, in two steps.
        half = resized_box(first, "nw", scene.on_stage(*first[:2]), corner, *scene)
        if half[2:] == first[2:]:  # it did not cross to the other side
            found = resized_box(half, "se", scene.on_stage(*first[2:]), opposite, *scene)
            assert found == pytest.approx(wanted, abs=ROUNDING)
        left, top = scene.on_stage(scene.view.x / scene.size[0], scene.view.y / scene.size[1])
        bars.add("sides" if left > top else "above")
    assert bars == {"sides", "above"}


def test_a_pointer_goes_to_the_picture_and_back_unchanged() -> None:
    """The box that is drawn has its corner where the pointer let go: within a millionth of the
    longer side of the stage."""
    rng = random.Random(18)  # noqa: S311
    for scene in _scenes():
        box = scene.seen(rng)
        start, end = scene.on_stage(*box[:2]), scene.on_stage(*box[2:])
        near = max(scene.stage) * 1e-6
        drawn = new_box(start, end, *scene)
        assert drawn is not None
        assert scene.on_stage(*drawn[:2]) == pytest.approx(start, abs=near)
        assert scene.on_stage(*drawn[2:]) == pytest.approx(end, abs=near)
        pulled = resized_box(drawn, "se", end, start, *scene)  # onto its other corner
        assert scene.on_stage(*pulled[2:]) == pytest.approx(start, abs=near)


def test_a_box_moved_there_and_back_is_where_it_was() -> None:
    rng = random.Random(19)  # noqa: S311
    for scene in _scenes():
        box = scene.seen(rng)
        held = ((box.left + box.right) / 2, (box.top + box.bottom) / 2)
        start = scene.on_stage(*held)
        # Not so far that an edge of the picture stops it.
        across = rng.uniform(-box.left, 1 - box.right) * scene.view.width / scene.size[0] / 3
        end_x = min(max(held[0] + across, scene.view.x / scene.size[0]), 1)
        end = scene.on_stage(end_x, held[1])
        moved = moved_box(box, start, end, *scene)
        assert moved.right - moved.left == pytest.approx(box.right - box.left, abs=ROUNDING)
        assert (moved.top, moved.bottom) == pytest.approx((box.top, box.bottom), abs=ROUNDING)
        assert moved_box(moved, end, start, *scene) == pytest.approx(box, abs=ROUNDING)


def test_no_drag_leaves_the_picture_or_turns_a_box_over() -> None:
    rng = random.Random(20)  # noqa: S311
    for scene in _scenes():
        box = scene.seen(rng)
        reach = 3 * max(scene.stage)
        start, end = ((rng.uniform(-reach, reach), rng.uniform(-reach, reach)) for _ in "ab")
        for found in (
            new_box(start, end, *scene) or box,
            moved_box(box, start, end, *scene),
            *(resized_box(box, h, start, end, *scene) for h in ("n", "se", "w", "ne")),
        ):
            assert 0 <= found.left <= found.right <= 1
            assert 0 <= found.top <= found.bottom <= 1
