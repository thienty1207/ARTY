"""The interpreter version is one owner decision (CPython 3.14.11), pinned in four places.

``.python-version`` drives uv, the Dockerfile ``PYTHON_VERSION`` build argument picks the base
image, ``requires-python`` is the compatibility range, and the CI workflow sets ``PYTHON_VERSION``
and ``UV_PYTHON`` for host steps. They must agree, and the interpreter that runs the tests must be
the pinned one, so a CI runner or image on another patch fails loudly
instead of passing on whatever Python it happened to have.
"""

import platform
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from app.tools.check_python_version import verify_interpreter

BACKEND = Path(__file__).resolve().parents[2]
PINNED = (BACKEND / ".python-version").read_text(encoding="utf-8").strip()


def _dockerfile_argument() -> str:
    match = re.search(
        r"^ARG PYTHON_VERSION=(\S+)$", (BACKEND / "Dockerfile").read_text("utf-8"), re.MULTILINE
    )
    assert match is not None, "Dockerfile has no ARG PYTHON_VERSION"
    return match.group(1)


CI_WORKFLOW = BACKEND.parent / ".github" / "workflows" / "ci.yml"


@pytest.mark.skipif(not CI_WORKFLOW.exists(), reason="the CI workflow is not part of this image")
def test_ci_workflow_uses_the_same_pin() -> None:
    text = CI_WORKFLOW.read_text("utf-8")
    for name in ("PYTHON_VERSION", "UV_PYTHON"):
        match = re.search(rf'^\s*{name}:\s*"?([\d.]+)"?\s*$', text, re.MULTILINE)
        assert match is not None, f"ci.yml does not set {name}"
        assert match.group(1) == PINNED, f"ci.yml {name} is {match.group(1)}, pin is {PINNED}"


def test_pin_is_a_full_patch_version() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", PINNED), f".python-version is {PINNED!r}, not X.Y.Z"


def test_dockerfile_and_python_version_file_agree() -> None:
    assert _dockerfile_argument() == PINNED


def test_pin_sits_inside_the_requires_python_range() -> None:
    requires = tomllib.loads((BACKEND / "pyproject.toml").read_text("utf-8"))["project"][
        "requires-python"
    ]
    assert requires == ">=3.14,<3.15"  # compatibility range stays minor-level on purpose
    assert PINNED.startswith("3.14.")


def test_running_interpreter_is_the_pinned_version() -> None:
    assert platform.python_version() == PINNED, (
        f"tests run on CPython {platform.python_version()}, the project pins {PINNED}"
    )


def test_verify_interpreter_accepts_a_match_and_names_both_versions_on_mismatch() -> None:
    assert verify_interpreter(expected="3.14.11", actual="3.14.11") is None
    message = verify_interpreter(expected="3.14.11", actual="3.14.4")
    assert message is not None
    assert "3.14.11" in message
    assert "3.14.4" in message


def test_command_line_exits_non_zero_on_a_mismatch_and_zero_on_a_match() -> None:
    def run(expected: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 (fixed argument list, no untrusted input)
            [sys.executable, "-m", "app.tools.check_python_version", "--expect", expected],
            cwd=BACKEND,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    bad = run("3.14.0" if platform.python_version() != "3.14.0" else "3.14.1")
    assert bad.returncode == 1
    assert "expected" in bad.stderr.lower()
    good = run(platform.python_version())
    assert good.returncode == 0, good.stderr


@pytest.mark.parametrize("bad", ["", "3.14", "3.14.11.1", "v3.14.11"])
def test_verify_interpreter_rejects_a_malformed_expectation(bad: str) -> None:
    message = verify_interpreter(expected=bad, actual="3.14.11")
    assert message is not None
    assert "X.Y.Z" in message
