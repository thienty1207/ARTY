"""Run the browser suite of prompt09_capture.js and report the outcome as an exit code.

Usage, from the repository root, after building frontend/build/web-release and web-debug:
  uv run --no-project python tests/e2e/prompt09_run.py [--parts history] [--evidence prompt-11]

The runner fills the template, serves both builds on 127.0.0.1:8765 and :8766 (it refuses a port
that something else already serves), drives them with playwright-cli in its own browser session and
closes what it opened. The history table is written whether the run passes or not.

Exit codes: 0 every requested part passed; 1 at least one part failed (a failed, missing or
repeated case, or a page error); 2 a part could not be run (playwright-cli, browser, server or
build). Standard library only.
"""

import argparse
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prompt09_capture as capture

ROOT = Path(__file__).resolve().parents[2]
EXIT_PASS, EXIT_FAIL, EXIT_BLOCKED = 0, 1, 2
REPORT_MARK = "ARTY_HISTORY_REPORT "
SERVERS = {8765: ROOT / "frontend/build/web-release", 8766: ROOT / "frontend/build/web-debug"}
# Messages that mean the part never ran, not that the app failed.
INFRASTRUCTURE = re.compile(
    r"is not open, please run open first|Executable doesn't exist|ERR_CONNECTION_REFUSED"
    r"|ECONNREFUSED|Target page, context or browser has been closed|timed out after"
)


@dataclass
class PartResult:
    part: str
    status: str  # PASS, FAIL or BLOCKED
    detail: str
    report: dict | None = None
    lines: list[str] = field(default_factory=list)


def _json_at(text: str, start: int) -> object | None:
    try:
        value, _ = json.JSONDecoder().raw_decode(text, start)
    except ValueError:
        return None
    return value


def table_problems(report: dict) -> list[str]:
    """The runner's own verdict is checked again here: a report that contradicts itself fails."""
    problems: list[str] = []
    table = report.get("table")
    verdict = report.get("verdict") or {}
    if not isinstance(table, list) or not table:
        return ["the report holds no case"]
    ids = [row.get("id") for row in table if isinstance(row, dict)]
    if len(ids) != len(table):
        problems.append("a table row is malformed")
    if len(set(ids)) != len(ids):
        problems.append("a case is recorded more than once")
    if not isinstance(verdict.get("required"), int) or verdict["required"] < 1:
        problems.append("the report names no required cases")
    elif len(set(ids)) != verdict["required"]:
        problems.append(f"{len(set(ids))} cases recorded, {verdict['required']} required")
    bad = [f"{row.get('id')}={row.get('result')}" for row in table if row.get("result") != "PASS"]
    if bad:
        problems.append("not PASS: " + ", ".join(bad))
    if verdict.get("ok") is not True:
        problems.extend(str(f) for f in verdict.get("faults") or ["the verdict is not ok"])
    return problems


def judge(part: str, returncode: int, output: str) -> PartResult:
    """Turn playwright-cli's exit code and --raw output into a status. Nothing defaults to PASS."""
    if part == "history" and REPORT_MARK in output:
        report = _json_at(output, output.index(REPORT_MARK) + len(REPORT_MARK))
        if isinstance(report, dict):
            faults = table_problems(report) or ["the runner threw"]
            return PartResult(part, "FAIL", "; ".join(faults[:6]), report)
    if returncode != 0:
        status = "BLOCKED" if INFRASTRUCTURE.search(output) else "FAIL"
        first = next((line for line in output.splitlines() if line.startswith("Error")), "")
        return PartResult(part, status, first[:400] or f"playwright-cli exited {returncode}")
    result = _json_at(output.lstrip(), 0) if output.lstrip().startswith("{") else None
    if not isinstance(result, dict) or result.get("part") != part:
        return PartResult(part, "BLOCKED", "playwright-cli returned no result for this part")
    if part == "history":
        faults = table_problems(result)
        status = "PASS" if not faults else "FAIL"
        return PartResult(part, status, "; ".join(faults[:6]) or "all cases PASS", result)
    if not result.get("shots") and not result.get("checks"):
        return PartResult(part, "FAIL", "the part finished without a screenshot or a check", result)
    detail = f"{result.get('checks', 0)} checks, {result.get('shots', 0)} screenshots"
    return PartResult(part, "PASS", detail, result)


def exit_code(results: list[PartResult]) -> int:
    if not results or any(r.status == "BLOCKED" for r in results):
        return EXIT_FAIL if any(r.status == "FAIL" for r in results) else EXIT_BLOCKED
    return EXIT_PASS if all(r.status == "PASS" for r in results) else EXIT_FAIL


