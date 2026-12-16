"""Import every video/pose library for real and report which distribution provides ``cv2``.

Run inside the worker image:  python -m app.tools.check_video_libs
Prints one JSON object and exits 0 only if everything imports and exactly one distribution
provides ``cv2`` (SPEC-001 §3). This imports the libraries; it does not only look for them.
"""

import importlib
import importlib.metadata as metadata
import json
import sys

MODULES = ("av", "cv2", "numpy", "scipy", "dtaidistance", "mediapipe")


def cv2_providers() -> list[str]:
    names = {
        str(dist.metadata["Name"])
        for dist in metadata.distributions()
        if any(str(path).startswith("cv2/") for path in (dist.files or []))
    }
    return sorted(names)


def check() -> dict[str, object]:
    report: dict[str, object] = {"python": sys.version.split()[0], "imports": {}}
    imports: dict[str, str] = {}
    failures: list[str] = []
    for name in MODULES:
        try:
            module = importlib.import_module(name)
            imports[name] = str(getattr(module, "__version__", "unknown"))
        except Exception as exc:  # report the type only; messages may carry local paths
            imports[name] = f"FAILED {type(exc).__name__}"
            failures.append(name)
    report["imports"] = imports
    try:
        vision = importlib.import_module("mediapipe.tasks.python.vision")
        report["pose_landmarker"] = hasattr(vision, "PoseLandmarker")
    except Exception as exc:
        report["pose_landmarker"] = f"FAILED {type(exc).__name__}"
        failures.append("mediapipe.tasks.python.vision")
    providers = cv2_providers()
    report["cv2_providers"] = providers
    report["ok"] = not failures and providers == ["opencv-python-headless"]
    if failures:
        report["failed"] = failures
    return report


if __name__ == "__main__":
    result = check()
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
