"""The video gate must fail loudly on the situations it exists to catch.

These run on any host: they replace the library loader or the environment, so no video library is
needed. The positive path (everything really works) is ``test_video_deps.py``, which runs only
where the ``worker`` extra is installed, i.e. in the worker and dev images.
"""

import platform
from types import ModuleType

import pytest
from app.tools import video_checks
from app.tools.runtime_check import Check, exit_code, run_checks


def test_two_cv2_providers_fail_the_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        video_checks, "cv2_providers", lambda: ["opencv-contrib-python", "opencv-python-headless"]
    )
    report = run_checks([Check("opencv_single_provider", video_checks.opencv_single_provider)])
    assert report["ok"] is False
    error = report["checks"]["opencv_single_provider"].get("error", "")
    assert "opencv-contrib-python" in error
    assert "opencv-python-headless" in error


def test_no_cv2_provider_fails_the_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(video_checks, "cv2_providers", lambda: [])
    report = run_checks([Check("opencv_single_provider", video_checks.opencv_single_provider)])
    assert report["ok"] is False


def test_the_expected_single_provider_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(video_checks, "cv2_providers", lambda: ["opencv-python-headless"])
    report = run_checks([Check("opencv_single_provider", video_checks.opencv_single_provider)])
    assert report["ok"] is True


def test_a_required_library_that_is_missing_fails_the_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_loader(name: str) -> ModuleType:
        raise ImportError(f"No module named {name!r}")

    monkeypatch.setattr(video_checks, "_load", broken_loader)
    report = run_checks(video_checks.video_checks())
    required = {c.name for c in video_checks.video_checks() if c.required}
    independent_of_libraries = {"python_version", "opencv_single_provider", "runtime_uid"}
    for name in required - independent_of_libraries:
        assert report["checks"][name]["status"] == "FAIL", name
    assert report["ok"] is False
    assert exit_code(report) == 1


def test_an_import_that_works_but_a_native_call_that_fails_is_still_a_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The MediaPipe regression: the module loads, the first real operation raises OSError."""

    class FakeMediapipe(ModuleType):
        __version__ = "1.4.0"
        ImageFormat = type("ImageFormat", (), {"SRGB": 1})

        def Image(self, **_: object) -> object:
            raise OSError("libEGL.so.1: cannot open shared object file: No such file or directory")

    class FakeVision(ModuleType):
        PoseLandmarker = object

    class FakeArray:
        def reshape(self, *_: object) -> FakeArray:
            return self

    class FakeNumpy(ModuleType):
        uint8 = 1

        def arange(self, *_: object, **__: object) -> FakeArray:
            return FakeArray()

    def loader(name: str) -> ModuleType:
        if name == "mediapipe":
            return FakeMediapipe("mediapipe")
        if name == "mediapipe.tasks.python.vision":
            return FakeVision("vision")
        return FakeNumpy("numpy")

    monkeypatch.setattr(video_checks, "_load", loader)
    report = run_checks([Check("mediapipe_image", video_checks.mediapipe_image)])
    assert report["ok"] is False
    assert "libEGL.so.1" in report["checks"]["mediapipe_image"].get("error", "")


def test_a_runtime_on_another_python_fails_the_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    other = "3.14.0" if platform.python_version() != "3.14.0" else "3.14.1"
    monkeypatch.setenv("ARTY_PYTHON_VERSION", other)
    report = run_checks([Check("python_version", video_checks.python_version)])
    assert report["ok"] is False
    assert other in report["checks"]["python_version"].get("error", "")


def test_the_pinned_python_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTY_PYTHON_VERSION", platform.python_version())
    report = run_checks([Check("python_version", video_checks.python_version)])
    assert report["ok"] is True


def test_missing_ffmpeg_tools_and_portaudio_are_information_not_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(video_checks.shutil, "which", lambda _name: None)

    def no_portaudio(name: str) -> ModuleType:
        raise OSError("PortAudio library not found")

    monkeypatch.setattr(video_checks, "_load", no_portaudio)
    report = run_checks(
        [
            Check("core", lambda: "ok"),
            Check("ffmpeg_executables", video_checks.ffmpeg_executables, required=False),
            Check("audio_portaudio", video_checks.audio_portaudio, required=False),
        ]
    )
    assert report["ok"] is True
    assert report["summary"] == {"PASS": 1, "FAIL": 0, "INFO": 2}
    assert "PyAV" in report["checks"]["ffmpeg_executables"].get("error", "")


def test_the_optional_checks_are_marked_optional_and_the_rest_required() -> None:
    optional = {c.name for c in video_checks.video_checks() if not c.required}
    assert optional == {"ffmpeg_executables", "audio_portaudio"}


def test_a_worker_running_as_another_user_than_the_image_declares_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ARTY_EXPECTED_UID", "10001")
    monkeypatch.setattr(video_checks, "current_uid", lambda: 0)
    report = run_checks([Check("runtime_uid", video_checks.runtime_uid)])
    assert report["ok"] is False
    error = report["checks"]["runtime_uid"].get("error", "")
    assert error == "RuntimeError: running as uid 0, the image declares uid 10001"


def test_the_declared_uid_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTY_EXPECTED_UID", "10001")
    monkeypatch.setattr(video_checks, "current_uid", lambda: 10001)
    report = run_checks([Check("runtime_uid", video_checks.runtime_uid)])
    assert report["ok"] is True
    assert report["checks"]["runtime_uid"].get("detail") == {
        "uid": 10001,
        "expected": 10001,
        "asserted": True,
    }


def test_an_image_that_declares_no_uid_is_reported_not_assumed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The dev image runs as root on purpose; the gate must not force the worker's user on it."""
    monkeypatch.delenv("ARTY_EXPECTED_UID", raising=False)
    monkeypatch.setattr(video_checks, "current_uid", lambda: 0)
    detail = video_checks.runtime_uid()
    assert detail == {"uid": 0, "expected": None, "asserted": False}


def test_a_malformed_declared_uid_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARTY_EXPECTED_UID", "arty")
    report = run_checks([Check("runtime_uid", video_checks.runtime_uid)])
    assert report["ok"] is False
    assert "ARTY_EXPECTED_UID" in report["checks"]["runtime_uid"].get("error", "")
