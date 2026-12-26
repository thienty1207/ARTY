"""The fixture cutter: a repeated segment must end within the asked length (W12 fixtures)."""

import importlib
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("av")
pytest.importorskip("numpy")

from app.tools import cut_clip

from tests.support import device_clips
from tests.support.media import anamorphic_video, later_anamorphic_video, video


def _track_ms(path: Path) -> float:
    av: Any = importlib.import_module("av")
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        return float(stream.duration * stream.time_base * 1000)


@pytest.mark.parametrize("seconds", [6, 12, 60])
def test_a_looped_segment_is_no_longer_than_asked(tmp_path: Path, seconds: int) -> None:
    ticks = [round(i * 1001 / 30) for i in range(96)]  # 29.97 fps, 3.2 s
    source = video(tmp_path / "source.mp4", 3_203, ticks=ticks)
    out = tmp_path / "loop.mp4"
    assert cut_clip.main([str(source), str(out), "--end", "3.2", "--repeat-to", str(seconds)]) == 0
    length = _track_ms(out)
    assert seconds * 1000 - 40 < length <= seconds * 1000
    av: Any = importlib.import_module("av")
    facts = cut_clip.measure(av, out)
    assert facts["end_ms"] <= seconds * 1000
    assert abs(facts["end_ms"] - length) < 1


def _stream(path: Path) -> tuple[str, str, int]:
    av: Any = importlib.import_module("av")
    with av.open(str(path)) as container:
        context = container.streams.video[0].codec_context
        frame = next(container.decode(video=0))
        return context.name, frame.format.name, int(frame.color_trc)


def test_an_hevc_clip_is_8_bit_main(tmp_path: Path) -> None:
    source = video(tmp_path / "source.mp4", 400)
    out = tmp_path / "hevc8.mp4"
    assert cut_clip.main([str(source), str(out), "--end", "0.4", "--hevc-8bit"]) == 0
    codec, pixels, _ = _stream(out)
    assert (codec, pixels) == ("hevc", "yuv420p")


def test_the_device_only_inputs_are_what_their_names_say(tmp_path: Path) -> None:
    paths = {p.name: p for p in device_clips.write_device_only_inputs(tmp_path)}
    main10 = _stream(paths["bad_decode_unsupported__hevc_main10.mp4"])
    assert main10[:2] == ("hevc", "yuv420p10le")
    assert _stream(paths["bad_decode_unsupported__prores.mov"])[:2] == ("prores", "yuv422p10le")
    assert _stream(paths["bad_decode_unsupported__mjpeg.mov"])[:2] == ("mjpeg", "yuvj420p")


@pytest.mark.parametrize(
    ("in_stream", "in_container"), [(True, False), (False, True), (True, True)]
)
def test_a_source_with_non_square_pixels_is_not_cut(
    tmp_path: Path, in_stream: bool, in_container: bool
) -> None:
    """The clip would lose the declaration, so the pipeline would measure squeezed bodies."""
    source = anamorphic_video(tmp_path / "w.mp4", in_stream=in_stream, in_container=in_container)
    out = tmp_path / "clip.mp4"
    with pytest.raises(SystemExit, match=r"non-square pixels \(2:1\)"):
        cut_clip.main([str(source), str(out), "--end", "0.1"])
    assert not out.exists()


def test_pixels_that_stop_being_square_part_way_are_not_cut(tmp_path: Path) -> None:
    source, out = later_anamorphic_video(tmp_path / "w.mp4"), tmp_path / "clip.mp4"
    with pytest.raises(SystemExit, match="non-square pixels"):
        cut_clip.main([str(source), str(out), "--end", "60"])
    assert not out.exists()
