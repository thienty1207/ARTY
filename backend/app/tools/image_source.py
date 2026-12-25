"""Hash the source files a backend image should contain, and compare two snapshots.

A lockfile check proves the *dependencies* in an image are right; it says nothing about the
*application source*. An image built before a fix keeps the old files while ``uv.lock`` still
matches. This module is standard library only and has no imports from ``app``, so the host script
``scripts/verify_image_source.py`` can send this very file into any image (even a stale one that
lacks it) and hash what is really there, then compare with the working tree.

Which paths each Dockerfile target copies (see ``backend/Dockerfile``):

* ``api``    - ``alembic.ini``, ``app/``, ``migrations/``
* ``worker`` - ``app/``
* ``dev``    - everything in ``backend/`` that ``.dockerignore`` does not exclude

Line endings are normalised (CRLF to LF) for text files so a Windows checkout and a Linux image
compare equal, and files that differ only by line endings are listed separately.
"""

import hashlib
import json
import sys
from collections.abc import Mapping
from pathlib import Path

TARGETS: dict[str, tuple[str, ...]] = {
    "api": ("alembic.ini", "app", "migrations"),
    "worker": ("app",),
    "dev": (".",),
}
# What backend/.dockerignore keeps out, at every depth (tests/harness/test_dockerignore.py).
EXCLUDED_DIRS = {
    ".hypothesis", ".mypy_cache", ".pyright", ".pytest_cache", ".ruff_cache", ".venv",
    "__pycache__", "htmlcov",
}  # fmt: skip
# These names and those of is_runtime_file exclude a folder too, as `**/.env.*` does in Docker.
EXCLUDED_NAMES = {".coverage", ".env", "coverage.json", "coverage.lcov", "coverage.xml"}

# Set by `LABEL` in the final stage of each target in backend/Dockerfile. Source hashes cannot tell
# a smaller target from a bigger one (they only read the directories of the requested target), so
# an image also has to name the target it was built for. Repository tags are never trusted.
TARGET_LABEL = "io.arty.image-target"


def is_runtime_file(relative: Path) -> bool:
    """False for caches and local files that the image build also excludes."""
    return not any(
        name in EXCLUDED_DIRS
        or name in EXCLUDED_NAMES
        or name.endswith((".pyc", ".log"))
        or name.startswith((".env.", ".coverage."))
        for name in relative.parts
    )


def _digests(path: Path) -> tuple[str, str]:
    data = path.read_bytes()
    raw = hashlib.sha256(data).hexdigest()
    is_text = b"\x00" not in data[:8000]
    normalised = hashlib.sha256(data.replace(b"\r\n", b"\n") if is_text else data).hexdigest()
    return normalised, raw


def snapshot(root: Path, target: str) -> dict[str, list[str]]:
    """Map of POSIX relative path -> [normalised sha256, raw sha256] for the target's files."""
    files: dict[str, list[str]] = {}
    for entry in TARGETS[target]:
        base = root / entry
        candidates = [base] if base.is_file() else sorted(base.rglob("*")) if base.is_dir() else []
        for path in candidates:
            if path.is_file() and is_runtime_file(path.relative_to(root)):
                normalised, raw = _digests(path)
                files[path.relative_to(root).as_posix()] = [normalised, raw]
    return files


def compare(expected: dict[str, list[str]], actual: dict[str, list[str]]) -> dict[str, object]:
    """Report missing, unexpected and changed files. ``ok`` needs a non-empty, identical set."""
    missing = sorted(set(expected) - set(actual))
    unexpected = sorted(set(actual) - set(expected))
    shared = sorted(set(expected) & set(actual))
    changed = [name for name in shared if expected[name][0] != actual[name][0]]
    eol_only = [
        name
        for name in shared
        if expected[name][0] == actual[name][0] and expected[name][1] != actual[name][1]
    ]
    return {
        "expected_files": len(expected),
        "image_files": len(actual),
        "missing": missing,
        "unexpected": unexpected,
        "changed": changed,
        "eol_only": eol_only,
        "ok": bool(expected) and bool(actual) and not (missing or unexpected or changed),
    }


def check_target(expected: str, labels: Mapping[str, str] | None) -> dict[str, object]:
    """Does the image name the target it is checked as? Independent of any file hash.

    ``failure`` is ``None``, ``"target-missing"`` (an image from before the label existed, or
    none at all; never a pass) or ``"target-mismatch"`` (the label names another target).
    """
    actual = (labels or {}).get(TARGET_LABEL) or None
    failure = (
        None if actual == expected else ("target-missing" if actual is None else "target-mismatch")
    )
    return {"ok": failure is None, "failure": failure, "expected": expected, "actual": actual}


if __name__ == "__main__":
    # Used inside the image: python - <target> [root] < image_source.py
    chosen = sys.argv[1]
    print(json.dumps(snapshot(Path(sys.argv[2] if len(sys.argv) > 2 else "/app"), chosen)))
