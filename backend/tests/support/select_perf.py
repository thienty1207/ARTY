"""Times every stage of the selection experiment, frame by frame (Prompt 16C, phase C).

On the host, from backend/, on a WORK that ``select_clips`` made. FILE.json is a new file:

    uv run --offline --with "numpy==2.5.5" python -m tests.support.select_perf --work WORK
        --out FILE.json [--clips 4] [--repeats 5]

One container a variant and model, one after another, so that the peak of memory belongs to that
variant alone. In each: one clip as a warm-up, not counted, then every clip ``repeats`` times. The
whole of it runs twice, the second time in the opposite order; the gap between the two is what the
machine itself adds.

These are numbers of this laptop's CPU in Docker. They say nothing about a phone.
"""

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from tests.support import select_work
from tests.support.select_run import IMAGE, prepare_code

VARIANTS = ("A", "C", "D", "D0")
SHARES = (("median", 0.5), ("p90", 0.9), ("p95", 0.95))


def spread(values: Sequence[float]) -> dict[str, Any]:
    ordered = sorted(values)
    found: dict[str, Any] = {"n": len(ordered)}
    for name, share in SHARES:
        at = share * (len(ordered) - 1)
        low = int(at)
        high = min(low + 1, len(ordered) - 1)
        found[name] = round(ordered[low] + (ordered[high] - ordered[low]) * (at - low), 3)
    return found | {"mean": round(statistics.fmean(ordered), 3), "max": round(ordered[-1], 3)}


# ---- in the container ----------------------------------------------------------------------------


class Timed:
    """An estimator with the time that each stage of each frame took."""

    def __init__(self, inner: Any, stages: dict[str, list[float]]) -> None:
        self._inner, self._stages = inner, stages
        self.model, self.num_poses = inner.model, inner.num_poses

    def detect(self, image: Any, timestamp_ms: int) -> Any:
        before = dict(getattr(self._inner, "stage_ms", {}))
        started = time.perf_counter()
        poses = self._inner.detect(image, timestamp_ms)
        spent = (time.perf_counter() - started) * 1000
        parts = {k: v - before[k] for k, v in getattr(self._inner, "stage_ms", {}).items()}
        for stage, ms in parts.items():
            self._stages[stage].append(ms)
        if parts:
            self._stages["follow"].append(spent - sum(parts.values()))
        else:
            self._stages["inference"].append(spent)
        self._stages["detect"].append(spent)
        return poses

    def close(self) -> None:
        self._inner.close()


class TimedSource:
    def __init__(self, inner: Any, stages: dict[str, list[float]]) -> None:
        self._inner, self._stages = inner, stages

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def frames(self) -> Iterator[Any]:
        frames = self._inner.frames()
        while True:
            upright, started = self._inner.preprocess_ms, time.perf_counter()
            frame = next(frames, None)
            spent = (time.perf_counter() - started) * 1000
            if frame is None:
                return
            turned = self._inner.preprocess_ms - upright
            self._stages["decode"].append(spent - turned)
            self._stages["preprocess"].append(turned)
            yield frame


