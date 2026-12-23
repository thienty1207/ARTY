"""SPEC-003 reference pipeline (ADR-010 spike) on local clips the caller has the rights to.

    python -m app.tools.pose_spike --manifest manifest.json --clip ID=FILE --clip ID=FILE \\
        --variant lite --models DIR --out result.json
    python -m app.tools.pose_spike --single FILE --dominant-foot right --i-have-rights \\
        --variant full --models DIR --out result.json

No API, no upload. The MediaPipe runtime contains a usage-metrics logger that reports to Google,
so the tool refuses to run while the machine has a default network route unless
``--allow-network`` is given; in Docker use ``--network none``. Needs the ``worker`` extra.
"""

import argparse
import json
import platform
import signal
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.modules.analysis.manifest_input import parse_manifest
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.analysis.session import (
    Adapters,
    ClipTimes,
    analyze_session,
    analyze_single_clip,
)
from app.modules.pose.adapters.mediapipe_pose import NUM_POSES, MediaPipePoseEstimator
from app.modules.pose.adapters.pyav_source import PyAVFrameSource
from app.modules.pose.model_files import ModelError, resolve_model
from app.modules.pose.ports import AnalysisCancelled, InputError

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


def _timing_row(times: ClipTimes, analysis: ClipAnalysis) -> dict[str, Any]:
    row = asdict(times)
    stages = row.pop("stages")
    each = stages.pop("inference_each_ms")
    warm = sorted(each[1:])
    row.update(stages)
    row["first_inference_ms"] = each[0] if each else None
    row["warm_inference_median_ms"] = warm[len(warm) // 2] if warm else None
    row["warm_inference_p95_ms"] = warm[int(0.95 * (len(warm) - 1))] if warm else None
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
    parser.add_argument("--timings", type=Path)
    parser.add_argument("--repeat", type=int, default=1, help="extra runs for warm timings")
    parser.add_argument("--overlay", type=Path, help="folder for evidence images")
    parser.add_argument("--label", default="ARTY S003 spike", help="caption on the images")
    parser.add_argument("--allow-network", action="store_true")
    return parser.parse_args(argv)


def run(argv: Sequence[str]) -> int:
    args = _parse(argv)
    if network_reachable() and not args.allow_network:
        raise InputError("network_open", "disconnect (docker --network none) or --allow-network")
    cancelled: list[bool] = []

    def cancel(_signal: int, _frame: object) -> None:
        cancelled.append(True)

    signal.signal(signal.SIGINT, cancel)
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
            analysis, times = analyze_single_clip(
                clip_id="single",
                role="single",
                path=args.single,
                dominant_foot=foot,
                adapters=adapters,
                contact_pts_ms=contacts.get("single"),
                should_cancel=lambda: bool(cancelled),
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
                should_cancel=lambda: bool(cancelled),
            )
        runs.append(
            {
                clip.pose.clip_id: _timing_row(all_times[clip.pose.clip_id], clip)
                for clip in result.clips
            }
        )
    assert result is not None  # noqa: S101 - at least one run happened
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(result.model_dump_json(), encoding="utf-8")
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
        args.timings.parent.mkdir(parents=True, exist_ok=True)
        args.timings.write_text(json.dumps(report, indent=2), encoding="utf-8")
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
        print(json.dumps(summary))
        if args.overlay:
            from app.tools.pose_overlay import draw

            names = draw(clip, files[clip.pose.clip_id], args.overlay, label=args.label)
            print(json.dumps({"clip": clip.pose.role, "overlay": names}))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except (InputError, ModelError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except AnalysisCancelled:
        print("cancelled; nothing was written", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
