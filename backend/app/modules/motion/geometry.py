"""2D geometry in display pixels with NumPy, vectorised over frames.

Points are multiplied by the frame width and height first, so a 16:9 and a 9:16 frame give the
same angle for the same body. A missing point is NaN and stays NaN.
"""

import importlib
from typing import Any

from app.modules.motion.domain import DEGENERATE_PX
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import LANDMARK_COUNT

np: Any = importlib.import_module("numpy")


def pixel_points(sequence: PoseSequence) -> Any:
    """Array (frames, 33, 2) of usable landmarks in display pixels, NaN where unusable."""
    points = np.full((len(sequence.frames), LANDMARK_COUNT, 2), np.nan)
    scale = np.array([sequence.display_width, sequence.display_height], dtype=float)
    for position, frame in enumerate(sequence.frames):
        rows = frame.landmarks or []
        for landmark in frame.usable_landmarks():
            points[position, landmark] = rows[landmark][:2]
    return points * scale


def angle_at(a: Any, b: Any, c: Any) -> Any:
    """Angle ABC in degrees, in [0, 180]; NaN when a point is missing or two coincide."""
    ba = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    bc = np.asarray(c, dtype=float) - np.asarray(b, dtype=float)
    norm = np.linalg.norm(ba, axis=-1) * np.linalg.norm(bc, axis=-1)
    dot = np.sum(ba * bc, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        cosine = np.where(norm > DEGENERATE_PX**2, dot / norm, np.nan)
        return np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))


def lean_from_vertical(bottom: Any, top: Any) -> Any:
    """Signed degrees of bottom->top from the image's upward direction; + leans to image right."""
    vector = np.asarray(top, dtype=float) - np.asarray(bottom, dtype=float)
    dx, dy = vector[..., 0], vector[..., 1]
    length = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dx, -dy))
    with np.errstate(invalid="ignore"):
        return np.where(length > DEGENERATE_PX, angle, np.nan)


def turn(start: float, end: float) -> float:
    """Signed degrees from ``start`` to ``end`` the short way round, in [-180, 180]: a trunk that
    leans -179 and then 179 degrees has turned by 2, not by 358. Joint angles (0 to 180) differ
    by at most 180, so for them it is the plain difference."""
    difference = end - start
    if difference > 180:
        return difference - 360
    return difference + 360 if difference < -180 else difference


def midpoint(a: Any, b: Any) -> Any:
    return (np.asarray(a, dtype=float) + np.asarray(b, dtype=float)) / 2
