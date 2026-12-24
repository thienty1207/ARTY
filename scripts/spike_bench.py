"""Time the Android pose spike on an emulator and check that the runs are complete (SPEC-003).

    uv run --no-project python scripts/spike_bench.py --apk TEST.apk --out DIR --label release \\
        --clips real_punt.mp4,... --pairs a.mp4+b.mp4 [--rounds 3] [--models lite,full] \\
        [--expect real_punt_hevc10.mp4=decode_failed] [--hevc-main10 real_punt_hevc10.mp4]
    uv run --no-project python scripts/spike_bench.py --summarise DIR

The test APK comes from `gradlew :pose_spike:assembleDebugAndroidTest` (or the release variant with
-Party.spikeRelease=true) with the clips packed by -Party.spikeFixtures. One process measures one
converter; every round runs both, in alternating order. Only an emulator without a network route is
used, so that MediaPipe's usage metrics cannot leave.

Before anything runs, plan.json states what must come back: the session, the build variant, the APK
and clip checksums, converters, models, clips with the outcome expected for each (``--expect``; a
``--hevc-main10`` clip is expected to be refused as decode_unsupported, because the spike reads
8-bit pictures only, whatever the device can decode), pairs and rounds. The check then fails on
anything missing, repeated, unexpected, mixed from another run or not a finite measurement. Folders
without a plan (made before Prompt 13) can at best be UNVERIFIED.

Exit codes: 0 verified complete; 1 problems found; 2 the run could not start; 3 no problem found
but nothing to verify against (UNVERIFIED).
"""

import argparse
import csv
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any, TypeGuard

PACKAGE = "app.arty.posespike.test"
RUNNER = f"{PACKAGE}/androidx.test.runner.AndroidJUnitRunner"
RESULTS = f"/sdcard/Android/data/{PACKAGE}/files/results/bench"
CONVERTERS = ("kotlin", "libyuv")
PLAN_SCHEMA = "arty.spike_bench.plan/1"
# PoseExtractor reads 8-bit pictures only: a 10-bit stream is refused before a decoder is made.
PIPELINE_BIT_DEPTH = 8
TEN_BIT_OUTCOME = "decode_unsupported"
EXIT_PASS, EXIT_FAIL, EXIT_BLOCKED, EXIT_UNVERIFIED = 0, 1, 2, 3
# Every successful extraction reports these; all are finite and not negative.
TIMINGS = (
    "total_ms", "open_ms", "model_init_ms", "decode_ms", "preprocess_ms", "copy_ms", "rotate_ms",
    "convert_ms", "bitmap_ms", "inference_ms", "landmark_ms", "serialize_ms",
    "first_inference_ms", "warm_inference_median_ms", "warm_inference_p95_ms", "pss_peak_kb",
    "pss_before_kb", "pss_after_kb", "native_heap_peak_kb", "java_heap_peak_kb",
    "graphics_peak_kb", "vm_hwm_kb", "gc_count", "gc_time_ms", "allocated_bytes",
)  # fmt: skip
STAGES = ("total_ms", "wall_ms", *TIMINGS[1:])
NEEDS_TWO_FRAMES = {"warm_inference_median_ms", "warm_inference_p95_ms"}
FOLDER = re.compile(r"^(?P<label>[a-z]+)-(?P<converter>[a-z0-9]+)-(?P<round>\d+)$")


class Blocked(Exception):
    """The benchmark could not run; nothing was measured."""


# ---- plan ------------------------------------------------------------------------------------


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def assets_of(apk: Path, names: list[str]) -> dict[str, dict[str, Any]]:
    """Checksum and size of each clip as packed into the APK the device will run."""
    with zipfile.ZipFile(apk) as archive:
        packed = set(archive.namelist())
        result = {}
        for name in names:
            entry = f"assets/{name}"
            if entry not in packed:
                raise Blocked(f"{name} is not packed in the APK")
            data = archive.read(entry)
            result[name] = {"sha256": _sha256(data), "size_bytes": len(data)}
        return result


