"""W12: 60 000 ms and 100 000 000 bytes are inclusive hard limits (ADR-023), with no slack.

Real MP4 files whose video track has exactly the named length; black frames, fake pose model.
"""

from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("av")
pytest.importorskip("numpy")

from app.modules.analysis.session import analyze_single_clip
from app.modules.pose.adapters import pyav_source
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.extract import extract_pose
from app.modules.pose.ports import InputError

from tests.support import device_clips
from tests.support.analysis import Recorder
from tests.support.media import padded, video


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    folder = tmp_path_factory.mktemp("shared")
    paths = device_clips.write_limits(folder) + device_clips.write_bad_inputs(folder)
    return {p.name: p for p in paths}


@pytest.fixture(scope="module")
def make(tmp_path_factory: pytest.TempPathFactory) -> Callable[..., Path]:
    folder = tmp_path_factory.mktemp("limits")
    made: dict[tuple[Any, ...], Path] = {}

    def build(duration_ms: int, **options: Any) -> Path:
        key = (duration_ms, *sorted((k, str(v)) for k, v in options.items()))
        if key not in made:
            made[key] = video(folder / f"{len(made)}.mp4", duration_ms, **options)
        return made[key]

    return build


def _analyse(path: Path, recorder: Recorder | None = None) -> Any:
    recorder = recorder or Recorder()
    analysis, _ = analyze_single_clip(
        clip_id="single",
        role="single",
        path=path,
        dominant_foot=None,
        adapters=recorder.adapters(),
    )
    assert recorder.all_closed()
    return analysis


def _refused(path: Path, code: str = "clip_too_long") -> None:
    recorder = Recorder()
    with pytest.raises(InputError) as caught:
        _analyse(path, recorder)
    assert caught.value.code == code, str(caught.value)
    assert recorder.all_closed()


@pytest.mark.parametrize("duration_ms", [1, 59_999, 60_000])
def test_within_the_limit_is_analysed(make: Callable[..., Path], duration_ms: int) -> None:
    assert _analyse(make(duration_ms)).pose.coverage.frames_decoded >= 1


@pytest.mark.parametrize("duration_ms", [60_001, 60_027, 60_400, 60_500, 61_000])
def test_over_the_limit_is_refused_before_any_model(
    make: Callable[..., Path], duration_ms: int
) -> None:
    path = make(duration_ms)
    recorder = Recorder()
    with pytest.raises(InputError, match="clip_too_long"):
        _analyse(path, recorder)
    assert recorder.estimators == []


@pytest.mark.parametrize(("duration_ms", "accepted"), [(60_000, True), (60_001, False)])
def test_the_length_counts_from_the_first_frame(
    make: Callable[..., Path], duration_ms: int, accepted: bool
) -> None:
    path = make(duration_ms, offset_ms=5_000)
    if accepted:
        assert _analyse(path).pose.start_source_pts_ms == 5_000
    else:
        _refused(path)


@pytest.mark.parametrize(("duration_ms", "accepted"), [(60_000, True), (60_001, False)])
def test_uneven_frame_times_are_measured_the_same(
    make: Callable[..., Path], duration_ms: int, accepted: bool
) -> None:
    ticks = [0, 40, 1_000, 1_033, 30_000, 45_000, 59_000, 59_950]
    path = make(duration_ms, ticks=ticks)
    if accepted:
        assert _analyse(path).pose.coverage.frames_decoded == len(ticks)
    else:
        _refused(path)


def test_a_longer_sound_track_does_not_make_the_video_longer(make: Callable[..., Path]) -> None:
    assert _analyse(make(59_900, audio_ms=60_500)).pose.coverage.frames_decoded == 599


def test_a_short_sound_track_does_not_hide_a_long_video(make: Callable[..., Path]) -> None:
    _refused(make(60_001, audio_ms=1_000))


