"""The ``arty.pose_motion`` v1 result document. It carries no file path, name or other location.

A document whose parts belong to different clips, or whose motion says more than its pose can
support, is refused with a code (contracts README of SPEC-003).
"""

from statistics import median
from typing import Literal, Self

from pydantic import model_validator

from app.modules.analysis.manifest_input import OPAQUE_ID
from app.modules.motion.domain import ClipMotion, MetricObservation
from app.modules.pose.domain import Contract, PoseSequence, SchemaVersion

RESULT_CONTRACT = "arty.pose_motion"

_MEDIAN_ROUNDING = 1e-3 + 1e-9
"""Series and medians are written with 3 decimals; the median is taken before that rounding."""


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
        """Times, counts and values of the motion are those of the frames beside it (P14-07)."""
        pose, motion = self.pose, self.motion
        mark = motion.contact.pts_ms
        posed = [frame.status == "pose" for frame in pose.frames]
        times = [(i, f.pts_ms) for i, f in enumerate(pose.frames) if f.pts_ms is not None]
        instants = {time for _, time in times}
        for phase in motion.phases:
            start, end = phase.start_pts_ms, phase.end_pts_ms
            if start is None or end is None or phase.coverage is None:
                continue
            if not {start, end} <= instants | {mark}:
                raise ValueError(f"phase_inconsistent: {phase.phase_id} is not between two frames")
            inside = [i for i, time in times if start <= time <= end]
            counts = phase.coverage
            if counts.denominator != len(inside) or counts.numerator > sum(
                posed[i] for i in inside
            ):
                raise ValueError(f"coverage_mismatch: {phase.phase_id} has other frames")

        series = {one.metric_id: one.values for one in motion.series}
        for metric_id, values in series.items():
            if any(v is not None and not one for v, one in zip(values, posed, strict=True)):
                raise ValueError(f"value_mismatch: {metric_id} has a value without a pose")
        # A clip that cannot be read as one person keeps its counts and has no value at all (W11).
        withheld = all(v is None for values in series.values() for v in values)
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
            values = [series[o.metric_id][i] for i in scope]
            _check_summary(where, o, values, sum(posed[i] for i in scope) if withheld else 0)
        return self


def _check_summary(
    where: str, o: MetricObservation, values: list[float | None], withheld: int
) -> None:
    """``values`` is the series over the scope; ``withheld`` counts poses whose value is kept back.

    An unknown summary may still have usable frames: too few of them, or not reliable enough.
    """
    usable = [value for value in values if value is not None]
    used = o.coverage.numerator
    kept_back = o.value is None and used <= withheld
    if o.coverage.denominator != len(values) or not (used == len(usable) or kept_back):
        raise ValueError(f"coverage_mismatch: {where} counts other frames")
    if o.value is not None:
        rounding = 0.0 if o.statistic == "at_mark" else _MEDIAN_ROUNDING
        if abs(o.value - median(usable)) > rounding:
            raise ValueError(f"value_mismatch: {where} is not the value of its series")


class PoseMotionResult(Contract):
    contract: Literal["arty.pose_motion"] = "arty.pose_motion"
    schema_version: SchemaVersion = 1
    session_id: str | None
    skill: Literal["shooting_basic"] = "shooting_basic"
    clips: list[ClipAnalysis]
    """One clip of any role, or a session: the personal clip, then the reference."""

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
