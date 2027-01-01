"""Runs one of the two pose-trial integration tests on an Android emulator.

The APK is built beforehand, so no Gradle runs beside the emulator. This installs it, copies the
clips into the app's private folder, runs `flutter drive --use-application-binary`, presses Home
when the test asks, keeps the report, pictures and logs in --out, and removes the app again.

    uv run --no-project python tests/e2e/pose_trial_android.py function \
        --apk <apk> --device emulator-5554 --clips <folder> [--clips <folder>] --out <folder>

`pair --pair OWN IDOL` times one way through the app, from the last answer to the result, with a
profile APK of the function test.

The exit code is 0 only when the test passed AND the report it left is complete.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "app.arty.arty"
ACTIVITY = f"{PACKAGE}/.MainActivity"
STAGING = "/data/local/tmp/arty_trial"

RENDERED = ["rendered_run_a.mp4", "rendered_run_b.mp4", "rendered_run_far.mp4"]
REAL = [
    f"real_{name}.mp4"
    for name in (
        "punt_loop_06s",
        "punt_loop_12s",
        "punt_loop_30s",
        "punt_loop_60s",
        "punt_vfr",
        "punt_rotated",
        "punt_hevc8",
        "two_people",
        "single_kick",
    )
]
# One rendered runner forwards and backwards in turn: long clips without a cut, which the looped
# real ones have at every turn.
LONG = [f"rendered_long_{seconds}s.mp4" for seconds in ("05", "10", "30", "60")]
CANCEL_CLIP = LONG[0]

TESTS = {
    "function": ("pose_trial_test.dart", "debug", RENDERED),
    "benchmark": ("pose_trial_benchmark_test.dart", "profile", LONG + REAL + RENDERED),
    "pair": ("pose_trial_test.dart", "profile", LONG + RENDERED),
}
CASES = ["pause", "main", "back", "cancel", "unreadable", "consent", "far", "twice"]
PICTURES = [
    "p18-main-ready-with-entry",
    "p18-main-choose-personal",
    "p18-main-choose-reference",
    "p18-main-contact-personal",
    "p18-main-contact-reference-cant-tell",
    "p18-main-measuring",
    "p18-main-result-light",
    "p18-main-result-dark",
    "p18-pause-stopped",
    "p18-unreadable-unreadable",
]


def mp4_video_frames(path: Path) -> int:
    """Samples of the video track, from its `stsz` box: what the file holds, read by no decoder."""
    data = path.read_bytes()

    def boxes(start: int, end: int):
        while start + 8 <= end:
            size, kind = struct.unpack_from(">I4s", data, start)
            body = start + 8
            if size == 1:
                size = struct.unpack_from(">Q", data, body)[0]
                body += 8
            elif size == 0:
                size = end - start
            if size < body - start or start + size > end:
                raise ValueError(f"{path.name}: broken box")
            yield kind, body, start + size
            start += size

    def first(start: int, end: int, *names: bytes):
        for name in names:
            found = next((b for b in boxes(start, end) if b[0] == name), None)
            if found is None:
                return None
            start, end = found[1], found[2]
        return start, end

    moov = first(0, len(data), b"moov")
    for kind, start, end in boxes(*moov) if moov else ():
        if kind != b"trak":
            continue
        handler = first(start, end, b"mdia", b"hdlr")
        if handler is None or data[handler[0] + 8 : handler[0] + 12] != b"vide":
            continue
        sizes = first(start, end, b"mdia", b"minf", b"stbl", b"stsz")
        if sizes:
            return struct.unpack_from(">I", data, sizes[0] + 8)[0]
    raise ValueError(f"{path.name}: no video samples found")


def facts_of(path: Path) -> dict:
    """Frames and checksum of a clip; a registered fixture must still match its facts file."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    frames = mp4_video_frames(path)
    recorded = path.with_suffix(".facts.json")
    if recorded.exists():
        facts = json.loads(recorded.read_text(encoding="utf-8"))
        if facts["sha256"] != digest or facts["frames"] != frames:
            raise ValueError(f"{path.name} does not match {recorded.name}")
    return {"frames": frames, "sha256": digest, "registered": recorded.exists()}


def find_clips(names: list[str], folders: list[Path]) -> dict[str, Path]:
    found = {}
    for name in names:
        hit = next((f / name for f in folders if (f / name).is_file()), None)
        if hit is None:
            raise FileNotFoundError(f"clip not found in --clips: {name}")
        found[name] = hit
    return found


