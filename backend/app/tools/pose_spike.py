"""SPEC-003 reference pipeline (ADR-010 spike) on local clips the caller has the rights to.

    python -m app.tools.pose_spike --manifest manifest.json --clip ID=FILE --clip ID=FILE \\
        --variant lite --models DIR --out result.json
    python -m app.tools.pose_spike --single FILE --dominant-foot right --i-have-rights \\
        --variant full --models DIR --out result.json

No API, no upload. The MediaPipe runtime contains a usage-metrics logger that reports to Google,
so the tool refuses to run while the machine has a default network route unless
``--allow-network`` is given; in Docker use ``--network none``. Needs the ``worker`` extra.

For the evaluation dataset, name the fixture each clip answers; the result is then listed in
``predictions.json`` beside ``--out``, with the checksum of the input file that was read. Keep
other files (timings, images) out of that folder:

    python -m app.tools.pose_spike --single real_punt.mp4 --i-have-rights --variant full \\
        --out predictions/lic-punt.json --prediction single=lic-punt
    python -m app.tools.dataset evaluate MANIFEST --predictions predictions

Ctrl+C or SIGTERM cancels (W9). Outputs are written aside and moved into place only when no
cancellation has arrived by then; otherwise nothing is written and earlier outputs are kept.
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import signal
import statistics
import sys
import tempfile
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.modules.analysis.manifest_input import parse_manifest
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.analysis.session import (
    Adapters,
    Cancellation,
    ClipTimes,
    analyze_session,
    analyze_single_clip,
)
from app.modules.pose.adapters.mediapipe_pose import NUM_POSES, MediaPipePoseEstimator
from app.modules.pose.adapters.pyav_source import PyAVFrameSource
from app.modules.pose.model_files import ModelError, ModelSpec, resolve_model
from app.modules.pose.ports import AnalysisCancelled, InputError
from app.tools.dataset import PREDICTIONS_FILE, read_prediction_set, with_result
from app.tools.private_data import PrivateDataError, keep_private, refuse_agent

ROUTES = Path("/proc/net/route")
STATUS = Path("/proc/self/status")


def network_reachable() -> bool:
    """True when a default route exists, or when it cannot be checked (fail closed)."""
    if not ROUTES.is_file():
        return True
    rows = [line.split() for line in ROUTES.read_text(encoding="ascii").splitlines()[1:]]
    return any(len(row) > 1 and row[1] == "00000000" for row in rows)


def memory_kb(key: str) -> int | None:
    if not STATUS.is_file():
        return None
    for line in STATUS.read_text(encoding="ascii").splitlines():
        if line.startswith(f"{key}:"):
            return int(line.split()[1])
    return None


def _pairs(values: Sequence[str], what: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        key, separator, rest = value.partition("=")
        if not separator or not key or not rest or key in result:
            raise InputError("bad_argument", f"{what} must be a new CLIP_ID=VALUE")
        result[key] = rest
    return result


def _percentile(ordered: Sequence[float], share: float) -> float:
    """Linear interpolation between the closest ranks (NumPy's default)."""
    position = share * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _timing_row(times: ClipTimes, analysis: ClipAnalysis) -> dict[str, Any]:
    row = asdict(times)
    stages = row.pop("stages")
    each = stages.pop("inference_each_ms")
    warm = sorted(each[1:])
    row.update(stages)
    row["first_inference_ms"] = each[0] if each else None
    row["warm_inference_median_ms"] = statistics.median(warm) if warm else None
    row["warm_inference_p95_ms"] = _percentile(warm, 0.95) if warm else None
    row["coverage"] = analysis.pose.coverage.model_dump(mode="json")
    row["duration_ms"] = analysis.pose.duration_ms
    return {k: round(v, 2) if isinstance(v, float) else v for k, v in row.items()}


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--manifest", type=Path, help="VideoManifest v1 from S002")
    what.add_argument("--single", type=Path, help="one clip (engine reuse for S028)")
    parser.add_argument("--clip", action="append", default=[], help="CLIP_ID=FILE (manifest mode)")
    parser.add_argument("--contact", action="append", default=[], help="CLIP_ID=MS, user mark")
    parser.add_argument("--dominant-foot", choices=["left", "right", "unknown"], default="unknown")
    parser.add_argument("--i-have-rights", action="store_true", help="required with --single")
    parser.add_argument("--variant", choices=["lite", "full"], required=True)
    parser.add_argument("--models", type=Path, help="folder with the .task bundles")
    parser.add_argument("--num-poses", type=int, choices=[1, 2], default=NUM_POSES)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--prediction", action="append", default=[], help="CLIP_ID=FIXTURE_ID of the dataset"
    )
    parser.add_argument("--timings", type=Path)
    parser.add_argument("--repeat", type=int, default=1, help="extra runs for warm timings")
    parser.add_argument("--overlay", type=Path, help="folder for evidence images")
    parser.add_argument("--label", default="ARTY S003 spike", help="caption on the images")
    parser.add_argument("--allow-network", action="store_true")
    return parser.parse_args(argv)


