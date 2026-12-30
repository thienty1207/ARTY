"""Runs ARTY's pose extraction over the videos of COMFI, for ``accuracy_judge``.

COMFI (Zenodo 18163808, CC BY 4.0) shows adults in a laboratory with their joint centres measured by
markers. ``DATA`` holds ``videos*/<person>/<movement>/camera_<n>.mp4`` as its archives unpack. From
backend/ on the host (Docker cannot mount every drive, so the code is copied into WORK):

    uv run --offline python -m tests.support.accuracy_run --data DATA --work WORK --models MODELS
        [--kinds lite,full] [--part 1/3]

The container has no network and sees the videos, the models and ``backend/app`` with this file,
all read only, and WORK/pose. It does not see the markers. One result a video:
WORK/pose/<lite|full>/<person>_<movement>_<camera>.json.gz, with the pose or the reason why there is
none. A result that is there is not made again; ``--part`` shares the videos among containers.
Nothing is timed here and no picture is written or shown.

The engine refuses a video of more than 60 seconds. A few of these are a little longer; the limit
says nothing about angles, so it is raised here and the result says when the engine would refuse.
"""

import argparse
import gzip
import json
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

IMAGE = "arty-p3-dev:local"
KINDS = ("lite", "full")
MOVEMENTS = ("StraightWalking", "Jumping", "Squatting")
LIMIT_MS = 120_000


def videos(data: Path) -> dict[str, Path]:
    """Name -> file, by name."""
    found = {}
    for path in data.glob("videos*/*/*/camera_*.mp4"):
        person, movement = path.parts[-3:-1]
        if movement in MOVEMENTS:
            found[f"{person}_{movement}_{path.stem.removeprefix('camera_')}"] = path
    return dict(sorted(found.items()))


def extract(video: Path, spec: Any, model: Path) -> dict[str, Any]:
    from app.modules.pose.adapters.mediapipe_pose import MediaPipePoseEstimator
    from app.modules.pose.adapters.pyav_source import MAX_DURATION_MS, PyAVFrameSource
    from app.modules.pose.extract import extract_pose
    from app.modules.pose.model_files import ModelError
    from app.modules.pose.ports import InputError

    source = estimator = None
    try:
        source = PyAVFrameSource(video, max_duration_ms=LIMIT_MS)
        estimator = MediaPipePoseEstimator(spec, model)
        pose, _ = extract_pose(
            clip_id="single",
            role="single",
            source_kind="python_reference",
            source=source,
            estimator=estimator,
            max_duration_ms=LIMIT_MS,
        )
    except (InputError, ModelError) as error:
        if isinstance(error, ModelError) and error.code != "inference_failed":
            raise  # no runtime, no model: that says nothing about this video
        return {"pose": None, "error": error.code}
    finally:
        for opened in (estimator, source):
            if opened is not None:
                opened.close()
    refused = pose.duration_ms > MAX_DURATION_MS
    return {"pose": pose.model_dump(mode="json"), "error": None, "over_60_s": refused}


def run(data: Path, models: Path, out: Path, kinds: Sequence[str], part: tuple[int, int]) -> int:
    from app.modules.pose.model_files import resolve_model
    from app.tools.pose_spike import network_reachable

    if network_reachable():
        raise SystemExit("MediaPipe reports usage: run this with --network none")
    files = {kind: resolve_model(kind, models) for kind in kinds}
    mine = list(videos(data).items())[part[0] - 1 :: part[1]]
    for number, (name, video) in enumerate(mine):
        for kind, (spec, model) in files.items():
            target = out / kind / f"{name}.json.gz"
            if target.is_file():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            result = json.dumps(extract(video, spec, model)).encode()
            unfinished = target.with_suffix(".part")
            unfinished.write_bytes(gzip.compress(result, 6, mtime=0))
            unfinished.replace(target)
        print(f"{number + 1}/{len(mine)}", flush=True)
    return 0


def run_container(data: Path, work: Path, models: Path, kinds: str, part: str, memory: str) -> int:
    backend = Path(__file__).resolve().parents[2]
    code = work / f"code-{part.replace('/', '-')}"
    if code.exists():
        shutil.rmtree(code)
    shutil.copytree(backend / "app", code / "app", ignore=shutil.ignore_patterns("__pycache__"))
    (code / "tests" / "support").mkdir(parents=True)
    shutil.copy2(__file__, code / "tests" / "support" / "accuracy_run.py")
    # Only the videos: what the markers say must not be within reach of what is measured.
    seen = [folder for folder in sorted(data.glob("videos*")) if folder.is_dir()]
    mounts = [(folder, f"data/{folder.name}", ":ro") for folder in seen]
    mounts += [(code, "src", ":ro"), (models, "models", ":ro"), (work / "pose", "pose", "")]
    command = [
        "docker", "run", "--rm", "--name", f"arty-accuracy-{part.replace('/', '-')}",
        "--pull", "never", "--network", "none", "--memory", memory, "--memory-swap", memory,
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        *[a for there, inside, mode in mounts for a in ("-v", f"{there}:/{inside}{mode}")],
        "-w", "/src", "--entrypoint", "python", IMAGE, "-m", "tests.support.accuracy_run",
        "--inside", "--kinds", kinds, "--part", part,
    ]  # fmt: skip
    return subprocess.run(command, check=False).returncode  # noqa: S603 - fixed arguments


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inside", action="store_true", help="only the container uses this")
    parser.add_argument("--data", type=Path)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--kinds", default="lite,full")
    parser.add_argument("--part", default="1/1")
    parser.add_argument("--memory", default="2g")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    kinds = args.kinds.split(",")
    number, _, parts = args.part.partition("/")
    if not set(kinds) <= set(KINDS):
        parser.error(f"--kinds are of {', '.join(KINDS)}")
    if not (number.isdigit() and parts.isdigit() and 1 <= int(number) <= int(parts)):
        parser.error("--part is like 1/3")
    if args.inside:
        part = int(number), int(parts)
        return run(Path("/data"), Path("/models"), Path("/pose"), kinds, part)
    if None in (args.data, args.work, args.models):
        parser.error("--data, --work and --models are needed")
    if not videos(args.data):
        parser.error("no videos of the three movements in --data")
    (args.work / "pose").mkdir(parents=True, exist_ok=True)
    folders = (args.data.resolve(), args.work.resolve(), args.models.resolve())
    return run_container(*folders, args.kinds, args.part, args.memory)


if __name__ == "__main__":
    sys.exit(main())
