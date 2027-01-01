"""The ``arty.pose_motion`` result document. It carries no file path, name or other location.

Version 2 is written. Its kicking leg comes from the movement alone, and each contact mark says
whether the movement supports it (ADR-034). Version 1 stays readable by its own rules: there the
dominant foot was the kicking leg, and nobody checked a mark.

A document whose parts belong to different clips, or whose motion says more than its pose can
support, is refused with a code (contracts README of SPEC-003).
"""

import math
from statistics import median
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BeforeValidator,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from app.modules.analysis.manifest_input import OPAQUE_ID
from app.modules.motion.domain import (
    DIRECTION_METHODS,
    METRIC_LANDMARKS,
    METRIC_METHODS,
    ClipMotion,
    MetricObservation,
    MetricSeries,
    Point,
    lowest_visibility,
    median_direction,
)
from app.modules.pose.domain import Contract, PoseSequence
from app.modules.pose.landmarks import INDEX

RESULT_CONTRACT = "arty.pose_motion"

_MEDIAN_ROUNDING = 1e-3 + 1e-9
"""Series and medians are written with 3 decimals; the median is taken before that rounding."""
_VALUE_ROUNDING = 5e-4 + 1e-6
"""Half of the last decimal of a series, and the last bits in which two trigonometries differ."""


class ClipAnalysis(Contract):
    pose: PoseSequence
    motion: ClipMotion

    @model_validator(mode="after")
    def _motion_is_of_this_pose(self) -> Self:
        pose, motion = self.pose, self.motion
        owners = (motion, *motion.observations, *motion.phases)
        if any(owner.clip_id != pose.clip_id for owner in owners):
            raise ValueError("motion_clip_mismatch: the motion names another clip")
        for series in motion.series:
            if len(series.values) != len(pose.frames):
                raise ValueError(f"motion_clip_mismatch: {series.metric_id}, one value per frame")
        mark = motion.contact.pts_ms
        if mark is not None and not 0 <= mark <= pose.duration_ms:
            raise ValueError("contact_mark_outside_clip: the mark is not in this clip")
        return self

    @model_validator(mode="after")
    def _motion_is_supported_by_this_pose(self) -> Self:
        """Times, counts and values of the motion are those of the landmarks beside it.

        Each value is measured again from the landmarks that may be used (P14-07, W25). Where the
        phases are and which leg kicks is the engine's reading of the motion: it is not repeated.
        """
        pose, motion = self.pose, self.motion
        mark = motion.contact.pts_ms
        usable = [frozenset(frame.usable_landmarks()) for frame in pose.frames]
        times = [(i, f.pts_ms) for i, f in enumerate(pose.frames) if f.pts_ms is not None]
        series = {one.metric_id: one.values for one in motion.series}
        directions = {o.metric_id for o in motion.series if _is_direction(o)}
        measured = {one.metric_id: _measure(pose, usable, one) for one in motion.series}
        # A clip that cannot be read as one person keeps its counts and has no value at all (W11).
        empty = all(v is None for values in series.values() for v in values)
        withheld = empty and any(v is not None for values in measured.values() for v in values)
        # Where the landmarks give no value either, such a clip shows only by its visibilities.
        unseen = withheld or (
            empty
            and pose.coverage.frames_multiple_people > 0
            and all(o.min_visibility is None for o in motion.observations)
        )
        if not withheld:
            for metric_id, values in series.items():
                pairs = zip(values, measured[metric_id], strict=True)
                circle = metric_id in directions
                if not all(_is_rounded(written, exact, circle) for written, exact in pairs):
                    raise ValueError(f"value_mismatch: {metric_id} is not what its landmarks give")
        _check_phases(motion, times, usable)
        nearest = (
            None if mark is None else min(((abs(t - mark), i) for i, t in times), default=None)
        )
        if len({o.start_pts_ms for o in motion.observations if o.statistic == "at_mark"}) > 1:
            raise ValueError("observation_scope: one mark is on one frame")
        for o in motion.observations:
            where = f"{o.phase_id or 'clip'}/{o.metric_id}"
            start, end = o.start_pts_ms, o.end_pts_ms
            if o.statistic == "at_mark":
                # The frame nearest to the mark, the earlier one of two, or none that is near.
                time = None if nearest is None else pose.frames[nearest[1]].pts_ms
                if start != time and (start is not None or time == mark):
                    raise ValueError(f"observation_scope: {where} is not of the frame at the mark")
                scope = [i for i, t in times if t == start]
            elif o.phase_id is None:
                if end != pose.duration_ms:
                    raise ValueError(f"observation_scope: {where} is not of the whole clip")
                scope = list(range(len(pose.frames)))
            else:
                scope = [i for i, t in times if (start or 0) <= t <= (end or 0)]
            _check_summary(where, o, [series[o.metric_id][i] for i in scope])
            used = [i for i in scope if measured[o.metric_id][i] is not None]
            at_mark = o.statistic == "at_mark"
            if o.coverage.numerator != (0 if withheld and at_mark else len(used)):
                raise ValueError(f"coverage_mismatch: {where} counts other frames")
            # At a mark there is one frame, and its visibility is stated even without a value.
            seen = [] if unseen else scope if at_mark else used
            if o.min_visibility != lowest_visibility(pose, o.metric_id, seen):
                raise ValueError(f"value_mismatch: {where} has another lowest visibility")
        if withheld:
            if not pose.coverage.frames_multiple_people:
                raise ValueError("value_mismatch: the landmarks of one person give values")
            if any(phase.status == "observed" for phase in motion.phases):
                raise ValueError("phase_inconsistent: a clip without a value has no phase")
        return self


