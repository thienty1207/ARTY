"""Run ARTY's engine on the videos of a dataset, so that the labels can be compared with it.

    uv run --no-project python scripts/predict_clips.py D:/arty-private/pilot.json \\
        --clip pilot-01=D:/arty-private/clips/one.mp4 \\
        --clip pilot-02=D:/arty-private/clips/two.mp4 \\
        --out D:/arty-private/predictions --i-have-rights

Every video item of the dataset gets one answer. The engine is given the video alone: no label, no
marked contact, no dominant foot. It runs in the worker image without a network. A clip of
tests/fixtures/pose/generated is found by itself. Then, in backend/:

    uv run python -m app.tools.dataset evaluate D:/arty-private/pilot.json \\
        --predictions D:/arty-private/predictions --out D:/arty-private/report.json

Private clips, their dataset and the answers lie in the owner's arty-private folder outside the
repository, and only a person at the console can start this for them, never an AI agent.

Label first, predict afterwards: whoever labels does not look at these files. Standard library only.
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import prepare_annotation as container

MODELS = container.ROOT / "models" / "pose"
LIST = "predictions.json"
CHECKSUM = re.compile(r"[0-9a-f]{64}")
MAX_ANSWER_BYTES = 256 * 1024 * 1024
MAX_LIST_BYTES = 64 * 1024
WORK_COPY = "arty-predict-"


def wanted(manifest: Path) -> dict[str, str]:
    """Fixture id -> checksum of its videos. Nothing else of the dataset is read."""
    try:
        items = json.loads(manifest.read_bytes())["items"]
        videos = [(i["fixture_id"], i["sha256"]) for i in items if i["media"] == "video"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        raise SystemExit(f"This is not a dataset: {type(error).__name__}") from None
    for name, checksum in videos:
        if not (isinstance(name, str) and container.FIXTURE_ID.fullmatch(name)):
            raise SystemExit("A fixture id is a-z, 0-9 and -.")
        if not (isinstance(checksum, str) and CHECKSUM.fullmatch(checksum)):
            raise SystemExit(f"{name}: its sha256 is no checksum.")
        if name == Path(LIST).stem:
            raise SystemExit(f"{name} is the name of the list, not of a clip.")
    if len(dict(videos)) != len(videos):
        raise SystemExit("One fixture id names two videos.")
    return dict(videos)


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


def answer_of(made: Path, name: str, checksum: str) -> tuple[bytes, dict[str, str]]:
    """The answer to one clip and its entry in the list. The container is not believed: the list
    has to say what it must say about this clip, and nothing more."""
    read: list[bytes] = []
    for file, limit in ((f"{name}.json", MAX_ANSWER_BYTES), (LIST, MAX_LIST_BYTES)):
        source = made / file
        if source.is_symlink() or not source.is_file():
            raise SystemExit(f"{name}: the engine left no answer.")
        if source.stat().st_size > limit:
            raise SystemExit(f"{name}: the answer is too large.")
        read.append(source.read_bytes())
    answer, listed = read
    entry = {
        "fixture_id": name,
        "input_sha256": checksum,
        "result_file": f"{name}.json",
        "result_sha256": hashlib.sha256(answer).hexdigest(),
        "clip_id": "single",
    }
    try:
        said = json.loads(listed)
    except ValueError, RecursionError:
        said = None
    if said != prediction_list([entry]):
        raise SystemExit(f"{name}: the engine's list does not fit its answer.")
    return answer, entry


def prediction_list(entries: list[dict[str, str]]) -> dict[str, object]:
    return {"schema_name": "arty.prediction_set", "schema_version": 1, "entries": entries}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the engine on the videos of a dataset")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--clip", action="append", default=[], help="FIXTURE_ID=FILE")
    parser.add_argument("--out", type=Path, required=True, help="a new folder")
    parser.add_argument("--variant", choices=("lite", "full"), default="lite")
    parser.add_argument("--image", default="arty-p3-dev:local", help="has the worker extra")
    parser.add_argument("--i-have-rights", action="store_true")
    options = parser.parse_args(argv)
    container.remove_leftovers(WORK_COPY)
    given = [Path(pair.partition("=")[2]) for pair in options.clip]
    container.person_only([options.manifest, options.out, *given])
    container.keep_dataset_private(options.manifest, options.out)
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
    private = [video for video in files.values() if container.is_private(video)]
    if private:
        container.person_only(None)
        container.keep_private(options.manifest, "The dataset")
        container.keep_private(out, "--out")
        for video in private:
            container.keep_private(video, "A clip")
        container.confirm_consent()
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise SystemExit(f"--out cannot be made: {error.strerror}") from None
    with tempfile.TemporaryDirectory(prefix=WORK_COPY) as folder:
        work = Path(folder)
        shutil.copytree(MODELS, work / "models")
        kept = work / "kept"
        kept.mkdir()
        entries: list[dict[str, str]] = []
        for name, video in files.items():
            made = work / f"out-{name}"  # its own: one clip cannot touch the answer of another
            mounts = [*container.hand_over(work, video, made), f"{work / 'models'}:/models:ro"]
            engine = ["-m", "app.tools.pose_spike", "--single", "/in/clip.mp4", "--i-have-rights"]
            engine += ["--variant", options.variant, "--models", "/models"]
            engine += ["--out", f"/out/{name}.json", "--prediction", f"single={name}"]
            container.run_offline(options.image, mounts, engine, f"{name} was not analysed")
            answer, entry = answer_of(made, name, videos[name])
            (kept / f"{name}.json").write_bytes(answer)
            entries.append(entry)
            print(f"{name}: done", flush=True)
        (kept / LIST).write_text(json.dumps(prediction_list(entries), indent=1), encoding="utf-8")
        shutil.copytree(kept, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
