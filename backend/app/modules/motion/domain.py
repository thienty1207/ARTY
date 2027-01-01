"""MetricObservation and PhaseInterval. Missing evidence is ``null`` with a reason, never 0.

Angles are 2D angles in the image plane of one camera. They are not anatomical joint angles, not
forces, speeds or distances, and nothing here is a score or a judgement of technique.

As in ``pose/domain.py``, a document that contradicts itself is refused with a code; the texts name
the place and never quote the input. What the engine can never write is refused, but the thresholds
of the engine are not repeated here.

What a metric is made of and which methods exist is defined here, once and without NumPy: the engine
(metrics.py, geometry.py, phases.py) takes it from here, and a reader of documents needs no engine.
"""

import math
from bisect import bisect_right
from collections.abc import Callable, Hashable, Iterable, Sequence
from itertools import accumulate
from typing import Literal, Self, get_args

from pydantic import model_validator

from app.modules.pose.domain import Contract, Float, Int, PoseSequence
from app.modules.pose.landmarks import INDEX

Side = Literal["left", "right"]
PhaseId = Literal["approach", "preparation", "swing", "follow_through"]
PHASE_ORDER: tuple[PhaseId, ...] = get_args(PhaseId)
ANGLE_METHOD = "angle_2d_display_pixels"
LEAN_METHOD = "trunk_lean_image_plane"
TRUNK_LEAN = "trunk_lean_image_plane"
# metric id -> (method, lowest value, highest value) in degrees
METRICS: dict[str, tuple[str, float, float]] = {
    f"{side}_{joint}_angle": (ANGLE_METHOD, 0.0, 180.0)
    for side in ("left", "right")
    for joint in ("knee", "hip", "elbow")
} | {TRUNK_LEAN: (LEAN_METHOD, -180.0, 180.0)}
# metric id -> the landmarks it is made of, in the order its method takes them
METRIC_LANDMARKS: dict[str, tuple[str, ...]] = {
    f"{side}_{joint}_angle": (f"{side}_{a}", f"{side}_{vertex}", f"{side}_{c}")
    for side in ("left", "right")
    for joint, a, vertex, c in (
        ("knee", "hip", "knee", "ankle"),
        ("hip", "shoulder", "hip", "knee"),
        ("elbow", "shoulder", "elbow", "wrist"),
    )
} | {TRUNK_LEAN: ("left_shoulder", "right_shoulder", "left_hip", "right_hip")}

DEGENERATE_PX = 1e-6
"""Points this close (display pixels) coincide: no direction."""

Point = tuple[float, float]
"""x to the right and y down, in display pixels."""


def _angle(points: Sequence[Point]) -> float | None:
    """The angle a-vertex-c in degrees."""
    (ax, ay), (bx, by), (cx, cy) = points
    ux, uy, vx, vy = ax - bx, ay - by, cx - bx, cy - by
    norm = math.sqrt(ux * ux + uy * uy) * math.sqrt(vx * vx + vy * vy)
    if not norm > DEGENERATE_PX**2:
        return None
    return math.degrees(math.acos(max(-1.0, min(1.0, (ux * vx + uy * vy) / norm))))


