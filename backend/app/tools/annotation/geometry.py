"""Angles and coordinates of hand-placed points, without NumPy.

The angles are the engine's definitions (``app.modules.motion.geometry``), written a second time so
that a label does not come out of the code it will judge; a test holds the two together. They are
angles in the image plane, not in the body.

Points are ``display_normalized``: x and y from 0 to 1 over the upright picture.
"""

import math
from collections.abc import Mapping
from typing import NamedTuple

ANGLE_METHOD = "angle_2d_display_pixels"
LEAN_METHOD = "trunk_lean_image_plane"
METHOD_VERSION = 1
DEGENERATE_PX = 1e-6

SIDES = ("left", "right")
LANDMARKS = tuple(
    f"{side}_{joint}"
    for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
    for side in SIDES
)
# metric -> the points it needs; for a joint angle the middle one is the vertex.
METRIC_POINTS: dict[str, tuple[str, ...]] = {
    f"{side}_{joint}_angle": (f"{side}_{a}", f"{side}_{joint}", f"{side}_{b}")
    for a, joint, b in (
        ("hip", "knee", "ankle"),
        ("shoulder", "hip", "knee"),
        ("shoulder", "elbow", "wrist"),
    )
    for side in SIDES
} | {LEAN_METHOD: ("left_hip", "right_hip", "left_shoulder", "right_shoulder")}


class Point(NamedTuple):
    """In display pixels. ``error`` is how far the true point may be from it."""

    x: float
    y: float
    error: float


class Box(NamedTuple):
    x: float
    y: float
    width: float
    height: float


def method_of(metric_id: str) -> str:
    return LEAN_METHOD if metric_id == LEAN_METHOD else ANGLE_METHOD


def _swing(a: Point, b: Point) -> float:
    """How far the direction a->b may turn, in degrees, while both ends stay within their error."""
    length, error = math.hypot(b.x - a.x, b.y - a.y), a.error + b.error
    return 180.0 if error >= length else math.degrees(math.asin(error / length))


def joint_angle(a: Point, b: Point, c: Point) -> tuple[float, float] | None:
    """(degrees, uncertainty) of the angle ABC in [0, 180]; None when an arm has no length."""
    ba, bc = (a.x - b.x, a.y - b.y), (c.x - b.x, c.y - b.y)
    norm = math.hypot(*ba) * math.hypot(*bc)
    if not norm > DEGENERATE_PX**2:
        return None
    cosine = (ba[0] * bc[0] + ba[1] * bc[1]) / norm
    degrees = math.degrees(math.acos(max(-1.0, min(1.0, cosine))))
    return degrees, min(180.0, _swing(a, b) + _swing(b, c))


def _middle(a: Point, b: Point) -> Point:
    return Point((a.x + b.x) / 2, (a.y + b.y) / 2, (a.error + b.error) / 2)


def trunk_lean(points: tuple[Point, ...]) -> tuple[float, float] | None:
    """Signed degrees of mid-hip -> mid-shoulder from upright; + leans to the right of the image."""
    left_hip, right_hip, left_shoulder, right_shoulder = points
    bottom, top = _middle(left_hip, right_hip), _middle(left_shoulder, right_shoulder)
    dx, dy = top.x - bottom.x, top.y - bottom.y
    if not math.hypot(dx, dy) > DEGENERATE_PX:
        return None
    return math.degrees(math.atan2(dx, -dy)), _swing(bottom, top)


def measure(metric_id: str, points: Mapping[str, Point]) -> tuple[float, float] | None:
    """(degrees, uncertainty); None when the points coincide. Every point it needs is there."""
    needed = tuple(points[name] for name in METRIC_POINTS[metric_id])
    return trunk_lean(needed) if metric_id == LEAN_METHOD else joint_angle(*needed)


def _fit(stage: tuple[float, float], view: Box) -> tuple[float, float, float]:
    """(scale, left, top): ``view`` centred in ``stage`` as large as it fits, bars at the rest.

    The page draws with the same rule (SVG ``xMidYMid meet``, CSS ``object-fit: contain``).
    """
    scale = min(stage[0] / view.width, stage[1] / view.height)
    return scale, (stage[0] - view.width * scale) / 2, (stage[1] - view.height * scale) / 2


def click_to_picture(
    click: tuple[float, float], stage: tuple[float, float], view: Box, size: tuple[int, int]
) -> tuple[float, float] | None:
    """A click in the stage -> normalised picture coordinates; None beside the picture.

    ``view`` is the visible part of the picture in display pixels (all of it, or a zoomed part).
    """
    scale, left, top = _fit(stage, view)
    dx, dy = (click[0] - left) / scale, (click[1] - top) / scale
    if not (0 <= dx <= view.width and 0 <= dy <= view.height):
        return None
    x, y = (view.x + dx) / size[0], (view.y + dy) / size[1]
    return (x, y) if 0 <= x <= 1 and 0 <= y <= 1 else None


def picture_to_stage(
    point: tuple[float, float], stage: tuple[float, float], view: Box, size: tuple[int, int]
) -> tuple[float, float]:
    scale, left, top = _fit(stage, view)
    return (
        left + (point[0] * size[0] - view.x) * scale,
        top + (point[1] * size[1] - view.y) * scale,
    )
