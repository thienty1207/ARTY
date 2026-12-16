"""The video gate must notice a wrong codec or a wrong container, not only wrong pixels or times.

History: ``_codec_roundtrip`` compared timestamps, pixel format, frame order, stream count and
size, so a "MOV HEVC" check still passed when the bytes really were MOV H.264, MP4 HEVC or MP4
H.264. PyAV reports the same demuxer name (``mov,mp4,m4a,3gp,3g2,mj2``) for MP4 and MOV, so the
container is told apart by the ``major_brand`` code: ``isom`` for the MP4 fixtures and ``qt``
(stored as ``"qt  "``) for MOV.

These tests need no video library: they feed ``verify_decoded`` the facts a decode would report.
The real encode/decode mismatch cases run in ``test_video_deps.py`` inside the worker image.
"""

from typing import Any

import pytest
from app.tools import video_checks
from app.tools.runtime_check import Check, exit_code, run_checks

COMBINATIONS = [
    ("mp4", "libx264", "yuv420p", "h264", "isom"),
    ("mp4", "libx265", "yuv420p", "hevc", "isom"),
    ("mov", "libx264", "yuv420p", "h264", "qt  "),
    ("mov", "libx265", "yuv420p", "hevc", "qt  "),
    ("mov", "libx265", "yuv420p10le", "hevc", "qt  "),
]
TICKS = video_checks.TICKS_MS


def decoded(
    *,
    codec: str = "hevc",
    brand: str | None = "qt  ",
    pix_fmt: str = "yuv420p",
    times: list[int] | None = None,
    size: tuple[int, int] | None = None,
    streams: int = 1,
) -> dict[str, Any]:
    times = list(TICKS) if times is None else times
    return {
        "times": times,
        "means": [index * video_checks.FRAME_LEVEL_STEP for index in range(len(times))],
        "pix_fmt": pix_fmt,
        "codec": codec,
        "size": size or video_checks.FRAME_SIZE,
        "video_streams": streams,
        "container": "mov,mp4,m4a,3gp,3g2,mj2",
        "brand": brand,
        "rotation": 0,
    }


def verify(
    data: dict[str, Any],
    *,
    container: str = "mov",
    encoder: str = "libx265",
    pix_fmt: str = "yuv420p",
) -> dict[str, object]:
    return video_checks.verify_decoded(
        data, container=container, encoder=encoder, ticks=list(TICKS), pix_fmt=pix_fmt
    )


@pytest.mark.parametrize(("container", "encoder", "pix_fmt", "codec", "brand"), COMBINATIONS)
def test_each_correct_combination_passes_and_reports_expected_and_actual(
    container: str, encoder: str, pix_fmt: str, codec: str, brand: str
) -> None:
    detail = video_checks.verify_decoded(
        decoded(codec=codec, brand=brand, pix_fmt=pix_fmt),
        container=container,
        encoder=encoder,
        ticks=list(TICKS),
        pix_fmt=pix_fmt,
    )
    assert detail["codec"] == {"expected": codec, "actual": codec}
    assert detail["container"]["expected"] == container  # type: ignore[index]
    assert detail["container"]["major_brand"] == brand.strip()  # type: ignore[index]
    assert detail["size"] == list(video_checks.FRAME_SIZE)
    assert detail["timestamps_ms"] == TICKS
    assert detail["pix_fmt"] == pix_fmt


def test_expected_hevc_but_actual_h264_fails() -> None:
    with pytest.raises(AssertionError, match=r"codec h264 .*expected hevc"):
        verify(decoded(codec="h264", brand="qt  "))


def test_expected_h264_but_actual_hevc_fails() -> None:
    with pytest.raises(AssertionError, match=r"codec hevc .*expected h264"):
        verify(decoded(codec="hevc", brand="isom"), container="mp4", encoder="libx264")


def test_expected_mov_but_actual_mp4_fails() -> None:
    with pytest.raises(AssertionError, match=r"major_brand 'isom' .*expected 'qt'"):
        verify(decoded(codec="hevc", brand="isom"))


def test_expected_mp4_but_actual_mov_fails() -> None:
    with pytest.raises(AssertionError, match=r"major_brand 'qt' .*expected 'isom'"):
        verify(decoded(codec="h264", brand="qt  "), container="mp4", encoder="libx264")


def test_wrong_codec_and_wrong_container_together_fail_and_name_both() -> None:
    with pytest.raises(AssertionError) as caught:
        verify(decoded(codec="h264", brand="isom"))
    message = str(caught.value)
    assert "codec h264" in message
    assert "major_brand 'isom'" in message


def test_missing_container_metadata_fails_clearly() -> None:
    with pytest.raises(AssertionError, match="no major_brand"):
        verify(decoded(brand=None))


def test_brand_padding_is_ignored_but_a_look_alike_is_not() -> None:
    for brand in ("qt  ", "qt"):  # padded as stored, and unpadded
        assert verify(decoded(brand=brand))["container"]["major_brand"] == "qt"
    with pytest.raises(AssertionError, match="major_brand"):
        verify(decoded(brand="qt2"))


def test_wrong_timestamps_fail() -> None:
    with pytest.raises(AssertionError, match="timestamps"):
        verify(decoded(times=[0, 33, 84, 124, 171]))


def test_wrong_pixel_format_fails() -> None:
    with pytest.raises(AssertionError, match="pixel format"):
        verify(decoded(pix_fmt="yuv420p10le"))


def test_wrong_dimensions_fail() -> None:
    with pytest.raises(AssertionError, match="video streams of size"):
        verify(decoded(size=(64, 96)))


def test_wrong_stream_count_fails() -> None:
    with pytest.raises(AssertionError, match="video streams of size"):
        verify(decoded(streams=2))


def test_frames_out_of_order_fail() -> None:
    data = decoded()
    data["means"] = list(reversed(data["means"]))
    with pytest.raises(AssertionError, match=r"frame \d+ mean"):
        verify(data)


def test_a_wrong_codec_makes_the_whole_gate_fail_with_a_non_zero_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Through the engine, as the real gate runs it: MOV HEVC expected, MOV H.264 produced."""
    monkeypatch.setattr(video_checks, "_encode", lambda *a, **k: b"")
    monkeypatch.setattr(video_checks, "_decode", lambda _data: decoded(codec="h264", brand="qt  "))
    report = run_checks([Check("pyav_mov_hevc", video_checks.pyav_mov_hevc)])
    assert report["ok"] is False
    assert exit_code(report) == 1
    assert "expected hevc" in report["checks"]["pyav_mov_hevc"].get("error", "")


def test_the_gate_still_passes_when_everything_matches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(video_checks, "_encode", lambda *a, **k: b"")
    monkeypatch.setattr(video_checks, "_decode", lambda _data: decoded(codec="hevc", brand="qt  "))
    report = run_checks([Check("pyav_mov_hevc", video_checks.pyav_mov_hevc)])
    assert report["ok"] is True
    assert exit_code(report) == 0