@contextmanager
def _cancellable() -> Generator[Callable[[], bool]]:
    """Ctrl+C and SIGTERM set a flag; the previous handlers come back afterwards."""
    seen: list[bool] = []

    def cancel(_signal: int, _frame: object) -> None:
        seen.append(True)

    previous = {number: signal.signal(number, cancel) for number in (signal.SIGINT, signal.SIGTERM)}
    try:
        yield lambda: bool(seen)
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


class _Outputs:
    """Files written aside, moved into place only by ``commit``; everything else is removed."""

    def __init__(self) -> None:
        self._staged: list[tuple[Path, Path]] = []
        self._folders: list[Path] = []

    def text(self, path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        aside = path.with_name(f".{path.name}.{os.getpid()}.part")
        self._staged.append((aside, path))
        aside.write_text(content, encoding="utf-8", newline="\n")  # the bytes that were hashed

    def folder(self, path: Path) -> Path:
        """A temporary folder whose files are moved into ``path`` by ``commit``."""
        path.parent.mkdir(parents=True, exist_ok=True)
        aside = Path(tempfile.mkdtemp(prefix=".part-", dir=path.parent))
        self._folders.append(aside)
        self._staged.append((aside, path))
        return aside

    def commit(self) -> None:
        for aside, path in self._staged:
            if aside in self._folders:
                path.mkdir(parents=True, exist_ok=True)
                for file in aside.iterdir():
                    file.replace(path / file.name)
            else:
                aside.replace(path)

    def discard(self) -> None:
        for aside, _path in self._staged:
            if aside in self._folders:
                shutil.rmtree(aside, ignore_errors=True)
            else:
                aside.unlink(missing_ok=True)


def run(argv: Sequence[str]) -> int:
    args = _parse(argv)
    named = (args.manifest, args.single, args.models, args.out, args.timings, args.overlay)
    clips = [Path(pair.partition("=")[2]) for pair in args.clip]
    refuse_agent([*(path for path in named if path), *clips])
    made = (args.out, args.timings, args.overlay)
    keep_private(
        [*(path for path in (args.manifest, args.single) if path), *clips],
        (path for path in made if path),
    )
    if network_reachable() and not args.allow_network:
        raise InputError("network_open", "use scripts/predict_clips.py, which has no network")
    with _cancellable() as cancelled:
        return _run(args, Cancellation(cancelled))


def _fixtures(args: argparse.Namespace) -> dict[str, str]:
    """clip id -> fixture id; asked before the analysis, so that a typing error costs nothing."""
    fixtures = _pairs(args.prediction, "--prediction")
    clips = {"single"} if args.single is not None else set(_pairs(args.clip, "--clip"))
    if set(fixtures) - clips:
        raise InputError("bad_argument", "--prediction names a clip that is not analysed")
    return fixtures


def _prediction_list(
    out: Path, content: str, files: dict[str, Path], fixtures: dict[str, str]
) -> str:
    """The text of ``predictions.json`` once ``out`` holds ``content``."""
    answered: dict[str, dict[str, str]] = {}
    for clip_id, fixture_id in fixtures.items():
        with files[clip_id].open("rb") as file:
            checksum = hashlib.file_digest(file, "sha256").hexdigest()
        answered[clip_id] = {"fixture_id": fixture_id, "input_sha256": checksum}
    try:
        listed = with_result(read_prediction_set(out.parent), out.name, content.encode(), answered)
    except ValueError as error:
        raise InputError("bad_prediction_list", str(error)) from error
    return listed.model_dump_json(indent=1) + "\n"


def _run(args: argparse.Namespace, cancel: Cancellation) -> int:
    fixtures = _fixtures(args)
    rss_start = memory_kb("VmRSS")
    spec, model_path = resolve_model(args.variant, args.models)
    adapters = Adapters(
        open_source=PyAVFrameSource,
        create_estimator=lambda: MediaPipePoseEstimator(spec, model_path, num_poses=args.num_poses),
    )
    runs: list[dict[str, Any]] = []
    result: PoseMotionResult | None = None
    files: dict[str, Path] = {}
    for _ in range(max(1, args.repeat)):
        if args.single is not None:
            if not args.i_have_rights:
                raise InputError("rights_missing", "confirm with --i-have-rights")
            foot = None if args.dominant_foot == "unknown" else args.dominant_foot
            contacts = {k: int(v) for k, v in _pairs(args.contact, "--contact").items()}
            if set(contacts) - {"single"}:
                raise InputError("contact_unknown_clip", "--contact single=MS with --single")
            analysis, times = analyze_single_clip(
                clip_id="single",
                role="single",
                path=args.single,
                dominant_foot=foot,
                adapters=adapters,
                contact_pts_ms=contacts.get("single"),
                should_cancel=cancel,
            )
            files = {"single": args.single}
            result = PoseMotionResult(session_id=None, clips=[analysis])
            all_times = {"single": times}
        else:
            manifest = parse_manifest(args.manifest.read_bytes())
            files = {k: Path(v) for k, v in _pairs(args.clip, "--clip").items()}
            contacts = {k: int(v) for k, v in _pairs(args.contact, "--contact").items()}
            result, all_times = analyze_session(
                manifest,
                files,
                adapters,
                contacts=contacts,
                should_cancel=cancel,
            )
        runs.append(
            {
                clip.pose.clip_id: _timing_row(all_times[clip.pose.clip_id], clip)
                for clip in result.clips
            }
        )
    assert result is not None  # noqa: S101 - at least one run happened
    cancel.check()
    outputs = _Outputs()
    try:
        summaries = _write(args, outputs, result, files, fixtures, spec, rss_start, runs)
        cancel.check()  # the commit point: later cancellations find the outputs written
        outputs.commit()
    finally:
        outputs.discard()
    for line in summaries:
        print(line)
    return 0


def _write(
    args: argparse.Namespace,
    outputs: _Outputs,
    result: PoseMotionResult,
    files: dict[str, Path],
    fixtures: dict[str, str],
    spec: ModelSpec,
    rss_start: int | None,
    runs: list[dict[str, Any]],
) -> list[str]:
    """Stage every output; return the lines to print once they are in place."""
    content = result.model_dump_json()
    outputs.text(args.out, content)
    if fixtures:
        listed = _prediction_list(args.out, content, files, fixtures)
        outputs.text(args.out.parent / PREDICTIONS_FILE, listed)
    if args.timings:
        report = {
            "variant": spec.variant,
            "model_sha256": spec.sha256,
            "num_poses": args.num_poses,
            "python": platform.python_version(),
            "machine": platform.machine(),
            "system": platform.system(),
            "rss_kb_before_model": rss_start,
            "rss_kb_end": memory_kb("VmRSS"),
            "rss_kb_peak": memory_kb("VmHWM"),
            "runs": runs,
        }
        outputs.text(args.timings, json.dumps(report, indent=2))
    images = outputs.folder(args.overlay) if args.overlay else None
    summaries: list[str] = []
    for clip in result.clips:
        summary = {
            "clip": clip.pose.role,
            "frames": clip.pose.coverage.frames_decoded,
            "pose_ratio": clip.pose.coverage.pose_ratio,
            "multiple_people": clip.pose.coverage.frames_multiple_people,
            "side": clip.motion.kicking_side.side,
            "phases": {
                p.phase_id: [p.start_pts_ms, p.end_pts_ms] if p.status == "observed" else p.reason
                for p in clip.motion.phases
            },
        }
        summaries.append(json.dumps(summary))
        if images is not None:
            from app.tools.pose_overlay import draw

            names = draw(clip, files[clip.pose.clip_id], images, label=args.label)
            summaries.append(json.dumps({"clip": clip.pose.role, "overlay": names}))
    return summaries


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except (InputError, ModelError, PrivateDataError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except AnalysisCancelled:
        print("cancelled; nothing was written", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
