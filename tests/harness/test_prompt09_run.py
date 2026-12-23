"""The browser suite's runner (tests/e2e/prompt09_run.py) never turns a failure into exit code 0.

No browser is needed: the functions that judge playwright-cli's output are fed made-up outputs.
  uv run --no-project python -m unittest discover -s tests/harness
"""

import contextlib
import io
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/e2e"))
import prompt09_run as run  # noqa: E402  # pyright: ignore[reportMissingImports]


def report(*results: str, required: int | None = None, ok: bool | None = None) -> dict:
    table = [
        {"id": f"CASE{i:02}", "result": result, "expected": "e", "actual": "a"}
        for i, result in enumerate(results, 1)
    ]
    passed = sum(r == "PASS" for r in results)
    good = passed == len(results) if ok is None else ok
    verdict = {
        "ok": good,
        "required": len(results) if required is None else required,
        "passed": passed,
        "failed": len(results) - passed,
        "faults": [] if good else ["something failed"],
    }
    return {"part": "history", "verdict": verdict, "table": table, "shots": 1}


def threw(value: dict) -> str:
    return "### Error\nError: ARTY_HISTORY_REPORT " + json.dumps(value) + "\n"


class JudgeHistory(unittest.TestCase):
    def test_all_pass_is_pass(self):
        result = run.judge("history", 0, json.dumps(report("PASS", "PASS")))
        self.assertEqual(result.status, "PASS")

    def test_a_thrown_report_fails_and_keeps_every_row(self):
        result = run.judge("history", 1, threw(report("PASS", "FAIL")))
        self.assertEqual(result.status, "FAIL")
        self.assertEqual(len(result.report["table"]), 2)

    def test_exit_zero_with_a_failing_row_is_still_a_failure(self):
        # The old runner returned normally with FAIL rows: exit 0 must not be read as success.
        value = report("PASS", "FAIL", ok=True)
        self.assertEqual(run.judge("history", 0, json.dumps(value)).status, "FAIL")

    def test_contradictions_in_the_report_fail(self):
        duplicated = report("PASS", "PASS")
        duplicated["table"][1]["id"] = "CASE01"
        cases = {
            "duplicate": duplicated,
            "fewer cases than required": report("PASS", required=2),
            "no required count": report("PASS", required=0),
            "empty table": report(),
            "verdict not ok": report("PASS", ok=False),
        }
        for name, value in cases.items():
            with self.subTest(name):
                self.assertEqual(run.judge("history", 0, json.dumps(value)).status, "FAIL")

    def test_no_result_is_blocked_never_pass(self):
        for name, output in {
            "empty": "",
            "not json": "done",
            "another part": json.dumps({"part": "flows", "shots": 1}),
        }.items():
            with self.subTest(name):
                self.assertEqual(run.judge("history", 0, output).status, "BLOCKED")

    def test_an_error_without_a_report_fails_and_infrastructure_errors_block(self):
        crashed = run.judge("history", 1, "### Error\nError: page problems: boom\n")
        self.assertEqual(crashed.status, "FAIL")
        closed = run.judge("history", 1, "The browser 'x' is not open, please run open first")
        self.assertEqual(closed.status, "BLOCKED")
        refused = run.judge("flows", 1, "### Error\nError: page.goto: net::ERR_CONNECTION_REFUSED")
        self.assertEqual(refused.status, "BLOCKED")
        self.assertEqual(
            run.judge("history", 124, "Error: playwright-cli timed out after 1 s").status, "BLOCKED"
        )


class JudgeOtherParts(unittest.TestCase):
    def test_other_parts_need_their_own_result(self):
        good = json.dumps({"part": "flows", "shots": 3, "checks": 9})
        self.assertEqual(run.judge("flows", 0, good).status, "PASS")
        nothing = json.dumps({"part": "flows", "shots": 0, "checks": 0})
        self.assertEqual(run.judge("flows", 0, nothing).status, "FAIL")
        self.assertEqual(run.judge("flows", 1, "### Error\nError: not on the page").status, "FAIL")


class ExitCode(unittest.TestCase):
    def codes(self, *statuses: str) -> int:
        return run.exit_code([run.PartResult("p", s, "") for s in statuses])

    def test_exit_codes(self):
        self.assertEqual(self.codes("PASS", "PASS"), 0)
        self.assertEqual(self.codes("PASS", "FAIL"), 1)
        self.assertEqual(self.codes("PASS", "BLOCKED"), 2)
        self.assertEqual(self.codes("FAIL", "BLOCKED"), 1)
        self.assertEqual(self.codes(), 2)


class Evidence(unittest.TestCase):
    def test_the_table_keeps_failed_cases_and_faults(self):
        value = report("PASS", "FAIL")
        text = run.history_table(value, "2026-12-23")
        self.assertIn("CASE02\tFAIL", text)
        self.assertIn("Verdict: NOT ok", text)
        self.assertIn("fault: something failed", text)

    def test_a_failing_run_still_writes_its_table(self):
        failed = [run.judge("history", 1, threw(report("FAIL")))]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(run, "ROOT", Path(folder)):
            written = run.write_history(failed, None)
            self.assertIn("FAIL", written.read_text(encoding="utf-8"))


class Infrastructure(unittest.TestCase):
    def test_a_busy_port_blocks_before_anything_runs(self):
        with tempfile.TemporaryDirectory() as folder, socket.socket() as other:
            (Path(folder) / "index.html").write_text("x", encoding="utf-8")
            other.bind(("127.0.0.1", 0))
            other.listen()
            busy = {other.getsockname()[1]: Path(folder)}
            with (
                mock.patch.dict(run.SERVERS, busy, clear=True),
                self.assertRaisesRegex(RuntimeError, "already in use"),
                run.Servers(),
            ):
                self.fail("the servers started")

    def test_main_is_blocked_without_a_build(self):
        with (
            mock.patch.dict(run.SERVERS, {1: ROOT / "frontend/no-such-build"}, clear=True),
            contextlib.redirect_stdout(io.StringIO()) as out,
        ):
            self.assertEqual(run.main(["--parts", "history"]), run.EXIT_BLOCKED)
        self.assertIn("BLOCKED no build", out.getvalue())


if __name__ == "__main__":
    unittest.main()
