"""The S002 gates before S003, and two clips analysed independently (fake decoder and model)."""

import json
import os
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.manifest_input import parse_manifest, require_ready
from app.modules.analysis.session import Adapters, analyze_session
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.ports import AnalysisCancelled, FileFacts, InputError

from tests.support import pose_synthetic as synthetic

PERSONAL = "c1f1f4a0-0000-4000-8000-000000000001"
REFERENCE = "c1f1f4a0-0000-4000-8000-000000000002"
# The repository contracts live outside backend/; the test stack mounts them and sets the variable.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent


def _clip(clip_id: str, role: str) -> dict[str, Any]:
    return {
        "clip_id": clip_id,
        "role": role,
        "rights_acknowledged_at": "2026-12-18T09:00:00.000Z",
        "metadata": {
            "size_bytes": 28428,
            "duration_ms": 12000,
            "container": "mp4",
            "video_codec": "h264",
            "width": 640,
            "height": 360,
            "rotation_degrees": 90,
            "display_width": 360,
            "display_height": 640,
            "frame_rate_fps": 25.0,
            "bit_depth": 8,
            "has_video_track": True,
            "has_audio_track": False,
            "decode_support": "supported",
            "metadata_source": "android_native",
        },
        "validation": {"status": "accepted", "rejection_reasons": []},
        "measured_brightness": None,
        "user_answers": {"single_person": "yes", "full_body": "yes", "lighting": "yes"},
        "quality_flags": [],
    }


def _manifest(**changes: Any) -> dict[str, Any]:
    data = {
        "schema_version": 1,
        "session_id": "0b0a7a2e-6f0e-4c2f-9d0e-5d7d1d6a1c11",
        "created_at": "2026-12-18T09:05:00.000Z",
        "status": "ready",
        "skill": "shooting_basic",
        "dominant_foot": "right",
        "processing_consent": {
            "granted_at": "2026-12-18T09:00:00.000Z",
            "scope": "on_device_analysis",
            "cloud_processing": False,
        },
        "personal_video": _clip(PERSONAL, "personal"),
        "reference_video": _clip(REFERENCE, "reference"),
        "session_quality_flags": [],
    }
    data.update(changes)
    return data


def test_the_committed_example_manifest_is_accepted() -> None:
    example = CONTRACT_DIR / "video_manifest.v1.example.json"
    require_ready(parse_manifest(example.read_bytes()))


def _set(path: str, value: Any) -> dict[str, Any]:
    data = _manifest()
    node = data
    *parents, leaf = path.split(".")
    for key in parents:
        node = node[key]
    node[leaf] = value
    return data


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (_set("status", "rejected"), "manifest_not_ready"),
        (_set("processing_consent.granted_at", None), "consent_missing"),
        (_set("dominant_foot", None), "dominant_foot_missing"),
        (_set("reference_video.clip_id", PERSONAL), "manifest_invalid"),
        (_set("personal_video.clip_id", "../../etc/passwd"), "manifest_invalid"),
        (_set("reference_video.role", "personal"), "manifest_invalid"),
        (_set("personal_video.rights_acknowledged_at", None), "rights_missing"),
        (_set("reference_video.validation.status", "rejected"), "clip_rejected"),
        (_set("personal_video.user_answers.single_person", "unsure"), "quality_answers_missing"),
        (_set("personal_video.user_answers.lighting", None), "quality_answers_missing"),
        (_set("personal_video.metadata.duration_ms", 61_000), "invalid_metadata"),
        (_set("personal_video.metadata.duration_ms", None), "invalid_metadata"),
        (_set("personal_video.metadata.size_bytes", 100_000_001), "invalid_metadata"),
        (_set("personal_video.metadata.container", "3gp"), "invalid_metadata"),
        (_set("personal_video.metadata.has_video_track", False), "invalid_metadata"),
        (_set("personal_video.metadata.decode_support", "unsupported"), "invalid_metadata"),
        (_set("personal_video.metadata.display_width", 640), "invalid_metadata"),
        (_set("personal_video.metadata.width", None), "invalid_metadata"),
    ],
)
def test_anything_short_of_ready_is_refused_before_a_file_is_opened(
    data: dict[str, Any], code: str
) -> None:
    with pytest.raises(InputError) as caught:
        require_ready(parse_manifest(json.dumps(data)))
    assert caught.value.code == code


def test_an_unknown_container_in_the_manifest_is_left_to_the_decoder() -> None:
    require_ready(parse_manifest(json.dumps(_set("personal_video.metadata.container", None))))


@pytest.mark.parametrize(
    "data",
    [
        "{not json",
        json.dumps(_manifest(schema_version=2)),
        json.dumps(_manifest(skill="passing_basic")),
        json.dumps(_set("processing_consent.cloud_processing", True)),
        json.dumps(_set("personal_video.metadata.duration_ms", "12000")),
    ],
)
def test_a_document_that_is_not_manifest_v1_is_invalid(data: str) -> None:
    with pytest.raises(InputError) as caught:
        parse_manifest(data)
    assert caught.value.code == "manifest_invalid"


