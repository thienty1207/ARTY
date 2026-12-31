"""Release smoke for SPEC-001 (T06): the debug-only preview must not exist in a release web build.

Usage (after `flutter build web --release --output build/web-release`, and optionally a
debug build):
    python scripts/check_release_build.py --release frontend/build/web-release \
        [--debug frontend/build/web-debug]

Standard library only. Exit code 0 only if every check passes.

What it proves, and what it does not:
- It scans every text file of the release bundle for string literals that exist only in debug
  code. Dart tree-shakes
  code behind `kPreviewEnabled` (= kDebugMode), so a release bundle must contain none of them.
- A positive control (a product string that must be present) shows the scan reads real
  compiled code.
- With --debug it also shows each marker IS found in a debug build, so a marker that is never
  emitted cannot pass.
- It does not drive a browser; the browser check (no toolbar, gallery route is "not found") is
  recorded separately.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# String literals that appear only in debug-only code (frontend/lib/features/preview,
# preview_config).
DEBUG_ONLY_MARKERS = (
    "VELOCITY",  # mock Home promotion
    "/__preview/",  # gallery, probe and state routes
    "SYNTHETIC-DEMO",  # demo data
    "Preview gallery",  # gallery title
    "Show preview toolbar",  # toolbar button
    "Device Preview is not active",  # toolbar fallback text
    "State probe",  # hot reload probe screen
    "No LAN address was passed",  # gallery LAN card
    "DevicePreview",  # package symbols and messages
    "device_preview",  # package name in assets and messages
    "preview-session",  # S002 synthetic Video Input session id (video_input_scenarios)
    "Video input (SPEC-002)",  # S002 gallery section
    "Tap yourself in the video",  # S003 screens that wait for the owner's approval
    "Try measuring (trial)",  # S003 the way into the trial (ADR-033)
    "Weak-foot finishing",  # sample training session
    "Cone weave at pace",  # sample drill
    "Sample Player",  # sample profile
    "Central midfielder",  # sample profile position
)
# Product strings that must survive in release: a bundle without them proves nothing.
POSITIVE_CONTROLS = ("Analyze technique", "Compare with Idol", "Your training starts here")
TEXT_SUFFIXES = {".js", ".html", ".json", ".map", ".txt", ".css", ".wasm"}


def read_bundle(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            files[str(path.relative_to(root)).replace("\\", "/")] = path.read_bytes().decode(
                "utf-8", "replace"
            )
    return files


def find(files: dict[str, str], needle: str) -> list[str]:
    return [name for name, text in files.items() if needle in text]


def main() -> int:
    # Markers include Vietnamese text; a redirected Windows console would otherwise use cp1252.
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--debug", type=Path)
    args = parser.parse_args()

    failures = 0

    def check(ok: bool, text: str) -> None:
        nonlocal failures
        print(("PASS  " if ok else "FAIL  ") + text)
        failures += 0 if ok else 1

    if not (args.release / "main.dart.js").is_file():
        print(
            f"FAIL  {args.release / 'main.dart.js'} not found: "
            "build with `flutter build web --release` first"
        )
        return 1
    release = read_bundle(args.release)
    total = sum(len(t) for t in release.values())
    print(
        f"release bundle: {len(release)} text files, {total} characters, from {args.release.name}"
    )
    for control in POSITIVE_CONTROLS:
        check(bool(find(release, control)), f"positive control present in release: {control!r}")
    for marker in DEBUG_ONLY_MARKERS:
        hits = find(release, marker)
        check(not hits, f"release has no {marker!r}" + (f" (found in {hits})" if hits else ""))

    if args.debug:
        debug = read_bundle(args.debug)
        print(f"debug bundle: {len(debug)} text files, from {args.debug.name}")
        for marker in DEBUG_ONLY_MARKERS:
            check(
                bool(find(debug, marker)),
                f"debug build contains {marker!r} (so the scan can see it)",
            )

    print("\nresult:", "ALL CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
