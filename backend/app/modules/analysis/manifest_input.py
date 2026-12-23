"""VideoManifest v1 (from S002) as S003's input, read as strictly as Flutter reads it (W8).

``video_manifest.dart`` is the reference reader: the same types, the same UTC time format, and the
same consistency rules (rejection reasons and quality flags must be exactly what the facts give).
Python is stricter only for a ``schema_version`` written as 1.0 and the year 0000. Other fields
are ignored, not dropped from the contract. The manifest carries no paths: the caller gives each
clip's local file separately, and ``file_check`` compares the facts with that file.
"""

import calendar
import json
import math
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError

from app.modules.pose.ports import InputError

MAX_SIZE_BYTES = 100_000_000  # ADR-023, inclusive
MAX_DURATION_MS = 60_000
RECOMMENDED_MIN_MS = 10_000  # advice only (a flag, never a refusal)
RECOMMENDED_MAX_MS = 30_000
LOW_LIGHT_MEAN_LUMA = 0.12
BRIGHTNESS_METHOD = "sampled_frames_mean_luma_bt601"
_OPAQUE_ID = re.compile(r"[A-Za-z0-9-]{1,64}")
_UTC_TIME = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?Z", re.ASCII
)

Answer = Literal["yes", "no", "unsure"]
RejectionReason = Literal[
    "empty_file",
    "not_a_video",
    "unreadable",
    "corrupt_file",
    "access_denied",
    "timed_out",
    "no_video_track",
    "duration_unreadable",
    "duration_invalid",
    "duration_exceeded",
    "size_exceeded",
    "dimensions_unreadable",
    "container_unsupported",
    "codec_unsupported",
    "metadata_invalid",
]
FlagCode = Literal[
    "shorter_than_recommended",
    "longer_than_recommended",
    "decode_support_unknown",
    "frame_rate_unknown",
    "low_light_measured",
    "low_light_reported",
    "low_light_unsure_reported",
    "not_full_body_reported",
    "full_body_unsure_reported",
    "not_single_person_reported",
    "single_person_unsure_reported",
    "angle_mismatch_reported",
    "angle_unsure_reported",
]
_REPORTED: dict[tuple[str, str], FlagCode] = {
    ("single_person", "no"): "not_single_person_reported",
    ("single_person", "unsure"): "single_person_unsure_reported",
    ("full_body", "no"): "not_full_body_reported",
    ("full_body", "unsure"): "full_body_unsure_reported",
    ("lighting", "no"): "low_light_reported",
    ("lighting", "unsure"): "low_light_unsure_reported",
}


def _utc_time(text: str) -> str:
    """``YYYY-MM-DDTHH:MM:SS[.ffffff]Z``, and a moment that exists."""
    match = _UTC_TIME.fullmatch(text)
    if match is None:
        raise ValueError("not a UTC time ending in Z")
    year, month, day, hour, minute, second = (int(match[i]) for i in range(1, 7))
    if not (
        year >= 1
        and 1 <= month <= 12
        and 1 <= day <= calendar.monthrange(year, month)[1]
        and hour <= 23
        and minute <= 59
        and second <= 59
    ):
        raise ValueError("not a real time")
    return text


def _version_one(value: int) -> int:
    if value != 1:
        raise ValueError("unsupported schema_version")
    return value


def _never(value: bool) -> bool:
    if value:
        raise ValueError("cloud processing is not allowed in schema v1")
    return value


UtcTime = Annotated[str, AfterValidator(_utc_time)]


