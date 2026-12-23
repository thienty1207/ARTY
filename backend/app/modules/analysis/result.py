"""The ``arty.pose_motion`` v1 result document. It carries no file path, name or other location."""

from typing import Literal

from app.modules.motion.domain import ClipMotion
from app.modules.pose.domain import Contract, PoseSequence

RESULT_CONTRACT = "arty.pose_motion"


class ClipAnalysis(Contract):
    pose: PoseSequence
    motion: ClipMotion


class PoseMotionResult(Contract):
    contract: Literal["arty.pose_motion"] = "arty.pose_motion"
    schema_version: Literal[1] = 1
    session_id: str | None
    skill: Literal["shooting_basic"] = "shooting_basic"
    clips: list[ClipAnalysis]
