"""Worker-image check: exactly one distribution provides ``cv2`` (SPEC-001 §3)."""

import importlib.metadata as metadata
import importlib.util

import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("mediapipe") is None,
    reason="video libraries are only installed with the 'worker' extra",
)


def test_exactly_one_distribution_provides_cv2() -> None:
    providers = sorted(
        {
            dist.metadata["Name"]
            for dist in metadata.distributions()
            if any(str(path).startswith("cv2/") for path in (dist.files or []))
        }
    )
    assert providers == ["opencv-python-headless"]


def test_video_and_math_libraries_import() -> None:
    for module in ("av", "cv2", "numpy", "scipy", "dtaidistance", "mediapipe"):
        assert importlib.util.find_spec(module) is not None, module
    from mediapipe.tasks.python import vision

    assert hasattr(vision, "PoseLandmarker")
