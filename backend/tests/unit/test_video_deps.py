"""Worker-image check: the video libraries really import and exactly one provider owns ``cv2``.

The imports run in a child process so a native crash or a missing shared library fails this test
instead of taking down the test session. The same module is run against the real worker image by
``compose.test.yaml`` (service ``worker-libs``).
"""

import importlib.util
import json
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("mediapipe") is None,
    reason="video libraries are only installed with the 'worker' extra",
)


def test_video_libraries_import_and_cv2_has_one_provider() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "app.tools.check_video_libs"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    report = json.loads(completed.stdout.strip().splitlines()[-1])
    assert report["cv2_providers"] == ["opencv-python-headless"], report
    assert all(not v.startswith("FAILED") for v in report["imports"].values()), report
    assert report["pose_landmarker"] is True, report
    assert report["ok"] is True
    assert completed.returncode == 0
