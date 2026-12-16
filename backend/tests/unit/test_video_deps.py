"""Worker-image gate: the video libraries really work, not only import.

The check runs in a child process so a native crash or a missing shared library fails this test
instead of taking down the test session. The same module is run against the real worker image by
``compose.test.yaml`` (service ``worker-libs``). It uses synthetic data only: no model download,
no network, no GPU.

History: MediaPipe 1.4.0 imported fine while ``mp.Image`` raised ``OSError: libEGL.so.1`` in the
image, and the earlier import-only gate reported OK. Every required check below therefore performs
a real operation on a library, and a required failure makes the whole gate fail.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("mediapipe") is None,
    reason="video libraries are only installed with the 'worker' extra",
)

PINNED = (Path(__file__).resolve().parents[2] / ".python-version").read_text("utf-8").strip()

REQUIRED = (
    "python_version",
    "runtime_uid",
    "mediapipe_image",
    "opencv_operations",
    "opencv_single_provider",
    "pyav_frame_roundtrip",
    "pyav_mp4_h264",
    "pyav_mp4_hevc",
    "pyav_mov_h264",
    "pyav_mov_hevc",
    "pyav_mov_hevc_10bit",
    "pyav_variable_frame_rate",
    "pyav_rotation_metadata",
    "pyav_rejects_invalid_input",
    "numpy_operations",
    "scipy_operations",
    "dtaidistance_native",
    "dtaidistance_alignment_path",
    "dtaidistance_multidimensional",
)


@pytest.fixture(scope="module")
def gate() -> tuple[int, dict[str, Any]]:
    completed = subprocess.run(
        [sys.executable, "-m", "app.tools.check_video_libs"],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    report = json.loads(completed.stdout.strip().splitlines()[-1])
    return completed.returncode, report


def test_the_gate_passes_and_exits_zero(gate: tuple[int, dict[str, Any]]) -> None:
    code, report = gate
    failures = {n: c for n, c in report["checks"].items() if c["status"] == "FAIL"}
    assert not failures, failures
    assert report["ok"] is True
    assert code == 0


def test_every_required_runtime_check_is_present_and_passes(
    gate: tuple[int, dict[str, Any]],
) -> None:
    _, report = gate
    missing = [name for name in REQUIRED if name not in report["checks"]]
    assert not missing, f"the gate no longer checks: {missing}"
    not_passing = {
        n: report["checks"][n] for n in REQUIRED if report["checks"][n]["status"] != "PASS"
    }
    assert not not_passing, not_passing


def test_optional_capabilities_are_reported_but_never_fail_the_gate(
    gate: tuple[int, dict[str, Any]],
) -> None:
    _, report = gate
    for name in ("ffmpeg_executables", "audio_portaudio"):
        assert report["checks"][name]["status"] in {"PASS", "INFO"}, report["checks"][name]


def test_only_one_distribution_provides_cv2(gate: tuple[int, dict[str, Any]]) -> None:
    _, report = gate
    assert report["checks"]["opencv_single_provider"]["detail"] == ["opencv-python-headless"]


def test_the_report_carries_library_versions(gate: tuple[int, dict[str, Any]]) -> None:
    _, report = gate
    assert report["python"] == PINNED
    for name in ("mediapipe", "opencv", "av", "numpy", "scipy", "dtaidistance"):
        assert report["versions"][name], name


# The three false positives an independent review reproduced: a "MOV HEVC" check that was handed
# MOV H.264, MP4 HEVC or MP4 H.264 bytes still passed because only pixels and times were compared.
@pytest.mark.parametrize(
    ("actual_container", "actual_encoder", "needle"),
    [
        ("mov", "libx264", "expected hevc"),
        ("mp4", "libx265", "expected 'qt'"),
        ("mp4", "libx264", "expected hevc"),
    ],
)
def test_the_mov_hevc_check_rejects_other_real_encodings(
    monkeypatch: pytest.MonkeyPatch, actual_container: str, actual_encoder: str, needle: str
) -> None:
    from app.tools import video_checks
    from app.tools.runtime_check import Check, exit_code, run_checks

    real_encode = vars(video_checks)["_encode"]

    def other_encoding(_container: str, _encoder: str, **options: Any) -> bytes:
        return real_encode(actual_container, actual_encoder, **options)

    monkeypatch.setattr(video_checks, "_encode", other_encoding)
    report = run_checks([Check("pyav_mov_hevc", video_checks.pyav_mov_hevc)])
    assert report["ok"] is False
    assert exit_code(report) == 1
    assert needle in report["checks"]["pyav_mov_hevc"].get("error", "")


def test_the_mov_hevc_check_reports_what_it_found_when_the_encoding_is_right() -> None:
    from app.tools import video_checks

    detail = video_checks.pyav_mov_hevc()
    assert detail["codec"] == {"expected": "hevc", "actual": "hevc"}
    assert detail["container"]["major_brand"] == "qt"  # type: ignore[index]
    assert detail["size"] == list(video_checks.FRAME_SIZE)
