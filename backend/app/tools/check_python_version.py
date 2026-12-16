"""Fail when the running interpreter is not the pinned CPython version.

Standard library only, so it runs on a bare CI runner, in any image and on a developer machine:

    python -m app.tools.check_python_version                  # expects ARTY_PYTHON_VERSION or the
                                                              # backend/.python-version file
    python -m app.tools.check_python_version --expect 3.14.11

Exit 0 on a match, 1 on a mismatch or a malformed expectation. Printing the version and carrying
on would turn a wrong interpreter into a green build, so the exit code is the point.
"""

import argparse
import os
import platform
import re
import sys
from pathlib import Path

PIN_FILE = Path(__file__).resolve().parents[2] / ".python-version"
ENVIRONMENT_VARIABLE = "ARTY_PYTHON_VERSION"
_PATCH_VERSION = re.compile(r"\d+\.\d+\.\d+")


def verify_interpreter(*, expected: str, actual: str) -> str | None:
    """Return an error message, or None when ``actual`` is exactly ``expected`` (X.Y.Z)."""
    if _PATCH_VERSION.fullmatch(expected) is None:
        return f"the expected version {expected!r} is not of the form X.Y.Z"
    if actual != expected:
        return f"expected CPython {expected}, running CPython {actual}"
    return None


def expected_version(explicit: str | None) -> str:
    """The expectation: the flag, else the environment (set in the images), else the pin file."""
    if explicit:
        return explicit
    from_environment = os.environ.get(ENVIRONMENT_VARIABLE)
    if from_environment:
        return from_environment
    return PIN_FILE.read_text(encoding="utf-8").strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", help="exact version X.Y.Z (default: environment or pin file)")
    options = parser.parse_args(argv)
    expected = expected_version(options.expect)
    actual = platform.python_version()
    problem = verify_interpreter(expected=expected, actual=actual)
    if problem is not None:
        print(problem, file=sys.stderr)
        return 1
    print(f"CPython {actual} matches the pin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