def build_plan(
    *,
    label: str,
    clips: list[str],
    pairs: list[tuple[str, str]],
    models: list[str],
    rounds: int,
    expect: dict[str, str],
    hevc_main10: list[str],
    device: dict[str, Any],
    apk_sha256: str,
    assets: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    names = list(dict.fromkeys([*clips, *(n for pair in pairs for n in pair)]))
    unknown = sorted((set(expect) | set(hevc_main10)) - set(names))
    if unknown:
        raise Blocked(f"--expect or --hevc-main10 names clips that are not measured: {unknown}")
    entries = []
    for name in names:
        expected = expect.get(name, "ok")
        if name in hevc_main10:
            expected = TEN_BIT_OUTCOME
        entries.append({"name": name, "expected": expected, **assets[name]})
    return {
        "schema": PLAN_SCHEMA,
        "pipeline_bit_depth": PIPELINE_BIT_DEPTH,
        "session": uuid.uuid4().hex,
        "created_utc": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "label": label,
        "apk_sha256": apk_sha256,
        "device": device,
        "converters": list(CONVERTERS),
        "models": models,
        "rounds": rounds,
        "clips": entries,
        "measured": clips,
        "pairs": [list(pair) for pair in pairs],
    }


def expected_runs(plan: dict[str, Any]) -> dict[tuple[str, str, str], str]:
    """(kind, model, clip) -> expected outcome, for one instrumentation process."""
    outcome = {clip["name"]: clip["expected"] for clip in plan["clips"]}
    runs: dict[tuple[str, str, str], str] = {}
    first = plan["measured"][0]
    for model in plan["models"]:
        runs["cold", model, first] = outcome[first]
    for clip in plan["measured"]:
        for model in plan["models"]:
            runs["single", model, clip] = outcome[clip]
    for model in plan["models"]:
        for one, two in plan["pairs"]:
            both = "ok" if outcome[one] == outcome[two] == "ok" else "failed"
            runs["pair-first", model, one] = outcome[one]
            runs["pair-second", model, two] = outcome[two]
            runs["pair", model, f"{one}+{two}"] = both
    return runs


# ---- measuring -------------------------------------------------------------------------------


class Device:
    def __init__(self) -> None:
        sdk = os.environ.get("ANDROID_HOME") or os.path.join(
            os.environ.get("LOCALAPPDATA", ""), "Android", "Sdk"
        )
        found = shutil.which("adb") or shutil.which("adb", path=os.path.join(sdk, "platform-tools"))
        if not found:
            raise Blocked("adb not found")
        self.adb = found

    def run(self, *args: str, check: bool = True) -> str:
        env = {**os.environ, "MSYS_NO_PATHCONV": "1"}
        done = subprocess.run(
            [self.adb, *args], capture_output=True, text=True, env=env, check=False
        )
        if check and done.returncode:
            raise Blocked(f"adb {' '.join(args[:3])} failed: {done.stderr.strip()[-500:]}")
        return done.stdout

    def require_offline_emulator(self) -> dict[str, Any]:
        def prop(name: str) -> str:
            return self.run("shell", "getprop", name).strip()

        if "1" not in (prop("ro.kernel.qemu"), prop("ro.boot.qemu")):
            raise Blocked("only an emulator is used for this benchmark")
        if self.run("shell", "ip", "route").strip():
            raise Blocked("the emulator has a network route: adb shell svc wifi/data disable")
        meminfo = self.run("shell", "grep", "MemTotal", "/proc/meminfo").split()
        codecs = self.run("shell", "dumpsys", "media.player")
        return {
            "avd": prop("ro.boot.qemu.avd_name") or prop("ro.kernel.qemu.avd_name"),
            "sdk": prop("ro.build.version.sdk"),
            "abi": prop("ro.product.cpu.abi"),
            "cores": self.run("shell", "nproc").strip(),
            "mem_total_kb": meminfo[1] if len(meminfo) > 1 else "",
            "hevc_main10_decoder": hevc_main10_decoder(codecs),
        }


def hevc_main10_decoder(media_player_dump: str) -> bool:
    """Whether some HEVC decoder declares a Main 10 profile (2, or the HDR10 variants)."""
    section = media_player_dump.split("Media type 'video/hevc':", 1)
    if len(section) < 2:
        return False
    text = section[1].split("Media type '", 1)[0]
    decoders = [block for block in re.split(r'(?=Decoder "|Encoder ")', text) if "Decoder" in block]
    return any(re.search(r"\b(2|4096|8192)/\d+ \(Main", block) for block in decoders)


def measure(args: argparse.Namespace) -> None:
    out: Path = args.out
    if out.exists() and any(out.iterdir()):
        raise Blocked(f"{out} is not empty: an earlier run could pass for this one")
    clips = [c for c in args.clips.split(",") if c]
    pairs = [tuple(p.split("+", 1)) for p in args.pairs.split(",") if p]
    models = [m for m in args.models.split(",") if m]
    expect = dict(value.split("=", 1) for value in args.expect)
    device = Device()
    facts = device.require_offline_emulator()
    names = list(dict.fromkeys([*clips, *(n for pair in pairs for n in pair)]))
    plan = build_plan(
        label=args.label,
        clips=clips,
        pairs=[(a, b) for a, b in pairs],
        models=models,
        rounds=args.rounds,
        expect=expect,
        hevc_main10=args.hevc_main10,
        device=facts,
        apk_sha256=_sha256(args.apk.read_bytes()),
        assets=assets_of(args.apk, names),
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    device.run("install", "-r", "-t", str(args.apk))
    options = ["-e", "bench", "true", "-e", "session", plan["session"], "-e", "models", args.models]
    options += ["-e", "clips", args.clips]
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
                "-e", "converter", converter, "-e", "round", str(number), *options, RUNNER,
            )  # fmt: skip
            if "OK (1 test)" not in output:
                (out / f"{name}.log").write_text(output, encoding="utf-8")
                raise Blocked(f"{name}: the instrumentation run failed, see {name}.log")
            device.run("pull", RESULTS, str(out / name))
            print(f"{name}: done", flush=True)


# ---- checking --------------------------------------------------------------------------------


def _reject_constant(value: str) -> float:
    raise ValueError(f"{value} is not a JSON number")


def _load(path: Path, problems: list[str], where: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    except FileNotFoundError:
        problems.append(f"{where}: missing")
    except (ValueError, UnicodeDecodeError) as error:
        problems.append(f"{where}: not valid JSON ({error})")
    return None


def _finite(value: Any) -> TypeGuard[float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _timing_problems(entry: dict[str, Any], converter: str, label: str | None) -> list[str]:
    timings = entry.get("timings")
    if not isinstance(timings, dict):
        return ["no timings"]
    found = []
    frames = timings.get("frames")
    if not isinstance(frames, int) or isinstance(frames, bool) or frames <= 0:
        found.append(f"frames is {frames!r}")
        frames = 0
    for stage in TIMINGS:
        value = timings.get(stage)
        if stage in NEEDS_TWO_FRAMES and frames == 1 and value is None:
            continue
        if not _finite(value) or value < 0:
            found.append(f"{stage} is {value!r}")
    if not _finite(entry.get("wall_ms")) or entry["wall_ms"] <= 0:
        found.append(f"wall_ms is {entry.get('wall_ms')!r}")
    if _finite(timings.get("total_ms")) and timings["total_ms"] <= 0:
        found.append("total_ms is zero")
    used = timings.get("converter_used")
    if used != converter or timings.get("converter_fallback_frames") != 0:
        found.append(f"converter {used!r} with {timings.get('converter_fallback_frames')} fallback")
    if label == "release" and timings.get("debuggable") is not False:
        found.append("a debuggable build in a release run")
    if label == "debug" and timings.get("debuggable") is not True:
        found.append("a release build in a debug run")
    return found


class Check:
    """One result folder against its plan (or, without one, against itself)."""

    def __init__(self, out: Path, plan: dict[str, Any] | None) -> None:
        self.out = out
        self.plan = plan
        self.problems: list[str] = []
        self.rows: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
        self.records: list[dict[str, Any]] = []
        self.frames: dict[str, set[int]] = defaultdict(set)
        self.poses: dict[tuple[str, str, str], dict[str, int]] = defaultdict(dict)
        self.seen_keys: dict[str, set[tuple[str, str, str]]] = {}

    def run(self) -> None:
        folders = {p.name: p for p in self.out.iterdir() if p.is_dir() and FOLDER.match(p.name)}
        if self.plan is not None:
            wanted = [
                (f"{self.plan['label']}-{converter}-{number}", converter, number)
                for converter in self.plan["converters"]
                for number in range(1, self.plan["rounds"] + 1)
            ]
            for name in sorted(set(folders) - {w[0] for w in wanted}):
                self.problems.append(f"{name}: a result folder the plan does not expect")
        else:
            matches = [FOLDER.match(name) for name in folders]
            labels = {m["label"] for m in matches if m}
            rounds = max((int(m["round"]) for m in matches if m), default=0)
            wanted = [
                (f"{label}-{converter}-{number}", converter, number)
                for label in sorted(labels)
                for converter in CONVERTERS
                for number in range(1, rounds + 1)
            ]
            if not wanted:
                self.problems.append("no result folders")
        for name, converter, number in wanted:
            if name not in folders:
                self.problems.append(f"{name}: the round is missing")
                continue
            self._process(folders[name], name, converter, number)
        self._across()

    def _process(self, folder: Path, name: str, converter: str, number: int) -> None:
        report = _load(folder / "bench.json", self.problems, f"{name}/bench.json")
        if not isinstance(report, dict) or not isinstance(report.get("runs"), list):
            if report is not None:
                self.problems.append(f"{name}/bench.json: no list of runs")
            return
        label = name.rsplit("-", 2)[0]
        if report.get("converter") != converter:
            self.problems.append(f"{name}: converter {report.get('converter')!r} in the report")
        expected = None
        checksums: dict[str, str] = {}
        if self.plan is not None:
            expected = expected_runs(self.plan)
            checksums = {c["name"]: c["sha256"] for c in self.plan["clips"]}
            if report.get("session") != self.plan["session"]:
                self.problems.append(f"{name}: from another session ({report.get('session')!r})")
                return
            if report.get("round") != number:
                self.problems.append(f"{name}: round {report.get('round')!r} in the report")
        keys: dict[tuple[str, str, str], int] = defaultdict(int)
        for entry in report["runs"]:
            if not isinstance(entry, dict):
                self.problems.append(f"{name}: a run that is not an object")
                continue
            key = (str(entry.get("kind")), str(entry.get("model")), str(entry.get("clip")))
            keys[key] += 1
            if keys[key] > 1:
                self.problems.append(f"{name}: {' '.join(key)} is repeated")
                continue
            self._run(folder, name, converter, label, number, entry, key, expected, checksums)
        self.seen_keys[name] = set(keys)
        if expected is not None:
            for key in sorted(set(expected) - set(keys)):
                self.problems.append(f"{name}: {' '.join(key)} is missing")

    def _run(
        self,
        folder: Path,
        name: str,
        converter: str,
        label: str,
        number: int,
        entry: dict[str, Any],
        key: tuple[str, str, str],
        expected: dict[tuple[str, str, str], str] | None,
        checksums: dict[str, str],
    ) -> None:
        kind, model, clip = key
        where = f"{name}: {kind} {model} {clip}"
        outcome = entry.get("outcome")
        if expected is not None:
            if key not in expected:
                self.problems.append(f"{where} is not in the plan")
                return
            want = expected[key]
        else:  # before Prompt 13 the HEVC clip was the one expected failure, by name
            want = "decode_failed" if "hevc10" in clip and kind != "pair" else "ok"
        if outcome != want:
            self.problems.append(f"{where}: {outcome!r}, expected {want!r}")
            return
        if kind == "pair":
            if not _finite(entry.get("wall_ms")) or entry["wall_ms"] <= 0:
                self.problems.append(f"{where}: wall_ms is {entry.get('wall_ms')!r}")
                return
            values: dict[str, Any] = {"wall_ms": entry["wall_ms"]}
        else:
            if checksums and entry.get("sha256") != checksums.get(clip):
                self.problems.append(f"{where}: the clip on the device is not the planned one")
                return
            if want != "ok":
                values = {"wall_ms": entry.get("wall_ms")}
            else:
                plan_label = self.plan["label"] if self.plan else label
                found = _timing_problems(entry, converter, plan_label if self.plan else None)
                if found:
                    self.problems.extend(f"{where}: {p}" for p in found)
                    return
                timings = entry["timings"]
                values = {stage: timings.get(stage) for stage in TIMINGS}
                values["wall_ms"] = entry["wall_ms"]
                values["frames"] = timings["frames"]
                self.frames[clip].add(timings["frames"])
                if kind == "single":
                    self._pose(folder, name, converter, model, clip)
        self.rows[label, converter, model, clip, kind].append(values)
        self.records.append(
            {"converter": converter, "round": number, "kind": kind, "model": model, "clip": clip,
             "outcome": outcome, **values}
        )  # fmt: skip

    def _pose(self, folder: Path, name: str, converter: str, model: str, clip: str) -> None:
        file = folder / f"{model}__{Path(clip).stem}.json"
        data = _load(file, self.problems, f"{name}/{file.name}")
        if data is None:
            return
        frames = data.get("frames") if isinstance(data, dict) else None
        if not frames:
            self.problems.append(f"{name}/{file.name}: no frames")
            return
        digest = _sha256(json.dumps(frames, sort_keys=True).encode())
        self.poses[converter, model, clip][digest] = len(frames)

    def _across(self) -> None:
        for clip, counts in sorted(self.frames.items()):
            if len(counts) > 1:
                self.problems.append(f"{clip}: frame counts differ between runs: {sorted(counts)}")
        for (converter, model, clip), digests in sorted(self.poses.items()):
            if len(digests) > 1:
                self.problems.append(f"{converter} {model} {clip}: the pose differs between rounds")
        if self.plan is None and self.seen_keys:
            every = set().union(*self.seen_keys.values())
            for name, keys in sorted(self.seen_keys.items()):
                for key in sorted(every - keys):
                    self.problems.append(f"{name}: {' '.join(key)} is missing")


def _spread(values: list[float]) -> dict[str, float | int]:
    return {
        "n": len(values),
        "median": round(statistics.median(values), 2),
        "min": round(min(values), 2),
        "max": round(max(values), 2),
    }


def _summary(rows: dict[tuple[str, str, str, str, str], list[dict[str, Any]]]) -> list[dict]:
    summary = []
    for (label, converter, model, clip, kind), values in sorted(rows.items()):
        entry: dict[str, Any] = {
            "label": label, "converter": converter, "model": model, "clip": clip, "kind": kind,
            "runs": len(values), "frames": values[0].get("frames"),
        }  # fmt: skip
        for stage in STAGES:
            numbers = [v[stage] for v in values if _finite(v.get(stage))]
            if numbers:
                entry[stage] = _spread(numbers)
        summary.append(entry)
    return summary


def summarise(out: Path, plan_file: Path | None = None) -> int:
    """Check the folders, write summary, per-run records and verdict; return the exit code."""
    if not out.is_dir():
        print(f"PROBLEM: {out} is not a folder")
        return EXIT_FAIL
    problems: list[str] = []
    plan: dict[str, Any] | None = None
    path = plan_file or out / "plan.json"
    if path.exists():
        loaded = _load(path, problems, path.name)
        if isinstance(loaded, dict) and loaded.get("schema") == PLAN_SCHEMA:
            plan = loaded
        else:
            problems.append(f"{path.name}: not a plan of this tool")
    elif plan_file is not None:
        problems.append(f"{plan_file.name}: missing")
    check = Check(out, plan)
    if not problems:
        check.run()
    problems += check.problems
    summary = _summary(check.rows)
    if problems:
        status, code = "FAIL", EXIT_FAIL
    elif plan is None:
        status, code = "UNVERIFIED", EXIT_UNVERIFIED
    else:
        status, code = "PASS", EXIT_PASS
    total = None
    if plan:
        total = len(expected_runs(plan)) * len(plan["converters"]) * plan["rounds"]
    verdict = {
        "status": status,
        "session": plan["session"] if plan else None,
        "label": plan["label"] if plan else None,
        "expected_runs": total,
        "valid_runs": len(check.records),
        "rows": len(summary),
        "problems": problems,
    }
    (out / "verdict.json").write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    (out / "runs.json").write_text(json.dumps(check.records, indent=1) + "\n", encoding="utf-8")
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
    print(
        f"{status}: {len(summary)} rows, {len(check.records)} valid runs"
        f"{f' of {verdict["expected_runs"]}' if plan else ''}, {len(problems)} problems"
    )
    return code


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--summarise", type=Path, help="only check an earlier --out folder")
    parser.add_argument("--plan", type=Path, help="a plan kept elsewhere, with --summarise")
    parser.add_argument("--label", default="debug", choices=["debug", "release"])
    parser.add_argument("--clips", default="real_punt.mp4")
    parser.add_argument("--pairs", default="", help="a.mp4+b.mp4,... run one after the other")
    parser.add_argument("--models", default="lite,full")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--expect", action="append", default=[], help="CLIP=CODE, e.g. a refusal")
    parser.add_argument("--hevc-main10", action="append", default=[], help="CLIP needing Main 10")
    args = parser.parse_args()
    if args.summarise:
        return summarise(args.summarise, args.plan)
    if not args.apk or not args.out:
        parser.error("--apk and --out are required")
    try:
        measure(args)
    except Blocked as error:
        print(f"BLOCKED: {error}")
        return EXIT_BLOCKED
    return summarise(args.out)


if __name__ == "__main__":
    sys.exit(main())
