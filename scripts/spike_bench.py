"""Time the Android pose spike on an emulator and summarise repeated runs (SPEC-003).

    uv run --no-project python scripts/spike_bench.py --apk TEST.apk --out DIR --label debug \\
        --clips real_punt.mp4,... --pairs a.mp4+b.mp4 [--rounds 3] [--models lite,full]
    uv run --no-project python scripts/spike_bench.py --summarise DIR

The test APK comes from `gradlew :pose_spike:assembleDebugAndroidTest` (or the release variant with
-Party.spikeRelease=true) with the clips packed by -Party.spikeFixtures. One process measures one
converter; every round runs both, in alternating order. Only an emulator without a network route is
used, so that MediaPipe's usage metrics cannot leave. A clip named ``*hevc10*`` must be refused with
decode_failed; every other run must succeed with the converter asked for and no fallback frame.
"""

import argparse
import csv
import json
import os
import shutil
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

PACKAGE = "app.arty.posespike.test"
RUNNER = f"{PACKAGE}/androidx.test.runner.AndroidJUnitRunner"
RESULTS = f"/sdcard/Android/data/{PACKAGE}/files/results/bench"
CONVERTERS = ("kotlin", "libyuv")
STAGES = (
    "total_ms", "wall_ms", "open_ms", "model_init_ms", "decode_ms", "preprocess_ms", "copy_ms",
    "rotate_ms", "convert_ms", "bitmap_ms", "inference_ms", "landmark_ms", "serialize_ms",
    "first_inference_ms", "warm_inference_median_ms", "warm_inference_p95_ms", "pss_peak_kb",
    "pss_before_kb", "pss_after_kb", "native_heap_peak_kb", "java_heap_peak_kb",
    "graphics_peak_kb", "vm_hwm_kb", "gc_count", "gc_time_ms", "allocated_bytes",
)  # fmt: skip


def expected(clip: str) -> str:
    return "decode_failed" if "hevc10" in clip else "ok"


class Device:
    def __init__(self) -> None:
        sdk = os.environ.get("ANDROID_HOME") or os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"
        )
        found = shutil.which("adb") or shutil.which("adb", path=os.path.join(sdk, "platform-tools"))
        if not found:
            raise SystemExit("adb not found")
        self.adb = found

    def run(self, *args: str, check: bool = True) -> str:
        env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
        done = subprocess.run(
            [self.adb, *args], capture_output=True, text=True, env=env, check=False
        )
        if check and done.returncode:
            raise SystemExit(f"adb {' '.join(args[:3])} failed: {done.stderr.strip()[-500:]}")
        return done.stdout

    def require_offline_emulator(self) -> dict[str, str]:
        def prop(name: str) -> str:
            return self.run("shell", "getprop", name).strip()

        if "1" not in (prop("ro.kernel.qemu"), prop("ro.boot.qemu")):
            raise SystemExit("only an emulator is used for this benchmark")
        if self.run("shell", "ip", "route").strip():
            raise SystemExit("the emulator has a network route: adb shell svc wifi/data disable")
        meminfo = self.run("shell", "grep", "MemTotal", "/proc/meminfo").split()
        return {
            "avd": prop("ro.boot.qemu.avd_name") or prop("ro.kernel.qemu.avd_name"),
            "sdk": prop("ro.build.version.sdk"),
            "abi": prop("ro.product.cpu.abi"),
            "cores": self.run("shell", "nproc").strip(),
            "mem_total_kb": meminfo[1] if len(meminfo) > 1 else "",
        }


def measure(args: argparse.Namespace) -> None:
    device = Device()
    facts = device.require_offline_emulator()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    device.run("install", "-r", "-t", str(args.apk))
    options = ["-e", "bench", "true", "-e", "models", args.models, "-e", "clips", args.clips]
    if args.pairs:
        options += ["-e", "pairs", args.pairs]
    for number in range(1, args.rounds + 1):
        order = CONVERTERS if number % 2 else tuple(reversed(CONVERTERS))
        for converter in order:
            name = f"{args.label}-{converter}-{number}"
            device.run("shell", "am", "force-stop", PACKAGE)
            device.run("shell", "rm", "-rf", RESULTS)
            output = device.run(
                "shell", "am", "instrument", "-w",
                "-e", "class", "app.arty.posespike.PoseBenchmark#measure",
                "-e", "converter", converter, *options, RUNNER,
            )  # fmt: skip
            if "OK (1 test)" not in output:
                (out / f"{name}.log").write_text(output, encoding="utf-8")
                raise SystemExit(f"{name}: the instrumentation run failed, see {name}.log")
            device.run("pull", RESULTS, str(out / name))
            print(f"{name}: done", flush=True)
    (out / f"{args.label}-device.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")


