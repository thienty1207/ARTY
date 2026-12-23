"""SPEC-002 on the release APK, driven like a person, on an Android EMULATOR.

The two clips are chosen with the Android system photo picker (no fake picker), then the app bar
arrow and the real Back key walk the app (cases CASE11 and CASE13), and the APK's permissions and
the running process's groups are recorded. Standard library only.

Usage, from the repository root, with an emulator running and no videos of yours in its library:
  (in frontend/) flutter build apk --release --target-platform android-x64
  uv run --no-project python tests/e2e/s002_android_release.py [--serial emulator-5554] \
      [--evidence prompt-10]

It installs the APK and copies two synthetic fixtures to /sdcard/Movies/arty_synthetic, and removes
both again (the app only if it was not installed before). Without --evidence, the screenshots and
the tables go to the ignored frontend/build/e2e-android/. The screen is read with uiautomator, so
the app is used in English.
"""

import argparse
import datetime
import glob
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APK = ROOT / "frontend/build/app/outputs/flutter-apk/app-release.apk"
FIXTURES = ROOT / "tests/fixtures/video/generated"
CLIPS = ("personal_h264_portrait_12s.mp4", "reference_h264_landscape_15s.mp4")
SHARED = "/sdcard/Movies/arty_synthetic"
PACKAGE = "app.arty.arty"
TABS = ("Home", "Analyze", "Training", "Progress", "Profile")
SDK = Path(os.environ.get("ANDROID_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk")


class Device:
    def __init__(self, serial: str):
        self.serial = serial
        self.adb_path = str(SDK / "platform-tools/adb")

    def adb(self, *args: str) -> bytes:
        return subprocess.run(
            [self.adb_path, "-s", self.serial, *args], check=True, capture_output=True
        ).stdout

    def text(self, *args: str) -> str:
        return self.adb(*args).decode("utf-8", "replace").replace("\r", "")

    def nodes(self) -> list[dict]:
        # A failed dump leaves the previous file behind, so it is removed first.
        for _ in range(8):
            self.adb("shell", "rm", "-f", "/sdcard/arty-ui.xml")
            self.adb("shell", "uiautomator", "dump", "/sdcard/arty-ui.xml")
            data = self.adb("shell", "cat /sdcard/arty-ui.xml 2>/dev/null || true")
            if data.startswith(b"<?xml"):
                break
            time.sleep(1)
        else:
            raise RuntimeError("uiautomator could not dump the screen")
        found = []
        for node in ET.fromstring(data).iter("node"):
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
                raise RuntimeError(f"not on screen: {pattern}")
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
        self.touch(next(n for n in self.nodes() if n["label"] == name and n["y"] > height * 0.9))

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


def back_matrix(device: Device, shot) -> list[str]:
    rows: list[str] = []

    def check(ok: bool, line: str) -> None:
        rows.append(f"{'PASS' if ok else 'FAIL'}  {line}")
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
        press(f"tap {tab}", f"tab {tab}", lambda: device.bottom(tab))
        press("Android Back", "tab Home", key)
    shot("05-home")
    press("Android Back", "left the app", key)
    return rows


def permissions(device: Device) -> list[str]:
    aapt2 = sorted(glob.glob(str(SDK / "build-tools/*/aapt2*")))[-1]
    listed = subprocess.run(
        [aapt2, "dump", "permissions", str(APK)], check=True, capture_output=True, text=True
    ).stdout.strip()
    pid = device.text("shell", "pidof", PACKAGE).strip()
    status = device.text("shell", "cat", f"/proc/{pid}/status")
    groups = next(l for l in status.splitlines() if l.startswith("Groups:")).split()[1:]
    internet = "android.permission.INTERNET'" in listed
    return [
        "$ aapt2 dump permissions app-release.apk",
        listed,
        "",
        f"android.permission.INTERNET in the merged release manifest: {'YES' if internet else 'no'}.",
        f"Groups of the running release process (/proc/{pid}/status): {' '.join(groups)}",
        "Group 3003 (inet), which Android requires to open an IP socket: "
        + ("PRESENT" if "3003" in groups else "absent"),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="emulator-5554")
    parser.add_argument("--evidence")
    args = parser.parse_args()
    if not args.serial.startswith("emulator-"):
        raise SystemExit("emulators only: this installs an app and copies files to the device")
    if args.evidence is None:
        shots = logs = ROOT / "frontend/build/e2e-android"
        prefix = "run"
    else:
        match = re.fullmatch(r"prompt-(\d{2})", args.evidence)
        if not match:
            raise SystemExit("--evidence must look like prompt-10")
        shots = ROOT / f"tests/evidence/SPEC-002/ui/{args.evidence}/android"
        logs = ROOT / "tests/evidence/SPEC-002/logs"
        prefix = f"p{match[1]}"
    shots.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    name = f"prompt{prefix[1:]}" if args.evidence else "run"

    device = Device(args.serial)
    installed_before = PACKAGE in device.text("shell", "pm", "list", "packages", PACKAGE)
    device.adb("install", "-r", str(APK))
    try:
        device.adb("shell", "mkdir", "-p", SHARED)
        for clip in CLIPS:
            device.adb("push", str(FIXTURES / clip), f"{SHARED}/{clip}")
        device.adb(
            "shell",
            "content call --uri content://media/ --method scan_volume --arg external_primary",
        )
        device.adb("shell", "am", "force-stop", PACKAGE)
        device.adb("shell", "am", "start", "-W", "-n", f"{PACKAGE}/.MainActivity")

        def shot(label: str) -> None:
            png = device.adb("exec-out", "screencap", "-p")
            (shots / f"{prefix}-release-device-{label}.png").write_bytes(png)

        device.find("^Analyze$")
        make_ready(device)
        facts = permissions(device)
        rows = back_matrix(device, shot)
    finally:
        device.adb("shell", "rm", "-rf", SHARED, "/sdcard/arty-ui.xml")
        if not installed_before:
            device.adb("uninstall", PACKAGE)

    today = datetime.date.today().isoformat()
    passed = sum(r.startswith("PASS") for r in rows)
    summary = f"{passed} PASS, {len(rows) - passed} FAIL"
    head = (
        f"CASE11 and CASE13 on the release APK, {today}: clips chosen with the Android system photo "
        "picker (synthetic fixtures), the app bar arrow and adb KEYCODE_BACK, the screen read with "
        "uiautomator."
    )
    (logs / f"{name}-android-release-back.txt").write_bytes(
        "\n".join([head, "", *rows, "", summary, ""]).encode("utf-8")
    )
    (logs / f"{name}-release-permissions.txt").write_bytes(
        "\n".join([f"Release APK on the emulator, {today}.", "", *facts, ""]).encode("utf-8")
    )
    print(summary)
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