def problems(
    kind: str,
    report: dict | None,
    exit_code: int,
    pictures: list[str],
    cases_asked: list[str] | None = None,
) -> list[str]:
    """Why a run may not be called passed. Empty: passed."""
    found = [] if exit_code == 0 else [f"flutter drive ended with {exit_code}"]
    if report is None:
        return [*found, "no report was left on the device"]
    mode = TESTS[kind][1]
    if report.get("test") != kind or report.get("build_mode") != mode:
        found.append(f"the APK is not the {mode} build of the {kind} test")
    if kind == "function":
        cases = report.get("cases", {})
        asked = cases_asked or CASES
        found += [f"case did not pass: {c}" for c in asked if not cases.get(c, {}).get("passed")]
        needed = [p for p in PICTURES if p.split("-")[1] in asked]
        found += [f"picture missing: {p}" for p in needed if p not in pictures]
    elif kind == "pair":
        pair = report.get("cases", {}).get("pair", {})
        if not pair.get("passed") or not pair.get("answer_to_result_ms"):
            found.append("the two videos were not timed to the result")
    else:
        if report.get("complete") is not True:
            found.append("the measurement did not finish")
        if not report.get("runs"):
            found.append("no run was measured")
        found += report.get("failures", [])
        if pictures:
            found.append("a measurement run must leave no picture")
    return found


def scrub(text: str, hidden: dict[str, str]) -> str:
    """Takes folders that name the user out of a log, whatever way their slashes lean."""
    for secret, mark in sorted(hidden.items(), key=lambda item: -len(item[0])):
        if not secret:
            continue
        forms = {secret, secret.replace("\\", "/"), secret.replace("\\", "\\\\")}
        for form in forms:
            text = text.replace(form, mark)
    return text


