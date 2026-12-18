"""Synthetic video fixtures for SPEC-002 (no real person, no personal media).

Run inside the worker image (it has PyAV/FFmpeg and NumPy):

    docker run --rm --user 0 -v "<repo>/tests/fixtures/video:/fx" -w /fx \
        --entrypoint python arty-worker:latest generate_fixtures.py generated

Output goes to ``generated/`` which is git-ignored: the generated files (two of them are about
100 MB) are never committed. ``fixtures.json`` next to the files records what was written, so tests
can compare what a probe reports with how the fixture was made.

Every clip is a moving block on a coloured background, so thumbnails and playback are easy to see.
The block colour tells the role apart (blue personal, orange reference).
"""

from __future__ import annotations

import json
import struct
import sys
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

LIMIT_BYTES = 100_000_000


def _frame(width: int, height: int, index: int, total: int, base: tuple[int, int, int], level: float) -> av.VideoFrame:
    array = np.empty((height, width, 3), np.uint8)
    array[:, :] = np.array(base, np.float32) * level
    block = max(8, min(width, height) // 6)
    span = max(1, width - block)
    left = int(span * index / max(1, total - 1))
    top = int((height - block) * (0.5 + 0.4 * np.sin(index / 6.0)))
    array[top : top + block, left : left + block] = np.clip(np.array(base, np.float32) * level + 90, 0, 255)
    return av.VideoFrame.from_ndarray(array, format="rgb24")


def write_video(
    path: Path,
    *,
    container: str,
    encoder: str,
    width: int,
    height: int,
    seconds: float,
    fps: int = 25,
    pix_fmt: str = "yuv420p",
    rotation: int | None = None,
    base: tuple[int, int, int] = (40, 90, 200),
    level: float = 1.0,
    ticks_ms: list[int] | None = None,
    with_audio: bool = False,
) -> None:
    total = len(ticks_ms) if ticks_ms is not None else int(round(seconds * fps))
    with av.open(str(path), mode="w", format=container) as output:
        stream = output.add_stream(encoder, rate=fps)
        codec = stream.codec_context
        codec.width, codec.height = width, height
        codec.pix_fmt = pix_fmt
        codec.time_base = Fraction(1, 1000)
        codec.thread_count = 1
        options = {"preset": "ultrafast", "crf": "30"}
        if encoder == "libx265":
            params = "log-level=error:pools=none:frame-threads=1"
            if pix_fmt == "yuv420p10le":
                params += ":profile=main10"
            options["x265-params"] = params
        codec.options = options
        if rotation is not None:
            stream.set_display_rotation(rotation)
        audio = None
        if with_audio:
            audio = output.add_stream("aac", rate=44100)
        for index in range(total):
            frame = _frame(width, height, index, total, base, level).reformat(format=pix_fmt)
            tick = ticks_ms[index] if ticks_ms is not None else int(round(index * 1000 / fps))
            frame.pts, frame.time_base = tick, Fraction(1, 1000)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
        if audio is not None:
            _write_silence(output, audio, seconds)


def _write_silence(output: av.container.OutputContainer, stream: av.audio.stream.AudioStream, seconds: float) -> None:
    rate, samples = 44100, 1024
    for index in range(int(seconds * rate / samples)):
        frame = av.AudioFrame.from_ndarray(np.zeros((1, samples), np.int16), format="s16", layout="mono")
        frame.sample_rate = rate
        frame.pts = index * samples
        output.mux(stream.encode(frame))
    output.mux(stream.encode())


def append_free_box(path: Path, target_size: int) -> None:
    """Pad a valid MP4 to an exact size with a trailing ``free`` box (still a valid file)."""
    current = path.stat().st_size
    extra = target_size - current
    if extra < 8:
        raise ValueError(f"{path.name} is already {current} bytes")
    with path.open("ab") as handle:
        handle.write(struct.pack(">I4s", 0, b"free") if extra > 0xFFFFFFFF else struct.pack(">I4s", extra, b"free"))
        handle.write(b"\0" * (extra - 8))


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    notes: dict[str, dict[str, object]] = {}

    def make(name: str, note: dict[str, object], **kwargs: object) -> Path:
        path = out / name
        write_video(path, **kwargs)  # type: ignore[arg-type]
        notes[name] = {**note, "bytes": path.stat().st_size}
        return path

    blue, orange = (40, 90, 200), (230, 120, 30)
    make("personal_h264_portrait_12s.mp4", {"codec": "h264", "container": "mp4", "width": 360, "height": 640, "duration_ms": 12000, "rotation": 0},
         container="mp4", encoder="libx264", width=360, height=640, seconds=12, base=blue)
    make("reference_h264_landscape_15s.mp4", {"codec": "h264", "container": "mp4", "width": 640, "height": 360, "duration_ms": 15000, "rotation": 0},
         container="mp4", encoder="libx264", width=640, height=360, seconds=15, base=orange)
    make("hevc_landscape_8s.mp4", {"codec": "hevc", "container": "mp4", "width": 640, "height": 360, "duration_ms": 8000, "rotation": 0},
         container="mp4", encoder="libx265", width=640, height=360, seconds=8, base=orange)
    make("h264_landscape_10s.mov", {"codec": "h264", "container": "mov", "width": 640, "height": 360, "duration_ms": 10000, "rotation": 0},
         container="mov", encoder="libx264", width=640, height=360, seconds=10, base=blue)
    make("hevc_portrait_10s.mov", {"codec": "hevc", "container": "mov", "width": 360, "height": 640, "duration_ms": 10000, "rotation": 0},
         container="mov", encoder="libx265", width=360, height=640, seconds=10, base=blue)
    make("hevc10bit_landscape_6s.mp4", {"codec": "hevc", "container": "mp4", "pix_fmt": "yuv420p10le", "width": 640, "height": 360, "duration_ms": 6000, "rotation": 0},
         container="mp4", encoder="libx265", width=640, height=360, seconds=6, pix_fmt="yuv420p10le", base=orange)
    make("rotated90_h264_10s.mp4", {"codec": "h264", "container": "mp4", "stored_width": 640, "stored_height": 360, "display_width": 360, "display_height": 640, "rotation": 90, "duration_ms": 10000},
         container="mp4", encoder="libx264", width=640, height=360, seconds=10, rotation=90, base=blue)
    vfr = [0, 40, 120, 160, 400] + [400 + 40 * i for i in range(1, 200)]
    make("vfr_h264_8s.mp4", {"codec": "h264", "container": "mp4", "variable_frame_rate": True, "frames": len(vfr), "duration_ms": vfr[-1] + 40},
         container="mp4", encoder="libx264", width=320, height=180, seconds=8, ticks_ms=vfr, base=blue)
    make("three_gp_h264_6s.3gp", {"codec": "h264", "container": "3gp", "duration_ms": 6000, "note": "ISO-BMFF but not MP4: must be rejected as an unsupported container"},
         container="3gp", encoder="libx264", width=176, height=144, seconds=6, base=blue)
    make("dark_h264_10s.mp4", {"codec": "h264", "container": "mp4", "mean_luma_hint": "very dark", "duration_ms": 10000},
         container="mp4", encoder="libx264", width=320, height=180, seconds=10, base=blue, level=0.05)
    make("bright_h264_10s.mp4", {"codec": "h264", "container": "mp4", "mean_luma_hint": "bright", "duration_ms": 10000},
         container="mp4", encoder="libx264", width=320, height=180, seconds=10, base=(200, 200, 200), level=1.0)
    make("duration_60s.mp4", {"codec": "h264", "container": "mp4", "duration_ms_expected": 60000, "note": "limit, inclusive"},
         container="mp4", encoder="libx264", width=160, height=90, seconds=60, fps=10, base=blue)
    make("duration_61s.mp4", {"codec": "h264", "container": "mp4", "duration_ms_expected": 61000, "note": "over the limit"},
         container="mp4", encoder="libx264", width=160, height=90, seconds=61, fps=10, base=blue)
    make("with_audio_h264_10s.mp4", {"codec": "h264", "container": "mp4", "audio": True, "duration_ms": 10000},
         container="mp4", encoder="libx264", width=320, height=180, seconds=10, base=orange, with_audio=True)

    # Audio only inside an MP4 container: no video track.
    audio_path = out / "audio_only.mp4"
    with av.open(str(audio_path), mode="w", format="mp4") as output:
        stream = output.add_stream("aac", rate=44100)
        _write_silence(output, stream, 5)
    notes["audio_only.mp4"] = {"expected": "rejected: no video track", "bytes": audio_path.stat().st_size}

    # Not a video, renamed to .mp4.
    fake = out / "fake_video.mp4"
    fake.write_bytes(b"ARTY synthetic text that is not a video\n" * 50)
    notes["fake_video.mp4"] = {"expected": "rejected: not media", "bytes": fake.stat().st_size}

    empty = out / "empty.mp4"
    empty.write_bytes(b"")
    notes["empty.mp4"] = {"expected": "rejected: empty file", "bytes": 0}

    source = out / "personal_h264_portrait_12s.mp4"
    data = source.read_bytes()
    truncated = out / "truncated.mp4"
    truncated.write_bytes(data[: len(data) // 2])
    notes["truncated.mp4"] = {"expected": "rejected: cut file", "bytes": truncated.stat().st_size}

    for name, size, note in (
        ("size_exact_100mb.mp4", LIMIT_BYTES, "exactly the limit, valid"),
        ("size_over_100mb.mp4", LIMIT_BYTES + 1, "one byte over the limit"),
    ):
        path = out / name
        path.write_bytes(data)
        append_free_box(path, size)
        notes[name] = {"codec": "h264", "container": "mp4", "duration_ms": 12000, "note": note, "bytes": path.stat().st_size}

    (out / "fixtures.json").write_text(json.dumps(notes, indent=2, sort_keys=True), encoding="utf-8")
    for name, info in sorted(notes.items()):
        print(f"{name:34s} {info['bytes']:>12,} bytes")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "generated")
