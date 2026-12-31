"""Fetch the pinned libyuv sources into third_party/libyuv/ for the Android pose engine (ADR-028).

Usage, from the repository root:
  uv run --no-project python scripts/prepare_libyuv.py            # fetch if missing, then check
  uv run --no-project python scripts/prepare_libyuv.py --verify-only

Only the pinned commit of the official repository is fetched. The checkout is checked against that
commit, a clean tree, the library version and a SHA-256 over every file the build reads.
third_party/ is git-ignored: libyuv is never committed. It is compiled into the pose spike
(-Party.poseSpike=true) and into debug and profile builds of the trial (-Party.poseTrial=true,
ADR-033), never into a release.
"""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://chromium.googlesource.com/libyuv/libyuv"
# The revision Chromium 158.0.8127.138 pins in its DEPS (committed 2026-10-12). BSD-3-Clause
# (LICENSE), with a patent grant (PATENTS).
COMMIT = "1e2e3a35993609da1d89ac170b907719d555f4b3"
VERSION = 1974
SOURCE_SHA256 = "d19aa17e5822261224eff264979d4e4558658fcb0b0139fb26bab1e2cb366f38"
BUILD_INPUTS = (
    "CMakeLists.txt",
    "CM_linux_packages.cmake",
    "LICENSE",
    "PATENTS",
    "include",
    "source",
    "util",
)


class CheckError(Exception):
    pass


def git(folder: Path, *arguments: str) -> str:
    command = ["git", "-C", str(folder), *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def fetch(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise CheckError(f"{folder.name} exists and is not a checkout: remove it and run again")
    git(folder, "init", "--quiet")
    # The working files must be the repository's bytes, whatever the user's git settings are.
    git(folder, "config", "core.autocrlf", "false")
    git(folder, "config", "core.eol", "lf")
    git(folder, "remote", "add", "origin", REPOSITORY)
    git(folder, "fetch", "--quiet", "--depth", "1", "origin", COMMIT)
    git(folder, "checkout", "--quiet", "--detach", COMMIT)


def digest(folder: Path) -> str:
    names = sorted(git(folder, "ls-files", "-z", "--", *BUILD_INPUTS).split("\0")[:-1])
    total = hashlib.sha256()
    for name in names:
        data = (folder / name).read_bytes()
        total.update(name.encode() + b"\0" + len(data).to_bytes(8, "big") + data)
    return total.hexdigest()


def check(folder: Path) -> str:
    if not (folder / ".git").is_dir():
        raise CheckError("not fetched")
    head = git(folder, "rev-parse", "HEAD").strip()
    if head != COMMIT:
        raise CheckError(f"checked out {head}, expected {COMMIT}")
    if git(folder, "status", "--porcelain", "--untracked-files=all").strip():
        raise CheckError("the checkout has local changes")
    header = (folder / "include" / "libyuv" / "version.h").read_text(encoding="utf-8")
    if f"#define LIBYUV_VERSION {VERSION}" not in header:
        raise CheckError(f"the version is not {VERSION}")
    found = digest(folder)
    if found != SOURCE_SHA256:
        raise CheckError(f"sources sha256 {found}, expected {SOURCE_SHA256}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="download nothing")
    parser.add_argument("--dir", type=Path, help="destination (default third_party/libyuv)")
    args = parser.parse_args()
    folder: Path = args.dir or ROOT / "third_party" / "libyuv"
    try:
        if not args.verify_only and not (folder / ".git").is_dir():
            print(f"fetching libyuv {COMMIT}")
            fetch(folder)
        found = check(folder)
    except subprocess.CalledProcessError as error:
        print(f"FAILED  git: {error.stderr.strip()}")
        return 1
    except (CheckError, OSError) as error:
        print(f"FAILED  libyuv: {error}")
        return 1
    print(f"OK      libyuv {VERSION} {COMMIT}  sources sha256 {found}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
