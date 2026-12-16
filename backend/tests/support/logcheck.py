"""Shared assertions for logging tests: nothing sensitive in any output, enough left to debug."""

import json
import re
from typing import Any

# Windows (``D:\``, also JSON-escaped ``D:\\``) and common Linux absolute prefixes.
_ABSOLUTE_PATH = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:\\|(?<![\w./])/(?:usr|opt|home|Users|root|tmp|var|app|workspace)/"
)


def json_lines(text: str) -> list[dict[str, Any]]:
    """Every line that is a JSON object."""
    found: list[dict[str, Any]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("{"):
            try:
                found.append(json.loads(stripped))
            except json.JSONDecodeError:
                continue
    return found


def non_json_lines(text: str) -> list[str]:
    return [
        line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("{")
    ]


def assert_clean(output: str, fakes: tuple[str, ...] | list[str], *, where: str = "output") -> None:
    """``output`` (stdout and stderr, JSON and plain text) has no ``fakes`` and no machine paths."""
    for fake in fakes:
        assert fake not in output, f"{fake!r} leaked into {where}"
    assert "Traceback (most recent call last)" not in output, f"raw traceback in {where}"
    match = _ABSOLUTE_PATH.search(output)
    if match is not None:
        line_start = output.rfind("\n", 0, match.start()) + 1
        line_end = output.find("\n", match.end())
        offending = output[line_start : line_end if line_end != -1 else None][:300]
        raise AssertionError(f"absolute path leaked into {where}: {offending!r}")
