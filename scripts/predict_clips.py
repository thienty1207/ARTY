"""Run ARTY's engine on the videos of a dataset, so that the labels can be compared with it.

    uv run --no-project python scripts/predict_clips.py .annotations/pilot.json \\
        --clip pilot-01=C:/clips/one.mp4 --clip pilot-02=C:/clips/two.mp4 \\
        --out .annotations/predictions --i-have-rights

Every video item of the dataset gets one answer. The engine is given the video alone: no label, no
marked contact, no dominant foot. It runs in the worker image without a network. A clip of
tests/fixtures/pose/generated is found by itself. Then, in backend/:

    uv run python -m app.tools.dataset evaluate ../.annotations/pilot.json \\
        --predictions ../.annotations/predictions

Label first, predict afterwards: whoever labels does not look at these files. Standard library only.
"""

import argparse
import json
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import prepare_annotation as container

MODELS = container.ROOT / "models" / "pose"
LIST = "predictions.json"
MAX_ANSWER_BYTES = 256 * 1024 * 1024


def wanted(manifest: Path) -> dict[str, str]:
    """Fixture id -> checksum of its videos. Nothing else of the dataset is read."""
    try:
        items = json.loads(manifest.read_bytes())["items"]
        videos = {i["fixture_id"]: i["sha256"] for i in items if i["media"] == "video"}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"This is not a dataset: {type(error).__name__}") from None
    for name in videos:
        if not (isinstance(name, str) and container.FIXTURE_ID.fullmatch(name)):
            raise SystemExit("A fixture id is a-z, 0-9 and -.")
        if name == Path(LIST).stem:
            raise SystemExit(f"{name} is the name of the list, not of a clip.")
    return videos


def located(videos: dict[str, str], given: Sequence[str]) -> dict[str, Path]:
    """Where each video is, checked by its checksum before anything runs."""
    files: dict[str, Path] = {}
    for pair in given:
        name, _, path = pair.partition("=")
        if name not in videos or name in files:
            raise SystemExit(f"--clip {name}: one file for one video of the dataset.")
        files[name] = Path(path)
    here = {container.sha256(p): p for p in container.VIDEOS.glob("*.mp4")}
    for name, checksum in videos.items():
        files.setdefault(name, here.get(checksum, Path()))
        if not files[name].is_file():
            raise SystemExit(f"{name}: say where its video is with --clip {name}=FILE.")
        if container.sha256(files[name]) != checksum:
            raise SystemExit(f"{name}: that file is not the video of the dataset.")
    return files


def taken(made: Path, out: Path, names: Sequence[str]) -> None:
    """The answers and their list, and nothing else the container may have left."""
    for name in (*names, Path(LIST).stem):
        source = made / f"{name}.json"
        if source.is_symlink() or not source.is_file():
            raise SystemExit(f"{name}: the engine left no answer.")
        if source.stat().st_size > MAX_ANSWER_BYTES:
            raise SystemExit(f"{name}: the answer is too large.")
        shutil.copyfile(source, out / source.name)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the engine on the videos of a dataset")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--clip", action="append", default=[], help="FIXTURE_ID=FILE")
    parser.add_argument("--out", type=Path, required=True, help="a new folder")
    parser.add_argument("--variant", choices=("lite", "full"), default="lite")
    parser.add_argument("--image", default="arty-p3-dev:local", help="has the worker extra")
    parser.add_argument("--i-have-rights", action="store_true")
    options = parser.parse_args(argv)
    out = container.work_folder(options.out)
    if not options.i_have_rights:
        raise SystemExit("Add --i-have-rights: the people in these clips agreed to this use.")
    if out.exists():
        raise SystemExit("--out exists. Nothing is overwritten; name a new folder.")
    videos = wanted(options.manifest)
    if not videos:
        raise SystemExit("This dataset has no video.")
    files = located(videos, options.clip)
    if not (MODELS / f"pose_landmarker_{options.variant}.task").is_file():
        raise SystemExit("The model is not here. Run scripts/prepare_pose_models.py first.")
    with tempfile.TemporaryDirectory(prefix="arty-predict-") as folder:
        work = Path(folder)
        shutil.copytree(MODELS, work / "models")
        for name, video in files.items():
            mounts = [*container.hand_over(work, video), f"{work / 'models'}:/models:ro"]
            engine = ["-m", "app.tools.pose_spike", "--single", "/in/clip.mp4", "--i-have-rights"]
            engine += ["--variant", options.variant, "--models", "/models"]
            engine += ["--out", f"/out/{name}.json", "--prediction", f"single={name}"]
            container.run_offline(options.image, mounts, engine, f"{name} was not analysed")
            print(f"{name}: done", flush=True)
        kept = work / "kept"
        kept.mkdir()
        taken(work / "out", kept, list(files))
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(kept, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
