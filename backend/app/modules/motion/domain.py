"""MetricObservation and PhaseInterval v1. Missing evidence is ``null`` with a reason, never 0.

Angles are 2D angles in the image plane of one camera. They are not anatomical joint angles, not
forces, speeds or distances, and nothing here is a score or a judgement of technique.

As in ``pose/domain.py``, a document that contradicts itself is refused with a code; the texts name
the place and never quote the input. What the engine can never write is refused, but the thresholds
of the engine are not repeated here.
"""

from collections.abc import Hashable, Iterable
from typing import Literal, Self, get_args

from pydantic import model_validator

from app.modules.pose.domain import Contract, Float, Int

Side = Literal["left", "right"]
PhaseId = Literal["approach", "preparation", "swing", "follow_through"]
PHASE_ORDER: tuple[PhaseId, ...] = get_args(PhaseId)
# metric id -> (method, lowest value, highest value) in degrees, without NumPy: the engine
# (metrics.py, geometry.py) needs it, a reader of documents does not. A test keeps them equal.
METRICS: dict[str, tuple[str, float, float]] = {
    f"{side}_{joint}_angle": ("angle_2d_display_pixels", 0.0, 180.0)
    for side in ("left", "right")
    for joint in ("knee", "hip", "elbow")
} | {"trunk_lean_image_plane": ("trunk_lean_image_plane", -180.0, 180.0)}


def _check_metric(metric_id: str, method: str, values: Iterable[float | None]) -> None:
    """A metric of the engine, by its method and within its range."""
    known = METRICS.get(metric_id)
    if known is None:
        raise ValueError("unknown_metric: the engine has no such metric")
    expected, low, high = known
    if method != expected:
        raise ValueError(f"unknown_metric: {metric_id} is not measured by that method")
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
        _check_metric(self.metric_id, self.method, self.values)
        return self


class MetricObservation(Contract):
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
        _check_metric(self.metric_id, self.method, [self.value])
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
        found = (self.start_pts_ms, self.end_pts_ms, self.start_event, self.end_event)
        if self.status == "observed":
            fits = (
                None not in found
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
    status: Literal["user_marked", "unknown"]
    pts_ms: Int | None

    @model_validator(mode="after")
    def _a_mark_has_a_time(self) -> Self:
        if (self.status == "user_marked") != (self.pts_ms is not None):
            raise ValueError("contact_inconsistent: a mark, and only a mark, has a time")
        return self


class KickingSide(Contract):
    dominant_foot: Side | None
    """The owner's answer for this clip; a reference clip never inherits the user's foot."""
    side: Side | None
    """The leg whose motion is segmented (anatomical, as the model names it)."""
    source: Literal["user_dominant_foot", "motion_inference"] | None
    image_side: Side | None
    """Side of the picture on which the kicking leg's hip appears; null when the hips overlap."""
    mirrored: Literal["not_detectable"] = "not_detectable"
    reason: str | None

    @model_validator(mode="after")
    def _the_side_has_its_source(self) -> Self:
        """The answer when there is one, else the motion, else no side and the reason."""
        if self.dominant_foot is not None:
            fits = self.side == self.dominant_foot and self.source == "user_dominant_foot"
        elif self.side is not None:
            fits = self.source == "motion_inference" and self.reason is None
        else:
            fits = self.source is None and self.image_side is None and bool(self.reason)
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