def _spread(values: list[float]) -> dict[str, float | int]:
    return {
        "n": len(values),
        "median": round(statistics.median(values), 2),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
    }


def summarise(out: Path) -> int:
    rows: dict[tuple[str, str, str, str, str], list[dict]] = defaultdict(list)
    problems: list[str] = []
    seen: dict[tuple[str, str], set[str]] = defaultdict(set)
    for folder in sorted(p for p in out.iterdir() if p.is_dir()):
        label, converter, _round = folder.name.rsplit("-", 2)
        report = json.loads((folder / "bench.json").read_text(encoding="utf-8"))
        for entry in report["runs"]:
            clip, model, kind = entry["clip"], entry["model"], entry["kind"]
            where = f"{folder.name} {kind} {model} {clip}"
            want = "ok" if "+" in clip else expected(clip)
            if entry["outcome"] != want:
                problems.append(f"{where}: {entry['outcome']}, expected {want}")
                continue
            timings = entry.get("timings")
            if timings is not None:
                if timings["converter_used"] != converter or timings["converter_fallback_frames"]:
                    problems.append(f"{where}: {timings['converter_used']} with fallback")
                values = {k: timings.get(k) for k in STAGES if k != "wall_ms"}
                values["wall_ms"] = entry["wall_ms"]
                values["frames"] = timings["frames"]
            else:
                values = {"wall_ms": entry["wall_ms"]}
            rows[(label, converter, model, clip, kind)].append(values)
        for path in folder.glob("*__*.json"):  # the same pose in every round (deterministic)
            seen[(f"{label}-{converter}", path.name)].add(path.read_text(encoding="utf-8"))
    for key, texts in seen.items():
        if len(texts) > 1:
            frames = {json.dumps(json.loads(t)["frames"]) for t in texts}
            if len(frames) > 1:
                problems.append(f"{key}: the pose differs between rounds")
    summary = []
    for (label, converter, model, clip, kind), values in sorted(rows.items()):
        entry: dict[str, object] = {
            "label": label,
            "converter": converter,
            "model": model,
            "clip": clip,
            "kind": kind,
        }
        entry["runs"] = len(values)
        entry["frames"] = values[0].get("frames")
        for stage in STAGES:
            numbers = [v[stage] for v in values if isinstance(v.get(stage), (int, float))]
            if numbers:
                entry[stage] = _spread(numbers)
        summary.append(entry)
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        head = ["label", "converter", "model", "clip", "kind", "runs", "frames"]
        writer.writerow(head + [f"{s}_{k}" for s in STAGES for k in ("median", "min", "max")])
        for entry in summary:
            cells = [entry.get(k) for k in head]
            for stage in STAGES:
                spread = entry.get(stage, {})
                cells += [spread.get(k, "") for k in ("median", "min", "max")]
            writer.writerow(cells)
    for problem in problems:
        print("PROBLEM:", problem)
    print(f"{len(summary)} rows, {len(problems)} problems")
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--summarise", type=Path, help="only summarise an earlier --out folder")
    parser.add_argument("--label", default="debug", choices=["debug", "release"])
    parser.add_argument("--clips", default="real_punt.mp4")
    parser.add_argument("--pairs", default="", help="a.mp4+b.mp4,... run one after the other")
    parser.add_argument("--models", default="lite,full")
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if args.summarise:
        return summarise(args.summarise)
    if not args.apk or not args.out:
        parser.error("--apk and --out are required")
    measure(args)
    return summarise(args.out)


if __name__ == "__main__":
    sys.exit(main())
