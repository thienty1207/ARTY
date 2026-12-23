"""Tiny synthetic MP4/MOV files with an exact video-track length, and manifests describing them.

Black frames written with PyAV. The last packet carries the rest of the length, so
``duration_ms`` is what the file declares, not something near it. The manifest helpers read the
facts back with PyAV directly, not through the application code under test.
"""

import importlib
import itertools
import math
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

SESSION_ID = "0b0a7a2e-6f0e-4c2f-9d0e-5d7d1d6a1c11"
PERSONAL = "c1f1f4a0-0000-4000-8000-000000000001"
REFERENCE = "c1f1f4a0-0000-4000-8000-000000000002"


def video(
    path: Path,
    duration_ms: int,
    *,
    step_ms: int = 100,
    ticks: Sequence[int] | None = None,
    size: tuple[int, int] = (64, 64),
    offset_ms: int = 0,
    container: str = "mp4",
    rotation: int | None = None,
    audio_ms: int | None = None,
    movflags: str | None = None,
) -> Path:
    """An H.264 video whose track is exactly ``duration_ms`` long."""
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    if ticks is None:
        ticks = list(range(0, max(duration_ms, 1), step_ms))
        if len(ticks) > 1 and duration_ms - ticks[-1] < step_ms // 2:
            ticks.pop()
    lengths = [b - a for a, b in itertools.pairwise(ticks)] + [duration_ms - ticks[-1]]
    length_at = dict(zip(ticks, lengths, strict=True))
    width, height = size
    muxer = {"movflags": movflags} if movflags else {}
    with av.open(str(path), "w", format=container, options=muxer) as output:
        stream = output.add_stream("libx264", rate=10)
        context = stream.codec_context
        context.width, context.height = width, height
        context.pix_fmt, context.time_base = "yuv420p", Fraction(1, 1000)
        context.options = {"preset": "ultrafast", "bf": "0"}
        if rotation is not None:
            stream.set_display_rotation(rotation)  # counter-clockwise, as FFmpeg
        sound = output.add_stream("aac", rate=8000) if audio_ms else None

        def mux(packets: list[Any]) -> None:
            for packet in packets:
                key = round(packet.pts * packet.time_base * 1000) - offset_ms
                packet.duration = round(length_at[key] / (packet.time_base * 1000))
                output.mux(packet)

        image = numpy.zeros((height, width, 3), numpy.uint8)
        for tick in ticks:
            frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format="yuv420p")
            frame.pts, frame.time_base = tick + offset_ms, Fraction(1, 1000)
            mux(stream.encode(frame))
        mux(stream.encode())
        if sound is not None and audio_ms is not None:
            for start in range(0, audio_ms * 8, 1024):
                silence = av.AudioFrame.from_ndarray(
                    numpy.zeros((1, 1024), numpy.float32), format="fltp", layout="mono"
                )
                silence.sample_rate, silence.pts = 8000, start
                output.mux(sound.encode(silence))
            output.mux(sound.encode())
    return path


def padded(source: Path, target: Path, size_bytes: int) -> Path:
    """A copy of ``source`` exactly ``size_bytes`` long: a ``free`` box that readers skip."""
    data = source.read_bytes()
    extra = size_bytes - len(data)
    assert extra >= 8, "the padding box needs at least its header"
    with target.open("wb") as handle:
        handle.write(data)
        handle.write(extra.to_bytes(4, "big") + b"free")
        handle.write(bytes(extra - 8))
    return target


def facts(path: Path) -> dict[str, Any]:
    """What a probe would write in ``metadata``, read with PyAV alone."""
    av: Any = importlib.import_module("av")
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        frame = next(container.decode(stream))
        turned = (-(frame.rotation or 0)) % 360
        width, height = int(frame.width), int(frame.height)
        duration = math.ceil(stream.duration * stream.time_base * 1000)
        codec = str(stream.codec_context.name)
        major = str(container.metadata.get("major_brand", "")).strip()
    shown = (height, width) if turned in (90, 270) else (width, height)
    return {
        "size_bytes": path.stat().st_size,
        "duration_ms": duration,
        "container": "mov" if major == "qt" else "mp4",
        "video_codec": codec,
        "width": width,
        "height": height,
        "rotation_degrees": turned,
        "display_width": shown[0],
        "display_height": shown[1],
        "frame_rate_fps": 10.0,
        "bit_depth": 8,
        "has_video_track": True,
        "has_audio_track": False,
        "decode_support": "supported",
        "metadata_source": "android_native",
    }


def clip_entry(clip_id: str, role: str, path: Path) -> dict[str, Any]:
    """A manifest clip for ``path``, with the flags Flutter would derive from these facts."""
    metadata = facts(path)
    flags: list[dict[str, str]] = []
    if metadata["duration_ms"] < 10_000:
        flags.append({"code": "shorter_than_recommended", "severity": "info", "source": "measured"})
    if metadata["duration_ms"] > 30_000:
        flags.append({"code": "longer_than_recommended", "severity": "info", "source": "measured"})
    return {
        "clip_id": clip_id,
        "role": role,
        "rights_acknowledged_at": "2026-12-18T09:00:00.000Z",
        "metadata": metadata,
        "validation": {"status": "accepted", "rejection_reasons": []},
        "measured_brightness": None,
        "user_answers": {"single_person": "yes", "full_body": "yes", "lighting": "yes"},
        "quality_flags": flags,
    }


def manifest_for(personal: Path, reference: Path) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "session_id": SESSION_ID,
        "created_at": "2026-12-18T09:05:00.000Z",
        "status": "ready",
        "skill": "shooting_basic",
        "dominant_foot": "right",
        "processing_consent": {
            "granted_at": "2026-12-18T09:00:00.000Z",
            "scope": "on_device_analysis",
            "cloud_processing": False,
        },
        "personal_video": clip_entry(PERSONAL, "personal", personal),
        "reference_video": clip_entry(REFERENCE, "reference", reference),
        "session_quality_flags": [],
    }
