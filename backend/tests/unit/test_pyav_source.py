"""S003-T03 on real files: PTS (variable and offset), rotation, codecs and bad input.

Synthetic videos only (a white square on black), written with PyAV in a temporary folder.
"""

import importlib
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

av: Any = pytest.importorskip("av")
np: Any = pytest.importorskip("numpy")

from app.modules.pose.adapters.pyav_source import (  # noqa: E402
    PyAVFrameSource,
    clockwise_rotation,
    is_mp4_or_mov,
)
from app.modules.pose.ports import InputError  # noqa: E402

from tests.support.device_clips import COLOURS  # noqa: E402
from tests.support.media import (  # noqa: E402
    anamorphic_video,
    later_anamorphic_video,
    size_change_video,
    tagged_video,
    video,
)

WIDTH, HEIGHT = 96, 64  # coded size; the square sits in the coded top-left corner


def _write(
    path: Path,
    ticks: Sequence[int],
    *,
    container: str = "mp4",
    codec: str = "libx264",
    rotation: int | None = None,
    faststart: bool = False,
) -> Path:
    options = {"movflags": "faststart"} if faststart else {}
    with av.open(str(path), "w", format=container, options=options) as output:
        stream = output.add_stream(codec, rate=25)
        context = stream.codec_context
        context.width, context.height = WIDTH, HEIGHT
        context.pix_fmt = "yuv420p"
        context.time_base = Fraction(1, 1000)
        context.options = {"preset": "ultrafast"} | (
            {"x265-params": "log-level=none:pools=none:frame-threads=1"}
            if codec == "libx265"
            else {}
        )
        if rotation is not None:
            stream.set_display_rotation(rotation)
        for tick in ticks:
            image = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
            image[4:20, 4:20] = 255
            frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format="yuv420p")
            frame.pts, frame.time_base = tick, Fraction(1, 1000)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    return path


def _read(path: Path, **limits: int) -> tuple[PyAVFrameSource, list[int | None], Any]:
    source = PyAVFrameSource(path, **limits)
    try:
        frames = list(source.frames())
    finally:
        source.close()
    return source, [f.source_pts_ms for f in frames], frames[0].image


def _code(path: Path, **limits: int) -> str:
    with pytest.raises(InputError) as caught:
        _read(path, **limits)
    return caught.value.code


def test_variable_frame_times_are_kept_as_written(tmp_path: Path) -> None:
    ticks = [0, 40, 120, 160, 400, 440]
    _, pts, _ = _read(_write(tmp_path / "vfr.mp4", ticks))
    assert pts == ticks


def test_a_start_offset_stays_in_the_source_times(tmp_path: Path) -> None:
    _, pts, _ = _read(_write(tmp_path / "offset.mp4", [5000 + 40 * i for i in range(10)]))
    assert pts == [5000 + 40 * i for i in range(10)]


