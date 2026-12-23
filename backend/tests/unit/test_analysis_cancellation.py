"""W9: a cancellation (consent withdrawn, user left, clip replaced) wins over any late result."""

import json
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("av")
pytest.importorskip("numpy")

from app.modules.analysis import session as session_module
from app.modules.analysis.manifest_input import parse_manifest
from app.modules.analysis.session import Adapters, analyze_session
from app.modules.pose.ports import AnalysisCancelled, RawLandmark
from app.tools import pose_spike

from tests.support.analysis import Recorder
from tests.support.media import PERSONAL, REFERENCE, manifest_for, video


@pytest.fixture(scope="module")
def clips(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    folder = tmp_path_factory.mktemp("cancel")
    return (
        video(folder / "personal.mp4", 10_000),
        video(folder / "reference.mp4", 10_000, size=(96, 64)),
    )


class _Flag:
    def __init__(self) -> None:
        self.value = False

    def __call__(self) -> bool:
        return self.value


def _session(
    clips: tuple[Path, Path], adapters: Adapters, should_cancel: Callable[[], bool]
) -> Any:
    personal, reference = clips
    return analyze_session(
        parse_manifest(json.dumps(manifest_for(personal, reference))),
        {PERSONAL: personal, REFERENCE: reference},
        adapters,
        should_cancel=should_cancel,
    )


def _cancelled(clips: tuple[Path, Path], recorder: Recorder, flag: Callable[[], bool]) -> None:
    with pytest.raises(AnalysisCancelled):
        _session(clips, recorder.adapters(), flag)
    assert recorder.all_closed()


def _wrap_motion(
    monkeypatch: pytest.MonkeyPatch,
    at_call: int,
    before: Callable[[], None] | None = None,
    after: Callable[[], None] | None = None,
) -> None:
    real = session_module.analyze_clip
    calls: list[None] = []

    def motion(*args: Any, **kwargs: Any) -> Any:
        calls.append(None)
        mine = len(calls) == at_call
        if mine and before:
            before()
        result = real(*args, **kwargs)
        if mine and after:
            after()
        return result

    monkeypatch.setattr(session_module, "analyze_clip", motion)


def test_cancelling_while_the_model_loads_infers_nothing(clips: tuple[Path, Path]) -> None:
    recorder, flag = Recorder(), _Flag()

    def create() -> Any:
        estimator = recorder.create_estimator()
        flag.value = True
        return estimator

    adapters = Adapters(open_source=recorder.open_source, create_estimator=create)
    with pytest.raises(AnalysisCancelled):
        _session(clips, adapters, flag)
    assert recorder.inferred_frames == 0
    assert recorder.all_closed()


@pytest.mark.parametrize("at_frame", [1, 5, 100])
def test_cancelling_during_inference_drops_the_late_result(
    clips: tuple[Path, Path], at_frame: int
) -> None:
    recorder, flag = Recorder(), _Flag()

    def create() -> Any:
        estimator = recorder.create_estimator()
        real = estimator.detect

        def detect(image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
            poses = real(image, timestamp_ms)
            if len(estimator.timestamps) == at_frame:
                flag.value = True
            return poses

        estimator.detect = detect  # type: ignore[method-assign]
        return estimator

    adapters = Adapters(open_source=recorder.open_source, create_estimator=create)
    with pytest.raises(AnalysisCancelled):
        _session(clips, adapters, flag)
    assert recorder.inferred_frames == at_frame
    assert recorder.all_closed()


def test_cancelling_between_the_clips_never_starts_the_second(
    clips: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder, flag = Recorder(), _Flag()
    _wrap_motion(monkeypatch, 1, after=lambda: setattr(flag, "value", True))
    _cancelled(clips, recorder, flag)
    assert len(recorder.estimators) == 1


@pytest.mark.parametrize("clip_index", [1, 2], ids=["personal", "reference"])
def test_cancelling_during_the_motion_of_a_clip_returns_nothing(
    clips: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, clip_index: int
) -> None:
    recorder, flag = Recorder(), _Flag()
    _wrap_motion(monkeypatch, clip_index, before=lambda: setattr(flag, "value", True))
    _cancelled(clips, recorder, flag)


def test_cancelling_after_the_last_motion_returns_nothing(
    clips: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    recorder, flag = Recorder(), _Flag()
    _wrap_motion(monkeypatch, 2, after=lambda: setattr(flag, "value", True))
    _cancelled(clips, recorder, flag)


def test_a_cancellation_that_was_seen_is_final(
    clips: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A caller that resets its flag (consent given again, a new session) does not revive it."""
    recorder, flag = Recorder(), _Flag()
    _wrap_motion(
        monkeypatch,
        2,
        before=lambda: setattr(flag, "value", True),
        after=lambda: setattr(flag, "value", False),
    )
    _cancelled(clips, recorder, flag)


def test_several_cancellations_leave_the_next_analysis_untouched(
    clips: tuple[Path, Path],
) -> None:
    flag = _Flag()
    for _ in range(3):
        recorder = Recorder()
        flag.value = True
        _cancelled(clips, recorder, flag)
    flag.value = False
    recorder = Recorder()
    result, _ = _session(clips, recorder.adapters(), flag)
    first, _ = _session(clips, Recorder().adapters(), flag)
    assert result == first
    assert recorder.all_closed()


def test_a_deadline_cancels_and_releases_everything(clips: tuple[Path, Path]) -> None:
    recorder = Recorder()
    deadline = time.monotonic() + 0.05

    def slow_create() -> Any:
        estimator = recorder.create_estimator()
        real = estimator.detect

        def detect(image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
            time.sleep(0.002)
            return real(image, timestamp_ms)

        estimator.detect = detect  # type: ignore[method-assign]
        return estimator

    adapters = Adapters(open_source=recorder.open_source, create_estimator=slow_create)
    with pytest.raises(AnalysisCancelled):
        _session(clips, adapters, lambda: time.monotonic() > deadline)
    assert recorder.all_closed()


@pytest.fixture
def spike(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Recorder]:
    """The command line tool with the real decoder, a fake model and no network guard."""
    recorder = Recorder()
    spec = SimpleNamespace(variant="lite", sha256="0" * 64)
    monkeypatch.setattr(pose_spike, "network_reachable", lambda: False)
    monkeypatch.setattr(pose_spike, "resolve_model", lambda *_: (spec, tmp_path / "none.task"))
    monkeypatch.setattr(pose_spike, "PyAVFrameSource", recorder.open_source)
    monkeypatch.setattr(
        pose_spike, "MediaPipePoseEstimator", lambda *_, **__: recorder.create_estimator()
    )
    previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    yield recorder
    for number, handler in previous.items():
        signal.signal(number, handler)


def _argv(video_file: Path, folder: Path, *extra: str) -> list[str]:
    return [
        "--single", str(video_file), "--i-have-rights", "--variant", "lite",
        "--out", str(folder / "result.json"), "--timings", str(folder / "timings.json"), *extra,
    ]  # fmt: skip


def test_the_tool_writes_nothing_when_cancelled_after_the_analysis(
    spike: Recorder, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, clips: tuple[Path, Path]
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "result.json").write_text("an earlier result")
    real = pose_spike.analyze_single_clip

    def late(**kwargs: Any) -> Any:
        finished = real(**kwargs)
        signal.raise_signal(signal.SIGINT)
        return finished

    monkeypatch.setattr(pose_spike, "analyze_single_clip", late)
    assert pose_spike.main(_argv(clips[0], out)) == 130
    assert (out / "result.json").read_text() == "an earlier result"
    assert sorted(p.name for p in out.iterdir()) == ["result.json"]


def test_a_cancel_while_the_images_are_drawn_writes_nothing(
    spike: Recorder, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, clips: tuple[Path, Path]
) -> None:
    out = tmp_path / "out"

    def draw(_clip: Any, _file: Path, folder: Path, **_: Any) -> list[str]:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "frame.jpg").write_bytes(b"image")
        signal.raise_signal(signal.SIGINT)
        return ["frame.jpg"]

    monkeypatch.setattr("app.tools.pose_overlay.draw", draw)
    assert pose_spike.main(_argv(clips[0], out, "--overlay", str(out / "images"))) == 130
    assert [p for p in out.rglob("*") if p.is_file()] == []


def test_the_tool_handles_termination_too(
    spike: Recorder, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, clips: tuple[Path, Path]
) -> None:
    handlers: list[Any] = []
    real = pose_spike.analyze_single_clip

    def look(**kwargs: Any) -> Any:
        handlers.append(signal.getsignal(signal.SIGTERM))
        return real(**kwargs)

    monkeypatch.setattr(pose_spike, "analyze_single_clip", look)
    before = signal.getsignal(signal.SIGTERM)
    assert pose_spike.main(_argv(clips[0], tmp_path / "out")) == 0
    assert callable(handlers[0])
    assert json.loads((tmp_path / "out" / "result.json").read_text())["clips"]
    assert signal.getsignal(signal.SIGTERM) is before  # restored afterwards
