"""SPEC-002 on the release APK, driven like a person, on an Android EMULATOR.

The two clips are chosen with the Android system photo picker (no fake picker), then the app bar
arrow and the real Back key walk the app (cases CASE11 and CASE13). The APK must hold no
android.permission.INTERNET (the S002 contract), and the running process's groups are read as a
supplementary check. Standard library only.

Usage, from the repository root, with an emulator running and no videos of yours in its library:
  (in frontend/) flutter build apk --release --target-platform android-x64
  uv run --no-project python tests/e2e/s002_android_release.py [--serial emulator-5554] \
      [--evidence prompt-11] [--replace-installed]

On the device this run creates only: the folder /sdcard/Movies/arty_e2e/run-<id>/ with two
synthetic fixtures, and one screen dump in /data/local/tmp, both named after the run. Cleanup
removes exactly those files, one by one, and a folder only when it is empty. The app is installed
only if it is not installed yet (--replace-installed allows replacing it, keeping its data) and
uninstalled only if this run installed it. Without --evidence, the screenshots and the tables go to
the ignored frontend/build/e2e-android/. The screen is read with uiautomator, so the app is used in
English.

Exit codes: 0 navigation, manifest permission, runtime and cleanup all PASS; 1 FAIL; 2 BLOCKED (a
check could not run); 3 LIMITED (a supplementary reading or the cleanup is incomplete).
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APK = ROOT / "frontend/build/app/outputs/flutter-apk/app-release.apk"
FIXTURES = ROOT / "tests/fixtures/video/generated"
CLIPS = ("personal_h264_portrait_12s.mp4", "reference_h264_landscape_15s.mp4")
PACKAGE = "app.arty.arty"
INTERNET = "android.permission.INTERNET"
INET_GROUP = "3003"  # Android puts a process holding INTERNET in this group.
TABS = ("Home", "Analyze", "Training", "Progress", "Profile")
NAVIGATION_CHECKS = 18  # presses and state checks of one complete back_matrix

# Where this script writes on the device. Only names matching these patterns are ever removed.
SHARED_ROOT = "/sdcard/Movies/arty_e2e"
TMP = "/data/local/tmp"
RUN_DIR = re.compile(re.escape(SHARED_ROOT) + r"/run-[0-9a-f]{16}")
OWNED = (
    re.compile(RUN_DIR.pattern + r"/[A-Za-z0-9_][A-Za-z0-9._-]*"),
    re.compile(re.escape(TMP) + r"/arty-e2e-[0-9a-f]{16}-ui\.xml"),
)
FILE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")

PASS, FAIL, BLOCKED, LIMITED = "PASS", "FAIL", "BLOCKED", "LIMITED"
EXIT_CODES = {PASS: 0, FAIL: 1, BLOCKED: 2, LIMITED: 3}
SEVERITY = (FAIL, BLOCKED, LIMITED, PASS)


def combine(*statuses: str) -> str:
    return min(statuses, key=SEVERITY.index)


class DeviceError(RuntimeError):
    """adb failed, timed out, or the device is not what this script may touch."""


class ScreenError(RuntimeError):
    """The expected control never appeared on screen."""


def sdk_root() -> Path:
    home = os.environ.get("ANDROID_HOME")
    return Path(home) if home else Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk"


class Device:
    def __init__(self, serial: str, adb_path: str | None = None, run=subprocess.run):
        self.serial = serial
        self.adb_path = adb_path or str(sdk_root() / "platform-tools/adb")
        self.run = run
        self.ui_dump: str | None = None  # claimed by the run's Workspace

    def adb(self, *args: str, timeout: float = 180) -> bytes:
        try:
            done = self.run(
                [self.adb_path, "-s", self.serial, *args],
                check=True,
                capture_output=True,
                timeout=timeout,
            )
        except (OSError, subprocess.SubprocessError) as error:
            detail = getattr(error, "stderr", b"") or b""
            text = detail.decode("utf-8", "replace").strip()[:200]
            raise DeviceError(f"adb {args[0]} failed: {text or type(error).__name__}") from error
        return done.stdout

    def text(self, *args: str) -> str:
        return self.adb(*args).decode("utf-8", "replace").replace("\r", "")

    def require_emulator(self) -> None:
        if not self.serial.startswith("emulator-"):
            raise DeviceError("emulators only: this installs an app and copies files to the device")
        props = [
            self.text("shell", "getprop", name).strip()
            for name in ("ro.kernel.qemu", "ro.boot.qemu")
        ]
        if "1" not in props:
            raise DeviceError(f"{self.serial} does not report itself as an emulator")

    def is_installed(self, package: str) -> bool:
        listed = self.text("shell", "pm", "list", "packages", package).split()
        return f"package:{package}" in listed

    def exists(self, path: str) -> bool:
        return self.text("shell", f"test -e {path} && echo yes || echo no").strip() == "yes"

    def nodes(self) -> list[dict]:
        if self.ui_dump is None:
            raise DeviceError("no screen dump file is claimed for this run")
        # A failed dump leaves the previous file behind, so our own file is removed first.
        for _ in range(8):
            self.adb("shell", "rm", "-f", self.ui_dump)
            self.adb("shell", "uiautomator", "dump", self.ui_dump)
            data = self.adb("shell", f"cat {self.ui_dump} 2>/dev/null || true")
            if data.startswith(b"<?xml"):
                break
            time.sleep(1)
        else:
            raise DeviceError("uiautomator could not dump the screen")
        found = []
        for node in ET.fromstring(data).iter("node"):  # noqa: S314 - our emulator's dump
            a = node.attrib
            x1, y1, x2, y2 = map(int, re.findall(r"\d+", a["bounds"]))
            found.append(
                {
                    "label": a.get("content-desc") or a.get("text") or "",
                    "on": a.get("selected") == "true" or a.get("checked") == "true",
                    "enabled": a.get("enabled") == "true",
                    "x": (x1 + x2) // 2,
                    "y": (y1 + y2) // 2,
                }
            )
        return found

    def find(self, pattern: str, last: bool = False, timeout: float = 20) -> dict:
        end = time.monotonic() + timeout
        while True:
            hits = [n for n in self.nodes() if re.search(pattern, n["label"])]
            if hits:
                return hits[-1 if last else 0]
            if time.monotonic() > end:
                raise ScreenError(f"not on screen: {pattern}")
            time.sleep(0.7)

    def touch(self, node: dict) -> None:
        self.adb("shell", "input", "tap", str(node["x"]), str(node["y"]))
        time.sleep(1.5)

    def tap(self, pattern: str, last: bool = False) -> None:
        self.touch(self.find(pattern, last))

    def swipe_up(self) -> None:
        self.adb("shell", "input", "swipe", "540", "1800", "540", "900", "400")
        time.sleep(1.2)

    def back(self) -> None:
        self.adb("shell", "input", "keyevent", "KEYCODE_BACK")

    def bottom(self, name: str) -> None:
        """The bottom bar item (Home also has a Profile button higher up)."""
        height = int(re.findall(r"\d+x(\d+)", self.text("shell", "wm", "size"))[-1])
        bar = [n for n in self.nodes() if n["label"] == name and n["y"] > height * 0.9]
        if not bar:
            raise ScreenError(f"no bottom bar item: {name}")
        self.touch(bar[0])

    def where(self) -> str:
        front = self.text("shell", "dumpsys", "activity", "activities")
        resumed = re.search(r"topResumedActivity=ActivityRecord\{\S+ \S+ (\S+?)/", front)
        if resumed is None or resumed[1] != PACKAGE:
            return f"left the app ({resumed[1] if resumed else 'nothing in front'})"
        nodes = self.nodes()
        for node in nodes:
            step = re.match(r"Step (\d) of 3: ([A-Za-z ]+)\.", node["label"])
            if step:
                ready = any(n["label"].startswith("Videos ready") for n in nodes)
                return f"flow step {step[1]}: {step[2]}{' (Videos ready)' if ready else ''}"
        tabs = [n["label"] for n in nodes if n["on"] and n["label"] in TABS]
        return f"tab {tabs[0]}" if len(tabs) == 1 else "unknown screen"


class Workspace:
    """The files one run creates on the device; nothing else is ever removed."""

    def __init__(self, device: Device, run_id: str | None = None):
        run_id = run_id or secrets.token_hex(8)
        if not re.fullmatch(r"[0-9a-f]{16}", run_id):
            raise ValueError("run id must be 16 lowercase hex digits")
        self.device = device
        self.run_dir = f"{SHARED_ROOT}/run-{run_id}"
        self.dump = f"{TMP}/arty-e2e-{run_id}-ui.xml"
        self.files: list[str] = []
        self.made_run_dir = False
        self.made_root = False

    def create(self) -> None:
        if self.device.exists(self.run_dir) or self.device.exists(self.dump):
            raise DeviceError(f"{self.run_dir} or its screen dump already exists: not touching it")
        self.device.adb("shell", "mkdir", "-p", "/sdcard/Movies")
        if not self.device.exists(SHARED_ROOT):
            self.device.adb("shell", "mkdir", SHARED_ROOT)
            self.made_root = True
        self.device.adb("shell", "mkdir", self.run_dir)  # fails if someone else made it
        self.made_run_dir = True
        self.files.append(self.dump)
        self.device.ui_dump = self.dump

    def push(self, local: Path, name: str) -> str:
        if not self.made_run_dir:
            raise DeviceError("the run folder was not created")
        if not FILE_NAME.fullmatch(name):
            raise ValueError(f"unsafe file name: {name!r}")
        target = f"{self.run_dir}/{name}"
        if target in self.files or self.device.exists(target):
            raise DeviceError(f"{target} already exists: not overwriting it")
        self.files.append(target)  # recorded first, so a partial copy is removed too
        self.device.adb("push", str(local), target)
        return target

    def cleanup(self) -> list[str]:
        """Remove what this run created; returns what could not be removed. Safe to call twice."""
        problems: list[str] = []
        for path in list(reversed(self.files)):
            if not any(pattern.fullmatch(path) for pattern in OWNED):
                problems.append(f"not removed, not a path this run may own: {path!r}")
                continue
            try:
                self.device.adb("shell", "rm", "-f", path)
                self.files.remove(path)
            except DeviceError as error:
                problems.append(f"left on the device: {path} ({error})")
        folders = []
        if self.made_run_dir and RUN_DIR.fullmatch(self.run_dir):
            folders.append(self.run_dir)
        if self.made_root:
            folders.append(SHARED_ROOT)
        for folder in folders:
            try:
                self.device.adb("shell", "rmdir", folder)  # refuses a folder that is not empty
            except DeviceError as error:
                # Another run may be using the shared root; anything else is reported.
                if folder == SHARED_ROOT and self._not_empty(folder):
                    continue
                problems.append(f"left on the device: {folder} ({error})")
                continue
            if folder == self.run_dir:
                self.made_run_dir = False
            else:
                self.made_root = False
        return problems

    def _not_empty(self, folder: str) -> bool:
        try:
            return bool(self.device.text("shell", f"ls -A {folder}").strip())
        except DeviceError:
            return False


def make_ready(device: Device) -> None:
    """Both clips through the system picker, then every answer and the consent."""
    device.bottom("Analyze")
    device.tap("Compare with Idol")
    for duration in ("00:12", "00:15"):
        device.tap("^Choose video$")
        device.tap("^I appear|^I have the right")
        device.tap("^Continue$", last=True)
        device.tap(f"duration {duration}")
        device.tap("^Done$")
        device.find("^Replace: " + ("Your" if duration == "00:12" else "Reference"))
    device.tap("^Continue$")
    device.find("^Step 2 of 3")
    for _ in range(20):
        nodes = device.nodes()
        if any(n["label"] == "Continue" and n["enabled"] for n in nodes):
            break
        unanswered = [n for n in nodes if n["label"] == "Yes" and not n["on"]]
        if unanswered:
            device.touch(unanswered[0])
        else:
            device.swipe_up()
    device.tap("^Continue$")
    device.tap("^Right$")
    device.tap("^Yes$")
    device.swipe_up()
    device.tap("^I allow ARTY")
    device.tap("^Prepare for analysis$")
    device.find("^Videos ready")


def back_matrix(device: Device, shot: Callable[[str], None], rows: list[str]) -> None:
    """Appends one PASS/FAIL row per check to ``rows`` (kept even if a later check cannot run)."""

    def check(ok: bool, line: str) -> None:
        rows.append(f"{PASS if ok else FAIL}  {line}")
        print(rows[-1])

    def press(action: str, expected: str, do) -> None:
        before = device.where()
        do()
        time.sleep(1.8)
        after = device.where()
        check(
            after.startswith(expected),
            f"{before} -> {action} -> {after}   (expected: {expected})",
        )

    key = device.back
    shot("01-ready-system-picker-clips")
    press("app bar arrow", "flow step 2", lambda: device.tap("^Back$"))
    press("Continue", "flow step 3: Confirm (Videos ready)", lambda: device.tap("^Continue$"))
    press("Android Back", "flow step 2", key)
    shot("02-back-to-review")
    press("Android Back", "flow step 1", key)
    shot("03-back-to-add-clips-kept")
    press("Android Back", "tab Analyze", key)
    shot("04-back-to-analyze")
    press("Compare with Idol", "flow step 1", lambda: device.tap("Compare with Idol"))
    check(
        not any(n["label"].startswith("Replace:") for n in device.nodes()),
        "the reopened flow holds no clip",
    )
    press("Android Back", "tab Analyze", key)
    press("Android Back", "tab Home", key)
    for tab in TABS[1:]:
        press(f"tap {tab}", f"tab {tab}", lambda tab=tab: device.bottom(tab))
        press("Android Back", "tab Home", key)
    shot("05-home")
    press("Android Back", "left the app", key)


@dataclass
class Manifest:
    status: str
    reason: str
    apk: str
    sha256: str = ""
    package: str = ""
    permissions: list[str] = field(default_factory=list)
    internet: bool | None = None
    listing: str = ""


@dataclass
class Runtime:
    status: str
    reason: str
    pid: str = ""
    groups: list[str] = field(default_factory=list)


def find_aapt2(sdk: Path) -> Path | None:
    def version(path: Path) -> tuple[int, ...]:
        return tuple(int(n) for n in re.findall(r"\d+", path.parent.name))

    found = [p for p in sdk.glob("build-tools/*/aapt2*") if p.name in ("aapt2", "aapt2.exe")]
    return max(found, key=version) if found else None


def parse_permissions(listing: str) -> tuple[str, list[str]]:
    """`aapt2 dump permissions`: the package line, then used and declared permissions."""
    lines = [line.strip() for line in listing.splitlines() if line.strip()]
    if not lines or not re.fullmatch(r"package: \S+", lines[0]):
        raise ValueError("no package line")
    used: list[str] = []
    for line in lines[1:]:
        if line.startswith("uses-permission"):
            match = re.fullmatch(r"uses-permission[\w-]*: name='([^']+)'( \w+='[^']*')*", line)
            if not match:
                raise ValueError(f"unreadable permission line: {line[:80]!r}")
            used.append(match[1])
        elif not line.startswith("permission: "):
            raise ValueError(f"unexpected line: {line[:80]!r}")
    return lines[0].removeprefix("package: "), used


def check_manifest(apk: Path, aapt2: Path | None, run=subprocess.run) -> Manifest:
    name = apk.relative_to(ROOT).as_posix() if apk.is_relative_to(ROOT) else apk.name
    if not apk.is_file():
        return Manifest(BLOCKED, "no release APK to read", name)
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    if aapt2 is None:
        return Manifest(BLOCKED, "aapt2 not found in the Android SDK build-tools", name, digest)
    try:
        done = run(
            [str(aapt2), "dump", "permissions", str(apk)],
            check=True,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return Manifest(BLOCKED, f"aapt2 failed: {type(error).__name__}", name, digest)
    listing = done.stdout.strip()
    try:
        package, permissions = parse_permissions(listing)
    except ValueError as error:
        return Manifest(
            BLOCKED, f"aapt2 output not understood: {error}", name, digest, listing=listing
        )
    facts = Manifest(PASS, "", name, digest, package, permissions, INTERNET in permissions, listing)
    if package != PACKAGE:
        facts.status, facts.reason = FAIL, f"the APK is {package!r}, not {PACKAGE!r}"
    elif facts.internet:
        facts.status, facts.reason = FAIL, f"the release APK holds {INTERNET} (S002 allows none)"
    else:
        facts.reason = f"no {INTERNET}"
    return facts


def check_runtime(device: Device) -> Runtime:
    """Supplementary: a missing inet group is not proof that no traffic is possible."""
    try:
        pid = device.text("shell", f"pidof {PACKAGE} || true").strip()
        if not re.fullmatch(r"\d+", pid):
            return Runtime(LIMITED, f"no single running process ({pid or 'none'})")
        status = device.text("shell", "cat", f"/proc/{pid}/status")
        again = device.text("shell", f"pidof {PACKAGE} || true").strip()
    except DeviceError as error:
        return Runtime(LIMITED, f"could not read the process: {error}")
    if again != pid:
        return Runtime(LIMITED, "the process changed while it was read", pid)
    line = next((row for row in status.splitlines() if row.startswith("Groups:")), None)
    groups = line.split()[1:] if line else []
    if not groups:
        return Runtime(LIMITED, "no group list in /proc status", pid)
    if INET_GROUP in groups:
        return Runtime(
            FAIL, "the process is in the inet group (3003): it can open sockets", pid, groups
        )
    return Runtime(PASS, "not in the inet group (3003)", pid, groups)


def navigation_result(rows: list[str], error: BaseException | None) -> tuple[str, str]:
    passed = sum(r.startswith(PASS) for r in rows)
    counts = f"{passed} PASS, {len(rows) - passed} FAIL"
    if passed < len(rows):
        return FAIL, counts
    if error is not None:
        status = FAIL if isinstance(error, ScreenError) else BLOCKED
        return status, f"{counts}; stopped early: {error}"
    if len(rows) != NAVIGATION_CHECKS:
        return FAIL, f"{counts}; {NAVIGATION_CHECKS} checks expected, {len(rows)} ran"
    return PASS, counts


@dataclass
class Outcome:
    navigation: tuple[str, str] = (BLOCKED, "not run")
    manifest: Manifest | None = None
    runtime: Runtime = field(default_factory=lambda: Runtime(BLOCKED, "not run"))
    cleanup: list[str] = field(default_factory=list)
    stopped: str = ""  # why the device part did not run
    rows: list[str] = field(default_factory=list)

    @property
    def overall(self) -> str:
        manifest = self.manifest.status if self.manifest else BLOCKED
        cleanup = LIMITED if self.cleanup else PASS
        return combine(self.navigation[0], manifest, self.runtime.status, cleanup)


def on_device(
    device: Device,
    outcome: Outcome,
    apk: Path,
    replace_installed: bool,
    shots: Path,
    prefix: str,
    ready: Callable[[Device], None],
    matrix: Callable[[Device, Callable[[str], None], list[str]], None],
) -> None:
    """Install, run the flow and the matrix, and clean up whatever this run created."""
    installed_before = device.is_installed(PACKAGE)
    if installed_before and not replace_installed:
        outcome.stopped = (
            f"{PACKAGE} is already installed; this run would replace it. "
            "Pass --replace-installed to allow that (its data is kept and it stays installed)."
        )
        return

    def shot(label: str) -> None:
        png = device.adb("exec-out", "screencap", "-p")
        (shots / f"{prefix}-release-device-{label}.png").write_bytes(png)

    workspace = Workspace(device)
    error: BaseException | None = None
    installed = False
    try:
        workspace.create()
        device.adb("install", "-r", str(apk), timeout=600)
        installed = True
        for clip in CLIPS:
            workspace.push(FIXTURES / clip, clip)
        scan_media(device)
        device.adb("shell", "am", "force-stop", PACKAGE)
        device.adb("shell", "am", "start", "-W", "-n", f"{PACKAGE}/.MainActivity")
        shots.mkdir(parents=True, exist_ok=True)
        device.find("^Analyze$")
        ready(device)
        outcome.runtime = check_runtime(device)
        matrix(device, shot, outcome.rows)
    except Exception as caught:  # recorded and reported; the cleanup below still runs
        error = caught
        outcome.stopped = f"{type(caught).__name__}: {caught}"
    finally:
        outcome.cleanup = workspace.cleanup()
        try:
            scan_media(device)  # so the picker no longer lists the removed fixtures
        except DeviceError as failed:
            outcome.cleanup.append(f"media library not rescanned ({failed})")
        if installed and not installed_before:
            try:
                device.adb("uninstall", PACKAGE)
            except DeviceError as failed:
                outcome.cleanup.append(f"the app is still installed ({failed})")
    outcome.navigation = navigation_result(outcome.rows, error)


def scan_media(device: Device) -> None:
    device.adb(
        "shell",
        "content call --uri content://media/ --method scan_volume --arg external_primary",
    )


def report(outcome: Outcome, today: str) -> tuple[str, str]:
    """The navigation log and the permission log."""
    manifest = outcome.manifest or Manifest(BLOCKED, "not read", "")
    summary = [
        f"Overall: {outcome.overall}",
        f"Navigation: {outcome.navigation[0]} ({outcome.navigation[1]})",
        f"Manifest permission: {manifest.status} ({manifest.reason})",
        f"Runtime, supplementary: {outcome.runtime.status} ({outcome.runtime.reason})",
        "Cleanup: " + (f"{LIMITED} ({'; '.join(outcome.cleanup)})" if outcome.cleanup else PASS),
    ]
    if outcome.stopped:
        summary.append(f"Stopped: {outcome.stopped}")
    head = (
        f"CASE11 and CASE13 on the release APK, {today}: clips chosen with the Android "
        "system photo picker (synthetic fixtures), the app bar arrow and adb KEYCODE_BACK, "
        "the screen read with uiautomator."
    )
    navigation = "\n".join([head, "", *outcome.rows, "", *summary, ""])
    groups = " ".join(outcome.runtime.groups) or "not read"
    permissions = "\n".join(
        [
            f"Release APK on the emulator, {today}.",
            f"APK: {manifest.apk or '-'} sha256 {manifest.sha256 or '-'} "
            f"package {manifest.package or '-'}",
            "",
            "$ aapt2 dump permissions app-release.apk",
            manifest.listing or "(no output)",
            "",
            f"{INTERNET} in the merged release manifest: "
            + {True: "YES", False: "no", None: "unknown"}[manifest.internet],
            f"Running release process (pid {outcome.runtime.pid or '-'}) groups: {groups}",
            f"Group {INET_GROUP} (inet): "
            + (
                "PRESENT"
                if INET_GROUP in outcome.runtime.groups
                else "absent"
                if outcome.runtime.groups
                else "unknown"
            ),
            "",
            *summary[:4],
            "",
        ]
    )
    return navigation, permissions


def permission_facts(outcome: Outcome) -> dict:
    """The permission evidence as data; None means it could not be read."""
    manifest = outcome.manifest or Manifest(BLOCKED, "not read", "")
    runtime = outcome.runtime
    return {
        "apk": manifest.apk,
        "apk_sha256": manifest.sha256 or None,
        "package_name": manifest.package or None,
        "manifest_read_success": manifest.internet is not None,
        "permissions": manifest.permissions,
        "internet_permission_present": manifest.internet,
        "permission_check_status": manifest.status,
        "diagnostic_reason": manifest.reason,
        "process_running": bool(runtime.pid),
        "process_groups": runtime.groups or None,
        "inet_group_present": INET_GROUP in runtime.groups if runtime.groups else None,
        "runtime_check_status": runtime.status,
        "runtime_reason": runtime.reason,
        "navigation_status": outcome.navigation[0],
        "cleanup_left_behind": outcome.cleanup,
        "overall": outcome.overall,
    }


def run_checks(
    args: argparse.Namespace,
    device: Device,
    *,
    apk: Path = APK,
    aapt2: Path | None = None,
    run=subprocess.run,
    ready: Callable[[Device], None] = make_ready,
    matrix: Callable[[Device, Callable[[str], None], list[str]], None] = back_matrix,
    logs: Path | None = None,
    shots: Path | None = None,
) -> int:
    if args.evidence is None:
        shots = shots or ROOT / "frontend/build/e2e-android"
        logs = logs or ROOT / "frontend/build/e2e-android"
        prefix = name = "run"
    else:
        match = re.fullmatch(r"prompt-(\d{2})", args.evidence)
        if not match:
            raise SystemExit("--evidence must look like prompt-10")
        shots = shots or ROOT / f"tests/evidence/SPEC-002/ui/{args.evidence}/android"
        logs = logs or ROOT / "tests/evidence/SPEC-002/logs"
        prefix, name = f"p{match[1]}", f"prompt{match[1]}"
    outcome = Outcome()
    try:
        device.require_emulator()
        outcome.manifest = check_manifest(apk, aapt2 or find_aapt2(sdk_root()), run)
        if outcome.manifest.status == BLOCKED or outcome.manifest.package != PACKAGE:
            outcome.stopped = "the APK under test could not be used"
        else:
            on_device(device, outcome, apk, args.replace_installed, shots, prefix, ready, matrix)
    except DeviceError as error:
        outcome.stopped = str(error)
    today = datetime.date.today().isoformat()
    navigation, permissions = report(outcome, today)
    logs.mkdir(parents=True, exist_ok=True)
    (logs / f"{name}-android-release-back.txt").write_bytes(navigation.encode("utf-8"))
    (logs / f"{name}-release-permissions.txt").write_bytes(permissions.encode("utf-8"))
    facts = json.dumps(permission_facts(outcome), indent=2) + "\n"
    (logs / f"{name}-release-permissions.json").write_bytes(facts.encode("utf-8"))
    print(navigation.rstrip().rsplit("\n\n", 1)[-1])  # the summary block
    return EXIT_CODES[outcome.overall]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--evidence")
    parser.add_argument("--replace-installed", action="store_true")
    args = parser.parse_args(argv)
    return run_checks(args, Device(args.serial))


if __name__ == "__main__":
    sys.exit(main())