class _Part(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore", frozen=True, allow_inf_nan=False)


class Consent(_Part):
    granted_at: UtcTime | None = None
    scope: Literal["on_device_analysis"]
    cloud_processing: Annotated[bool, AfterValidator(_never)]


class QualityFlag(_Part):
    code: FlagCode
    severity: Literal["info", "warning"]
    source: Literal["measured", "user_reported", "unknown"]


class ClipMetadata(_Part):
    size_bytes: int
    duration_ms: int | None = None
    container: str | None = None
    video_codec: str | None = None
    width: int | None = None
    height: int | None = None
    rotation_degrees: int | None = None
    display_width: int | None = None
    display_height: int | None = None
    frame_rate_fps: float | None = None
    bit_depth: int | None = None
    has_video_track: bool
    has_audio_track: bool | None = None
    decode_support: Literal["supported", "unsupported", "unknown"]
    metadata_source: Literal["android_native", "video_player", "synthetic"]


class Validation(_Part):
    status: Literal["accepted", "rejected"]
    rejection_reasons: list[RejectionReason]


class Brightness(_Part):
    mean_luma: float
    method: Literal["sampled_frames_mean_luma_bt601"]


class Answers(_Part):
    single_person: Answer | None = None
    full_body: Answer | None = None
    lighting: Answer | None = None


class ManifestClip(_Part):
    clip_id: str
    role: Literal["personal", "reference"]
    rights_acknowledged_at: UtcTime | None = None
    metadata: ClipMetadata
    validation: Validation
    measured_brightness: Brightness | None = None
    user_answers: Answers
    quality_flags: list[QualityFlag]


class VideoManifest(_Part):
    schema_version: Annotated[int, AfterValidator(_version_one)]
    session_id: str
    created_at: UtcTime
    status: Literal["ready", "rejected"]
    skill: Literal["shooting_basic"]
    dominant_foot: Literal["left", "right"] | None
    processing_consent: Consent
    personal_video: ManifestClip
    reference_video: ManifestClip
    session_quality_flags: list[QualityFlag]

    @property
    def clips(self) -> tuple[ManifestClip, ManifestClip]:
        return (self.personal_video, self.reference_video)


def _no_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def parse_manifest(data: str | bytes) -> VideoManifest:
    try:
        json.loads(data, parse_constant=_no_constant)  # NaN and Infinity are not JSON
        return VideoManifest.model_validate_json(data)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise InputError("manifest_invalid", f"{where or 'document'}: {first['type']}") from None
    except ValueError:  # includes a JSON or text encoding error
        raise InputError("manifest_invalid", "document: not JSON") from None


def _impossible(meta: ClipMetadata) -> bool:
    """A value that is present but cannot exist (``VideoMetadata.hasImpossibleValues``)."""
    fps = meta.frame_rate_fps
    return (
        (meta.rotation_degrees is not None and meta.rotation_degrees not in (0, 90, 180, 270))
        or (fps is not None and not (math.isfinite(fps) and fps > 0))
        or (meta.bit_depth is not None and meta.bit_depth <= 0)
    )


def _judge(meta: ClipMetadata) -> tuple[list[RejectionReason], list[QualityFlag]]:
    """``validateVideo`` of video_validation.dart: rejections and the flags of the metadata."""
    reasons: list[RejectionReason] = []
    flags: list[QualityFlag] = []

    def measured(code: FlagCode) -> None:
        flags.append(QualityFlag(code=code, severity="info", source="measured"))

    def unknown(code: FlagCode) -> None:
        flags.append(QualityFlag(code=code, severity="info", source="unknown"))

    if meta.size_bytes <= 0:
        reasons.append("empty_file")
    elif meta.size_bytes > MAX_SIZE_BYTES:
        reasons.append("size_exceeded")
    if not meta.has_video_track:
        reasons.append("no_video_track")
    duration = meta.duration_ms
    if duration is None:
        if meta.has_video_track:
            reasons.append("duration_unreadable")
    elif duration <= 0:
        reasons.append("duration_invalid")
    elif duration > MAX_DURATION_MS:
        reasons.append("duration_exceeded")
    elif duration < RECOMMENDED_MIN_MS:
        measured("shorter_than_recommended")
    elif duration > RECOMMENDED_MAX_MS:
        measured("longer_than_recommended")
    if meta.has_video_track:
        if not meta.width or not meta.height or meta.width < 0 or meta.height < 0:
            reasons.append("dimensions_unreadable")
        if meta.container not in (None, "mp4", "mov"):
            reasons.append("container_unsupported")
        if meta.decode_support == "unsupported":
            reasons.append("codec_unsupported")
        elif meta.decode_support == "unknown":
            unknown("decode_support_unknown")
        if meta.frame_rate_fps is None:
            unknown("frame_rate_unknown")
    if _impossible(meta):
        reasons.append("metadata_invalid")
    return reasons, flags


def _expected_flags(clip: ManifestClip) -> list[QualityFlag]:
    """``clipQualityFlags`` of video_clip.dart."""
    flags = _judge(clip.metadata)[1]
    luma = clip.measured_brightness.mean_luma if clip.measured_brightness else None
    if luma is not None and luma < LOW_LIGHT_MEAN_LUMA:
        flags.append(QualityFlag(code="low_light_measured", severity="warning", source="measured"))
    for question in ("single_person", "full_body", "lighting"):
        code = _REPORTED.get((question, str(getattr(clip.user_answers, question))))
        if code is not None:
            flags.append(QualityFlag(code=code, severity="warning", source="user_reported"))
    return flags


def _display_size(meta: ClipMetadata) -> tuple[int | None, int | None]:
    turned = meta.rotation_degrees in (90, 270)
    return (meta.height, meta.width) if turned else (meta.width, meta.height)


def _invalid(message: str) -> InputError:
    return InputError("manifest_invalid", message)


def _check_ids_and_roles(manifest: VideoManifest) -> None:
    personal, reference = manifest.clips
    ids = (manifest.session_id, personal.clip_id, reference.clip_id)
    if not all(_OPAQUE_ID.fullmatch(value) for value in ids) or (
        personal.clip_id == reference.clip_id
    ):
        raise _invalid("ids must be opaque and distinct")
    if personal.role != "personal" or reference.role != "reference":
        raise _invalid("a clip is in the wrong role")


def check_consistency(manifest: VideoManifest) -> None:
    """``VideoManifest._checkConsistency``: a document that contradicts itself is refused."""
    _check_ids_and_roles(manifest)
    angle = ("angle_mismatch_reported", "angle_unsure_reported")
    if len(manifest.session_quality_flags) > 1 or any(
        flag.code not in angle or flag.severity != "warning" or flag.source != "user_reported"
        for flag in manifest.session_quality_flags
    ):
        raise _invalid("invalid session quality flags")
    for clip in manifest.clips:
        meta = clip.metadata
        if _impossible(meta):
            raise _invalid("a clip has metadata that cannot exist")
        if (meta.display_width, meta.display_height) != _display_size(meta):
            raise _invalid("display size does not match size and rotation")
        reasons = clip.validation.rejection_reasons
        if (clip.validation.status == "accepted") is bool(reasons):
            raise _invalid("validation status contradicts its reasons")
        luma = clip.measured_brightness.mean_luma if clip.measured_brightness else None
        if luma is not None:
            if not 0 <= luma <= 1:
                raise _invalid("brightness is out of range")
            if (
                manifest.processing_consent.granted_at is None
                or clip.rights_acknowledged_at is None
                or reasons
            ):
                raise _invalid("brightness without consent or rights, or for a rejected clip")
        flags, expected = clip.quality_flags, set(_expected_flags(clip))
        if len(flags) != len(expected) or set(flags) != expected or len(set(flags)) != len(flags):
            raise _invalid("a clip's quality flags do not match its facts")
        judged = set(_judge(meta)[0])
        if len(set(reasons)) != len(reasons) or set(reasons) != judged:
            raise _invalid("a clip's rejection reasons do not match its metadata")
    rejected = any(clip.validation.rejection_reasons for clip in manifest.clips)
    if manifest.status == "rejected" and not rejected:
        raise _invalid("a rejected manifest needs a rejected clip")
    if manifest.status == "ready" and rejected:
        raise _invalid("a ready manifest cannot contain a rejected clip")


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
    if _impossible(meta):
        return "impossible_value"
    if (meta.display_width, meta.display_height) != _display_size(meta):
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
    _check_ids_and_roles(manifest)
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
    check_consistency(manifest)
