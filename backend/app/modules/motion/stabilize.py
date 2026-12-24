"""Experimental landmark stabilisation of one clip (Prompt 13); not part of the analysis pipeline.

Only the x and y of usable landmarks change. Frames, timestamps, statuses and unusable marks are
kept, nothing missing is filled in, and no filter runs across a frame that is not exactly one
person, across a gap longer than ``max_gap_ms``, across an unusable sample of the same landmark or
across clips (one PoseSequence is one clip). ``median`` and ``hampel`` look one window ahead
(offline); ``ema`` and ``one_euro`` use only the past.
"""

import math
from dataclasses import dataclass
from itertools import pairwise
from statistics import median
from typing import Any, Literal

from app.modules.motion.geometry import np, pixel_points
from app.modules.motion.phases import PhaseConfig, kinematics
from app.modules.pose.domain import PoseSequence

Method = Literal["median", "hampel", "ema", "one_euro"]


@dataclass(frozen=True, slots=True)
class Stabilizer:
    method: Method
    window: int = 3
    """Frames of ``median`` and ``hampel``; odd."""
    threshold: float = 3.0
    """``hampel``: a sample this many scaled MADs from its window's median is an outlier."""
    floor_torso: float = 0.05
    """``hampel``: deviations smaller than this many torso lengths are never replaced."""
    tau_ms: float = 60.0
    """``ema`` time constant."""
    min_cutoff_hz: float = 2.0
    """``one_euro`` cut-off at rest; ``beta`` raises it with speed (pixels per second)."""
    beta: float = 0.01
    d_cutoff_hz: float = 1.0
    max_gap_ms: int = 150

    @property
    def causal(self) -> bool:
        return self.method in ("ema", "one_euro")


def _runs(sequence: PoseSequence, max_gap_ms: int) -> list[list[int]]:
    """Stretches of consecutive one-person frames with times at most ``max_gap_ms`` apart."""
    runs: list[list[int]] = []
    current: list[int] = []
    for frame in sequence.frames:
        if frame.status != "pose" or frame.pts_ms is None:
            current = []
            continue
        if current:
            before = sequence.frames[current[-1]].pts_ms
            assert before is not None  # noqa: S101
            if frame.pts_ms - before > max_gap_ms:
                current = []
        if not current:
            runs.append(current)
        current.append(frame.index)
    return runs


def _segments(run: list[int], values: Any) -> list[list[int]]:
    """``run`` split wherever this landmark coordinate is unusable."""
    parts: list[list[int]] = [[]]
    for i in run:
        if np.isfinite(values[i]):
            parts[-1].append(i)
        elif parts[-1]:
            parts.append([])
    return [part for part in parts if part]


def _windowed(samples: list[float], index: int, window: int) -> list[float]:
    half = min(window // 2, index, len(samples) - 1 - index)  # symmetric, so no shift at the ends
    return samples[index - half : index + half + 1]


def _filter(
    samples: list[float], times: list[int], stabilizer: Stabilizer, floor: float
) -> list[float]:
    method = stabilizer.method
    if method == "median":
        return [median(_windowed(samples, i, stabilizer.window)) for i in range(len(samples))]
    if method == "hampel":
        out = list(samples)
        for i, value in enumerate(samples):
            window = _windowed(samples, i, stabilizer.window)
            middle = median(window)
            spread = 1.4826 * median([abs(v - middle) for v in window])
            if abs(value - middle) > max(floor, stabilizer.threshold * spread):
                out[i] = middle
        return out
    out = [samples[0]]
    if method == "ema":
        for (before, now), value in zip(pairwise(times), samples[1:], strict=True):
            alpha = 1 - math.exp(-(now - before) / stabilizer.tau_ms)
            out.append(out[-1] + alpha * (value - out[-1]))
        return out

    def alpha_of(cutoff: float, dt: float) -> float:
        return 1 / (1 + 1 / (2 * math.pi * cutoff * dt))

    speed = 0.0
    for (before, now), value in zip(pairwise(times), samples[1:], strict=True):
        dt = (now - before) / 1000
        raw = (value - out[-1]) / dt
        speed += alpha_of(stabilizer.d_cutoff_hz, dt) * (raw - speed)
        cutoff = stabilizer.min_cutoff_hz + stabilizer.beta * abs(speed)
        out.append(out[-1] + alpha_of(cutoff, dt) * (value - out[-1]))
    return out


def stabilize(sequence: PoseSequence, stabilizer: Stabilizer) -> PoseSequence:
    """A copy of ``sequence`` with the usable landmark positions filtered."""
    points = pixel_points(sequence)
    torso = kinematics(sequence, points, PhaseConfig()).torso or 0.0
    floor = stabilizer.floor_torso * torso
    filtered = points.copy()
    for run in _runs(sequence, stabilizer.max_gap_ms):
        for joint in range(points.shape[1]):
            for axis in (0, 1):
                values = points[:, joint, axis]
                for part in _segments(run, values):
                    times = [t for i in part if (t := sequence.frames[i].pts_ms) is not None]
                    out = _filter([float(values[i]) for i in part], times, stabilizer, floor)
                    filtered[part, joint, axis] = out
    data = sequence.model_dump()
    size = (sequence.display_width, sequence.display_height)
    for position, frame in enumerate(data["frames"]):
        rows = frame["landmarks"]
        if rows is None:
            continue
        for joint, row in enumerate(rows):
            x, y = filtered[position, joint]
            if np.isfinite(x) and np.isfinite(y):  # unusable landmarks stay as they were
                rows[joint] = (float(x) / size[0], float(y) / size[1], *row[2:])
    return PoseSequence.model_validate(data)