# What the fake source "found" in its file: the facts the test manifest states.
FACTS = FileFacts(
    size_bytes=28428,
    container="mp4",
    video_codec="h264",
    track_duration_ms=12_000,
    track_start_ms=0,
    container_duration_ms=12_000,
    coded_width=640,
    coded_height=360,
    rotation_degrees=90,
    display_width=360,
    display_height=640,
)


class _Recorder:
    """One fake source and model per clip, remembering what was opened and closed."""

    def __init__(self) -> None:
        self.sources: list[tuple[Path, FakeFrameSource]] = []
        self.estimators: list[FakeEstimator] = []

    def adapters(self) -> Adapters:
        def open_source(path: Path) -> FakeFrameSource:
            source = FakeFrameSource([0, 40, 80], width=1280, height=720, facts=FACTS)
            self.sources.append((path, source))
            return source

        def create() -> FakeEstimator:
            # The kick only happens in the personal clip: the reference stands still.
            motion = synthetic.kick if len(self.estimators) == 0 else synthetic.standing
            estimator = FakeEstimator(
                lambda i: [synthetic.landmarks(motion(1.4 + i * 0.04), 1280, 720)]
            )
            self.estimators.append(estimator)
            return estimator

        return Adapters(open_source=open_source, create_estimator=create, source_kind="fake")


FILES = {PERSONAL: Path("personal.mp4"), REFERENCE: Path("reference.mp4")}


def test_two_clips_are_analysed_apart_and_never_mixed() -> None:
    recorder = _Recorder()
    result, times = analyze_session(
        parse_manifest(json.dumps(_manifest())), FILES, recorder.adapters()
    )
    assert [c.pose.clip_id for c in result.clips] == [PERSONAL, REFERENCE]
    assert [c.pose.role for c in result.clips] == ["personal", "reference"]
    # each file is checked before any model runs, then opened again to be analysed
    assert [path.name for path, _ in recorder.sources] == ["personal.mp4", "reference.mp4"] * 2
    assert len(recorder.estimators) == 2  # tracking state never crosses clips
    assert all(source.closed for _, source in recorder.sources)
    assert all(estimator.closed for estimator in recorder.estimators)
    personal, reference = result.clips
    assert personal.motion.kicking_side.dominant_foot == "right"
    assert reference.motion.kicking_side.dominant_foot is None  # never copied
    assert personal.pose.frames[0].landmarks != reference.pose.frames[0].landmarks
    assert {o.clip_id for o in personal.motion.observations} == {PERSONAL}
    assert {o.clip_id for o in reference.motion.observations} == {REFERENCE}
    assert set(times) == {PERSONAL, REFERENCE}
    assert result.session_id == "0b0a7a2e-6f0e-4c2f-9d0e-5d7d1d6a1c11"
    assert "personal.mp4" not in result.model_dump_json()  # no paths in the result


def test_cancelling_during_the_second_clip_discards_everything_and_closes() -> None:
    recorder = _Recorder()
    with pytest.raises(AnalysisCancelled):
        analyze_session(
            parse_manifest(json.dumps(_manifest())),
            FILES,
            recorder.adapters(),
            should_cancel=lambda: (
                len(recorder.estimators) == 2 and len(recorder.estimators[1].timestamps) >= 1
            ),
        )
    assert all(source.closed for _, source in recorder.sources)
    assert all(estimator.closed for estimator in recorder.estimators)


def test_a_withdrawn_consent_before_the_start_opens_nothing() -> None:
    recorder = _Recorder()
    with pytest.raises(AnalysisCancelled):
        analyze_session(
            parse_manifest(json.dumps(_manifest())),
            FILES,
            recorder.adapters(),
            should_cancel=lambda: True,
        )
    assert recorder.sources == []


def test_each_clip_needs_its_own_file() -> None:
    recorder = _Recorder()
    with pytest.raises(InputError, match="clip_file_missing: reference"):
        analyze_session(
            parse_manifest(json.dumps(_manifest())),
            {PERSONAL: Path("a.mp4")},
            recorder.adapters(),
        )
    assert recorder.sources == []


def test_a_failing_model_load_still_closes_the_decoder() -> None:
    source = FakeFrameSource([0], facts=FACTS)

    def broken() -> FakeEstimator:
        raise InputError("model_missing")

    adapters = Adapters(open_source=lambda _path: source, create_estimator=broken)
    with pytest.raises(InputError, match="model_missing"):
        analyze_session(parse_manifest(json.dumps(_manifest())), FILES, adapters)
    assert source.closed
