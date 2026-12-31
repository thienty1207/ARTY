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
8-bit pictures only, whatever the device can decode), pairs and rounds. The check then fails on an
invalid plan, on anything missing, repeated, unexpected, mixed from another run or not a finite
measurement, and on a pose file that is not a whole PoseSequence of the frames the run timed or
that its readers would refuse as contradicting itself (the codes of the SPEC-003 contracts README,
in the problem line). The runs of one clip and model are one measurement: their pose files must
agree on the model, the settings, the decoder, the picture sizes and the frame times.

A plan is "arty.spike_bench.plan/2": every successful single run in bench.json carries
"pose": {"file", "sha256", "frames"}, so the report with the session, round and converter vouches
for the exact bytes of its pose file, and states its "coverage". A plan/1 folder (Prompt 13) gets
every other check, but without that link it can at best be UNVERIFIED, as can folders without a
plan (before Prompt 13).

Exit codes: 0 verified complete; 1 problems found; 2 the run could not start; 3 no problem found
but not enough to verify against (UNVERIFIED, with the reason).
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
from itertools import pairwise
from pathlib import Path
from typing import Any, TypeGuard

PACKAGE = "app.arty.posespike.test"
RUNNER = f"{PACKAGE}/androidx.test.runner.AndroidJUnitRunner"
RESULTS = f"/sdcard/Android/data/{PACKAGE}/files/results/bench"
CONVERTERS = ("kotlin", "libyuv")
PLAN_SCHEMA_V1 = "arty.spike_bench.plan/1"
PLAN_SCHEMA = "arty.spike_bench.plan/2"
LABELS = ("debug", "release")
MODELS = ("lite", "full")  # the variants of pose/model_registry.json
# "ok" and every code PoseExtractor.kt and the engine under it can refuse or fail with; a test
# reads them from the sources.
OUTCOMES = frozenset({
    "ok", "cancelled", "clip_too_long", "convert_failed", "converter_unknown", "decode_failed",
    "decode_stalled", "decode_unsupported", "duration_invalid", "file_empty", "file_missing",
    "file_too_large", "inference_failed", "model_checksum_mismatch", "model_load_failed",
    "model_missing", "model_size_mismatch", "model_unknown", "no_frames", "no_video_track",
    "not_a_video", "timeout", "too_many_frames", "unsupported_container",
    "unsupported_pixel_aspect", "unsupported_pixel_format", "unsupported_rotation",
    "unsupported_size_change",
})  # fmt: skip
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
# The device times everything on one thread and one clock, one part after another (PoseExtractor.kt,
# PoseBenchmark.kt), and writes each time rounded to 2 decimals: n written numbers are together at
# most n x 0.005 ms away from the truth. FLOAT_NOISE is only for reading decimals as floats.
ROUNDING_MS, FLOAT_NOISE = 0.005, 1e-6
# What each time holds: parts that never overlap, and the median below the 95th percentile.
HOLDS = {
    "total_ms": (
        "open_ms", "model_init_ms", "decode_ms", "preprocess_ms", "inference_ms", "landmark_ms",
    ),
    "preprocess_ms": ("copy_ms", "rotate_ms", "convert_ms", "bitmap_ms"),
    "wall_ms": ("total_ms", "serialize_ms"),
    "inference_ms": ("first_inference_ms", "warm_inference_p95_ms"),
    "warm_inference_p95_ms": ("warm_inference_median_ms",),
}  # fmt: skip
FOLDER = re.compile(r"^(?P<label>[a-z]+)-(?P<converter>[a-z0-9]+)-(?P<round>\d+)$")
# No path, and none of the characters that separate clips and pairs on the command line.
CLIP_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.[A-Za-z0-9]+")
SHA256 = re.compile(r"[0-9a-f]{64}")
SESSION = re.compile(r"[0-9a-f]{32}")
# PoseSequence v1 as the spike writes it (backend/app/modules/pose/domain.py).
ANALYSED = ("pose", "no_pose", "multiple_people")
STATUSES = (*ANALYSED, "no_timestamp", "bad_timestamp")
UNUSABLE = {"non_finite", "low_presence", "low_visibility", "out_of_frame", "upside_down"}
POSE_IS = {
    "schema_version": 1,
    "role": "single",
    "source": "android_native",
    "coordinate_space": "display_normalized",
    "landmark_set": "mediapipe_pose_33",
}
# The objects of a PoseSequence v1 have exactly these fields, of these JSON types. Android writes a
# whole double without a decimal point, so a float field may hold an integer.
_TEXT, _INT, _FLOAT, _NULL = (str,), (int,), (int, float), type(None)
FRAME_FIELDS = {"index", "source_pts_ms", "pts_ms", "status", "poses_detected"}
FRAME_FIELDS |= {"landmarks", "unusable"}
POSE_FIELDS: dict[str, tuple[type, ...]] = {
    **dict.fromkeys(("clip_id", "role", "source", "coordinate_space", "landmark_set"), _TEXT),
    **dict.fromkeys(("schema_version", "num_poses", "display_width", "display_height"), _INT),
    **dict.fromkeys(("model", "decoder", "thresholds", "coverage"), (dict,)),
    "start_source_pts_ms": (int, _NULL),
    "duration_ms": _INT,
    "frames": (list,),
}
POSE_OBJECTS: dict[str, dict[str, tuple[type, ...]]] = {
    "model": dict.fromkeys(
        ("model_id", "variant", "version", "sha256", "runtime", "runtime_version"), _TEXT
    ),
    "decoder": {
        "name": _TEXT,
        "version": _TEXT,
        "codec": (str, _NULL),
        **dict.fromkeys(("rotation_degrees", "coded_width", "coded_height"), _INT),
    },
    "thresholds": {
        "version": _INT,
        **dict.fromkeys(("min_visibility", "min_presence", "edge_margin"), _FLOAT),
        "source": _TEXT,
    },
    "coverage": {
        **dict.fromkeys(("frames_decoded", "frames_analyzed", "frames_with_one_pose"), _INT),
        **dict.fromkeys(("frames_no_pose", "frames_multiple_people"), _INT),
        "frames_without_usable_timestamp": _INT,
        "sampling": _TEXT,
        "pose_ratio": _FLOAT,
    },
}
# Rows are written with 5 decimals, but the thresholds are compared before rounding (domain.py).
ROUNDING = 5e-6 + 1e-9
OUTPUTS = ("verdict.json", "summary.json", "runs.json", "summary.csv")