def _check_phases(
    motion: ClipMotion, times: list[tuple[int, int]], usable: list[frozenset[int]]
) -> None:
    """An observed phase lies between two frames and counts those that show the kicking leg.

    ``times`` holds the position and time of each frame that has one.
    """
    instants = {time for _, time in times}
    side = motion.kicking_side.side
    for phase in motion.phases:
        start, end = phase.start_pts_ms, phase.end_pts_ms
        if start is None or end is None or phase.coverage is None:
            continue
        if side is None:
            raise ValueError(f"phase_inconsistent: {phase.phase_id} is of no leg")
        if not {start, end} <= instants | {motion.contact.pts_ms}:
            raise ValueError(f"phase_inconsistent: {phase.phase_id} is not between two frames")
        leg = {INDEX[f"{side}_{joint}"] for joint in ("hip", "knee", "ankle")}
        shown = [leg <= usable[i] for i, time in times if start <= time <= end]
        if (phase.coverage.numerator, phase.coverage.denominator) != (sum(shown), len(shown)):
            raise ValueError(f"coverage_mismatch: {phase.phase_id} has other frames")


def _measure(
    pose: PoseSequence, usable: list[frozenset[int]], series: MetricSeries
) -> list[float | None]:
    """The metric on each frame by the method and version of ``series``, not rounded; None where
    a landmark it needs may not be used."""
    method = METRIC_METHODS[series.method, series.method_version]
    needed = [INDEX[name] for name in METRIC_LANDMARKS[series.metric_id]]
    values: list[float | None] = []
    for frame, allowed in zip(pose.frames, usable, strict=True):
        points: list[Point] = []
        for landmark in needed:
            x, y = frame.landmarks[landmark][:2] if frame.landmarks else (None, None)
            if landmark in allowed and x is not None and y is not None:
                points.append((x * pose.display_width, y * pose.display_height))
        values.append(method(points) if len(points) == len(needed) else None)
    return values


def _is_direction(measured: MetricSeries | MetricObservation) -> bool:
    return (measured.method, measured.method_version) in DIRECTION_METHODS


def _apart(a: float, b: float, circle: bool) -> float:
    """In degrees; the short way round for directions."""
    return abs(math.remainder(a - b, 360) if circle else a - b)


def _is_rounded(written: float | None, measured: float | None, circle: bool) -> bool:
    if written is None or measured is None:
        return written is measured
    return _apart(written, measured, circle) <= _VALUE_ROUNDING


