"""The parts of tests/e2e/s003_usage_reports.py that decide, without an emulator."""

import importlib.util
import json
import struct
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "s003_usage_reports", ROOT / "tests" / "e2e" / "s003_usage_reports.py"
)
assert SPEC and SPEC.loader  # noqa: S101 - of this test file
reports = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reports)

NETSTATS = """Xt stats:
  uid=10235 set=DEFAULT
      st=1 rb=9999 rp=1 tb=9999 tp=1 op=0
UID stats:
  ident=[{type=1}] uid=10235 set=DEFAULT tag=0x0
    NetworkStatsHistory: bucketDuration=7200
      st=1798632000 rb=332 rp=6 tb=889 tp=7 op=0
  ident=[{type=1}] uid=102351 set=DEFAULT tag=0x0
      st=1798632000 rb=5 rp=6 tb=5 tp=7 op=0
UID tag stats:
  ident=[{type=1}] uid=10235 set=DEFAULT tag=0x1
      st=1798632000 rb=332 rp=6 tb=889 tp=7 op=0
"""
JOBS = f"""  JOB #u0a235/-678484348: 11ebf61 {reports.PACKAGE}/com.google.Service
    u0a235 tag=*job*r/{reports.PACKAGE}/com.google.Service
  JOB #u0a99/12: 22 com.example.other/com.example.Service
"""


class FakeDevice(reports.Device):
    def __init__(self, text: str) -> None:
        self.text = text

    def run(self, *arguments: str, check: bool = True, timeout: int = 300) -> str:
        return self.text


def hello(name: str) -> bytes:
    """A TLS ClientHello with one other extension before the name."""
    host = name.encode()
    entry = struct.pack(">HBH", len(host) + 3, 0, len(host)) + host
    extensions = struct.pack(">HH", 23, 0) + struct.pack(">HH", 0, len(entry)) + entry
    body = b"\x03\x03" + bytes(32) + b"\x00" + b"\x00\x02\x13\x01" + b"\x01\x00"
    body += struct.pack(">H", len(extensions)) + extensions
    return b"\x16\x03\x01\x00\x00" + b"\x01\x00\x00\x00" + body


def step(name: str, **changes: Any) -> dict[str, Any]:
    quiet = {
        "step": name,
        "network": "on",
        "may_use_the_network": True,
        "events_at_the_end": 0,
        "library_log": {"requests": 0},
        "bytes_of_the_package": 0,
    }
    return {**quiet, **changes}


REPORTING = {"library_log": {"requests": 1}, "bytes_of_the_package": 1181}


class UsageReportsTest(unittest.TestCase):
    def test_only_the_bytes_of_the_package_itself_count(self) -> None:
        self.assertEqual(FakeDevice(NETSTATS).booked_bytes("10235"), 332 + 889)
        with self.assertRaises(RuntimeError):
            FakeDevice("another layout").booked_bytes("10235")

    def test_a_waiting_job_may_have_a_negative_number(self) -> None:
        self.assertEqual(FakeDevice(JOBS).jobs(), ["-678484348"])

    def test_the_name_in_a_client_hello(self) -> None:
        self.assertEqual(reports.server_name(hello(reports.REPORTS_TO)), reports.REPORTS_TO)
        self.assertEqual(reports.server_name(b"GET / HTTP/1.1"), "?")

    def test_silence_counts_only_beside_a_control_that_reports(self) -> None:
        removed = step("removed, clean")
        self.assertEqual(reports.verdict([step("control", **REPORTING), removed]), [])
        self.assertEqual(len(reports.verdict([step("control"), removed])), 1)

    def test_a_build_that_uses_the_network_or_keeps_events_fails(self) -> None:
        control = step("control", **REPORTING)
        for change in (
            {"bytes_of_the_package": 1},
            {"library_log": {"requests": 1}},
            {"events_at_the_end": 6},
            {"may_use_the_network": False},
        ):
            with self.subTest(change):
                self.assertEqual(
                    len(reports.verdict([control, step("removed, clean", **change)])), 1
                )

    def test_the_committed_result_says_what_its_steps_say(self) -> None:
        file = ROOT / "tests/evidence/SPEC-003/privacy/prompt17-usage-reports.json"
        result = json.loads(file.read_text(encoding="utf-8"))
        self.assertEqual(reports.verdict(result["steps"]), result["because"])
        self.assertEqual(result["holds"], not result["because"])


if __name__ == "__main__":
    unittest.main()
