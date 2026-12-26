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


def _annexb(size: tuple[int, int], frames: int, sar: str | None = None) -> list[Any]:
    """H.264 packets whose parameter sets travel in-band, so that one track may change them."""
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    width, height = size
    encoder = av.CodecContext.create("libx264", "w")
    encoder.width, encoder.height, encoder.pix_fmt = width, height, "yuv420p"
    encoder.time_base = Fraction(1, 30)
    params = "repeat-headers=1:bframes=0:annexb=1" + (f":sar={sar}" if sar else "")
    encoder.options = {"x264-params": params, "preset": "ultrafast"}
    packets: list[Any] = []
    for index in range(frames):
        image = numpy.full((height, width, 3), 40 + index * 10, numpy.uint8)
        frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format="yuv420p")
        frame.pts, frame.time_base = index, Fraction(1, 30)
        packets += encoder.encode(frame)
    return packets + list(encoder.encode())


def _mux(
    path: Path,
    packets: list[Any],
    size: tuple[int, int],
    sample_aspect_ratio: Fraction | None = None,
) -> Path:
    """The packets in an MP4 track of ``size``, with a ``pasp`` box when a ratio is given."""
    av: Any = importlib.import_module("av")
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("libx264", rate=30)
        context = stream.codec_context
        context.width, context.height, context.pix_fmt = size[0], size[1], "yuv420p"
        if sample_aspect_ratio is not None:
            context.sample_aspect_ratio = sample_aspect_ratio
        for index, source in enumerate(packets):
            packet = av.Packet(bytes(source))
            packet.stream, packet.time_base = stream, Fraction(1, 30)
            packet.pts = packet.dts = index
            packet.duration, packet.is_keyframe = 1, source.is_keyframe
            output.mux(packet)
    return path


def later_anamorphic_video(path: Path) -> Path:
    """320x240 whose pixels are square for ten frames and declared 2:1 by the stream after them."""
    size = (320, 240)
    return _mux(path, _annexb(size, 10) + _annexb(size, 10, sar="2/1"), size)


def anamorphic_video(path: Path, *, in_stream: bool, in_container: bool) -> Path:
    """320x240 samples declared 2:1 by the H.264 sequence parameter set (in the ``avcC`` record and
    the stream alike), by the MP4 ``pasp`` box, or by both."""
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    encoded = path.with_name(f"{path.stem}.source.mp4")
    with av.open(str(encoded), "w", format="mp4") as output:
        stream = output.add_stream("libx264", rate=30)
        context = stream.codec_context
        context.width, context.height, context.pix_fmt = 320, 240, "yuv420p"
        sar = {"x264-params": "sar=2/1"} if in_stream else {}
        context.options = {"preset": "ultrafast", "bf": "0", **sar}
        for index in range(6):
            image = numpy.full((240, 320, 3), 40 + index * 10, numpy.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format="yuv420p")
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    if not in_container:
        encoded.replace(path)
        return path
    with av.open(str(encoded)) as source, av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream_from_template(source.streams.video[0])
        stream.codec_context.sample_aspect_ratio = Fraction(2, 1)  # written as the pasp box
        for packet in source.demux(video=0):
            if packet.dts is not None:  # the last one only flushes
                packet.stream = stream
                output.mux(packet)
    encoded.unlink()
    return path


def _flat_video(
    path: Path, encoder: str, pix_fmt: str, options: dict[str, str], container: str = "mp4"
) -> Path:
    """12 frames of flat grey at 320x240 (device decoders have minimum sizes)."""
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    with av.open(str(path), "w", format=container) as output:
        stream = output.add_stream(encoder, rate=30)
        context = stream.codec_context
        context.width, context.height, context.pix_fmt = 320, 240, pix_fmt
        context.options = options
        for index in range(12):
            image = numpy.full((240, 320, 3), 40 + index * 10, numpy.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format=pix_fmt)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    return path


def hevc_main10_video(path: Path) -> Path:
    """HEVC Main 10 (yuv420p10le), the depth some phones record."""
    params = {"preset": "ultrafast", "x265-params": "log-level=none:profile=main10"}
    return _flat_video(path, "libx265", "yuv420p10le", params)


