"""Runs variants A, C, D and R of the selection experiment over a folder of neutral clips.

On the host, from backend/ (WORK was made by ``select_clips`` and only clips that it drew are run;
Docker cannot mount every drive, so the code is copied beside them):

    uv run --offline python -m tests.support.select_run --work WORK [--models lite,full]
        [--variants A,C,D] [--memory 2g] [--alone]

The container has no network and sees four folders: a checked copy of the clips with their
selections, the models, ``backend/app`` with this file, and the results. What a clip shows, who is
the right person and where he is stay in ``WORK/closed``, which is not mounted; nothing here knows
it exists. ``D0`` is D without the torso test. ``R`` is D with a user who chooses again: a clip of
selections.json may hold a list of choices in time order, which R is given whole and every other
variant only the first of. ``--alone`` runs D and R as version 7: a result then holds what is known
after the last picture, so a pose that was taken back is not in it and its step says ``lost``. Give
such a run its own ``--results`` folder. ``--fewer-looks`` runs D, D0 and R by the rule of
``sampling`` (S4) as in a clip without a mark: a result then holds only the pictures that were
looked at, says which those were under ``looks``, and its maker says that the rate was lowered.

One result a clip: WORK/results/<lite|full>/<variant>/<name>.json. A result that is there is not
made again. The variants of one clip follow each other, each clip starting with the next one, so
that a machine that slows down does not favour one. Before the first clip every model is loaded and
used once, and that is not timed. ``total`` is the time from the first frame to the last, without
loading; ``follow`` is what the prototype does besides cutting, asking the model and comparing the
torso.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tests.support import sampling, select_work

IMAGE = "arty-p3-dev:local"
VARIANTS = ("A", "C", "D", "D0", "R")
FOLLOWING = ("D", "D0", "R")
"""The variants that say of every picture whether he was followed, which ``--fewer-looks`` asks."""


# ---- in the container ----------------------------------------------------------------------------


def _write(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(content), encoding="utf-8", newline="\n")
    part.replace(path)


def _open(variant: str, selection: Any, spec: Any, model: Path, alone: bool) -> Any:
    from app.modules.pose.adapters.mediapipe_pose import MediaPipePoseEstimator
    from app.tools.subject_select import open_subject

    if variant == "A":
        return MediaPipePoseEstimator(spec, model)
    how = {"fixed": variant == "C", "torso": variant in ("D", "R")}
    if alone and variant in ("D", "R"):
        how["alone"] = True
    return open_subject(selection, spec, model, **how)


class _Keeps:
    """Hands every picture on and remembers the answers, by the time of the picture."""

    def __init__(self, estimator: Any) -> None:
        self._estimator, self.answers = estimator, dict[int, Any]()
        self.model, self.num_poses = estimator.model, estimator.num_poses

    def detect(self, image: Any, timestamp_ms: int) -> Any:
        found = self.answers[timestamp_ms] = self._estimator.detect(image, timestamp_ms)
        return found

    def close(self) -> None:
        self._estimator.close()


class _Again:
    """The same pictures without their content, and the answers as they are after the last one."""

    def __init__(self, pose: Any, source: Any, kept: _Keeps, released: dict[int, Any]) -> None:
        self._times = [frame.source_pts_ms for frame in pose.frames]
        self._answers = kept.answers | {now: [found] for now, found in released.items()}
        self.decoder, self.display_size = source.decoder, source.display_size
        self.model, self.num_poses = kept.model, kept.num_poses

    def frames(self) -> Any:
        from app.modules.pose.ports import DecodedFrame

        return (DecodedFrame(at, None) for at in self._times)

    def detect(self, _: Any, timestamp_ms: int) -> Any:
        return self._answers[timestamp_ms]


def _selection(chosen: dict[str, Any]) -> Any:
    from app.tools.subject_select import Selection

    given: dict[str, Any] = {"time_ms": chosen["time_ms"]}
    if "point" in chosen:
        given["point"] = dict(zip(("x", "y"), chosen["point"], strict=True))
    if "box" in chosen:
        given["box"] = dict(zip(("left", "top", "right", "bottom"), chosen["box"], strict=True))
    return Selection.model_validate(given)


def made_by(variant: str, alone: bool, spec: Any, fewer_looks: bool = False) -> dict[str, Any]:
    """What a result says made it, so that the numbers of one version are never reported as
    another's (W39). The version is read from the words of the module that runs here, and its
    checksum tells two states of one version apart. A asks no method: only the model made it."""
    method: dict[str, Any] = {"name": "whole_picture", "version": None, "code_sha256": None}
    if variant != "A":
        from app.tools import subject_select

        words = (
            r"With ``alone`` it is version (\d+)"
            if alone and variant in ("D", "R")  # the only ones that `alone` changes
            else r"This is version (\d+)"
        )
        found = re.search(words, subject_select.__doc__ or "")
        if found is None:
            raise SystemExit("app.tools.subject_select no longer says which version it is")
        code = Path(str(subject_select.__file__)).read_bytes().replace(b"\r\n", b"\n")
        method = {
            "name": "subject_select",
            "version": int(found[1]),
            "code_sha256": hashlib.sha256(code).hexdigest(),
            **({"rate": sampling.stamp()} if fewer_looks else {}),
        }
    return {"method": method, "model": {"variant": spec.variant, "sha256": spec.sha256}}


def run_clip(
    video: Path,
    chosen: dict[str, Any] | list[dict[str, Any]],
    variant: str,
    spec: Any,
    model: Path,
    alone: bool = False,
    fewer_looks: bool = False,
) -> Any:
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource
    from app.modules.pose.extract import extract_pose
    from app.modules.pose.model_files import ModelError
    from app.modules.pose.ports import InputError

    choices = chosen if isinstance(chosen, list) else [chosen]
    at = [one["time_ms"] for one in choices]
    if not choices or at != sorted(at):
        raise ValueError("a clip has at least one choice, and its choices go forward in time")
    if fewer_looks and variant not in FOLLOWING:
        raise ValueError(f"fewer looks need a variant of {', '.join(FOLLOWING)}")
    selection: Any = _selection(choices[0])
    if variant == "R" and isinstance(chosen, list):
        selection = [_selection(one) for one in chosen]
    source = estimator = None
    started = time.perf_counter()
    try:
        source = PyAVFrameSource(video)
        estimator = _open(variant, selection, spec, model, alone)
        settles = alone and variant in ("D", "R")
        asked: Any = _Keeps(estimator) if settles else estimator
        clip: Any = {"clip_id": "single", "role": "single", "source_kind": "python_reference"}
        shown: Any = sampling.FewerLooks(source, estimator, at) if fewer_looks else source
        loaded = time.perf_counter()
        pose, times = extract_pose(**clip, source=shown, estimator=asked)
        settled = estimator.finish() if settles else None
        total = (time.perf_counter() - loaded) * 1000
        if settled is not None and settled.released:
            again: Any = _Again(pose, source, asked, settled.released)
            pose, _ = extract_pose(**clip, source=again, estimator=again)
    except (InputError, ModelError) as error:
        if isinstance(error, ModelError) and error.code != "inference_failed":
            raise  # no runtime, no model: that says nothing about this clip, so no result
        return {"pose": None, "trace": None, "timings_ms": None, "error": error.code}
    finally:
        for opened in (estimator, source):
            if opened is not None:
                opened.close()
    spent = {
        "load": (loaded - started) * 1000,
        "decode": times.decode_ms,
        "inference": times.inference_ms,
        "conversion": times.conversion_ms,
    }
    trace = None
    if variant != "A":
        spent |= estimator.stage_ms
        spent["follow"] = times.inference_ms - sum(estimator.stage_ms.values())
        trace = [step._asdict() for step in estimator.trace]
    return {
        "pose": pose.model_dump(mode="json"),
        "trace": trace,
        "timings_ms": {k: round(v, 3) for k, v in {**spent, "total": total}.items()},
        **({"alone": True} if settles else {}),
        **({"looks": shown.looks()} if fewer_looks else {}),
        "error": None,
    }


def run(
    clips: Path,
    models: Path,
    results: Path,
    names: Sequence[str],
    kinds: str,
    alone: bool = False,
    fewer_looks: bool = False,
) -> int:
    from app.modules.pose.model_files import resolve_model
    from app.tools.pose_spike import memory_kb, network_reachable

    if network_reachable():
        raise SystemExit("MediaPipe reports usage: run this with --network none")

    def log(**what: Any) -> None:
        with (results / "log.jsonl").open("a", encoding="utf-8", newline="\n") as file:
            now = datetime.now(UTC).isoformat(timespec="seconds")
            file.write(json.dumps({"utc": now, **what}) + "\n")

    selections = json.loads((clips / "selections.json").read_text(encoding="utf-8"))
    files = {kind: resolve_model(kind, models) for kind in kinds.split(",")}
    rate = {"fewer_looks": True} if fewer_looks else {}
    log(event="start", clips=len(selections), models=kinds, variants=names, alone=alone, **rate)
    warm = False
    for number, name in enumerate(sorted(selections)):
        first = number % len(names)
        for kind, (spec, model) in files.items():
            for variant in (*names[first:], *names[:first]):
                out = results / kind / variant / f"{name}.json"
                stamp = made_by(variant, alone, spec, fewer_looks)
                if out.is_file():
                    if json.loads(out.read_text(encoding="utf-8")).get("made_by") != stamp:
                        raise SystemExit(
                            f"{variant}/{out.name}: the result there names something else, or "
                            "nothing, as its maker: run into a new --results folder"
                        )
                    continue
                video = clips / "videos" / f"{name}.mp4"
                if not warm:
                    for each in files.values():
                        run_clip(video, selections[name], "C", *each)  # loads both ways of asking
                    warm = True
                result = run_clip(video, selections[name], variant, spec, model, alone, fewer_looks)
                _write(out, result | {"made_by": stamp})
        print(f"{number + 1}/{len(selections)}", flush=True)
    log(event="end", peak_rss_kb=memory_kb("VmHWM"))
    return 0


# ---- on the host ---------------------------------------------------------------------------------


def prepare_code(work: Path) -> None:
    """WORK/run anew: the code as it is now, and a checked copy of the clips in WORK/run/open."""
    code = select_work.clear(work, "run")
    backend = Path(__file__).resolve().parents[2]
    shutil.copytree(backend / "app", code / "app", ignore=shutil.ignore_patterns("__pycache__"))
    here = code / "tests" / "support"
    here.mkdir(parents=True)
    for name in ("select_run.py", "select_work.py", "select_perf.py", "sampling.py"):
        shutil.copy2(Path(__file__).with_name(name), here / name)
    select_work.snapshot(work, code / "open")


def run_container(
    work: Path,
    variants: str,
    models: str,
    results: str,
    memory: str,
    alone: bool = False,
    fewer_looks: bool = False,
) -> int:
    prepare_code(work)
    (work / results).mkdir(exist_ok=True)
    mounts = [("run", "src", ":ro"), ("run/open", "open", ":ro"), ("models", "models", ":ro")]
    mounts.append((results, "results", ""))
    command = [
        "docker", "run", "--rm", "--name", select_work.container_name("run", work),
        "--pull", "never",
        "--network", "none", "--memory", memory, "--memory-swap", memory,
        "-e", "PYTHONDONTWRITEBYTECODE=1",
        *[a for there, inside, mode in mounts for a in ("-v", f"{work / there}:/{inside}{mode}")],
        "-w", "/src", "--entrypoint", "python", IMAGE, "-m", "tests.support.select_run",
        "--inside", "--variants", variants, "--models", models,
        *(["--alone"] if alone else []),
        *(["--fewer-looks"] if fewer_looks else []),
    ]  # fmt: skip
    return subprocess.run(command, check=False).returncode  # noqa: S603 - fixed arguments


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    place = parser.add_mutually_exclusive_group(required=True)
    place.add_argument("--work", type=Path)
    place.add_argument("--inside", action="store_true", help="only the container uses this")
    parser.add_argument("--variants", default="A,C,D")
    parser.add_argument("--models", default="lite,full")
    parser.add_argument("--results", default="results")
    parser.add_argument("--memory", default="2g")
    parser.add_argument("--alone", action="store_true", help="D and R as version 7")
    parser.add_argument("--fewer-looks", action="store_true", help="D, D0 and R by the rule of S4")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    names = args.variants.split(",")
    if not names or not set(names) <= set(VARIANTS):
        parser.error(f"--variants are of {', '.join(VARIANTS)}")
    if args.fewer_looks and not set(names) <= set(FOLLOWING):
        parser.error(f"--fewer-looks is for {', '.join(FOLLOWING)}")
    how = (args.alone, *([True] if args.fewer_looks else []))
    if args.inside:
        return run(Path("/open"), Path("/models"), Path("/results"), names, args.models, *how)
    try:
        folder = select_work.result_folder(args.results)
        select_work.check(args.work, ("run", "open", "models", folder))
    except (ValueError, OSError) as error:
        parser.error(
            str(error) if isinstance(error, select_work.WorkError) else select_work.NOT_WORK
        )
    work = args.work.resolve()
    try:
        with select_work.claim(work):
            return run_container(work, args.variants, args.models, folder, args.memory, *how)
    except select_work.WorkError as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