def _lean(points: Sequence[Point]) -> float | None:
    """Middle of the hips to middle of the shoulders, from the image's upward direction; + leans
    to the right of the image."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = points
    x, y = (ax + bx) / 2 - (cx + dx) / 2, (ay + by) / 2 - (cy + dy) / 2
    return math.degrees(math.atan2(x, -y)) if math.hypot(x, y) > DEGENERATE_PX else None


METRIC_METHODS: dict[tuple[str, int], Callable[[Sequence[Point]], float | None]] = {
    (ANGLE_METHOD, 1): _angle,
    (LEAN_METHOD, 1): _lean,
    (LEAN_METHOD, 2): _lean,
}
"""(method, version) -> what it measures from the points of ``METRIC_LANDMARKS``, not rounded, or
None where two of them coincide. The engine has the same definitions over whole clips, and tests
keep them equal. A version the engine gains is added here; the ones before it stay readable."""

DIRECTION_METHODS: frozenset[tuple[str, int]] = frozenset({(LEAN_METHOD, 2)})
"""(method, version) whose values are directions round a circle: -180 and 180 are the same one, and
the summary is the ``median_direction``. The summary of every other one is the ordinary median, also
of version 1 of the trunk lean, where 179 and -179 degrees gave 0 (P14-20)."""

NO_MEDIAN_DIRECTION = "no_unique_median_direction"

_CIRCLE = 360_000  # thousandths of a degree


def median_direction(degrees: Iterable[float]) -> float | None:
    """The direction with the smallest sum of distances, the short way round, to these directions:
    in (-180, 180] with 3 decimals, or None when there is no such direction or no single one.

    Where a whole arc is equally near, it is the middle of that arc. So directions that lie on less
    than half a circle have their ordinary median. Which directions are nearest is decided in whole
    thousandths of a degree, as they are written: an engine that has more decimals and a reader of
    its document always decide alike.
    """
    placed: list[tuple[int, float]] = []
    for value in degrees:
        at = round(round(value, 3) * 1000)
        placed.append((at, value) if at > -_CIRCLE // 2 else (at + _CIRCLE, value + 360))
    placed.sort()
    count = len(placed)
    # Twice round, so that half a circle ahead of any of them is one slice.
    line = [at for at, _ in placed]
    line += [at + _CIRCLE for at in line]
    sums = list(accumulate(line, initial=0))
    least: int | None = None
    # First and last position of each nearest direction, and whether the arc after it is as near.
    nearest: list[tuple[int, int, bool]] = []
    first = 0
    for last in range(count):
        at = line[last]
        if line[last + 1] == at:
            continue
        half = bisect_right(line, at + _CIRCLE // 2)
        ahead = half - last - 1
        behind = count - ahead  # itself and its equals too
        total = sums[half] - sums[last + 1] - ahead * at
        total += behind * (at + _CIRCLE) - (sums[last + 1 + count] - sums[half])
        if least is None or total < least:
            least, nearest = total, []
        if total == least:
            nearest.append((first, last, ahead == behind))
        first = last + 1
    ends = [i for i, (_, _, goes_on) in enumerate(nearest) if not goes_on]
    if len(ends) != 1:  # several apart, or the whole circle
        return None
    start = placed[nearest[(ends[0] + 1) % len(nearest)][1]]
    end = placed[nearest[ends[0]][0]]
    middle = round((start[1] + end[1] + (360 if end[0] < start[0] else 0)) / 2, 3)
    return round(middle - 360, 3) if middle > 180 else middle


def lowest_visibility(pose: PoseSequence, metric_id: str, frames: Iterable[int]) -> float | None:
    """Of the landmarks of the metric on these frames; None when none of them has one."""
    return min(
        (
            seen
            for position in frames
            for name in METRIC_LANDMARKS[metric_id]
            if (rows := pose.frames[position].landmarks) is not None
            and (seen := rows[INDEX[name]][3]) is not None
        ),
        default=None,
    )


PHASE_METHOD = "kick_leg_speed"
PHASE_METHOD_VERSION = 3
PHASE_METHODS: frozenset[tuple[str, int]] = frozenset((PHASE_METHOD, v) for v in (0, 1, 2, 3))
"""(method, version) of the phases, the experimental heuristic of phases.py. Version 0 gave
``no_kick_motion`` for an unclear motion too, with a contact mark or without (P17-01). Versions 0
and 1 took the last frame within 5 degrees of the deepest knee bend for the top of the backswing,
version 2 takes the deepest one, so their swings begin at different frames (P18-B3c). Versions
0 to 2 took the dominant foot for the kicking leg when it was known; version 3 reads the leg from
the movement around the mark and has none without that evidence (ADR-034)."""


def _check_metric(
    metric_id: str, method: str, version: int, values: Iterable[float | None]
) -> None:
    """A metric of the engine, by a method and version it has had, and within its range."""
    known = METRICS.get(metric_id)
    if known is None:
        raise ValueError("unknown_metric: the engine has no such metric")
    expected, low, high = known
    if method != expected:
        raise ValueError(f"unknown_metric: {metric_id} is not measured by that method")
    if (method, version) not in METRIC_METHODS:
        raise ValueError(f"unknown_metric: the method of {metric_id} has no such version")
    if any(value is not None and not low <= value <= high for value in values):
        raise ValueError(f"value_out_of_range: {metric_id}")


def _repeats(keys: Iterable[Hashable]) -> bool:
    listed = list(keys)
    return len(set(listed)) != len(listed)


class Coverage(Contract):
    numerator: Int
    """Frames of the scope with a usable value."""
    denominator: Int
    """All decoded frames of the scope, including frames without a pose."""
    ratio: Float | None

    @model_validator(mode="after")
    def _ratio_is_of_these_counts(self) -> Self:
        used, total, ratio = self.numerator, self.denominator, self.ratio
        if not 0 <= used <= total or (ratio is None) != (total == 0):
            raise ValueError("coverage_mismatch: the counts and the ratio disagree")
        # Producers may round a tie either way (Android half up, Python half even).
        if ratio is not None and abs(ratio - used / total) > 5e-5 + 1e-9:
            raise ValueError("coverage_mismatch: the counts and the ratio disagree")
        return self


class MetricSeries(Contract):
    metric_id: str
    unit: Literal["deg"]
    method: str
    method_version: Int
    values: list[Float | None]
    """One per frame of the PoseSequence; null where the landmarks are not usable."""

    @model_validator(mode="after")
    def _is_a_metric(self) -> Self:
        _check_metric(self.metric_id, self.method, self.method_version, self.values)
        return self


class MetricObservation(Contract):
    """One value of one metric in one scope. ``at_mark`` is the angle of the frame that the user
    chose and does not say that a ball was struck there: readers use the gated result
    (reliability.py), which refuses it when ``ContactMark.motion_check`` is not ``supported``."""

    metric_id: str
    clip_id: str
    phase_id: PhaseId | None
    """Null means the whole clip."""
    statistic: Literal["median", "at_mark"]
    value: Float | None
    unit: Literal["deg"]
    method: str
    method_version: Int
    source: Literal["pose_landmarks_2d"] = "pose_landmarks_2d"
    start_pts_ms: Int | None
    end_pts_ms: Int | None
    coverage: Coverage
    min_visibility: Float | None
    """Lowest model visibility of the landmarks used. Not a calibrated confidence."""
    validity: Literal["measured", "unknown"]
    uncertainty_reason: str | None

    @model_validator(mode="after")
    def _says_one_thing(self) -> Self:
        """Measured: a value from usable frames. Unknown: no value and the reason."""
        _check_metric(self.metric_id, self.method, self.method_version, [self.value])
        where = f"{self.phase_id or 'clip'}/{self.metric_id}"
        lowest = self.min_visibility
        if lowest is not None and not 0 <= lowest <= 1:
            raise ValueError(f"invalid_confidence: {where}")
        if self.validity == "measured":
            fits = (
                self.value is not None
                and self.uncertainty_reason is None
                and self.coverage.numerator > 0
                and lowest is not None
            )
        else:
            fits = self.value is None and bool(self.uncertainty_reason)
        if not fits:
            raise ValueError(f"observation_inconsistent: {where} is not {self.validity} as it says")
        return self


class PhaseInterval(Contract):
    phase_id: PhaseId
    clip_id: str
    status: Literal["observed", "unknown"]
    start_pts_ms: Int | None
    end_pts_ms: Int | None
    start_event: str | None
    end_event: str | None
    method: str
    method_version: Int
    validity: Literal["experimental_not_coach_validated", "unknown"]
    coverage: Coverage | None
    reason: str | None

    @model_validator(mode="after")
    def _says_one_thing(self) -> Self:
        """Observed: a time, an event at each end and its frames. Unknown: only the reason."""
        if (self.method, self.method_version) not in PHASE_METHODS:
            raise ValueError(
                f"unknown_metric: {self.phase_id} is not of a method and version of the engine"
            )
        found = (self.start_pts_ms, self.end_pts_ms, self.start_event, self.end_event)
        if self.status == "observed":
            fits = (
                None not in found
                and all(str(event).strip() for event in (self.start_event, self.end_event))
                and self.coverage is not None
                and self.coverage.numerator > 0
                and self.validity != "unknown"
                and self.reason is None
            )
        else:
            fits = (
                all(part is None for part in found)
                and self.coverage is None
                and self.validity == "unknown"
                and bool(self.reason)
            )
        if not fits:
            raise ValueError(f"phase_inconsistent: {self.phase_id} is not {self.status} as it says")
        return self


class ContactMark(Contract):
    """The frame that the user chose as the contact, kept as given. The document holds the angles of
    that frame whatever the check says: readers use the gated result (reliability.py)."""

    status: Literal["user_marked", "unknown"]
    pts_ms: Int | None
    motion_check: Literal["supported", "not_supported"] | None = None
    """Whether the movement around the mark looks like a kick, not whether a ball was seen to be
    struck. Null without a mark, and in version 1 documents, where nobody checked."""
    motion_reason: str | None = None

    @model_validator(mode="after")
    def _a_mark_has_a_time(self) -> Self:
        if (self.status == "user_marked") != (self.pts_ms is not None):
            raise ValueError("contact_inconsistent: a mark, and only a mark, has a time")
        if self.motion_check is not None and self.pts_ms is None:
            raise ValueError("contact_inconsistent: there is no mark to check")
        if (self.motion_check == "not_supported") != bool(self.motion_reason):
            raise ValueError("contact_inconsistent: a refused mark, and only that, has a reason")
        return self


class KickingSide(Contract):
    dominant_foot: Side | None
    """The owner's answer for this clip, recorded as given; a reference clip never inherits the
    user's foot. Since version 2 of the document it does not decide ``side``."""
    side: Side | None
    """The leg whose motion is segmented (anatomical, as the model names it): since version 2 of the
    document, the one that the movement shows to have kicked."""
    source: Literal["user_dominant_foot", "motion_inference"] | None
    """``user_dominant_foot`` is of version 1 documents only."""
    image_side: Side | None
    """Side of the picture on which the kicking leg's hip appears; null when the hips overlap."""
    mirrored: Literal["not_detectable"] = "not_detectable"
    reason: str | None

    @model_validator(mode="after")
    def _the_side_has_its_source(self) -> Self:
        """The motion, the answer (version 1), or no side and the reason. Which of them a version
        of the document allows is checked where the version is known (``PoseMotionResult``)."""
        if self.side is None:
            fits = self.source is None and self.image_side is None and bool(self.reason)
        elif self.source == "user_dominant_foot":
            fits = self.side == self.dominant_foot
        else:
            fits = self.source == "motion_inference" and self.reason is None
        if not fits:
            raise ValueError("side_inconsistent: the side, its source and the reason disagree")
        return self


