"""Synthetic skeletons for the numerical and phase tests: exact geometry, no video, no model.

A side view of a person facing image right. Points are display pixels; landmarks are written
normalised to the frame, as a pose model reports them. Nothing here is evidence that a model can
see a person or that a phase rule is right for real football.
"""

import math
from collections.abc import Callable, Sequence
from random import Random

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
    # The engines are tested on bodies turned on purpose, which the extractor does not measure
    # (P17-19): as in a document written before that rule, nothing says so here.
    frames = [
        f.model_copy(
            update={"unusable": {k: v for k, v in f.unusable.items() if k != "upside_down"} or None}
        )
        if f.unusable and "upside_down" in f.unusable
        else f
        for f in result.frames
    ]
    return result.model_copy(update={"frames": frames})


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


def trunk_at(hips: Point, lean: float) -> Body:
    """The shoulders one trunk length from the hips, ``lean`` degrees from straight up, + to the
    right of the image. Left and right are apart, so that neither pair coincides."""
    angle = math.radians(lean)
    x, y = hips[0] + TORSO * math.sin(angle), hips[1] - TORSO * math.cos(angle)
    return {
        "right_hip": (hips[0] + 4, hips[1]),
        "left_hip": (hips[0] - 4, hips[1]),
        "right_shoulder": (x + 4, y),
        "left_shoulder": (x - 4, y),
    }


def exactly(pose: PoseSequence, bodies: Sequence[list[list[RawLandmark]]]) -> PoseSequence:
    """The same clip with its points as they were given: a pose is written with 5 decimals, which
    moves a lean by some thousandths of a degree."""
    data = pose.model_dump(mode="json")
    for frame, people in zip(data["frames"], bodies, strict=True):
        for row, point in zip(frame["landmarks"] or [], people[0] if people else [], strict=True):
            row[:2] = [point.x, point.y]
    return PoseSequence.model_validate(data)


def leaning(leans: Sequence[float | None]) -> PoseSequence:
    """One frame per lean, 30 a second, with only the trunk in sight; nobody where it is None."""
    bodies = [
        [] if lean is None else [landmarks(trunk_at((640.0, 360.0), lean), 1280, 720)]
        for lean in leans
    ]
    return exactly(sequence(bodies, [round(i * 1000 / 30) for i in range(len(leans))]), bodies)


