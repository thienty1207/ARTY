"""A small engine for runtime gates: run named checks, never stop early, report PASS/FAIL/INFO.

A required check that raises is a FAIL and makes the report not ok. An optional check that raises
is INFO: it records a missing capability the project does not need yet (for example PortAudio)
without failing the gate. An empty list of checks is not ok, because a gate that checked nothing
proves nothing. The report is plain JSON and ``exit_code`` maps it to a process exit status.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, NotRequired, TypedDict

MAX_ERROR_LENGTH = 300

Status = Literal["PASS", "FAIL", "INFO"]


class CheckResult(TypedDict):
    status: Status
    detail: NotRequired[object]
    error: NotRequired[str]


class Report(TypedDict):
    ok: bool
    checks: dict[str, CheckResult]
    summary: dict[str, int]


@dataclass(frozen=True)
class Check:
    name: str
    run: Callable[[], object]
    required: bool = True


def _describe(error: Exception) -> str:
    # The message is kept (truncated) because it names the missing library or failed operation,
    # which is the whole point of a gate. The checks run on synthetic data inside an image, so
    # paths in a message are container paths, not user data.
    return f"{type(error).__name__}: {error}"[:MAX_ERROR_LENGTH]


def run_checks(checks: list[Check]) -> Report:
    results: dict[str, CheckResult] = {}
    summary: dict[str, int] = {"PASS": 0, "FAIL": 0, "INFO": 0}
    for check in checks:
        try:
            results[check.name] = {"status": "PASS", "detail": check.run()}
            summary["PASS"] += 1
        except Exception as error:  # a gate reports every failure instead of stopping at the first
            status: Status = "FAIL" if check.required else "INFO"
            results[check.name] = {"status": status, "error": _describe(error)}
            summary[status] += 1
    return {"ok": bool(checks) and summary["FAIL"] == 0, "checks": results, "summary": summary}


def exit_code(report: Report) -> int:
    return 0 if report["ok"] else 1