class ClipMotion(Contract):
    clip_id: str
    kicking_side: KickingSide
    contact: ContactMark
    series: list[MetricSeries]
    observations: list[MetricObservation]
    phases: list[PhaseInterval]

    @model_validator(mode="after")
    def _phases_are_ordered(self) -> Self:
        """Observed phases run forward and never overlap (W10): a result cannot say otherwise."""
        if tuple(phase.phase_id for phase in self.phases) != PHASE_ORDER:
            raise ValueError("phases_incomplete: each phase is stated once, in order")
        previous_end = 0
        for phase in self.phases:
            start, end = phase.start_pts_ms, phase.end_pts_ms
            if start is None or end is None:
                continue
            if not previous_end <= start < end:
                raise ValueError("phases_overlap: observed phases run forward, one after another")
            previous_end = end
        return self

    @model_validator(mode="after")
    def _each_thing_is_said_once(self) -> Self:
        """An observation is known by its phase, metric and statistic: two would be ambiguous."""
        if _repeats(series.metric_id for series in self.series):
            raise ValueError("series_duplicate: a metric has one series")
        if _repeats((o.phase_id, o.metric_id, o.statistic) for o in self.observations):
            raise ValueError("observation_duplicate: an observation is listed twice")
        phases = {phase.phase_id: phase for phase in self.phases}
        for o in self.observations:
            start, end = o.start_pts_ms, o.end_pts_ms
            if o.statistic == "at_mark":
                fits = (
                    self.contact.status == "user_marked"
                    and o.phase_id is None
                    and start == end
                    and o.coverage.denominator == int(start is not None)
                )
            elif o.phase_id is None:
                fits = start == 0 and end is not None and end >= 0
            else:
                phase = phases[o.phase_id]
                fits = start is not None and (start, end) == (phase.start_pts_ms, phase.end_pts_ms)
            if not fits:
                raise ValueError(
                    f"observation_scope: {o.phase_id or 'clip'}/{o.metric_id} is not of its scope"
                )
        return self

    @model_validator(mode="after")
    def _nothing_is_left_out(self) -> Self:
        """Every metric has a series and a summary in each scope: a value that is not known is
        stated as unknown, never dropped."""
        versions = {series.metric_id: series.method_version for series in self.series}
        if versions.keys() != METRICS.keys():
            raise ValueError("series_incomplete: every metric has one series")
        scopes: list[tuple[PhaseId | None, str]] = [
            (None, "median"),
            *((phase.phase_id, "median") for phase in self.phases if phase.status == "observed"),
        ]
        if self.contact.status == "user_marked":
            scopes.append((None, "at_mark"))
        expected = {(phase, metric, statistic) for phase, statistic in scopes for metric in METRICS}
        if {(o.phase_id, o.metric_id, o.statistic) for o in self.observations} != expected:
            raise ValueError(
                "observations_incomplete: every metric is stated for the clip, each observed phase "
                "and the mark"
            )
        if any(o.method_version != versions[o.metric_id] for o in self.observations):
            raise ValueError("unknown_metric: an observation has another version than its series")
        return self
