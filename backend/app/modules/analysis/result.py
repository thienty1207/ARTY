"""The ``arty.pose_motion`` v1 result document. It carries no file path, name or other location.

A document whose parts belong to different clips is refused with a code (contracts README of
SPEC-003).
"""

from typing import Literal, Self

from pydantic import model_validator

from app.modules.analysis.manifest_input import OPAQUE_ID
from app.modules.motion.domain import ClipMotion
from app.modules.pose.domain import Contract, PoseSequence, SchemaVersion

RESULT_CONTRACT = "arty.pose_motion"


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