class Device:
    def __init__(self, serial: str) -> None:
        sdk = Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk/platform-tools/adb.exe"
        self.base = [str(sdk) if sdk.exists() else "adb", "-s", serial]

    def run(self, *args: str, check: bool = True) -> str:
        done = subprocess.run(  # noqa: S603
            [*self.base, *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        if check and done.returncode != 0:
            raise RuntimeError(f"adb {' '.join(args[:3])}: {done.stderr or done.stdout}")
        return done.stdout.strip()

    def shell(self, *args: str, check: bool = True) -> str:
        return self.run("shell", *args, check=check)


def watch_for_pause(device: Device, log: Path, stop: threading.Event) -> None:
    """Keeps the app's log, and presses Home and returns when the test asks for a real pause."""
    reader = subprocess.Popen(  # noqa: S603
        [*device.base, "logcat", "-v", "brief", "flutter:I", "*:S"],
        stdout=subprocess.PIPE,
        encoding="utf-8",
        errors="replace",
    )
    threading.Thread(target=lambda: (stop.wait(), reader.kill()), daemon=True).start()
    asked = set()
    with log.open("w", encoding="utf-8") as out:
        for line in reader.stdout:
            out.write(line)
            out.flush()
            if "ARTY_TRIAL_PAUSE" not in line:
                continue
            mark = line.split("ARTY_TRIAL_PAUSE", 1)[1].strip()
            if mark in asked:
                continue
            asked.add(mark)
            device.shell("input", "keyevent", "KEYCODE_HOME", check=False)
            time.sleep(5)
            device.shell(
                "am", "start", "-a", "android.intent.action.MAIN",
                "-c", "android.intent.category.LAUNCHER", "-n", ACTIVITY, check=False,
            )  # fmt: skip


def git(*args: str) -> str:
    return subprocess.run(  # noqa: S603
        ["git", "-C", str(ROOT), *args],  # noqa: S607
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.strip()


def device_facts(device: Device) -> dict:
    prop = lambda name: device.shell("getprop", name)  # noqa: E731
    memory = device.shell("cat", "/proc/meminfo").splitlines()[0].split()[1]
    return {
        "model": prop("ro.product.model"),
        "android_sdk": int(prop("ro.build.version.sdk")),
        "abi": prop("ro.product.cpu.abi"),
        "cores": int(device.shell("nproc")),
        "ram_kb": int(memory),
        "emulator": prop("ro.kernel.qemu") == "1" or prop("ro.boot.qemu") == "1",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("test", choices=TESTS)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--clips", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new or empty folder")
    parser.add_argument("--timeout-min", type=int, help="default 120 (function), 360 (benchmark)")
    parser.add_argument("--variants", nargs="+", default=["lite", "full"])
    parser.add_argument(
        "--only", nargs="+", help="benchmark: a subset of the clips, as a smoke run"
    )
    parser.add_argument(
        "--cases", nargs="+", choices=CASES, help="function: some of the cases, each run its own"
    )
    parser.add_argument(
        "--pair", nargs=2, metavar=("OWN", "IDOL"), choices=LONG + RENDERED, help="pair: the clips"
    )
    args = parser.parse_args()
    if args.cases and args.test != "function":
        parser.error("--cases takes cases of the function test")
    if (args.pair is None) == (args.test == "pair"):
        parser.error("--pair names the two clips of the pair test, and only of that")

    target, mode, names = TESTS[args.test]
    if args.only:
        if args.test != "benchmark" or not set(args.only) <= set(names):
            parser.error("--only takes clip names of the benchmark")
        names = [n for n in names if n in args.only]
    if args.pair:
        names = [n for n in names if n in args.pair]
    clips = find_clips(names, args.clips)
    facts = {name: facts_of(path) for name, path in clips.items()}
    apk = args.apk.resolve(strict=True)
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        parser.error("--out is not empty; results of an earlier run are never overwritten")
    flutter = shutil.which("flutter")
    if flutter is None:
        parser.error("flutter is not on PATH")

    device = Device(args.device)
    phone = device_facts(device)
    if not phone["emulator"]:
        parser.error("not an emulator: this removes the app and its data afterwards")
    registry = json.loads(
        (ROOT / "backend/app/modules/pose/model_registry.json").read_text(encoding="utf-8")
    )
    config = {
        "device": phone,
        "clips": facts,
        "order": names,
        "variants": args.variants,
        "cases": ["pair"] if args.pair else args.cases,
        "pair": args.pair,
        "subset": bool(args.only or args.cases) or sorted(args.variants) != ["full", "lite"],
        "cancel_clip": CANCEL_CLIP if CANCEL_CLIP in names else names[0],
        "clock_ticks_per_second": int(device.shell("getconf", "CLK_TCK")),
        "models": {
            m["variant"]: {k: m[k] for k in ("model_id", "version", "sha256")}
            for m in registry["models"]
        },
    }

    out.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    exit_code, report = -1, None
    try:
        device.run("install", "-r", "-t", str(apk))
        # The files go in as the app itself, which only a debuggable build allows.
        device.shell("run-as", PACKAGE, "rm", "-rf", "files/arty_trial", "files/arty_trial_out")
        device.shell("run-as", PACKAGE, "mkdir", "-p", "files/arty_trial")
        device.shell("rm", "-rf", STAGING)
        device.shell("mkdir", "-p", STAGING)
        written = out / "config.json"
        written.write_text(json.dumps(config, indent=2), encoding="utf-8")
        # config.json last: the test takes it as the sign that the clips are all there.
        for name, path in [*clips.items(), ("config.json", written)]:
            device.run("push", str(path.resolve()), f"{STAGING}/{name}")
            device.shell("run-as", PACKAGE, "cp", f"{STAGING}/{name}", f"files/arty_trial/{name}")
        device.shell("rm", "-rf", STAGING)

        device.run("logcat", "-c")
        watcher = threading.Thread(
            target=watch_for_pause, args=(device, out / "app.log", stop), daemon=True
        )
        watcher.start()
        command = [
            flutter, "drive",
            "--driver=test_driver/integration_test.dart",
            f"--target=integration_test/{target}",
            f"--use-application-binary={apk}",
            "--keep-app-running",
            "-d", args.device,
        ]  # fmt: skip
        if mode == "profile":
            command.append("--profile")
        minutes = args.timeout_min or (120 if args.test == "function" else 360)
        environment = dict(os.environ, ARTY_SCREENSHOT_DIR=str(out / "screenshots"))
        with (out / "drive.log").open("w", encoding="utf-8") as log:
            drive = subprocess.Popen(  # noqa: S603
                command, cwd=ROOT / "frontend", env=environment,
                stdout=log, stderr=subprocess.STDOUT,
            )  # fmt: skip
            try:
                exit_code = drive.wait(timeout=minutes * 60)
            except subprocess.TimeoutExpired:
                print(f"no end within {minutes} minutes: stopped", file=sys.stderr)
                if os.name == "nt":
                    kill = ["taskkill", "/T", "/F", "/PID", str(drive.pid)]
                    subprocess.run(kill, check=False)  # noqa: S603
                else:
                    drive.kill()

        left = device.run(
            "exec-out", "run-as", PACKAGE, "cat", "files/arty_trial_out/report.json", check=False
        )
        try:
            report = json.loads(left)
        except json.JSONDecodeError:
            report = None
    finally:
        stop.set()
        time.sleep(1)
        device.shell("am", "force-stop", PACKAGE, check=False)
        device.run("uninstall", PACKAGE, check=False)
        device.shell("rm", "-rf", STAGING, f"/data/local/tmp/sky.{PACKAGE}.sha1", check=False)
        hidden = {str(ROOT): "<repo>", str(Path.home()): "<home>", str(apk.parent): "<apk>"}
        for folder in [*args.clips, out]:
            hidden[str(folder.resolve())] = "<folder>"
        for name in ("drive.log", "app.log"):
            log = out / name
            if log.exists():
                text = log.read_text(encoding="utf-8", errors="replace")
                log.write_text(scrub(text, hidden), encoding="utf-8")

    pictures = sorted(p.stem for p in (out / "screenshots").glob("*.png"))
    found = problems(args.test, report, exit_code, pictures, args.cases)
    if report is not None:
        report["run"] = {
            "runner_head": git("rev-parse", "HEAD"),
            "runner_tree_dirty": bool(git("status", "--porcelain")),
            "apk_sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
            "clips": facts,
            "flutter_drive_exit": exit_code,
            "problems": found,
        }
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    asked = f" ({', '.join(args.cases or args.only)} only)" if args.cases or args.only else ""
    print(f"PASS{asked}" if not found else "FAIL\n  " + "\n  ".join(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
