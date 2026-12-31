"""What an Android build of ARTY really contains: run it on the exact APK that is handed over.

    uv run --no-project python scripts/check_android_apk.py app-debug.apk --engine present
    uv run --no-project python scripts/check_android_apk.py app-release.apk --release

It fails when MediaPipe's usage reports could be sent (ADR-010): datatransport sends only through
a backend that the manifest names, and frontend/android/pose_engine removes the only one. It also
fails when the pose engine is where it should not be (ADR-033), and for a release that is
debuggable or asks for the network. The permissions are printed for the reader.
"""

import argparse
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import NamedTuple

ENGINE_FILE = re.compile(r"lib/[^/]+/lib(arty_yuv|mediapipe\w*)\.so|.*\.task")
ELEMENT = re.compile(r"\s*E: ([\w-]+) ")
NAME = re.compile(r'\s*A: http://schemas\.android\.com/apk/res/android:name\(\w+\)="([^"]*)"')
DEBUGGABLE = re.compile(r"\s*A: \S+:debuggable\(\w+\)=(true|false)")


class Manifest(NamedTuple):
    permissions: list[str]
    backends: list[str]
    debuggable: bool


def read_tree(tree: str) -> Manifest:
    """The facts in the output of `aapt2 dump xmltree --file AndroidManifest.xml`."""
    permissions, backends, debuggable, element = [], [], False, ""
    if "E: manifest" not in tree or "E: application" not in tree:
        raise ValueError("no Android manifest in the output of aapt2")
    for line in tree.splitlines():
        if found := ELEMENT.match(line):
            element = found[1]
        elif found := NAME.match(line):
            if element.startswith("uses-permission"):
                permissions.append(found[1])
            elif element == "meta-data" and found[1].startswith("backend:"):
                backends.append(found[1])
        elif element == "application" and (found := DEBUGGABLE.match(line)):
            debuggable = found[1] == "true"
    return Manifest(permissions, backends, debuggable)


def problems(
    manifest: Manifest, files: list[str], *, engine: str | None = None, release: bool = False
) -> list[str]:
    found = [f"usage reports can be sent: {name}" for name in manifest.backends]
    if release:
        engine = "absent"
        if manifest.debuggable:
            found.append("a release must not be debuggable")
        if "android.permission.INTERNET" in manifest.permissions:
            found.append("a release asks for INTERNET")
    parts = [name for name in files if ENGINE_FILE.fullmatch(name)]
    if engine == "absent" and parts:
        found.append(f"the pose engine is in it: {', '.join(parts[:4])}")
    if engine == "present" and not parts:
        found.append("the pose engine is not in it")
    return found


def aapt2() -> Path:
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    sdk = Path(home) if home else Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk"
    tools = [
        tool
        for tool in (sdk / "build-tools").glob("*/aapt2*")
        if tool.name in ("aapt2", "aapt2.exe")
    ]
    if not tools:
        raise SystemExit("aapt2 not found: set ANDROID_HOME to the Android SDK")
    return max(tools, key=lambda tool: [int(n) for n in re.findall(r"\d+", tool.parent.name)])


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("apk", type=Path)
    parser.add_argument("--engine", choices=("present", "absent"))
    parser.add_argument("--release", action="store_true", help="also: not debuggable, no INTERNET")
    args = parser.parse_args()
    if args.release and args.engine == "present":
        parser.error("a release never contains the pose engine (ADR-033)")
    dump = subprocess.run(
        [str(aapt2()), "dump", "xmltree", "--file", "AndroidManifest.xml", str(args.apk)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    manifest = read_tree(dump.stdout)
    with zipfile.ZipFile(args.apk) as apk:
        found = problems(manifest, apk.namelist(), engine=args.engine, release=args.release)
    print("debuggable:", manifest.debuggable)
    print("permissions:", ", ".join(manifest.permissions) or "none")
    for line in found:
        print("FAIL ", line)
    print("result:", "FAIL" if found else "PASS")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