@pytest.mark.parametrize(("duration_ms", "accepted"), [(60_000, True), (60_001, False)])
def test_without_a_declared_length_the_frames_decide(
    make: Callable[..., Path], monkeypatch: pytest.MonkeyPatch, duration_ms: int, accepted: bool
) -> None:
    asked: list[None] = []

    def undeclared(*_: Any) -> None:
        asked.append(None)

    monkeypatch.setattr(pyav_source, "declared_duration_ms", undeclared, raising=False)
    path = make(duration_ms)
    if accepted:
        assert _analyse(path).pose.coverage.frames_decoded == 600
    else:
        _refused(path)
    assert asked, "the declared length must be read through declared_duration_ms"


def test_no_length_at_all_is_not_a_valid_duration(
    make: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pyav_source, "declared_duration_ms", lambda *_: None, raising=False)
    monkeypatch.setattr(pyav_source, "frame_length_ms", lambda *_: None, raising=False)
    _refused(make(1), "duration_invalid")


@pytest.mark.parametrize(("last_ms", "accepted"), [(59_999, True), (60_000, False)])
def test_a_frame_starting_at_the_limit_is_refused(last_ms: int, accepted: bool) -> None:
    source = FakeFrameSource([1_000, 1_040, 1_000 + last_ms])
    estimator = FakeEstimator(lambda _i: [])

    def run() -> Any:
        return extract_pose(
            clip_id="single", role="single", source_kind="fake", source=source, estimator=estimator
        )

    if accepted:
        assert run()[0].duration_ms == last_ms
    else:
        with pytest.raises(InputError, match="clip_too_long"):
            run()


def test_repeated_and_backward_times_are_skipped_not_stretched() -> None:
    source = FakeFrameSource([0, 40, 40, 30, 80])
    sequence, _ = extract_pose(
        clip_id="single",
        role="single",
        source_kind="fake",
        source=source,
        estimator=FakeEstimator(lambda _i: []),
    )
    assert sequence.coverage.frames_without_usable_timestamp == 2
    assert sequence.duration_ms == 80


@pytest.mark.parametrize("size", [99_999_999, 100_000_000, 100_000_001])
def test_the_size_limit_counts_every_byte(
    make: Callable[..., Path], tmp_path: Path, size: int
) -> None:
    path = padded(make(2_000), tmp_path / "padded.mp4", size)
    assert path.stat().st_size == size
    if size <= 100_000_000:
        assert _analyse(path).pose.coverage.frames_decoded == 20
    else:
        _refused(path, "file_too_large")


@pytest.mark.parametrize(
    ("expected", "case"),
    [(expected, case) for expected, case, _, _ in device_clips.LIMITS],
)
def test_the_clips_the_device_spike_runs(shared: dict[str, Path], expected: str, case: str) -> None:
    path = shared[device_clips.limit_name(expected, case)]
    if expected == "ok":
        assert _analyse(path).pose.coverage.frames_decoded >= 1
    else:
        _refused(path, expected)


@pytest.mark.parametrize(
    "name",
    [
        "bad_not_a_video__text.mp4",
        "bad_file_empty__empty.mp4",
        "bad_decode_failed__cut_off.mp4",
        "bad_not_a_video__without_index.mp4",
        "bad_no_video_track__audio_only.mp4",
        "bad_unsupported_container__3gp.mp4",
        "bad_unsupported_container__avi.mp4",
        "bad_unsupported_pixel_aspect__pasp.mp4",
        "bad_unsupported_pixel_aspect__vui.mp4",
        "bad_unsupported_size_change__half.mp4",
    ],
)
def test_the_bad_files_the_device_spike_runs(shared: dict[str, Path], name: str) -> None:
    _refused(shared[name], name.removeprefix("bad_").split("__")[0])


def test_the_declared_length_is_exact() -> None:
    stream = type("Stream", (), {"duration": 960_001, "time_base": Fraction(1, 16_000)})()
    container = type("Container", (), {"duration": 1})()
    assert pyav_source.declared_duration_ms(stream, container) == Fraction(960_001, 16)