def one_run(
    video: Path, chosen: dict[str, Any], variant: str, files: Any, stages: dict[str, list[float]]
) -> int:
    from app.modules.motion.analyze import analyze_clip
    from app.modules.motion.phases import PhaseConfig
    from app.modules.pose.adapters.mediapipe_pose import MediaPipePoseEstimator
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource
    from app.modules.pose.extract import extract_pose
    from app.tools.subject_check import check_clip
    from app.tools.subject_select import Selection, open_subject

    keys = {"point": ("x", "y"), "box": ("left", "top", "right", "bottom")}
    given = {
        k: dict(zip(names, chosen[k], strict=True)) for k, names in keys.items() if k in chosen
    }
    selection = Selection.model_validate({"time_ms": chosen["time_ms"], **given})
    begun = time.perf_counter()
    if variant == "A":
        estimator: Any = MediaPipePoseEstimator(*files)
    else:
        estimator = open_subject(selection, *files, fixed=variant == "C", torso=variant == "D")
    stages["model_init"].append((time.perf_counter() - begun) * 1000)
    source = PyAVFrameSource(video)
    try:
        started = time.perf_counter()
        pose, _ = extract_pose(
            clip_id="single",
            role="single",
            source_kind="python_reference",
            source=TimedSource(source, stages),  # type: ignore[arg-type]
            estimator=Timed(estimator, stages),
        )
        whole = (time.perf_counter() - started) * 1000
    finally:
        estimator.close()
        source.close()
    if variant != "A":
        steps = [s.state for s in estimator.trace]
        first = next((i for i, s in enumerate(steps) if s != "before_selection"), 0)
        detect = stages["detect"][-len(steps) :]
        stages["start_frame"].append(detect[first])
    config = PhaseConfig(guess_without_mark=True)  # the whole work, also without a mark
    for name, call in (
        ("angles_and_phases", lambda: analyze_clip(pose, dominant_foot=None, config=config)),
        ("subject_check", lambda: check_clip(pose)),
    ):
        started = time.perf_counter()
        call()
        stages[name].append((time.perf_counter() - started) * 1000)
    frames = len(pose.frames)
    stages["whole_clip_per_frame"].append(whole / frames)
    stages["whole_clip_with_init"].append(whole + stages["model_init"][-1])
    return frames


def mapping_ms() -> dict[str, Any]:
    """33 landmarks from a region to the picture; part of ``follow`` in the frames above."""
    from app.modules.pose.ports import RawLandmark
    from app.tools.subject_select import Region

    region, points = Region(300, 400, 500, 900), [RawLandmark(0.4, 0.6, 0.1, 0.9, 0.9)] * 33
    spent: list[float] = []
    for _ in range(2000):
        started = time.perf_counter()
        for point in points:
            region.to_picture(point, (1080, 1920))
        spent.append((time.perf_counter() - started) * 1000)
    return spread(spent)


def inside(variant: str, model: str, clips: int, repeats: int) -> int:
    import importlib.metadata as metadata

    from app.modules.pose.model_files import resolve_model
    from app.tools.pose_spike import memory_kb, network_reachable

    if network_reachable():
        raise SystemExit("MediaPipe reports usage: run this with --network none")
    selections = json.loads(Path("/open/selections.json").read_text(encoding="utf-8"))
    names = sorted(selections)[:clips]
    files = resolve_model(model, Path("/models"))
    at_rest = memory_kb("VmRSS")

    def run(name: str, into: dict[str, list[float]]) -> int:
        return one_run(Path(f"/open/videos/{name}.mp4"), selections[name], variant, files, into)

    run(names[0], defaultdict(list))
    stages: dict[str, list[float]] = defaultdict(list)
    frames = [run(name, stages) for _ in range(repeats) for name in names]
    cpu = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    made = {
        "variant": variant,
        "model": model,
        "clips": len(names),
        "runs": len(frames),
        "frames": sum(frames),
        "stages_ms": {name: spread(values) for name, values in stages.items()},
        "mapping_33_landmarks_ms": mapping_ms(),
        "rss_before_model_kb": at_rest,
        "peak_rss_kb": memory_kb("VmHWM"),
        "machine": {
            "cpu": next(r.split(":")[1].strip() for r in cpu.splitlines() if "model name" in r),
            "cores_seen": cpu.count("processor\t"),
            "system": platform.platform(),
            "python": platform.python_version(),
            **{name: metadata.version(name) for name in ("mediapipe", "av", "numpy")},
        },
    }
    Path(f"/results/{model}-{variant}.json").write_text(json.dumps(made), encoding="utf-8")
    return 0


# ---- on the host ---------------------------------------------------------------------------------


