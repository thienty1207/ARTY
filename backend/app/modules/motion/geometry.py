"""2D geometry in display pixels with NumPy, vectorised over frames.

Points are multiplied by the frame width and height first, so a 16:9 and a 9:16 frame give the
same angle for the same body. A missing point is NaN and stays NaN.
"""

import importlib
from typing import Any

from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import LANDMARK_COUNT

np: Any = importlib.import_module("numpy")

_DEGENERATE = 1e-6  # pixels


def pixel_points(sequence: PoseSequence) -> Any:
    """Array (frames, 33, 2) of usable landmarks in display pixels, NaN where unusable."""
    points = np.full((len(sequence.frames), LANDMARK_COUNT, 2), np.nan)
    scale = np.array([sequence.display_width, sequence.display_height], dtype=float)
    for position, frame in enumerate(sequence.frames):
        if frame.landmarks is None:
            continue
        unusable = {i for indexes in (frame.unusable or {}).values() for i in indexes}
        for landmark, row in enumerate(frame.landmarks):
            x, y = row[0], row[1]
            if landmark not in unusable and x is not None and y is not None:
                points[position, landmark] = (x, y)
    return points * scale


def angle_at(a: Any, b: Any, c: Any) -> Any:
    """Angle ABC in degrees, in [0, 180]; NaN when a point is missing or two coincide."""
    ba = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    bc = np.asarray(c, dtype=float) - np.asarray(b, dtype=float)
    norm = np.linalg.norm(ba, axis=-1) * np.linalg.norm(bc, axis=-1)
    dot = np.sum(ba * bc, axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        cosine = np.where(norm > _DEGENERATE**2, dot / norm, np.nan)
        return np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))


def lean_from_vertical(bottom: Any, top: Any) -> Any:
    """Signed degrees of bottom->top from the image's upward direction; + leans to image right."""
    vector = np.asarray(top, dtype=float) - np.asarray(bottom, dtype=float)
    dx, dy = vector[..., 0], vector[..., 1]
    length = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dx, -dy))
    with np.errstate(invalid="ignore"):
        return np.where(length > _DEGENERATE, angle, np.nan)


def midpoint(a: Any, b: Any) -> Any:
    return (np.asarray(a, dtype=float) + np.asarray(b, dtype=float)) / 2
