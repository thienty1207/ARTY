"""MetricObservation and PhaseInterval v1. Missing evidence is ``null`` with a reason, never 0.

Angles are 2D angles in the image plane of one camera. They are not anatomical joint angles, not
forces, speeds or distances, and nothing here is a score or a judgement of technique.
"""

from typing import Literal

from app.modules.pose.domain import Contract

Side = Literal["left", "right"]
PhaseId = Literal["approach", "preparation", "swing", "follow_through"]


class Coverage(Contract):
    numerator: int
    """Frames of the scope with a usable value."""
    denominator: int
    """All decoded frames of the scope, including frames without a pose."""
    ratio: float | None


class MetricSeries(Contract):
    metric_id: str
    unit: Literal["deg"]
    method: str
    method_version: int
    values: list[float | None]
    """One per frame of the PoseSequence; null where the landmarks are not usable."""


class MetricObservation(Contract):
    metric_id: str
    clip_id: str
    phase_id: PhaseId | None
    """Null means the whole clip."""
    statistic: Literal["median", "at_mark"]
    value: float | None
    unit: Literal["deg"]
    method: str
    method_version: int
    source: Literal["pose_landmarks_2d"] = "pose_landmarks_2d"
    start_pts_ms: int | None
    end_pts_ms: int | None
    coverage: Coverage
    min_visibility: float | None
    """Lowest model visibility of the landmarks used. Not a calibrated confidence."""
    validity: Literal["measured", "unknown"]
    uncertainty_reason: str | None


class PhaseInterval(Contract):
    phase_id: PhaseId
    clip_id: str
    status: Literal["observed", "unknown"]
    start_pts_ms: int | None
    end_pts_ms: int | None
    start_event: str | None
    end_event: str | None
    method: str
    method_version: int
    validity: Literal["experimental_not_coach_validated", "unknown"]
    coverage: Coverage | None
    reason: str | None


class ContactMark(Contract):
    status: Literal["user_marked", "unknown"]
    pts_ms: int | None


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


class ClipMotion(Contract):
    clip_id: str
    kicking_side: KickingSide
    contact: ContactMark
    series: list[MetricSeries]
    observations: list[MetricObservation]
    phases: list[PhaseInterval]