def _check_summary(where: str, o: MetricObservation, values: list[float | None]) -> None:
    """``values`` is the series over the scope. An unknown summary may still have usable frames:
    too few of them, or not reliable enough."""
    usable = [value for value in values if value is not None]
    if o.coverage.denominator != len(values) or (o.value is not None and not usable):
        raise ValueError(f"coverage_mismatch: {where} counts other frames")
    if o.value is not None:
        circle, at_mark = _is_direction(o), o.statistic == "at_mark"
        middle = median_direction(usable) if circle and not at_mark else median(usable)
        rounding = 0.0 if at_mark else _MEDIAN_ROUNDING
        if middle is None or _apart(o.value, middle, circle) > rounding:
            raise ValueError(f"value_mismatch: {where} is not the value of its series")


def _plain_int(value: object) -> object:
    """A version is not read from true or 2.0, which are equal to a whole number."""
    if type(value) is not int:
        raise ValueError("invalid_number: expected an integer")
    return value


def _check_version_1(motion: ClipMotion) -> None:
    """The dominant foot, when it is known, is the leg; only without it does the motion decide."""
    side, contact = motion.kicking_side, motion.contact
    if side.dominant_foot is not None and side.source != "user_dominant_foot":
        raise ValueError("side_inconsistent: in version 1 the answer is the side")
    if contact.motion_check is not None:
        raise ValueError("contact_inconsistent: version 1 does not check a mark")
    if any(phase.method_version >= 3 for phase in motion.phases):
        raise ValueError("phase_inconsistent: these phases rest on the check that version 2 has")


def _check_version_2(motion: ClipMotion) -> None:
    side, contact = motion.kicking_side, motion.contact
    if any(phase.method_version < 3 for phase in motion.phases):
        raise ValueError("phase_inconsistent: these phases are of a method of version 1")
    if side.source == "user_dominant_foot":
        raise ValueError("side_inconsistent: in version 2 the dominant foot is not the side")
    swung = any(
        phase.status == "observed" and phase.phase_id in ("swing", "follow_through")
        for phase in motion.phases
    )
    expected = None if contact.pts_ms is None else "supported" if swung else "not_supported"
    if contact.motion_check != expected:
        raise ValueError("contact_inconsistent: the check of the mark and the phases disagree")


class PoseMotionResult(Contract):
    contract: Literal["arty.pose_motion"] = "arty.pose_motion"
    schema_version: Annotated[Literal[1, 2], BeforeValidator(_plain_int)] = 2
    session_id: str | None
    skill: Literal["shooting_basic"] = "shooting_basic"
    clips: list[ClipAnalysis]
    """One clip of any role, or a session: the personal clip, then the reference."""

    @model_validator(mode="after")
    def _says_what_its_version_can_say(self) -> Self:
        for clip in self.clips:
            (_check_version_1 if self.schema_version == 1 else _check_version_2)(clip.motion)
        return self

    # No return annotation: pydantic would take it for the schema of the document.
    @model_serializer(mode="wrap")
    def _written_as_its_version(self, handler: SerializerFunctionWrapHandler):  # type: ignore[no-untyped-def]
        """A version 1 document has no fields of version 2, also when it is written again."""
        document: dict[str, Any] = handler(self)
        if self.schema_version == 1:
            for clip in document.get("clips", []):
                for name in ("motion_check", "motion_reason"):
                    clip["motion"]["contact"].pop(name, None)
        return document

    @model_validator(mode="after")
    def _is_one_clip_or_a_session(self) -> Self:
        poses = [clip.pose for clip in self.clips]
        if len(poses) == 1:
            return self
        if [pose.role for pose in poses] != ["personal", "reference"]:
            raise ValueError("role_mismatch: a session is one personal, then one reference clip")
        if not all(OPAQUE_ID.fullmatch(pose.clip_id) for pose in poses):
            raise ValueError("clip_id_invalid: ids must be opaque")
        if poses[0].clip_id == poses[1].clip_id:
            raise ValueError("clip_id_duplicate: two clips need two ids")
        return self
