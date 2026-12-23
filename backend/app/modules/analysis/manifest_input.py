"""VideoManifest v1 (from S002) as S003's input, checked again and failing closed.

Only the fields S003 relies on are modelled; other v1 fields are ignored, not dropped from the
contract. The manifest carries no paths: the caller gives each clip's local file separately.
"""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from app.modules.pose.ports import InputError

MAX_SIZE_BYTES = 100_000_000
MAX_DURATION_MS = 60_000
_OPAQUE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")

Answer = Literal["yes", "no", "unsure"]


class _Part(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", frozen=True)


class Consent(_Part):
    granted_at: datetime | None
    scope: Literal["on_device_analysis"]
    cloud_processing: Literal[False]


class ClipMetadata(_Part):
    size_bytes: int
    duration_ms: int | None
    container: str | None
    width: int | None
    height: int | None
    rotation_degrees: int | None
    display_width: int | None
    display_height: int | None
    has_video_track: bool
    decode_support: Literal["supported", "unsupported", "unknown"]


class Validation(_Part):
    status: Literal["accepted", "rejected"]
    rejection_reasons: list[str]


class Answers(_Part):
    single_person: Answer | None
    full_body: Answer | None
    lighting: Answer | None


class ManifestClip(_Part):
    clip_id: str
    role: Literal["personal", "reference"]
    rights_acknowledged_at: datetime | None
    metadata: ClipMetadata
    validation: Validation
    user_answers: Answers


class VideoManifest(_Part):
    schema_version: Literal[1]
    session_id: str
    status: Literal["ready", "rejected"]
    skill: Literal["shooting_basic"]
    dominant_foot: Literal["left", "right"] | None
    processing_consent: Consent
    personal_video: ManifestClip
    reference_video: ManifestClip

    @property
    def clips(self) -> tuple[ManifestClip, ManifestClip]:
        return (self.personal_video, self.reference_video)


def parse_manifest(data: str | bytes) -> VideoManifest:
    try:
        return VideoManifest.model_validate_json(data)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise InputError("manifest_invalid", f"{where or 'document'}: {first['type']}") from None


def _metadata_problem(meta: ClipMetadata) -> str | None:
    if not 0 < meta.size_bytes <= MAX_SIZE_BYTES:
        return "size"
    if meta.duration_ms is None or not 0 < meta.duration_ms <= MAX_DURATION_MS:
        return "duration"
    if meta.container not in (None, "mp4", "mov"):  # unknown is checked when the file is opened
        return "container"
    if not meta.has_video_track or meta.decode_support == "unsupported":
        return "video_track"
    if not meta.width or not meta.height or meta.width < 0 or meta.height < 0:
        return "size_of_frame"
    if meta.rotation_degrees not in (None, 0, 90, 180, 270):
        return "rotation"
    turned = meta.rotation_degrees in (90, 270)
    shown = (meta.height, meta.width) if turned else (meta.width, meta.height)
    if (meta.display_width, meta.display_height) != shown:
        return "display_size"
    return None


def require_ready(manifest: VideoManifest) -> None:
    """Refuse anything S002 would not call ready, before any file is opened."""
    if manifest.status != "ready":
        raise InputError("manifest_not_ready")
    if manifest.processing_consent.granted_at is None:
        raise InputError("consent_missing")
    if manifest.dominant_foot is None:
        raise InputError("dominant_foot_missing")
    personal, reference = manifest.clips
    ids = (manifest.session_id, personal.clip_id, reference.clip_id)
    if not all(_OPAQUE_ID.match(value) for value in ids) or personal.clip_id == reference.clip_id:
        raise InputError("manifest_invalid", "ids must be opaque and distinct")
    if personal.role != "personal" or reference.role != "reference":
        raise InputError("manifest_invalid", "a clip is in the wrong role")
    for clip in manifest.clips:
        if clip.validation.status != "accepted" or clip.validation.rejection_reasons:
            raise InputError("clip_rejected", clip.role)
        if clip.rights_acknowledged_at is None:
            raise InputError("rights_missing", clip.role)
        answers = clip.user_answers
        if answers.single_person != "yes" or answers.full_body != "yes" or answers.lighting is None:
            raise InputError("quality_answers_missing", clip.role)
        problem = _metadata_problem(clip.metadata)
        if problem is not None:
            raise InputError("invalid_metadata", f"{clip.role}: {problem}")
