"""Checks for scripts/agent_usage.py on made-up transcripts, with numbers worked out by hand."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "agent_usage.py"
START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def at(minutes: float) -> str:
    return (START + timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def answer(
    minutes: float,
    name: str,
    *,
    write: int,
    read: int = 0,
    plain: int = 0,
    out: int = 10,
    hour: bool = False,
    model: str = "m1",
) -> dict:
    return {
        "type": "assistant",
        "timestamp": at(minutes),
        "effort": "high",
        "message": {
            "id": name,
            "model": model,
            "content": [{"type": "text", "text": "SECRET-TEXT"}],
            "usage": {
                "input_tokens": plain,
                "cache_creation_input_tokens": write,
                "cache_read_input_tokens": read,
                "output_tokens": out,
                "cache_creation": {
                    "ephemeral_1h_input_tokens": write if hour else 0,
                    "ephemeral_5m_input_tokens": 0 if hour else write,
                },
            },
        },
    }


def compaction(minutes: float) -> dict:
    return {"type": "system", "subtype": "compact_boundary", "timestamp": at(minutes)}


class AgentUsage(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(
        self, records: list[dict], specialist: list[dict] | None = None, tail: str = ""
    ) -> None:
        lines = "\n".join(map(json.dumps, records))
        (self.folder / "abc.jsonl").write_text(lines + "\n" + tail, encoding="utf-8")
        if specialist is not None:
            inner = self.folder / "abc" / "subagents"
            inner.mkdir(parents=True)
            lines = "\n".join(map(json.dumps, specialist))
            (inner / "agent-1.jsonl").write_text(lines, encoding="utf-8")
            about = {"agentType": "arty-qa-engineer", "description": "Check W1"}
            (inner / "agent-1.meta.json").write_text(json.dumps(about), encoding="utf-8")

    def run_script(self, *options: str) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, str(SCRIPT), "--folder", str(self.folder), *options]
        return subprocess.run(  # noqa: S603 - the script under test, no shell
            command, capture_output=True, text=True, encoding="utf-8", check=False
        )

    def usage(self, *options: str) -> dict:
        done = self.run_script("--json", *options)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_new_tokens_are_split_by_cause(self) -> None:
        self.write(
            [
                answer(0, "a", write=30_000, plain=5),  # start
                answer(1, "b", write=2_000, read=30_000),  # grow
                answer(7, "c", write=33_000),  # after 6 minutes the 5-minute cache is gone: idle
                answer(8, "d", write=34_000, model="m2"),  # warm, but nothing was read: other
                compaction(8.5),
                answer(9, "e", write=12_000, read=1_000),  # compact
            ]
        )
        run = self.usage()["runs"][0]
        causes = {key: run[key] for key in ("start", "grow", "idle", "other", "compact")}
        self.assertEqual(
            causes,
            {"start": 30_005, "grow": 2_000, "idle": 33_000, "other": 34_000, "compact": 12_000},
        )
        self.assertEqual((run["new"], run["read"], run["out"]), (111_005, 31_000, 50))
        self.assertEqual((run["requests"], run["peak"], run["minutes"]), (5, 34_000, 9.0))
        self.assertEqual((run["compactions"], run["idle_reloads"]), (1, 1))
        self.assertEqual(run["models"], {"m1 high": 4, "m2 high": 1})
        self.assertEqual(run["cost"], 5 + 138_750 + 3_100 + 250)

    def test_a_one_hour_cache_survives_a_break_of_six_minutes(self) -> None:
        times = ((0, "a", 30_000), (6, "b", 30_500), (70, "c", 31_000))
        self.write([answer(at_, name, write=size, hour=True) for at_, name, size in times])
        run = self.usage()["runs"][0]
        self.assertEqual((run["other"], run["idle"], run["idle_reloads"]), (30_500, 31_000, 1))
        self.assertEqual(run["cost"], 183_000 + 150)

    def test_one_response_on_several_lines_counts_once(self) -> None:
        lines = [answer(0, "a", write=30_000, out=1), answer(0.1, "a", write=30_000, out=400)]
        lines.append(answer(0.2, "b", write=100, read=30_000))
        self.write(lines, tail='{"type": "assist')
        run = self.usage()["runs"][0]
        self.assertEqual((run["requests"], run["new"], run["out"]), (2, 30_100, 410))

    def test_specialists_the_total_and_the_window(self) -> None:
        self.write(
            [
                answer(0, "a", write=1_000),
                answer(1, "b", write=50, read=1_000),
                answer(20, "c", write=70, read=1_050),
            ],
            specialist=[answer(2, "s", write=8_000), answer(3, "t", write=500, read=8_000)],
        )
        whole = self.usage()
        names = [(run["agent"], run["task"]) for run in whole["runs"]]
        self.assertEqual(names, [("orchestrator", "main session"), ("qa-engineer", "Check W1")])
        total = whole["total"]
        self.assertEqual((total["new"], total["requests"], total["peak"]), (9_620, 5, 8_500))
        late = self.usage("--since", at(1))["runs"][0]
        self.assertEqual((late["requests"], late["start"], late["grow"]), (2, 0, 120))
        self.assertEqual(len(self.usage("--since", at(10))["runs"]), 1)
        self.assertEqual(self.usage("--since", at(500)), {"runs": [], "total": {}})

    def test_the_output_holds_no_message_text_and_no_path(self) -> None:
        self.write([answer(0, "a", write=1_000)], specialist=[answer(1, "b", write=1_000)])
        for options in ((), ("--json",)):
            done = self.run_script(*options)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn("SECRET-TEXT", done.stdout)
            self.assertNotIn(self.folder.name, done.stdout)
            self.assertIn("m1 high", done.stdout)

    def test_minutes_run_from_the_first_request_to_the_last_response(self) -> None:
        # A specialist's transcript can open with a message that is hours older than its work.
        stale = {"type": "attachment", "timestamp": at(-700)}
        times = ((0, "a", 0), (1, "b", 1_000), (9, "c", 0), (9.5, "c", 0))
        self.write([stale, *(answer(m, name, write=1_000, read=read) for m, name, read in times)])
        run = self.usage()["runs"][0]
        self.assertEqual((run["minutes"], run["wait"], run["idle_reloads"]), (9.5, 8.0, 1))

    def test_windows_that_touch_add_up(self) -> None:
        times = ((0, "a"), (1, "b"), (2, "c"))
        self.write([answer(minutes, name, write=1_000, read=5_000) for minutes, name in times])
        whole, before, after = (
            self.usage(),
            self.usage("--until", at(1)),
            self.usage("--since", at(1)),
        )
        self.assertEqual(before["total"]["requests"], 1)
        for key in ("requests", "new", "read", "out", "cost"):
            self.assertEqual(before["total"][key] + after["total"][key], whole["total"][key])

    def test_no_transcript_is_an_error(self) -> None:
        done = self.run_script()
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("no transcript", done.stderr)

    def raw(self, records: list[dict], tail: bytes = b"") -> None:
        # Like JSON.stringify, which writes the transcripts: non-ASCII characters stay raw.
        lines = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
        (self.folder / "abc.jsonl").write_bytes(lines.encode("utf-8") + tail)

    def test_a_line_separator_in_message_text_loses_no_response(self) -> None:
        for code in ("\u2028", "\u2029", "\x85"):
            with self.subTest(code=f"U+{ord(code):04X}"):
                second = answer(1, "b", write=900, read=1_000)
                second["message"]["content"][0]["text"] = f"one{code}two"
                self.raw([answer(0, "a", write=1_000), second])
                run = self.usage()["runs"][0]
                self.assertEqual((run["requests"], run["new"]), (2, 1_900))

    def test_a_damaged_line_in_the_middle_is_not_silent(self) -> None:
        cut = json.dumps(answer(1, "b", write=900, read=1_000))[:60]
        last = json.dumps(answer(2, "c", write=10, read=1_900))
        self.raw([answer(0, "a", write=1_000)], tail=f"{cut}\n{last}\n".encode())
        done = self.run_script("--json")
        self.assertTrue(done.returncode != 0 or done.stderr, "a response was dropped silently")

    def test_a_last_line_cut_inside_a_character_is_skipped(self) -> None:
        second = answer(1, "b", write=900, read=1_000)
        second["message"]["content"][0]["text"] = "\u1ec3"
        line = json.dumps(second, ensure_ascii=False).encode("utf-8")
        cut = line[: line.index("\u1ec3".encode()) + 1]
        self.raw([answer(0, "a", write=1_000)], tail=cut)
        self.assertEqual(self.usage()["runs"][0]["requests"], 1)

    def test_a_damaged_meta_file_shows_no_traceback(self) -> None:
        self.write([answer(0, "a", write=1_000)], specialist=[answer(1, "b", write=1_000)])
        meta = self.folder / "abc" / "subagents" / "agent-1.meta.json"
        meta.write_text('{"agentType": "arty-qa', encoding="utf-8")
        done = self.run_script()
        # A traceback prints absolute paths, which can hold the account name.
        self.assertNotIn("Traceback", done.stderr)

    def test_mixed_cache_writes_are_priced_by_their_lifetime(self) -> None:
        mixed = answer(0, "a", write=101_000, out=10)
        created = mixed["message"]["usage"]["cache_creation"]
        created["ephemeral_1h_input_tokens"] = 1_000
        created["ephemeral_5m_input_tokens"] = 100_000
        self.write([mixed])
        self.assertEqual(self.usage()["runs"][0]["cost"], 125_000 + 2_000 + 50)

    def test_the_first_request_is_the_earliest_one(self) -> None:
        early = answer(0, "a", write=30_000)
        later = answer(10, "b", write=2_000, read=30_000)
        self.write([later, early])
        run = self.usage()["runs"][0]
        self.assertEqual((run["start"], run["grow"], run["other"]), (30_000, 2_000, 0))


if __name__ == "__main__":
    unittest.main()