def history_table(report: dict, today: str) -> str:
    rows = [
        "\t".join(str(row.get(k, "")) for k in ("id", "result", "expected", "actual"))
        for row in report.get("table", [])
    ]
    verdict = report.get("verdict") or {}
    head = (
        f"Browser Back, Forward and reload on the release build, Chromium, {today}. "
        f"Required cases: {verdict.get('required')}. PASS: {verdict.get('passed')}. "
        f"FAIL: {verdict.get('failed')}. Verdict: {'ok' if verdict.get('ok') else 'NOT ok'}."
    )
    faults = [f"fault: {f}" for f in verdict.get("faults", [])]
    return "\n".join([head, "", "id\tresult\texpected\tactual", *rows, "", *faults, ""])


class Servers:
    """http.server on loopback for the two builds; only processes this run started are stopped."""

    def __init__(self) -> None:
        self.started: list[subprocess.Popen] = []

    def __enter__(self) -> Servers:
        for port, folder in SERVERS.items():
            if not (folder / "index.html").is_file():
                raise RuntimeError(f"no build in {folder.relative_to(ROOT).as_posix()}")
            if _answers(port):
                raise RuntimeError(f"port {port} is already in use by another process")
            self.started.append(
                subprocess.Popen(  # noqa: S603 - fixed argument list
                    [
                        sys.executable,
                        "-m",
                        "http.server",
                        str(port),
                        "--bind",
                        "127.0.0.1",
                        "-d",
                        str(folder),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
        for port in SERVERS:
            _wait_for(port)
        return self

    def __exit__(self, *_: object) -> None:
        for server in self.started:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()


def _answers(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _wait_for(port: int, seconds: float = 15) -> None:
    end = time.monotonic() + seconds
    while not _answers(port):
        if time.monotonic() > end:
            raise RuntimeError(f"the server on port {port} did not start")
        time.sleep(0.2)


class Browser:
    """One playwright-cli session, used for every part and closed at the end."""

    def __init__(self, session: str) -> None:
        cli = shutil.which("playwright-cli")
        if cli is None:
            raise RuntimeError("playwright-cli is not on PATH")
        self.base = [cli, f"-s={session}"]

    def run(self, *args: str, timeout: float) -> tuple[int, str]:
        try:
            done = subprocess.run(  # noqa: S603 - fixed argument list
                [*self.base, *args], cwd=ROOT, capture_output=True, timeout=timeout, check=False
            )
        except subprocess.TimeoutExpired:
            return 124, f"Error: playwright-cli timed out after {timeout:.0f} s"
        text = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
        return done.returncode, text

    def __enter__(self) -> Browser:
        code, text = self.run("open", "about:blank", timeout=120)
        if code != 0:
            raise RuntimeError("the browser did not open: " + text.strip()[:300])
        return self

    def __exit__(self, *_: object) -> None:
        self.run("close", timeout=60)


def run_parts(parts: list[str], evidence: str | None, browser: Browser) -> list[PartResult]:
    work = ROOT / "frontend/build/e2e-scripts"
    capture.write_scripts(work, evidence)
    results = []
    for part in parts:
        script = work / f"prompt09_capture_{part}.js"
        code, output = browser.run(
            "--raw", "run-code", f"--filename={script.relative_to(ROOT).as_posix()}", timeout=1500
        )
        result = judge(part, code, output)
        results.append(result)
        print(f"{result.status:7} {part}: {result.detail}", flush=True)
    return results


def write_history(results: list[PartResult], evidence: str | None) -> Path | None:
    report = next((r.report for r in results if r.part == "history" and r.report), None)
    if report is None:
        return None
    if evidence is None:
        target = ROOT / "frontend/build/e2e-logs/browser-history.txt"
    else:
        name = f"prompt{evidence.removeprefix('prompt-')}-browser-history.txt"
        target = ROOT / "tests/evidence/SPEC-002/logs" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(history_table(report, datetime.date.today().isoformat()).encode("utf-8"))
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", default=",".join(capture.PARTS))
    parser.add_argument("--evidence")
    args = parser.parse_args(argv)
    parts = [p for p in args.parts.split(",") if p]
    unknown = [p for p in parts if p not in capture.PARTS]
    if not parts or unknown:
        parser.error(f"parts must be among {', '.join(capture.PARTS)}")
    capture.destination(args.evidence)  # refuses a badly formed --evidence before anything runs
    try:
        with Servers(), Browser(f"arty-e2e-{os.getpid()}") as browser:
            results = run_parts(parts, args.evidence, browser)
    except RuntimeError as error:
        print(f"BLOCKED {error}")
        return EXIT_BLOCKED
    written = write_history(results, args.evidence)
    if written:
        print(f"history table: {written.relative_to(ROOT).as_posix()}")
    code = exit_code(results)
    print({EXIT_PASS: "PASS", EXIT_FAIL: "FAIL", EXIT_BLOCKED: "BLOCKED"}[code])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