def _bright_corner(image: Any) -> str:
    height, width = image.shape[:2]
    corners = {
        "top-left": image[: height // 4, : width // 4],
        "top-right": image[: height // 4, -width // 4 :],
        "bottom-left": image[-height // 4 :, : width // 4],
        "bottom-right": image[-height // 4 :, -width // 4 :],
    }
    return max(corners, key=lambda name: float(corners[name].mean()))


@pytest.mark.parametrize(
    ("matrix", "clockwise", "corner", "size"),
    [
        (None, 0, "top-left", (WIDTH, HEIGHT)),
        (90, 270, "bottom-left", (HEIGHT, WIDTH)),
        (180, 180, "bottom-right", (WIDTH, HEIGHT)),
        (-90, 90, "top-right", (HEIGHT, WIDTH)),
    ],
)
def test_frames_are_turned_upright_exactly_once(
    tmp_path: Path, matrix: int | None, clockwise: int, corner: str, size: tuple[int, int]
) -> None:
    path = _write(tmp_path / "r.mp4", [0, 40], rotation=matrix)
    source, _, image = _read(path)
    assert source.decoder.rotation_degrees == clockwise
    assert (source.decoder.coded_width, source.decoder.coded_height) == (WIDTH, HEIGHT)
    assert source.display_size == size
    assert image.shape == (size[1], size[0], 3)
    assert _bright_corner(image) == corner


@pytest.mark.parametrize(("reported", "clockwise"), [(0, 0), (90, 270), (-90, 90), (-180, 180)])
def test_ffmpeg_rotation_is_counter_clockwise(reported: int, clockwise: int) -> None:
    assert clockwise_rotation(reported) == clockwise


def test_a_tilted_matrix_is_refused() -> None:
    with pytest.raises(InputError, match="unsupported_rotation"):
        clockwise_rotation(45)


@pytest.mark.parametrize(
    ("container", "codec"), [("mov", "libx264"), ("mov", "libx265"), ("mp4", "libx265")]
)
def test_h264_and_hevc_in_mp4_and_mov(tmp_path: Path, container: str, codec: str) -> None:
    source, pts, _ = _read(
        _write(tmp_path / f"c.{container}", [0, 40, 80], container=container, codec=codec)
    )
    assert pts == [0, 40, 80]
    assert source.decoder.codec == {"libx264": "h264", "libx265": "hevc"}[codec]


def test_the_extension_does_not_decide_the_container(tmp_path: Path) -> None:
    path = _write(tmp_path / "really_avi.mp4", [0, 40], container="avi")
    assert _code(path) == "unsupported_container"


def test_a_3gp_file_is_refused_although_ffmpeg_reads_it_like_mp4(tmp_path: Path) -> None:
    path = _write(tmp_path / "phone.mp4", [0, 40], container="3gp")
    assert _code(path) == "unsupported_container"


@pytest.mark.parametrize(
    ("head", "accepted"),
    [
        (b"\0\0\0\x20ftypisom", True),
        (b"\0\0\0\x14ftypqt  ", True),
        (b"\0\0\0\x18ftypmp42", True),
        (b"\0\0\0\x18ftyp3gp4", False),
        (b"\0\0\0\x18ftypheic", False),
        (b"\0\0\0\x08wide\0\0\0\0", True),  # an old QuickTime movie without a brand
        (b"RIFF\0\0\0\0AVI ", False),
    ],
)
def test_the_brand_decides_between_mp4_mov_and_their_cousins(head: bytes, accepted: bool) -> None:
    assert is_mp4_or_mov(head) is accepted


def test_bad_input_is_refused_with_a_stable_code(tmp_path: Path) -> None:
    (tmp_path / "text.mp4").write_text("this is not a video")
    (tmp_path / "empty.mp4").write_bytes(b"")
    good = _write(tmp_path / "good.mp4", [40 * i for i in range(50)], faststart=True).read_bytes()
    (tmp_path / "cut.mp4").write_bytes(good[: int(len(good) * 0.8)])
    (tmp_path / "headless.mp4").write_bytes(
        _write(tmp_path / "tail.mp4", [40 * i for i in range(50)]).read_bytes()[:600]
    )
    assert _code(tmp_path / "missing.mp4") == "file_missing"
    assert _code(tmp_path / "text.mp4") == "not_a_video"
    assert _code(tmp_path / "empty.mp4") == "file_empty"
    assert _code(tmp_path / "cut.mp4") == "decode_failed"  # never a silent partial read
    assert _code(tmp_path / "headless.mp4") == "not_a_video"


@pytest.mark.parametrize("percent", [60, 80, 95])
def test_a_cut_off_file_is_never_a_shorter_clip(tmp_path: Path, percent: int) -> None:
    """FFmpeg reads such a small clip partway without an error (2 of 20 frames at 80%)."""
    whole = video(tmp_path / "good.mp4", 2_000, movflags="faststart", size=(128, 128))
    data = whole.read_bytes()
    (tmp_path / "cut.mp4").write_bytes(data[: len(data) * percent // 100])
    assert _code(tmp_path / "cut.mp4") == "decode_failed"


@pytest.mark.parametrize("tail", [b"\0\0\0", b"\0\0\x10\0free", b"\0\0\0\0mdat"])
def test_bytes_after_the_media_do_not_make_it_cut(tmp_path: Path, tail: bytes) -> None:
    whole = video(tmp_path / "good.mp4", 1_000, movflags="faststart", size=(128, 128))
    whole.write_bytes(whole.read_bytes() + tail)
    _, pts, _ = _read(whole)
    assert len(pts) == 10


def test_audio_only_has_no_video_track(tmp_path: Path) -> None:
    path = tmp_path / "audio.mp4"
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("aac", rate=44100)
        for index in range(20):
            frame = av.AudioFrame.from_ndarray(
                np.zeros((1, 1024), np.int16), format="s16", layout="mono"
            )
            frame.sample_rate, frame.pts = 44100, index * 1024
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    assert _code(path) == "no_video_track"


def test_size_and_duration_limits(tmp_path: Path) -> None:
    path = _write(tmp_path / "long.mp4", [0, 1000, 2000, 3000])
    assert _code(path, max_size_bytes=100) == "file_too_large"
    assert _code(path, max_duration_ms=1000) == "clip_too_long"


def test_a_source_is_read_once_and_closed_even_when_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path / "one.mp4", [0, 40])
    source = PyAVFrameSource(path)
    list(source.frames())
    with pytest.raises(InputError, match="source_consumed"):
        list(source.frames())
    source.close()
    opened: list[Any] = []
    real_import = importlib.import_module

    def remember(name: str) -> Any:
        module = real_import(name)
        if name == "av":

            class Spy:
                def __getattr__(self, attribute: str) -> Any:
                    return getattr(module, attribute)

                def open(self, *args: Any, **kwargs: Any) -> Any:
                    container = module.open(*args, **kwargs)
                    opened.append(container)
                    return container

            return Spy()
        return module

    monkeypatch.setattr(importlib, "import_module", remember)
    with pytest.raises(InputError, match="clip_too_long"):
        PyAVFrameSource(path, max_duration_ms=-600)
    with pytest.raises(AssertionError):  # a closed container has no streams to decode
        assert list(opened[0].decode(video=0))


@pytest.mark.parametrize(
    ("in_stream", "in_container"), [(True, False), (False, True), (True, True)]
)
def test_non_square_pixels_are_refused_wherever_they_are_declared(
    tmp_path: Path, in_stream: bool, in_container: bool
) -> None:
    path = anamorphic_video(tmp_path / "wide.mp4", in_stream=in_stream, in_container=in_container)
    assert _code(path) == "unsupported_pixel_aspect"


def test_a_picture_size_that_changes_part_way_is_refused(tmp_path: Path) -> None:
    """Landmarks are normalised to one picture size; another one cannot be measured with it."""
    path = size_change_video(tmp_path / "change.mp4")
    with av.open(str(path)) as container:  # FFmpeg reads both sizes without any error
        sizes = [(f.width, f.height) for f in container.decode(video=0)]
    assert sizes == [(320, 240)] * 6 + [(160, 120)] * 6
    assert _code(path) == "unsupported_size_change"


# (120, 90, 200) in Y'CbCr through the BT.601 and BT.709 equations, by hand. Red alone separates any
# two of them by 13 or more; the slack is for swscale, whose 10-bit input lands up to 3 levels low
# although the decoded planes are exact.
_SLACK = 3
_RGB = {
    "BT601_LIMITED": (236, 77, 44),
    "BT601_FULL": (221, 82, 53),
    "BT709_LIMITED": (250, 91, 41),
    "BT709_FULL": (233, 93, 49),
}


@pytest.mark.parametrize(
    ("options", "answer"),
    [pytest.param(options, python, id=case) for case, options, python, _ in COLOURS],
)
def test_colour_tags_decide_the_matrix_or_the_refusal(
    tmp_path: Path, options: dict[str, Any], answer: str
) -> None:
    path = tagged_video(tmp_path / "clip.mp4", **options)
    if answer in _RGB:
        source = PyAVFrameSource(path)
        frames = list(source.frames())
        source.close()
        assert len(frames) == 12
        for frame in frames:
            pixel = [int(value) for value in frame.image[120, 160]]
            assert all(
                abs(got - want) <= _SLACK for got, want in zip(pixel, _RGB[answer], strict=True)
            ), pixel
    else:
        assert _code(path) == answer


def test_pixels_that_stop_being_square_part_way_are_refused(tmp_path: Path) -> None:
    assert _code(later_anamorphic_video(tmp_path / "w.mp4")) == "unsupported_pixel_aspect"