class Blocked(Exception):
    """The benchmark could not run; nothing was measured."""


# ---- values ----------------------------------------------------------------------------------


def _integer(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _finite(value: Any) -> TypeGuard[float]:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # an integer too large for a float
        return False


def _matches(pattern: re.Pattern[str], value: Any) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _distinct(value: Any) -> TypeGuard[list[str]]:
    """A non-empty list of strings, none twice."""
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) for item in value)
        and len(set(value)) == len(value)
    )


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
    contradicted = sorted(
        n for n in hevc_main10 if expect.get(n, TEN_BIT_OUTCOME) != TEN_BIT_OUTCOME
    )
    if contradicted:
        raise Blocked(f"--expect contradicts --hevc-main10 for {contradicted}")
    entries = []
    for name in names:
        expected = expect.get(name, "ok")
        if name in hevc_main10:
            expected = TEN_BIT_OUTCOME
        entries.append({"name": name, "expected": expected, **assets[name]})
    plan = {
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
    if found := plan_problems(plan):
        raise Blocked("the plan cannot be used: " + "; ".join(found))
    return plan


def _clip_problems(clips: Any) -> tuple[list[str], set[str]]:
    """Problems of the declared clips, and the names that can be referred to."""
    if not isinstance(clips, list) or not clips:
        return ["clips must be a non-empty list"], set()
    found: list[str] = []
    names: set[str] = set()
    stems: set[str] = set()
    for clip in clips:
        if not isinstance(clip, dict):
            found.append("clips: an entry that is not an object")
            continue
        name = clip.get("name")
        if not isinstance(name, str) or not CLIP_NAME.fullmatch(name):
            found.append(f"clips: name {name!r} is not a plain file name")
            continue
        if Path(name).stem in stems:
            found.append(f"clips: {name} is repeated or shares its pose file name with another")
        names.add(name)
        stems.add(Path(name).stem)
        expected = clip.get("expected")
        if not isinstance(expected, str) or expected not in OUTCOMES:
            found.append(f"{name}: expected {expected!r} is not an outcome of the spike")
        if not _matches(SHA256, clip.get("sha256")):
            found.append(f"{name}: sha256 is not 64 hex digits")
        size = clip.get("size_bytes")
        if not _integer(size) or size <= 0:
            found.append(f"{name}: size_bytes is {size!r}")
    return found, names


def _run_list_problems(plan: dict[str, Any], names: set[str]) -> list[str]:
    """Problems of what is to be run: the measured clips and the pairs."""
    found: list[str] = []
    measured = plan.get("measured")
    if not _distinct(measured) or not set(measured) <= names:
        found.append(f"measured must list declared clips, each once: {measured!r}")
        measured = []
    pairs = plan.get("pairs")
    if not isinstance(pairs, list) or not all(
        isinstance(p, list) and len(p) == 2 and all(isinstance(n, str) and n in names for n in p)
        for p in pairs
    ):
        found.append(f"pairs must be a list of two declared clips each: {pairs!r}")
        pairs = []
    # pair-first and pair-second are told apart by their clip alone.
    if any(len({p[side] for p in pairs}) < len(pairs) for side in (0, 1)):
        found.append("pairs: two pairs start or end with the same clip")
    unused = names - set(measured) - {name for pair in pairs for name in pair}
    if unused:
        found.append(f"clips declared but never run: {sorted(unused)}")
    return found


def plan_problems(plan: dict[str, Any]) -> list[str]:
    """Why a plan cannot say what must come back; empty when it can."""
    if plan.get("schema") not in (PLAN_SCHEMA_V1, PLAN_SCHEMA):
        return ["not a plan of this tool"]
    found: list[str] = []
    depth = plan.get("pipeline_bit_depth")
    if not _integer(depth) or depth != PIPELINE_BIT_DEPTH:
        found.append(f"pipeline_bit_depth is {depth!r}")
    if not _matches(SESSION, plan.get("session")):
        found.append("session is not the 32 hex digits of a run")
    if plan.get("label") not in LABELS:
        found.append(f"label is {plan.get('label')!r}")
    if not _matches(SHA256, plan.get("apk_sha256")):
        found.append("apk_sha256 is not 64 hex digits")
    if not isinstance(plan.get("device"), dict):
        found.append("device is not described")
    converters = plan.get("converters")
    if not _distinct(converters) or set(converters) != set(CONVERTERS):
        found.append(f"converters must be {list(CONVERTERS)}, each once: {converters!r}")
    models = plan.get("models")
    if not _distinct(models) or not set(models) <= set(MODELS):
        found.append(f"models must name some of {list(MODELS)}, each once: {models!r}")
    rounds = plan.get("rounds")
    if not _integer(rounds) or rounds <= 0:
        found.append(f"rounds must be a positive integer: {rounds!r}")
    clip_problems, names = _clip_problems(plan.get("clips"))
    return found + clip_problems + _run_list_problems(plan, names)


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
    pairs = [tuple(p.split("+")) for p in args.pairs.split(",") if p]
    if any(len(pair) != 2 for pair in pairs):
        raise Blocked(f"--pairs takes a.mp4+b.mp4: {args.pairs!r}")
    models = [m for m in args.models.split(",") if m]
    expect: dict[str, str] = {}
    for value in args.expect:
        clip, separator, code = value.partition("=")
        if not separator or clip in expect:
            raise Blocked(f"--expect takes CLIP=CODE, once for a clip: {value!r}")
        expect[clip] = code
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


class _RepeatedKey(ValueError):
    pass


def _unrepeated(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _RepeatedKey("a key appears twice")
    return result


def _load(path: Path, problems: list[str], where: str) -> tuple[dict[str, Any], str] | None:
    """The non-empty object of a JSON file and the SHA-256 of the very bytes it was read from.

    Anything else returns None, always with the reason recorded in ``problems``.
    """
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        problems.append(f"{where}: missing")
        return None
    except OSError as error:
        problems.append(f"{where}: unreadable ({type(error).__name__})")
        return None
    if not data.strip():
        problems.append(f"{where}: the file is empty")
        return None
    try:
        value = json.loads(
            data.decode("utf-8"),
            parse_constant=_reject_constant,
            object_pairs_hook=_unrepeated,
        )
    except _RepeatedKey as error:
        problems.append(f"{where}: {error}")
        return None
    except (ValueError, RecursionError) as error:
        problems.append(f"{where}: not valid JSON ({error})")
        return None
    if isinstance(value, dict) and value:
        return value, _sha256(data)
    if value is None:
        problem = "JSON null"
    elif value == {}:
        problem = "an empty object"
    elif value == []:
        problem = "an empty list, not an object"
    else:
        kinds = {bool: "boolean", int: "number", float: "number", str: "string", list: "list"}
        problem = f"a JSON {kinds[type(value)]}, not an object"
    problems.append(f"{where}: {problem}")
    return None


def _frame_problem(frame: Any, position: int) -> str | None:
    if not isinstance(frame, dict):
        return "not an object"
    if unknown := sorted(set(frame) - FRAME_FIELDS):
        return f"unknown fields {unknown}"
    index = frame.get("index")
    if not _integer(index) or index != position:
        return f"index is {index!r}"
    status = frame.get("status")
    if status not in STATUSES:
        return f"status is {status!r}"
    for key in ("source_pts_ms", "pts_ms", "poses_detected"):
        if key not in frame or not (frame[key] is None or _integer(frame[key])):
            return f"{key} is missing or not an integer"
    if (frame["pts_ms"] is None) == (status in ANALYSED):
        return f"pts_ms is {frame['pts_ms']!r} for a {status} frame"
    rows, unusable = frame.get("landmarks"), frame.get("unusable")
    if status != "pose":
        if rows is not None or unusable is not None:
            return "landmarks or unusable on a frame without one pose"
        return None
    if not (
        isinstance(rows, list)
        and len(rows) == 33
        and all(isinstance(row, list) and len(row) == 5 for row in rows)
        and all(value is None or _finite(value) for row in rows for value in row)
    ):
        return "landmarks must be 33 rows of 5 finite numbers or null"
    if unusable is not None and not (
        isinstance(unusable, dict)
        and set(unusable) <= UNUSABLE
        and all(isinstance(v, list) and all(map(_integer, v)) for v in unusable.values())
    ):
        return "unusable is not lists of landmark numbers by a known reason"
    return None


def _coverage_problems(declared: Any, statuses: list[str]) -> list[str]:
    """Where the stated coverage is not what the frames show (its shape is checked apart)."""
    if not isinstance(declared, dict):
        return ["no coverage"]
    analysed = sum(status in ANALYSED for status in statuses)
    counted = {
        "frames_decoded": len(statuses),
        "frames_analyzed": analysed,
        "frames_with_one_pose": statuses.count("pose"),
        "frames_no_pose": statuses.count("no_pose"),
        "frames_multiple_people": statuses.count("multiple_people"),
        "frames_without_usable_timestamp": len(statuses) - analysed,
    }
    found = [
        f"coverage {key} is {declared.get(key)!r}, the frames show {want}"
        for key, want in counted.items()
        if declared.get(key) != want
    ]
    exact = counted["frames_with_one_pose"] / len(statuses)
    return found + _ratio_problems(declared.get("pose_ratio"), exact)


def _ratio_problems(ratio: Any, exact: float) -> list[str]:
    # Producers may round a tie either way (Android half up, Python half to even).
    if not _finite(ratio) or abs(ratio - exact) > 5e-5 + 1e-9:
        return [f"coverage pose_ratio is {ratio!r}, the frames show {exact:.4f}"]
    return []


def _shape_problems(value: dict[str, Any], fields: dict, prefix: str = "") -> list[str]:
    found = [
        f"{prefix}{key} is not a field of a PoseSequence" for key in value if key not in fields
    ]
    found += [
        f"{prefix}{key} is missing or not of its type"
        for key, kinds in fields.items()
        if key not in value or type(value[key]) not in kinds
    ]
    return found


def _unreadable_values(document: Any) -> list[str]:
    """Numbers and texts that a reader cannot hold: Dart has 64 bits, UTF-8 no half characters."""
    pending: list[tuple[str, Any]] = [("", document)]
    while pending:
        where, value = pending.pop()
        if isinstance(value, dict):
            pending += [(f"{where}.{key}", item) for key, item in value.items()]
        elif isinstance(value, list):
            pending += [(f"{where}.{number}", item) for number, item in enumerate(value)]
        elif _integer(value) and not -(2**63) <= value < 2**63:
            return [f"invalid_integer: {where[1:]} is not a 64-bit integer"]
        elif isinstance(value, str) and any("\ud800" <= c <= "\udfff" for c in value):
            return [f"invalid_text: {where[1:]} holds half a character"]
    return []


def _setting_problems(pose: dict[str, Any]) -> list[str]:
    """Sizes and settings no extraction can have (the shape of ``pose`` is already checked)."""
    decoder, thresholds = pose["decoder"], pose["thresholds"]
    found = [
        f"invalid_dimensions: {name} is {value}"
        for name, value in (
            ("display_width", pose["display_width"]),
            ("display_height", pose["display_height"]),
            ("decoder.coded_width", decoder["coded_width"]),
            ("decoder.coded_height", decoder["coded_height"]),
        )
        if value <= 0
    ]
    found += [
        f"invalid_thresholds: thresholds.{name} is {thresholds[name]}"
        for name in ("min_visibility", "min_presence")
        if not 0 <= thresholds[name] <= 1
    ]
    if thresholds["edge_margin"] < 0:
        found.append(f"invalid_thresholds: thresholds.edge_margin is {thresholds['edge_margin']}")
    if pose["num_poses"] < 1:
        found.append(f"invalid_num_poses: num_poses is {pose['num_poses']}")
    if not pose["clip_id"]:
        found.append("invalid_clip_id: clip_id is empty")
    if (sampling := pose["coverage"]["sampling"]) != "all_frames":
        found.append(f"invalid_sampling: coverage.sampling is {sampling!r}")
    return found


def _reason_fits(flag: str | None, row: list[Any], thresholds: dict[str, Any]) -> bool:
    """Whether the extractor, which compares before rounding, could have flagged ``row`` so."""
    if any(value is None for value in row):
        return flag is None or flag == "non_finite"
    x, y, _, visibility, presence = row
    beyond_limit = (
        ("low_presence", thresholds["min_presence"] - presence),
        ("low_visibility", thresholds["min_visibility"] - visibility),
        ("out_of_frame", max(-x, x - 1, -y, y - 1) - thresholds["edge_margin"]),
    )
    for reason, beyond in beyond_limit:
        if flag == reason:
            return beyond >= -ROUNDING
        if beyond > ROUNDING:  # this reason comes first and is certain
            return False
    return flag is None or flag == "upside_down"  # about the whole pose, see below


def _upside_down_problem(rows: list[list[Any]], flags: dict[int, str]) -> str | None:
    """The flag is on every landmark without another reason, and their hips are above their
    shoulders. A frame without the flag is read: it may be older than the rule (P17-19)."""
    turned = {i: rows[i][1] for i in sorted(flags) if flags[i] == "upside_down"}
    if not turned:
        return None
    for landmark, row in enumerate(rows):
        if landmark not in flags and None not in row:
            return f"unusable_mismatch: unusable of landmark {landmark}"
    # y grows downwards; a side is the mean of the one or two points it has.
    shoulders = [turned[i] for i in (11, 12) if i in turned]
    hips = [turned[i] for i in (23, 24) if i in turned]
    if (
        not shoulders
        or not hips
        or sum(shoulders) / len(shoulders) - sum(hips) / len(hips) < -2 * ROUNDING
    ):  # both heights were rounded
        return f"unusable_mismatch: unusable of landmark {min(turned)}"
    return None


def _landmark_problem(frame: dict[str, Any], thresholds: dict[str, Any]) -> str | None:
    rows = frame.get("landmarks") or []
    for landmark, row in enumerate(rows):
        if any(value is not None and not 0 <= value <= 1 for value in row[3:]):
            return f"invalid_confidence: visibility or presence of landmark {landmark}"
    flags: dict[int, str] = {}
    for reason, indexes in (frame.get("unusable") or {}).items():
        for landmark in indexes:
            if not 0 <= landmark < 33 or landmark in flags:
                return f"invalid_unusable: unusable lists landmark {landmark}"
            flags[landmark] = reason
    for landmark, row in enumerate(rows):
        if not _reason_fits(flags.get(landmark), row, thresholds):
            return f"unusable_mismatch: unusable of landmark {landmark}"
    return _upside_down_problem(rows, flags)


def _time_fits(frame: dict[str, Any], start: int | None, previous: int | None) -> bool:
    """``previous`` is the last analysed time before this frame."""
    source, status = frame["source_pts_ms"], frame["status"]
    if source is None or start is None:
        return source is None and status == "no_timestamp"
    elapsed = source - start
    if status == "bad_timestamp":
        return elapsed < 0 or (previous is not None and elapsed <= previous)
    return status != "no_timestamp" and frame["pts_ms"] == elapsed


def _contradictions(pose: dict[str, Any]) -> list[str]:
    """What the frames say against the rest of the document; the first frame at fault only."""
    frames, num_poses = pose["frames"], pose["num_poses"]
    start = next((f["source_pts_ms"] for f in frames if f["source_pts_ms"] is not None), None)
    found = []
    if pose["start_source_pts_ms"] != start:
        found.append(
            f"source_time_mismatch: start_source_pts_ms is {pose['start_source_pts_ms']}, "
            f"the first time is {start}"
        )
    previous = None
    for position, frame in enumerate(frames):
        status, count = frame["status"], frame["poses_detected"]
        if status == "multiple_people":
            counted = count is not None and 2 <= count <= num_poses
        else:
            counted = count == {"pose": 1, "no_pose": 0}.get(status)
        problem = None
        if not _time_fits(frame, start, previous):
            problem = "source_time_mismatch: source_pts_ms does not give pts_ms and status"
        elif not counted:
            problem = f"pose_count_mismatch: poses_detected is {count} on a {status} frame"
        else:
            problem = _landmark_problem(frame, pose["thresholds"])
        if problem:
            return [*found, f"frame {position}: {problem}"]
        if frame["pts_ms"] is not None:
            previous = frame["pts_ms"]
    return found


def pose_problems(pose: dict[str, Any], model: str, clip: str) -> list[str]:
    """Where a pose file departs from the PoseSequence v1 the spike writes for this run."""
    found = _shape_problems(pose, POSE_FIELDS)
    for name, fields in POSE_OBJECTS.items():
        if isinstance(pose.get(name), dict):
            found += _shape_problems(pose[name], fields, f"{name}.")
    # Only values of the right type can be compared with one another.
    typed = not found
    unreadable = _unreadable_values(pose)
    found += unreadable
    if typed:
        found += _setting_problems(pose)
    # A number past 64 bits cannot be compared with a float either.
    typed = typed and not unreadable
    for key, want in (POSE_IS | {"clip_id": Path(clip).stem}).items():
        value = pose.get(key)
        if type(value) is not type(want) or value != want:
            found.append(f"{key} is {value!r}, expected {want!r}")
    decoder, reference = pose.get("decoder"), pose.get("model")
    rotation = decoder.get("rotation_degrees") if isinstance(decoder, dict) else None
    if rotation not in (0, 90, 180, 270):
        found.append(f"decoder rotation_degrees is {rotation!r}")
    variant = reference.get("variant") if isinstance(reference, dict) else None
    if variant != model:
        found.append(f"model variant is {variant!r}, expected {model!r}")
    frames = pose.get("frames")
    if not isinstance(frames, list) or not frames:
        return [*found, "no frames"]
    for position, frame in enumerate(frames):
        if problem := _frame_problem(frame, position):
            return [*found, f"frame {position}: {problem}"]
    if typed:
        found += _contradictions(pose)
    times = [frame["pts_ms"] for frame in frames if frame["status"] in ANALYSED]
    if times and (times[0] != 0 or any(b <= a for a, b in pairwise(times))):
        found.append("times of analysed frames must start at 0 and increase")
    duration, last = pose.get("duration_ms"), max(times, default=0)
    if not _integer(duration) or duration != last:
        found.append(f"duration_ms is {duration!r}, the frames end at {last}")
    return found + _coverage_problems(pose.get("coverage"), [f["status"] for f in frames])


def _report_coverage_problems(coverage: dict[str, Any]) -> list[str]:
    """A cold or pair run has no pose file: its coverage must at least add up in itself."""
    if found := _shape_problems(coverage, POSE_OBJECTS["coverage"], "coverage "):
        return found
    counts = {key: value for key, value in coverage.items() if key.startswith("frames_")}
    one, none = counts["frames_with_one_pose"], counts["frames_no_pose"]
    analysed, decoded = counts["frames_analyzed"], counts["frames_decoded"]
    if (
        min(counts.values()) < 0
        or analysed != one + none + counts["frames_multiple_people"]
        or decoded != analysed + counts["frames_without_usable_timestamp"]
    ):
        return ["coverage counts do not add up"]
    if coverage["sampling"] != "all_frames":
        return [f"coverage sampling is {coverage['sampling']!r}"]
    return _ratio_problems(coverage["pose_ratio"], one / decoded)


def _measurement(pose: dict[str, Any]) -> dict[str, Any]:
    """What every run of one clip and model has in common, whatever it saw in the pictures."""
    return {
        "model": pose["model"],
        "thresholds": pose["thresholds"],
        "num_poses": pose["num_poses"],
        "display size": {key: pose[key] for key in ("display_width", "display_height")},
        "decoder": pose["decoder"],
        "frame times": [(f["source_pts_ms"], f["pts_ms"]) for f in pose["frames"]],
    }


def _differing(one: Any, other: Any) -> str:
    """The fields of two objects that differ, to be named in a problem line."""
    if not isinstance(one, dict):
        return ""
    return f" ({', '.join(sorted(k for k in one | other if one.get(k) != other.get(k)))})"


def _timing_problems(entry: dict[str, Any], converter: str, label: str | None) -> list[str]:
    timings = entry.get("timings")
    if not isinstance(timings, dict):
        return ["no timings"]
    found = []
    frames = timings.get("frames")
    if not isinstance(frames, int) or isinstance(frames, bool) or frames <= 0:
        found.append(f"frames is {frames!r}")
        frames = 0
    # The device has no warm time when a single frame was analysed, however many it decoded.
    coverage = entry.get("coverage")
    analysed = coverage.get("frames_analyzed") if isinstance(coverage, dict) else None
    alone = frames == 1 or (_integer(analysed) and analysed == 1)
    for stage in TIMINGS:
        value = timings.get(stage)
        if stage in NEEDS_TWO_FRAMES and alone and value is None:
            continue
        if not _finite(value) or value < 0:
            found.append(f"{stage} is {value!r}")
    if _finite(timings.get("total_ms")) and timings["total_ms"] <= 0:
        found.append("total_ms is zero")
    used, fallback = timings.get("converter_used"), timings.get("converter_fallback_frames")
    if used != converter or not _integer(fallback) or fallback != 0:
        found.append(f"converter {used!r} with {fallback} fallback")
    if label == "release" and timings.get("debuggable") is not False:
        found.append("a debuggable build in a release run")
    if label == "debug" and timings.get("debuggable") is not True:
        found.append("a release build in a debug run")
    return found


def _shorter(times: dict[str, Any], holder: dict[str, int], held: dict[str, int]) -> list[str]:
    """The problem when ``held`` takes longer than ``holder``, which contains it, by more than
    rounding explains. Both say how many times each field counts."""

    def total(terms: dict[str, int]) -> float:
        return sum(times[field] * count for field, count in terms.items())

    def said(terms: dict[str, int]) -> str:
        return " + ".join(
            f"{field} {times[field]}" if count == 1 else f"{count} x {field} {times[field]}"
            for field, count in terms.items()
        )

    numbers = sum(holder.values()) + sum(held.values())
    if total(held) - total(holder) <= numbers * ROUNDING_MS + FLOAT_NOISE:
        return []
    return [f"{said(holder)} is shorter than {said(held)}"]


def _nesting_problems(times: dict[str, Any]) -> list[str]:
    """Times of one run, each already a finite number, that do not fit into one another."""
    found = []
    for holder, fields in HOLDS.items():
        held = {field: 1 for field in fields if times[field] is not None}
        if times[holder] is not None and held:
            found += _shorter(times, {holder: 1}, held)
    return found


def _inference_problems(entry: dict[str, Any]) -> list[str]:
    """inference_ms against the number of frames it ran on: the first one and the warm ones."""
    times = entry["timings"]
    analysed = entry.get("coverage", {}).get("frames_analyzed")
    if not (_integer(analysed) and 0 < analysed <= times["frames"]):
        if times["frames"] != 1:  # not stated: any number of frames may have had no usable time
            return []
        analysed = 1  # the first frame always has one
    warm = analysed - 1
    if not warm:
        stated = [f for f in sorted(NEEDS_TWO_FRAMES) if times.get(f) is not None]
        if stated:
            return [f"{f} {times[f]} although only one frame was analysed" for f in stated]
    first, median, inference = "first_inference_ms", "warm_inference_median_ms", "inference_ms"
    found = []
    if warm:  # half of the warm frames, and one more of an even number, take the median or longer
        found = _shorter(times, {inference: 1}, {first: 1, median: warm // 2 + 1})
    if warm <= 2:  # the median of one or two times is their mean: nothing else is left
        found += _shorter(times, {first: 1} | ({median: warm} if warm else {}), {inference: 1})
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
        # (model, clip) -> the pose files that hold up, each with what it says was measured
        self.measured: dict[tuple[str, str], list[tuple[str, dict[str, Any]]]] = defaultdict(list)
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
        expected = None
        if self.plan is not None:
            expected = expected_runs(self.plan)
            self._files(folder, name, expected)
        loaded = _load(folder / "bench.json", self.problems, f"{name}/bench.json")
        if loaded is None:
            return
        report = loaded[0]
        runs = report.get("runs")
        if not isinstance(runs, list) or not runs:
            what = "an empty list of runs" if runs == [] else "no list of runs"
            self.problems.append(f"{name}/bench.json: {what}")
            return
        # A report that says it is something else counts for nothing.
        if report.get("converter") != converter:
            self.problems.append(f"{name}: converter {report.get('converter')!r} in the report")
            return
        if self.plan is not None:
            if report.get("session") != self.plan["session"]:
                self.problems.append(f"{name}: from another session ({report.get('session')!r})")
                return
            stated = report.get("round")
            if not _integer(stated) or stated != number:
                self.problems.append(f"{name}: round {stated!r} in the report")
                return
        entries: dict[tuple[str, str, str], dict[str, Any]] = {}
        for entry in runs:
            if not isinstance(entry, dict):
                self.problems.append(f"{name}: a run that is not an object")
                continue
            kind, model, clip = (entry.get(part) for part in ("kind", "model", "clip"))
            if not (isinstance(kind, str) and isinstance(model, str) and isinstance(clip, str)) or (
                not (kind and model and clip)
            ):
                self.problems.append(
                    f"{name}: a run without a text kind, model and clip: {(kind, model, clip)!r}"
                )
                continue
            if (kind, model, clip) in entries:
                self.problems.append(f"{name}: {kind} {model} {clip} is repeated")
                continue
            entries[kind, model, clip] = entry
        for key, entry in entries.items():
            self._run(folder, name, converter, number, key, entry, entries, expected)
        self.seen_keys[name] = set(entries)
        if expected is not None:
            for key in sorted(set(expected) - set(entries)):
                self.problems.append(f"{name}: {' '.join(key)} is missing")

    def _files(self, folder: Path, name: str, expected: dict[tuple[str, str, str], str]) -> None:
        """Nothing but the report and the pose files of its successful single runs."""
        wanted = {"bench.json"} | {
            f"{model}__{Path(clip).stem}.json"
            for (kind, model, clip), outcome in expected.items()
            if kind == "single" and outcome == "ok"
        }
        for file in sorted(folder.glob("*.json")):
            if file.name not in wanted:
                self.problems.append(f"{name}/{file.name}: a file the plan does not expect")

    def _run(
        self,
        folder: Path,
        name: str,
        converter: str,
        number: int,
        key: tuple[str, str, str],
        entry: dict[str, Any],
        entries: dict[tuple[str, str, str], dict[str, Any]],
        expected: dict[tuple[str, str, str], str] | None,
    ) -> None:
        kind, model, clip = key
        label = name.rsplit("-", 2)[0]
        where = f"{name}: {kind} {model} {clip}"
        outcome = entry.get("outcome")
        if expected is not None:
            if key not in expected:
                self.problems.append(f"{where} is not in the plan")
                return
            want = expected[key]
        else:  # before Prompt 13 the HEVC clip was the one expected failure, by name
            want = "decode_failed" if "hevc10" in clip and kind != "pair" else "ok"
        if kind == "pair" and (problem := self._pair_problem(model, clip, entry, entries)):
            self.problems.append(f"{where}: {problem}")
            return
        if outcome != want:
            self.problems.append(f"{where}: {outcome!r}, expected {want!r}")
            return
        wall = entry.get("wall_ms")
        if not _finite(wall) or wall <= 0:
            self.problems.append(f"{where}: wall_ms is {wall!r}")
            return
        values: dict[str, Any] = {"wall_ms": wall}
        if kind != "pair":
            if self.plan is not None:
                checksums = {c["name"]: c["sha256"] for c in self.plan["clips"]}
                if entry.get("sha256") != checksums.get(clip):
                    self.problems.append(f"{where}: the clip on the device is not the planned one")
                    return
            if want != "ok":
                carried = [k for k in ("timings", "coverage", "pose") if k in entry]
                if carried:
                    self.problems.append(f"{where}: a refusal that carries {', '.join(carried)}")
                    return
            else:
                found = _timing_problems(entry, converter, label if self.plan else None)
                if not found:
                    times = entry["timings"] | {"wall_ms": wall}
                    # total_ms is timed inside the span wall_ms times: rounding keeps that order.
                    if wall < times["total_ms"]:
                        total = times["total_ms"]
                        found = [f"wall_ms {wall} is shorter than its own total_ms {total}"]
                    else:
                        found = _nesting_problems(times)
                if found:
                    self.problems.extend(f"{where}: {p}" for p in found)
                    return
                timings = entry["timings"]
                values = {stage: timings.get(stage) for stage in TIMINGS}
                values["wall_ms"] = wall
                values["frames"] = timings["frames"]
                self.frames[clip].add(timings["frames"])
                if not self._coverage(where, entry):
                    return
                if kind == "single" and not self._pose(folder, name, converter, key, entry):
                    return
                # Only now is the number of analysed frames one that holds up.
                if found := _inference_problems(entry):
                    self.problems.extend(f"{where}: {p}" for p in found)
                    return
        self.rows[label, converter, model, clip, kind].append(values)
        self.records.append(
            {"converter": converter, "round": number, "kind": kind, "model": model, "clip": clip,
             "outcome": outcome, **values}
        )  # fmt: skip

    def _coverage(self, where: str, entry: dict[str, Any]) -> bool:
        """The coverage a successful run states; sessions saved before plan/2 may state none."""
        stated = self.plan is not None and self.plan["schema"] == PLAN_SCHEMA
        if "coverage" not in entry:
            if stated:
                self.problems.append(f"{where}: no coverage")
            return not stated
        coverage = entry["coverage"]
        if not (
            isinstance(coverage, dict)
            and coverage.get("frames_decoded") == entry["timings"]["frames"]
        ):
            self.problems.append(f"{where}: the coverage in the report is not of its frames")
            return False
        # A single run's coverage is compared with its pose file instead (_pose).
        found = _report_coverage_problems(coverage) if stated and entry["kind"] != "single" else []
        self.problems.extend(f"{where}: {p}" for p in found)
        return not found

    def _pair_problem(
        self,
        model: str,
        clip: str,
        entry: dict[str, Any],
        entries: dict[tuple[str, str, str], dict[str, Any]],
    ) -> str | None:
        """The pair row must agree with its two halves (a missing half is reported as missing)."""
        one, _, two = clip.partition("+")
        first = entries.get(("pair-first", model, one))
        second = entries.get(("pair-second", model, two))
        if first is None or second is None:
            return None
        outcome = entry.get("outcome")
        if outcome != ("ok" if first.get("outcome") == second.get("outcome") == "ok" else "failed"):
            return f"{outcome!r} disagrees with its halves"
        whole, a, b = (e.get("wall_ms") for e in (entry, first, second))
        # A time that is not a time is reported as such, not compared.
        if not all(_finite(v) and v > 0 for v in (whole, a, b)):
            return None
        if whole < max(a, b):
            return f"wall_ms {whole} is shorter than its longer half {max(a, b)}"
        # The halves run one after the other inside the time of the pair.
        walls = {"wall_ms": whole, "pair-first wall_ms": a, "pair-second wall_ms": b}
        halves = {"pair-first wall_ms": 1, "pair-second wall_ms": 1}
        return next(iter(_shorter(walls, {"wall_ms": 1}, halves)), None)

    def _pose(
        self,
        folder: Path,
        name: str,
        converter: str,
        key: tuple[str, str, str],
        entry: dict[str, Any],
    ) -> bool:
        """Whether the pose file of a successful single run holds up; the reasons are recorded."""
        _, model, clip = key
        file_name = f"{model}__{Path(clip).stem}.json"
        where = f"{name}/{file_name}"
        loaded = _load(folder / file_name, self.problems, where)
        if loaded is None:
            return False
        pose, checksum = loaded
        found = pose_problems(pose, model, clip)
        frames = pose.get("frames")
        count = len(frames) if isinstance(frames, list) else 0
        timed = entry["timings"]["frames"]
        if count and count != timed:
            found.append(f"{count} frames, the run timed {timed}")
        stated = self.plan is not None and self.plan["schema"] == PLAN_SCHEMA
        if "coverage" in entry and (
            entry["coverage"] != pose.get("coverage")
            # Equality alone takes true for 1.
            or (stated and _shape_problems(entry["coverage"], POSE_OBJECTS["coverage"], ""))
        ):
            found.append("the coverage in the report is not that of this file")
        if stated:
            link = entry.get("pose")
            if not isinstance(link, dict):
                found.append("no pose link in bench.json")
            else:
                if link.get("file") != file_name:
                    found.append(f"bench.json links {link.get('file')!r}")
                if link.get("sha256") != checksum:
                    found.append("its sha256 differs from the one in bench.json")
                stated = link.get("frames")
                if not _integer(stated) or stated != count:
                    found.append(f"linked frames is {stated!r}, the file has {count}")
        if found:
            self.problems.extend(f"{where}: {p}" for p in found)
            return False
        digest = _sha256(json.dumps(frames, sort_keys=True).encode())
        self.poses[converter, model, clip][digest] = count
        self.measured[model, clip].append((where, _measurement(pose)))
        return True

    def _across(self) -> None:
        for clip, counts in sorted(self.frames.items()):
            if len(counts) > 1:
                self.problems.append(f"{clip}: frame counts differ between runs: {sorted(counts)}")
        for (converter, model, clip), digests in sorted(self.poses.items()):
            if len(digests) > 1:
                self.problems.append(f"{converter} {model} {clip}: the pose differs between rounds")
        for (model, clip), files in sorted(self.measured.items()):
            first_file, first = files[0]
            for aspect, value in first.items():
                for where, said in files[1:]:
                    if said[aspect] != value:
                        self.problems.append(
                            f"{model} {clip}: {aspect} differs{_differing(value, said[aspect])} "
                            f"between {first_file} and {where}"
                        )
                        break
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


def _shortfall(plan: dict[str, Any], records: list[dict[str, Any]]) -> str | None:
    """The last line of defence: the verified records are exactly the planned runs, each once."""
    wanted = {
        (converter, number, *key)
        for converter in plan["converters"]
        for number in range(1, plan["rounds"] + 1)
        for key in expected_runs(plan)
    }
    got = [tuple(r[k] for k in ("converter", "round", "kind", "model", "clip")) for r in records]
    matched = len(wanted & set(got))
    if wanted and matched == len(wanted) == len(got):
        return None
    return f"{matched} of {len(wanted)} expected runs verified, {len(got)} records"


def _judge(plan: dict[str, Any] | None, records: list, problems: list[str]) -> tuple[str, str]:
    """(status, why it is not a PASS); adds what only the whole result can show to ``problems``."""
    if not problems:
        short = _shortfall(plan, records) if plan else None
        if short:
            problems.append(short)
        elif not records:
            problems.append("no run could be verified")
    if problems:
        return "FAIL", ""
    if plan is None:
        return "UNVERIFIED", "no plan.json: nothing says which runs had to come back"
    if plan["schema"] == PLAN_SCHEMA_V1:
        return "UNVERIFIED", (
            "a plan/1 folder: bench.json carries no pose checksums, "
            "so nothing ties the pose files to this session"
        )
    return "PASS", ""


def summarise(out: Path, plan_file: Path | None = None) -> int:
    """Check the folders, write summary, per-run records and verdict; return the exit code."""
    if not out.is_dir():
        print(f"PROBLEM: {out} is not a folder")
        return EXIT_FAIL
    for name in OUTPUTS:  # an earlier verdict must not stand if this check does not finish
        (out / name).unlink(missing_ok=True)
    problems: list[str] = []
    plan: dict[str, Any] | None = None
    path = plan_file or out / "plan.json"
    if path.exists():
        loaded = _load(path, problems, path.name)
        if loaded is not None:
            found = plan_problems(loaded[0])
            problems += [f"{path.name}: {problem}" for problem in found]
            plan = None if found else loaded[0]
    elif plan_file is not None:
        problems.append(f"{plan_file.name}: missing")
    check = Check(out, plan)
    if not problems:
        check.run()
    problems += check.problems
    summary = _summary(check.rows)
    status, reason = _judge(plan, check.records, problems)
    code = {"PASS": EXIT_PASS, "FAIL": EXIT_FAIL, "UNVERIFIED": EXIT_UNVERIFIED}[status]
    total = None
    if plan:
        total = len(expected_runs(plan)) * len(plan["converters"]) * plan["rounds"]
    verdict = {
        "status": status,
        "reason": reason or None,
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
    if reason:
        print("REASON:", reason)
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