# ISO/IEC 23091-2 numbers: (primaries, transfer, matrix).
BT709 = (1, 1, 1)
BT601 = (6, 6, 6)
BT2020 = (9, 14, 9)  # SDR in BT.2020 colours
PQ = (9, 16, 9)  # HDR10
HLG = (9, 18, 9)


def tagged_video(
    path: Path,
    *,
    yuv: tuple[int, int, int] = (120, 90, 200),
    stream: tuple[int, int, int] | None = None,
    box: tuple[int, int, int] | None = None,
    full_range: bool = False,
    pix_fmt: str = "yuv420p",
) -> Path:
    """12 frames of one stored colour at 320x240 (8-bit H.264, or HEVC for a 10-bit ``pix_fmt``).

    ``stream`` is what the sequence parameter set declares and ``box`` what the MP4 ``colr`` box
    does; None leaves that place silent, so the two can be missing or contradict each other.
    """
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    deep = pix_fmt.endswith("10le")
    encoded = path.with_name(f"{path.stem}.source.mp4")
    with av.open(str(encoded), "w", format="mp4") as output:
        track = output.add_stream("libx265" if deep else "libx264", rate=30)
        context = track.codec_context
        context.width, context.height, context.pix_fmt = 320, 240, pix_fmt
        context.color_primaries, context.color_trc, context.colorspace = stream or (2, 2, 2)
        if full_range:
            context.color_range = 2
        quiet = {"x265-params": "log-level=none"} if deep else {"qp": "10"}
        context.options = {"preset": "ultrafast", **quiet}
        for _ in range(12):
            frame = av.VideoFrame(320, 240, pix_fmt)
            for plane, value in zip(frame.planes, yuv, strict=True):
                kind, stored = (numpy.uint16, value * 4) if deep else (numpy.uint8, value)
                plane.update(numpy.full(plane.buffer_size // (2 if deep else 1), stored, kind))
            output.mux(track.encode(frame))
        output.mux(track.encode())
    options = {"movflags": "write_colr"} if box is not None else {}
    with (
        av.open(str(encoded)) as source,
        av.open(str(path), "w", format="mp4", options=options) as output,
    ):
        track = output.add_stream_from_template(source.streams.video[0])
        context = track.codec_context
        context.color_primaries, context.color_trc, context.colorspace = box or (2, 2, 2)
        for packet in source.demux(video=0):
            if packet.dts is not None:  # the last one only flushes
                packet.stream = track
                output.mux(packet)
    encoded.unlink()
    return path


def prores_video(path: Path) -> Path:
    """ProRes in QuickTime, as some phones can record; phones rarely decode it."""
    return _flat_video(path, "prores_ks", "yuv422p10le", {}, container="mov")


def mjpeg_video(path: Path) -> Path:
    """Motion JPEG in QuickTime, an old camera format."""
    return _flat_video(path, "mjpeg", "yuvj420p", {}, container="mov")


def size_change_video(path: Path) -> Path:
    """One track of 6 frames at 320x240 and then 6 frames at 160x120."""
    return _mux(path, _annexb((320, 240), 6) + _annexb((160, 120), 6), (320, 240))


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


def moving_shapes_video(path: Path, *, size: tuple[int, int], frames: int, fps: int = 30) -> Path:
    """A gradient with boxes that move, and no person: something for a model to find nothing in."""
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    width, height = size
    ramp = numpy.linspace(40, 200, width, dtype=numpy.uint8)
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("libx264", rate=fps)
        context = stream.codec_context
        context.width, context.height, context.pix_fmt = width, height, "yuv420p"
        context.time_base = Fraction(1, fps)
        context.options = {"preset": "medium", "bf": "0"}
        for number in range(frames):
            image = numpy.zeros((height, width, 3), numpy.uint8)
            image[:, :] = numpy.stack([ramp, ramp[::-1], ramp // 2], axis=-1)
            for box, colour in enumerate(((220, 40, 40), (40, 200, 60), (50, 60, 220))):
                left = (number * (8 + 4 * box) + box * width // 3) % (width - width // 10)
                top = height // 6 + box * height // 4
                image[top : top + height // 8, left : left + width // 10] = colour
            frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format="yuv420p")
            frame.pts, frame.time_base = number, Fraction(1, fps)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    return path
