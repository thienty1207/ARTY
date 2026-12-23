"""Real MediaPipe inference smoke (SPEC-003): a registered model inside an ARTY backend image.

    uv run --no-project python scripts/prepare_pose_models.py --variant lite
    uv run --no-project python scripts/smoke_pose_inference.py IMAGE [--variant lite|full]

IMAGE must hold the worker extra and the app (the worker or dev target). The container runs with
networking off, writes a short synthetic video (flat grey frames) and runs the reference pipeline
on it. It proves that runtime, model and decoder work together; it says nothing about accuracy.
Standard library only.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models" / "pose"
REGISTRY = ROOT / "backend" / "app" / "modules" / "pose" / "model_registry.json"
FRAMES = 15

INSIDE = f"""
import sys
from pathlib import Path

import av
import numpy as np

from app.tools.pose_spike import main

path = Path("/tmp/smoke.mp4")
with av.open(str(path), "w") as out:
    stream = out.add_stream("libx264", rate=30)
    stream.width, stream.height, stream.pix_fmt = 320, 240, "yuv420p"
    for i in range({FRAMES}):
        image = np.full((240, 320, 3), 40 + i * 10, np.uint8)
        for packet in stream.encode(av.VideoFrame.from_ndarray(image, format="rgb24")):
            out.mux(packet)
    for packet in stream.encode(None):
        out.mux(packet)
code = main(["--single", str(path), "--i-have-rights", "--variant", sys.argv[1],
             "--models", "/models", "--out", "/tmp/result.json"])
if code == 0:
    print("RESULT " + Path("/tmp/result.json").read_text(encoding="utf-8"))
sys.exit(code)
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("image")
    parser.add_argument("--variant", choices=["lite", "full"], default="lite")
    args = parser.parse_args()
    expected = {
        model["variant"]: model["sha256"]
        for model in json.loads(REGISTRY.read_text(encoding="utf-8"))["models"]
    }[args.variant]
    command = [
        "docker", "run", "--rm", "--pull", "never", "--network", "none",
        "-v", f"{MODELS.as_posix()}:/models:ro", "--entrypoint", "python",
        args.image, "-c", INSIDE, args.variant,
    ]  # fmt: skip
    run = subprocess.run(command, capture_output=True, text=True, timeout=600)
    lines = [line for line in run.stdout.splitlines() if line.startswith("RESULT ")]
    if run.returncode != 0 or len(lines) != 1:
        print(run.stdout[-4000:])
        print(run.stderr[-4000:], file=sys.stderr)
        print(f"FAIL: the pipeline exited with {run.returncode}")
        return 1
    clip = json.loads(lines[0].removeprefix("RESULT "))["clips"][0]
    pose, motion = clip["pose"], clip["motion"]
    checks = {
        "model checksum": pose["model"]["sha256"] == expected,
        "real runtime": pose["model"]["runtime"] == "mediapipe-tasks-python",
        "frames analysed": pose["coverage"]["frames_analyzed"] == FRAMES,
        "no person in grey frames": pose["coverage"]["frames_no_pose"] == FRAMES,
        "phases unknown": {p["reason"] for p in motion["phases"]} == {"no_person"},
    }
    for name, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}: {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