def labels_ms(repeats: int) -> dict[str, Any]:
    """Reading and checking the labels, and scoring, on the committed set: this needs no video."""
    from app.modules.analysis.result import ClipAnalysis
    from app.modules.motion.analyze import analyze_clip
    from app.modules.motion.phases import PhaseConfig
    from app.tools.dataset import Prediction, evaluate, load, pose_checksum

    from tests.support import dataset_build

    manifest = Path(__file__).resolve().parents[3] / "tests/fixtures/football/dataset.json"
    config = PhaseConfig(guess_without_mark=True)  # no contact marks here
    predictions = {
        name: Prediction(
            pose_checksum(pose),
            ClipAnalysis(pose=pose, motion=analyze_clip(pose, dominant_foot=None, config=config)),
        )
        for name, pose, _ in dataset_build.synthetic()
    }
    dataset = load(manifest)
    read: list[float] = []
    scored: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        dataset = load(manifest)
        middle = time.perf_counter()
        evaluate(dataset, predictions)
        read.append((middle - started) * 1000)
        scored.append((time.perf_counter() - middle) * 1000)
    return {
        "where": "host, Windows",
        "items": len(dataset.items),
        "read_and_check_labels": spread(read),
        "evaluate": spread(scored),
    }


def timed(work: Path, out: Path, clips: int, repeats: int) -> int:
    """Both rounds of containers, and FILE.json from what they wrote."""
    labels = labels_ms(50)  # first: it needs NumPy here, and the containers take ten minutes
    prepare_code(work)
    folder = work / "perf"
    plan = [(model, variant) for model in ("lite", "full") for variant in VARIANTS]
    rounds: list[list[dict[str, Any]]] = []
    for order in (plan, plan[::-1]):
        select_work.clear(work, "perf").mkdir()
        for model, variant in order:
            mounts = [("run", "src", ":ro"), ("run/open", "open", ":ro")]
            mounts += [("models", "models", ":ro"), ("perf", "results", "")]
            command = [
                "docker", "run", "--rm", "--pull", "never", "--network", "none",
                "--memory", "2g", "--memory-swap", "2g", "-e", "PYTHONDONTWRITEBYTECODE=1",
                *[a for at, to, mode in mounts for a in ("-v", f"{work / at}:/{to}{mode}")],
                "-w", "/src", "--entrypoint", "python", IMAGE, "-m", "tests.support.select_perf",
                "--inside", variant, model,
                "--clips", str(clips), "--repeats", str(repeats),
            ]  # fmt: skip
            ran = subprocess.run(  # noqa: S603 - fixed arguments
                command, check=False, stderr=subprocess.PIPE, encoding="utf-8", errors="replace"
            )
            if ran.returncode != 0:  # what the model writes there is shown only now
                print(f"{model} {variant} failed:\n{ran.stderr[-4000:]}", file=sys.stderr)
                return ran.returncode
        rounds.append(
            [json.loads((folder / f"{m}-{v}.json").read_text(encoding="utf-8")) for m, v in plan]
        )
    files = list((work / "run/open/videos").iterdir())
    made = {
        "about": "One laptop CPU in Docker, no GPU. Not a phone, not an emulator.",
        "warm_up": "one clip a container, not counted",
        "input_bytes": sum(path.stat().st_size for path in files),
        "temporary_disk_bytes_of_the_prototype": 0,
        "machine": rounds[0][0]["machine"],
        "rounds": [[{k: v for k, v in r.items() if k != "machine"} for r in one] for one in rounds],
        "labels": labels,
    }
    select_work.write_new(out, json.dumps(made, indent=1) + "\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--clips", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--inside", nargs=2, metavar=("VARIANT", "MODEL"))
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.inside:
        variant, model = args.inside
        return inside(variant, model, args.clips, args.repeats)
    if not args.work or not args.out:
        parser.error("--work and --out are needed")
    try:
        select_work.new_outputs([args.out])
        select_work.check(args.work, ("run", "open", "models", "perf"))
    except (ValueError, OSError) as error:
        parser.error(
            str(error) if isinstance(error, select_work.WorkError) else select_work.NOT_WORK
        )
    try:
        with select_work.claim(args.work.resolve()):
            return timed(args.work.resolve(), args.out, args.clips, args.repeats)
    except select_work.WorkError as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