def direction_by_search(thousandths: Sequence[int]) -> float | None:
    """The oracle of the median direction: degrees in (-180, 180], or None when it is not unique.

    It follows the definition and nothing else. The sum of the distances round the circle is a
    straight line between neighbours among the values and their opposites, so its lowest places are
    found by trying each of those and the middle of each gap. It is slow, and shares no step with
    the engines, which walk once over sorted values.
    """
    whole = 720_000  # half thousandths of a degree, so that the middle of a gap is a whole number
    values = [2 * v % whole for v in thousandths]

    def total(at: int) -> int:
        return sum(min((at - v) % whole, (v - at) % whole) for v in values)

    corners = sorted({at % whole for v in values for at in (v, v + whole // 2)})
    gaps = list(zip(corners, [*corners[1:], corners[0] + whole], strict=True))
    lowest = min(map(total, corners))
    low = [total(at) == lowest for at in corners]
    # A gap is low all along when both of its ends and its middle are.
    flat = [total((a + b) // 2) == lowest for a, b in gaps]
    starts = [i for i in range(len(corners)) if low[i] and not flat[i - 1]]
    if len(starts) != 1:
        return None
    start = end = starts[0]
    while flat[end % len(corners)]:
        end += 1
    turns, at = divmod(end, len(corners))
    middle = (corners[start] + corners[at] + turns * whole) / 2 % whole
    return (middle - whole if middle > whole / 2 else middle) / 2000


def turned(motion: Callable[[float], Body], degrees: float) -> Callable[[float], Body]:
    """The same movement with the camera turned round the player: 0 is the side view, 90 the front.

    Far away (no perspective): what goes forward shortens by the cosine, heights stay, and the two
    sides of the body, 30 px from its middle, come apart by the sine.
    """
    forward, across = math.cos(math.radians(degrees)), 30 * math.sin(math.radians(degrees))

    def body(t: float) -> Body:
        return {
            name: (
                640 + (x - 640) * forward + (-across if name.startswith("right") else across),
                y,
            )
            for name, (x, y) in motion(t).items()
        }

    return body


STEP_MS = 125


def stepped(right: int, left: int = 0, *, step_ms: int = STEP_MS) -> PoseSequence:
    """A kick whose fastest ankle is known exactly: ``right`` (and ``left``) times 2 torso lengths a
    second at 125 ms a step, so 3 is exactly 6 and 5 is exactly 10.

    Everything lies on a grid of 32 px in 1024, which 5 decimals hold exactly. The trunk is 4 units
    long. The ankle is still on frames 0 to 3, goes back one unit a frame until frame 6 (the knee
    bends from 180 to 135 degrees), forward ``right`` units a frame until frame 9, and stays there.
    ``step_ms`` is the time of each step after frame 6.
    """
    bodies = []
    for frame in range(14):
        back, fast = min(max(frame - 3, 0), 3), min(max(frame - 6, 0), 3)
        body: Body = {}
        for side, units in (("right", right), ("left", left)):
            moved = fast * units - back if units else 0
            body |= {
                f"{side}_shoulder": (16.0, 10.0), f"{side}_hip": (16.0, 14.0),
                f"{side}_knee": (16.0, 17.0), f"{side}_ankle": (16.0 + moved, 20.0),
            }  # fmt: skip
        bodies.append([landmarks({k: (x * 32, y * 32) for k, (x, y) in body.items()}, 1024, 1024)])
    times = [STEP_MS * min(i, 6) + step_ms * max(i - 6, 0) for i in range(14)]
    return sequence(bodies, times, width=1024, height=1024)


def kick_and_flick(t: float) -> Body:
    """The kick; the leg stays up, bends its knee from 170 to 50 until 2.2 s and opens it again."""
    if t < 1.9:
        return kick(t)
    knee = 170 - 120 * smooth(t, 1.85, 2.2) + 120 * smooth(t, 2.2, 2.4)
    return side_view(600, (90.0, knee), (0.0, 176.0))


def kick_after_a_step(knee: float, front: float) -> Callable[[float], Body]:
    """A running step whose heel comes up, then a kick. The leg is furthest back at 1.15 s with its
    knee at ``knee`` degrees; the strike lasts until 1.45 s and lifts the thigh to ``front``."""

    def body(t: float) -> Body:
        heel = smooth(t, 0.35, 0.55) - smooth(t, 0.55, 0.75)
        back, strike = smooth(t, 0.9, 1.15), smooth(t, 1.15, 1.45)
        thigh = -20 * smooth(t, 0.35, 0.5) + 45 * smooth(t, 0.5, 0.7) - 25 * smooth(t, 0.7, 0.9)
        thigh += -20 * back + (20 + front) * strike
        angle = 175 - 115 * heel - (175 - knee) * back + (170 - knee) * strike
        return side_view(200 + 250 * min(t, 1.3), (thigh, angle), (0.0, 176.0))

    return body


def slow_kick_after_a_step(t: float) -> Body:
    """A running step whose heel comes up fast (0.35 to 0.75 s), then a kick slower than walking.
    The leg goes back from 0.9 to 1.4 s and forward to 2.2 s."""
    heel = smooth(t, 0.35, 0.55) - smooth(t, 0.55, 0.75)
    back, strike = smooth(t, 0.9, 1.4), smooth(t, 1.4, 2.2)
    thigh = -20 * smooth(t, 0.35, 0.5) + 20 * smooth(t, 0.5, 0.7) - 25 * back + 50 * strike
    return side_view(400, (thigh, 175 - 115 * heel - 50 * back + 45 * strike), (0.0, 176.0))


def heels_up(t: float) -> Body:
    """Both heels come up behind in 0.2 s and go down again."""
    leg = (0.0, 178 - 118 * (smooth(t, 1.0, 1.2) - smooth(t, 1.2, 1.4)))
    return side_view(400, leg, leg)


def on_a_grid(feet: Sequence[tuple[int, int, int, int]], step_ms: int = STEP_MS) -> PoseSequence:
    """One frame per ``(knee x, knee y, ankle x, ankle y)`` of the right leg from its hip, in units
    of 32 px that 5 decimals hold exactly. The trunk is 4 units long, so that one unit is exactly a
    quarter of it. The left leg stands."""
    bodies = []
    for knee_x, knee_y, ankle_x, ankle_y in feet:
        body: Body = {
            "right_shoulder": (12, 6), "right_hip": (12, 10),
            "right_knee": (12 + knee_x, 10 + knee_y), "right_ankle": (12 + ankle_x, 10 + ankle_y),
            "left_shoulder": (12, 6), "left_hip": (12, 10),
            "left_knee": (12, 14), "left_ankle": (12, 18),
        }  # fmt: skip
        bodies.append([landmarks({k: (x * 32, y * 32) for k, (x, y) in body.items()}, 1024, 1024)])
    return sequence(bodies, [i * step_ms for i in range(len(feet))], width=1024, height=1024)


def forward_and_back(units: int, step_ms: int = 60) -> PoseSequence:
    """The knee is bent most (135 degrees) on frame 6. The foot comes forward, goes back by
    ``units`` with a knee that stays straight within 13 degrees, and comes forward again: contact on
    frame 12."""
    back = [(0, 4, -x, 8) for x in (0, 0, 0, 1, 2, 3, 4)]
    straight = {1: (1, 4, 3, 8), 2: (1, 4, 2, 8)}[units]
    end = [(4, 4, 8, 8), *[(7, 4, 14, 8)] * 4]
    feet = [*back, (0, 4, 0, 8), *[(2, 4, 4, 8)] * 2, *[straight] * 2, *end]
    return on_a_grid(feet, step_ms)


def fast_twice(first: int, second: int, bend: int) -> PoseSequence:
    """The ankle goes back 3 units (knee 143 degrees) on frame 6 and forward in 3 frames, by one
    unit less than ``first``, ``first`` and one more: the median speed is highest at ``first``. It
    comes back slowly, one unit a frame, until it is ``bend`` units behind the hip (3: knee 143
    degrees, 2: 153), and goes forward again in the same way with ``second``. 60 ms a frame: one
    unit is 4.2 torso lengths a second."""

    def strike(start: int, top: int) -> list[int]:
        return [start + top - 1, start + 2 * top - 1, start + 3 * top]

    x = [0, 0, 0, 0, -1, -2, -3, *strike(-3, first)]
    x += range(x[-1] - 1, -bend - 1, -1)
    x += strike(-bend, second)
    x += [x[-1]] * 4
    return on_a_grid([(max(i, 0) // 2, 4, i, 8) for i in x], 60)


def bent_while_moving(units: int) -> PoseSequence:
    """The knee stays at 90 degrees from 375 to 750 ms, and between 500 and 625 the foot moves
    ``units`` back. Contact at 1000."""
    bent = [(0, 4, -4, 4)] * 2 + [(0, 4, -4 - units, 4)] * 2
    start = [(0, 4, 0, 8)] * 2 + [(0, 4, -2, 6)]
    return on_a_grid([*start, *bent, (0, 4, 0, 8), (3, 4, 6, 8), *[(6, 4, 12, 8)] * 5])


def mirrored(motion: Callable[[float], Body]) -> Callable[[float], Body]:
    """The same movement by the other leg, going the other way."""

    def body(t: float) -> Body:
        other = {"left": "right", "right": "left"}
        return {
            f"{other[side]}_{joint}": (1280 - x, y)
            for name, (x, y) in motion(t).items()
            for side, joint in [name.split("_", 1)]
        }

    return body


def noisy(pose: PoseSequence, seed: int, pixels: float = 1.0) -> PoseSequence:
    """Every landmark moved by normal noise of ``pixels`` on each axis."""
    random = Random(seed)  # noqa: S311
    document = pose.model_dump(mode="json")
    for frame in document["frames"]:
        for row in frame["landmarks"] or []:
            row[0] += random.gauss(0, pixels) / document["display_width"]
            row[1] += random.gauss(0, pixels) / document["display_height"]
    return PoseSequence.model_validate(document)


QUICK_STEPS = (  # start_s, period, leg, thigh back, thigh forward, knee
    (0.3, 0.346, "left", 23.2, 26.9, 90),
    (0.646, 0.346, "right", 22.9, 31.4, 75),
)


def quick_step_then_kick(t: float) -> Body:
    """A left step, a right step (0.646 to 0.992 s), then the right-footed kick from 0.992 s,
    furthest back at 1.202 s, with the ball met at about 1.352 s."""
    legs: dict[str, list[float]] = {"right": [0.0, 175.0], "left": [0.0, 175.0]}
    for s, p, leg, back, fwd, knee in QUICK_STEPS:
        u = (t - s) / p
        if 0 <= u <= 1:
            legs[leg][0] += -back * smooth(u, 0, 0.25) + (back + fwd) * smooth(u, 0.25, 0.7)
            legs[leg][0] -= fwd * smooth(u, 0.7, 1.0)
            legs[leg][1] -= (175 - knee) * (smooth(u, 0.0, 0.35) - smooth(u, 0.35, 0.75))
    legs["right"][0] += -54.5 * smooth(t, 0.992, 1.202) + 154.3 * smooth(t, 1.202, 1.477)
    legs["right"][0] -= 59.9 * smooth(t, 1.577, 2.077)
    legs["right"][1] += -110 * smooth(t, 0.992, 1.202) + 105 * smooth(t, 1.202, 1.395)
    x = 220 + 233 * min(t, 0.992) + 80 * smooth(t, 0.992, 1.302)
    return side_view(x, (legs["right"][0], legs["right"][1]), (legs["left"][0], legs["left"][1]))
