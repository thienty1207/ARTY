"""Synthetic skeletons for the numerical and phase tests: exact geometry, no video, no model.

A side view of a person facing image right. Points are display pixels; landmarks are written
normalised to the frame, as a pose model reports them. Nothing here is evidence that a model can
see a person or that a phase rule is right for real football.
"""

import math
from collections.abc import Callable, Sequence

from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence, Role
from app.modules.pose.extract import extract_pose
from app.modules.pose.landmarks import INDEX, LANDMARK_COUNT
from app.modules.pose.ports import RawLandmark

Point = tuple[float, float]
Body = dict[str, Point]

TORSO = 150.0
THIGH = 110.0
SHANK = 100.0


def landmarks(
    body: Body,
    width: int,
    height: int,
    *,
    hidden: Sequence[str] = (),
    visibility: float = 0.99,
) -> list[RawLandmark]:
    """33 landmarks; points missing from ``body`` sit at the centre with low visibility."""
    result = [RawLandmark(0.5, 0.5, 0.0, 0.1, 0.99)] * LANDMARK_COUNT
    for name, (x, y) in body.items():
        seen = 0.1 if name in hidden else visibility
        result[INDEX[name]] = RawLandmark(x / width, y / height, 0.0, seen, 0.99)
    return result


def sequence(
    bodies: Sequence[list[list[RawLandmark]]],
    pts_ms: Sequence[int | None],
    *,
    width: int = 1280,
    height: int = 720,
    clip_id: str = "clip-synthetic",
    role: Role = "single",
) -> PoseSequence:
    """``bodies[i]`` are the people the fake model reports for frame ``i``."""
    source = FakeFrameSource(pts_ms, width=width, height=height)
    estimator = FakeEstimator(lambda position: bodies[position])
    result, _ = extract_pose(
        clip_id=clip_id,
        role=role,
        source_kind="fake",
        source=source,
        estimator=estimator,
    )
    return result


def smooth(t: float, start: float, end: float) -> float:
    """0 before ``start``, 1 after ``end``, cosine easing between (bell-shaped speed)."""
    u = min(1.0, max(0.0, (t - start) / (end - start)))
    return (1 - math.cos(math.pi * u)) / 2


def _leg(hip: Point, thigh_deg: float, knee_deg: float) -> tuple[Point, Point]:
    """Thigh angle from straight down (+ forward), knee interior angle (180 = straight)."""
    thigh = math.radians(thigh_deg)
    knee = (hip[0] + THIGH * math.sin(thigh), hip[1] + THIGH * math.cos(thigh))
    shank = math.radians(thigh_deg - (180 - knee_deg))
    ankle = (knee[0] + SHANK * math.sin(shank), knee[1] + SHANK * math.cos(shank))
    return knee, ankle


def side_view(hip_x: float, right: tuple[float, float], left: tuple[float, float]) -> Body:
    hip_y = 400.0
    body: Body = {}
    for side, (thigh, knee_angle), offset in (("right", right, 4.0), ("left", left, -4.0)):
        hip = (hip_x + offset, hip_y)
        knee, ankle = _leg(hip, thigh, knee_angle)
        body[f"{side}_hip"] = hip
        body[f"{side}_knee"] = knee
        body[f"{side}_ankle"] = ankle
        body[f"{side}_shoulder"] = (hip_x + offset, hip_y - TORSO)
        body[f"{side}_elbow"] = (hip_x + offset + 20, hip_y - TORSO + 70)
        body[f"{side}_wrist"] = (hip_x + offset + 60, hip_y - TORSO + 100)
    return body


def kick(t: float) -> Body:
    """A right-footed shot: run-up 0-1.0 s, backswing 1.0-1.4 s, strike and follow 1.4-1.9 s."""
    hip_x = 200 + 300 * min(t, 1.0) + 100 * smooth(t, 1.0, 1.6)  # about 2 torso lengths a second
    stride = 8 * math.sin(2 * math.pi * 1.5 * t) if t < 1.0 else 0.0
    thigh = stride - 30 * smooth(t, 1.0, 1.4) + 120 * smooth(t, 1.4, 1.9)
    knee = 175 - 105 * smooth(t, 1.05, 1.4) + 100 * smooth(t, 1.4, 1.7)
    return side_view(hip_x, (thigh, knee), (0.0, 176.0))


def standing(_t: float) -> Body:
    return side_view(400, (0.0, 178.0), (0.0, 178.0))


def walking(t: float) -> Body:
    """Gentle alternating steps, about 4 to 6 torso lengths a second at the ankle."""
    phase = 2 * math.pi * 0.9 * t
    right = (25 * math.sin(phase), 165 - 20 * max(0.0, math.cos(phase)))
    left = (25 * math.sin(phase + math.pi), 165 - 20 * max(0.0, math.cos(phase + math.pi)))
    return side_view(200 + 140 * t, right, left)


def two_kicks(t: float) -> Body:
    return kick(t) if t < 2.2 else kick(t - 1.5)


def clip(
    motion: Callable[[float], Body],
    *,
    seconds: float = 2.6,
    fps: float = 30.0,
    pts_ms: Sequence[int] | None = None,
    hidden: Callable[[int], Sequence[str]] = lambda _i: (),
    people: Callable[[int], int] = lambda _i: 1,
    role: Role = "single",
) -> PoseSequence:
    times = (
        list(pts_ms)
        if pts_ms is not None
        else [round(i * 1000 / fps) for i in range(int(seconds * fps))]
    )
    bodies = [
        [landmarks(motion(t / 1000), 1280, 720, hidden=hidden(i))] * people(i)
        for i, t in enumerate(times)
    ]
    return sequence(bodies, times, role=role)


def upside_down(frame: int) -> Body:
    """Standing on the hands, the trunk swaying one degree about straight down: it leans 179
    degrees on two frames of three and -179 on the third, 2 degrees away and not 358."""
    sway = math.radians(-1.0 if frame % 3 == 2 else 1.0)
    body = standing(0)
    hips = [body["left_hip"], body["right_hip"]]
    middle = ((hips[0][0] + hips[1][0]) / 2, hips[0][1])
    cos, sin = math.cos(math.pi - sway), math.sin(math.pi - sway)
    return {
        name: (
            middle[0] + (x - middle[0]) * cos - (y - middle[1]) * sin,
            middle[1] + (x - middle[0]) * sin + (y - middle[1]) * cos,
        )
        for name, (x, y) in body.items()
    }
