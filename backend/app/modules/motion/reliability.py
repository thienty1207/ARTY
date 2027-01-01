"""``arty.reliability`` v1: experimental rules for which summary values the evidence supports.

Not coach validated and not part of the analysis pipeline. :func:`assess` judges the measured
observations of an analysed clip from its PoseSequence and ClipMotion; :func:`gate` returns a copy
in which the ones judged unreliable are unknown, with the reason, their coverage and method kept.
Version 1 also refuses the values at a contact mark that the movement does not support (W37,
ADR-034), and at one that nobody checked (a v1 document). Everything that shows, compares or judges
numbers reads the gated result. Reason codes are free text in ``arty.pose_motion``, and the rules
carry their own version.

The signals say that the evidence for a value is thin or unsteady, never that a kept value is right:
two models or converters can agree on a wrong one.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import median
from typing import Any

from app.modules.motion.domain import ClipMotion, MetricObservation, PhaseId
from app.modules.motion.geometry import np, pixel_points, turn
from app.modules.motion.metrics import metric_arrays, observations
from app.modules.motion.phases import PhaseConfig, input_problem, kicking_side, kinematics, segment
from app.modules.pose.domain import PoseSequence

RULES_VERSION = "arty.reliability/1"
"""Changes whenever a rule or a default below changes."""
PROBES = 4
# A fixed table of signs (no random generator at run time, so that any implementation reproduces the
# probe). Consecutive frames walk through it, which keeps their nudges nearly independent.
# Known limit (W43): the signs follow the number of the frame, so in a clip cut a little earlier or
# later a value near the limit can be shown instead of refused. The number itself stays the same.
_SIGNS = (
    "0111010000001100011001001000110000010011100101011"
    "001101111111100101001100010001101010111111110011"
)
Key = tuple[str, PhaseId | None, str]


@dataclass(frozen=True, slots=True)
class ReliabilityRules:
    """Experimental values; none is validated."""

    version: str = RULES_VERSION
    min_usable_frames: int = 3
    max_gap_ms: int = 150
    """Longest stretch of a phase without a usable value."""
    spike_degrees: float = 30.0
    """A value this far from both neighbours, on the same side of them, is a one-frame excursion."""
    max_spike_ratio: float = 0.1
    max_variability_degrees: float = 15.0
    """Median |second difference| / 2 of neighbouring frames: jitter, not smooth fast motion."""
    max_untimed_ratio: float = 0.1
    probe_offset_torso: float = 0.02
    """Every landmark is nudged this far (torso lengths) and the clip measured again; 0 = off."""
    max_probe_shift_degrees: float = 5.0
    """A value that the nudges move further than this is not reproducible."""


@dataclass(frozen=True, slots=True)
class Verdict:
    metric_id: str
    phase_id: PhaseId | None
    statistic: str
    reasons: tuple[str, ...]
    """Empty: the value is kept. Otherwise the first reason is the one reported."""
    usable_frames: int
    total_frames: int
    longest_gap_ms: int | None
    spikes: int
    variability_degrees: float | None
    probe_shift_degrees: float | None
    """Largest change under the nudges; null when a nudge makes the value unknown."""

    @property
    def reliable(self) -> bool:
        return not self.reasons


def _key(observation: MetricObservation) -> Key:
    return observation.metric_id, observation.phase_id, observation.statistic


def _nudged(points: Any, shift: float, pattern: int) -> Any:
    """Every landmark moved by +-shift in x and in y, the signs read from the fixed table."""
    table = np.array([1.0 if bit == "1" else -1.0 for bit in _SIGNS])
    frame = np.arange(points.shape[0])[:, None]
    joint = np.arange(points.shape[1])[None, :]
    moves = [
        table[(frame + 31 * joint + 61 * pattern + 11 * axis) % len(_SIGNS)] for axis in (0, 1)
    ]
    return points + shift * np.stack(moves, axis=-1)


def _measured_again(
    sequence: PoseSequence, motion: ClipMotion, moved: Any, config: PhaseConfig
) -> dict[Key, float | None]:
    """Every value of the clip when its landmarks are at ``moved`` instead."""
    refused = input_problem(sequence, config)
    foot, mark = motion.kicking_side.dominant_foot, motion.contact.pts_ms
    moves = kinematics(sequence, moved, config)
    side = kicking_side(moves, moved, foot, config, refused, mark)
    phases = segment(sequence, side, moves, mark, config, refused)
    arrays = metric_arrays(moved)
    return {_key(o): o.value for o in observations(sequence, arrays, phases, mark, refused)}


def probe(
    sequence: PoseSequence, motion: ClipMotion, rules: ReliabilityRules, config: PhaseConfig
) -> dict[Key, float | None]:
    """How far each measured value moves when the clip is measured again with nudged landmarks:
    None when a nudge makes it unknown (its phase may vanish or lose coverage)."""
    values = {_key(o): o.value for o in motion.observations if o.value is not None}
    points = pixel_points(sequence)
    torso = kinematics(sequence, points, config).torso
    if torso is None or rules.probe_offset_torso <= 0:
        return dict.fromkeys(values, 0.0)
    shifts: dict[Key, float | None] = dict.fromkeys(values, 0.0)
    for pattern in range(PROBES):
        moved = _nudged(points, rules.probe_offset_torso * torso, pattern)
        again = _measured_again(sequence, motion, moved, config)
        for key, value in values.items():
            new, worst = again.get(key), shifts[key]
            shifts[key] = (
                None if new is None or worst is None else max(worst, abs(turn(value, new)))
            )
    return shifts


def _scope(sequence: PoseSequence, observation: MetricObservation) -> list[int]:
    start, end = observation.start_pts_ms, observation.end_pts_ms
    if observation.statistic == "median" and observation.phase_id is None:
        return list(range(len(sequence.frames)))
    assert start is not None and end is not None  # noqa: S101
    return [
        i
        for i, frame in enumerate(sequence.frames)
        if frame.pts_ms is not None and start <= frame.pts_ms <= end
    ]


def _roughness(
    values: Sequence[float | None], usable: Sequence[int], spike_degrees: float
) -> tuple[int, float | None]:
    """One-frame excursions and the median |second difference| / 2 around the usable frames."""
    spikes = 0
    second: list[float] = []
    for i in usable:
        if not 0 < i < len(values) - 1:
            continue
        before, value, after = values[i - 1], values[i], values[i + 1]
        if before is None or value is None or after is None:
            continue
        back, ahead = turn(before, value), turn(after, value)
        second.append(abs(back + ahead) / 2)
        if min(abs(back), abs(ahead)) > spike_degrees and back * ahead > 0:
            spikes += 1
    return spikes, round(median(second), 3) if second else None


def assess(
    sequence: PoseSequence,
    motion: ClipMotion,
    rules: ReliabilityRules | None = None,
    config: PhaseConfig | None = None,
) -> list[Verdict]:
    """A verdict for every measured observation; unknown ones stay as the engine left them."""
    rules = rules or ReliabilityRules()
    config = config or PhaseConfig()
    series = {s.metric_id: s.values for s in motion.series}
    shifts = probe(sequence, motion, rules, config)
    coverage = sequence.coverage
    untimed = (
        coverage.frames_without_usable_timestamp > rules.max_untimed_ratio * coverage.frames_decoded
    )
    verdicts: list[Verdict] = []
    for observation in motion.observations:
        if observation.validity != "measured":
            continue
        scope = _scope(sequence, observation)
        values = series[observation.metric_id]
        usable = [i for i in scope if values[i] is not None]
        spikes, variability = _roughness(values, usable, rules.spike_degrees)
        gap = None
        if observation.phase_id is not None:  # a one-frame statistic has no gap to speak of
            times = [t for i in usable if (t := sequence.frames[i].pts_ms) is not None]
            assert observation.start_pts_ms is not None  # noqa: S101
            assert observation.end_pts_ms is not None  # noqa: S101
            edges = [observation.start_pts_ms, *times, observation.end_pts_ms]
            gap = max(b - a for a, b in pairwise(edges))
        summary = observation.statistic == "median"  # a value at a mark is one frame by design
        short = observation.phase_id is not None or not summary
        reasons: list[str] = []
        if observation.statistic == "at_mark" and motion.contact.motion_check != "supported":
            reasons.append(motion.contact.motion_reason or "contact_not_checked")
        # The engine already refuses a clip with more than a tenth of its frames crowded; in a short
        # window a second person can swap the body being measured.
        if short and any(sequence.frames[i].status == "multiple_people" for i in scope):
            reasons.append("multiple_people")
        if untimed:
            reasons.append("invalid_timestamps")
        if summary and len(usable) < rules.min_usable_frames:
            reasons.append("too_few_frames")
        if gap is not None and gap > rules.max_gap_ms:
            reasons.append("insufficient_temporal_coverage")
        jittery = variability is not None and variability > rules.max_variability_degrees
        if spikes > rules.max_spike_ratio * len(usable) or (summary and jittery):
            reasons.append("unstable_landmarks")
        shift = shifts[_key(observation)]
        if shift is None:
            reasons.append("unstable_phase")
        elif shift > rules.max_probe_shift_degrees:
            reasons.append("unstable_value")
        verdicts.append(
            Verdict(
                metric_id=observation.metric_id,
                phase_id=observation.phase_id,
                statistic=observation.statistic,
                reasons=tuple(reasons),
                usable_frames=len(usable),
                total_frames=len(scope),
                longest_gap_ms=gap,
                spikes=spikes,
                variability_degrees=variability,
                probe_shift_degrees=None if shift is None else round(shift, 3),
            )
        )
    return verdicts


def gate(motion: ClipMotion, verdicts: Sequence[Verdict]) -> ClipMotion:
    """``motion`` with each value judged unreliable made unknown; the series are unchanged."""
    refused = {(v.metric_id, v.phase_id, v.statistic): v.reasons[0] for v in verdicts if v.reasons}
    result: list[MetricObservation] = []
    for observation in motion.observations:
        reason = refused.get(_key(observation))
        if reason is None:
            result.append(observation)
            continue
        update = {"value": None, "validity": "unknown", "uncertainty_reason": reason}
        result.append(observation.model_copy(update=update))
    return motion.model_copy(update={"observations": result})
