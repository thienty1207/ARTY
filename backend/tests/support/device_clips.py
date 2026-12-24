"""Input files that the Python tests and the Android pose spike both run.

    python -m tests.support.device_clips OUTPUT_DIR [--bench]

``limit_<expected>__<case>.mp4`` are the ADR-023 boundary clips: ``ok`` must be accepted, anything
else is the stable code it must be refused with. Their video track is exactly the length in the
name; long ones have only three frames so that a device decodes them quickly.
``bad_<code>__<case>.mp4`` must be refused with that code; the device-only ones only by the Android
spike, because the Python reference converts 10-bit and HDR pictures itself.
``--bench`` writes only the benchmark's synthetic clip without a person.
"""

import importlib
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from tests.support.media import (
    anamorphic_video,
    hevc_main10_video,
    hlg_video,
    mjpeg_video,
    moving_shapes_video,
    prores_video,
    size_change_video,
    video,
)

_SPARSE = (0, 30_000, 59_000)
_UNEVEN = (0, 40, 1_000, 1_033, 30_000, 45_000, 59_000, 59_950)
_FRAGMENTED = "frag_keyframe+empty_moov+default_base_moof"
SIZE = (128, 128)  # device decoders have minimum sizes

LIMITS: tuple[tuple[str, str, int, dict[str, Any]], ...] = (
    ("ok", "track_1ms", 1, {}),
    ("ok", "track_59999ms", 59_999, {"ticks": _SPARSE}),
    ("ok", "track_60000ms", 60_000, {"ticks": _SPARSE}),
    ("clip_too_long", "track_60001ms", 60_001, {"ticks": _SPARSE}),
    ("clip_too_long", "track_60027ms", 60_027, {"ticks": _SPARSE}),
    ("clip_too_long", "track_60400ms", 60_400, {"ticks": _SPARSE}),
    ("clip_too_long", "track_61000ms", 61_000, {"ticks": _SPARSE}),
    ("ok", "sound_longer_than_video", 59_900, {"ticks": _SPARSE, "audio_ms": 60_500}),
    ("ok", "first_frame_at_5000ms", 59_999, {"ticks": _SPARSE, "offset_ms": 5_000}),
    ("ok", "uneven_frame_times", 60_000, {"ticks": _UNEVEN}),
    ("ok", "fragmented_3000ms", 3_000, {"movflags": _FRAGMENTED}),
    (
        "clip_too_long",
        "fragmented_61000ms",
        61_000,
        {"movflags": _FRAGMENTED, "step_ms": 1_000},
    ),
)


def _audio_only(path: Path) -> None:
    av: Any = importlib.import_module("av")
    numpy: Any = importlib.import_module("numpy")
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("aac", rate=8000)
        for start in range(0, 16_000, 1024):
            silence = av.AudioFrame.from_ndarray(
                numpy.zeros((1, 1024), numpy.float32), format="fltp", layout="mono"
            )
            silence.sample_rate, silence.pts = 8000, start
            output.mux(stream.encode(silence))
        output.mux(stream.encode())


def _bad_inputs(folder: Path) -> dict[str, Path]:
    paths = {
        code_and_case: folder / f"bad_{code_and_case}.mp4"
        for code_and_case in (
            "not_a_video__text",
            "file_empty__empty",
            "decode_failed__cut_off",
            "not_a_video__without_index",
            "no_video_track__audio_only",
            "unsupported_container__3gp",
            "unsupported_container__avi",
            "unsupported_pixel_aspect__pasp",
            "unsupported_pixel_aspect__vui",
            "unsupported_size_change__half",
        )
    }
    paths["not_a_video__text"].write_text("this is not a video")
    paths["file_empty__empty"].write_bytes(b"")
    index_first = video(folder / "index_first.tmp", 2_000, movflags="faststart", size=SIZE)
    data = index_first.read_bytes()
    paths["decode_failed__cut_off"].write_bytes(data[: int(len(data) * 0.8)])
    index_last = video(folder / "index_last.tmp", 2_000, size=SIZE)
    paths["not_a_video__without_index"].write_bytes(index_last.read_bytes()[:600])
    index_first.unlink()
    index_last.unlink()
    _audio_only(paths["no_video_track__audio_only"])
    video(paths["unsupported_container__3gp"], 2_000, container="3gp", size=SIZE)
    video(paths["unsupported_container__avi"], 2_000, container="avi", size=SIZE)
    anamorphic_video(paths["unsupported_pixel_aspect__pasp"], in_stream=False, in_container=True)
    anamorphic_video(paths["unsupported_pixel_aspect__vui"], in_stream=True, in_container=False)
    size_change_video(paths["unsupported_size_change__half"])
    return paths


def limit_name(expected: str, case: str) -> str:
    return f"limit_{expected}__{case}.mp4"


def write_limits(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return [
        video(folder / limit_name(expected, case), duration_ms, size=SIZE, **options)
        for expected, case, duration_ms, options in LIMITS
    ]


def write_bad_inputs(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return sorted(_bad_inputs(folder).values())


def write_device_only_inputs(folder: Path) -> list[Path]:
    """Pictures the device pipeline cannot read: it has no 10-bit or HDR path."""
    folder.mkdir(parents=True, exist_ok=True)
    return [
        hevc_main10_video(folder / "bad_decode_unsupported__hevc_main10.mp4"),
        hlg_video(folder / "bad_unsupported_pixel_format__hlg.mp4"),
        prores_video(folder / "bad_decode_unsupported__prores.mov"),
        mjpeg_video(folder / "bad_decode_unsupported__mjpeg.mov"),
    ]


def write_bench_clips(folder: Path) -> list[Path]:
    """The benchmark's clip without a person, at the size of the real ones."""
    folder.mkdir(parents=True, exist_ok=True)
    return [moving_shapes_video(folder / "no_person_3000ms.mp4", size=(1280, 720), frames=90)]


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    bench = "--bench" in arguments
    arguments = [a for a in arguments if a != "--bench"]
    if len(arguments) != 1:
        raise SystemExit(__doc__)
    folder = Path(arguments[0])
    if bench:
        paths = write_bench_clips(folder)
    else:
        paths = write_limits(folder) + write_bad_inputs(folder) + write_device_only_inputs(folder)
    for path in paths:
        print(f"{path.name}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
