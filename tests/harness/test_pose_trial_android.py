"""tests/e2e/pose_trial_android.py: the parts that decide. A run is not called passed without its
evidence, frames are counted from the file, and no folder of the user stays in a log. No device.

  uv run --no-project python -m unittest discover -s tests/harness
"""

import hashlib
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/e2e"))
import pose_trial_android as runner  # noqa: E402  # pyright: ignore[reportMissingImports]


def box(kind: bytes, *content: bytes) -> bytes:
    body = b"".join(content)
    return struct.pack(">I4s", 8 + len(body), kind) + body


def track(handler: bytes, samples: int) -> bytes:
    hdlr = box(b"hdlr", bytes(8), handler, bytes(13))
    stsz = box(b"stsz", struct.pack(">III", 0, 100, samples))
    return box(b"trak", box(b"mdia", hdlr, box(b"minf", box(b"stbl", stsz))))


def movie(*tracks: bytes) -> bytes:
    return box(b"ftyp", b"isom") + box(b"mdat", bytes(32)) + box(b"moov", *tracks)


class Frames(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.clip = Path(self.folder.name) / "clip.mp4"

    def test_counts_the_video_track_not_the_sound_before_it(self):
        self.clip.write_bytes(movie(track(b"soun", 999), track(b"vide", 240)))
        self.assertEqual(runner.mp4_video_frames(self.clip), 240)

    def test_refuses_a_file_it_cannot_count(self):
        for data in (b"", b"not a video at all", movie(track(b"soun", 9)), movie()[:-4]):
            with self.subTest(data=data[:12]):
                self.clip.write_bytes(data)
                with self.assertRaises(ValueError):
                    runner.mp4_video_frames(self.clip)

    def test_a_clip_that_no_longer_matches_its_facts_is_refused(self):
        data = movie(track(b"vide", 3))
        self.clip.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        facts = self.clip.with_suffix(".facts.json")
        facts.write_text(json.dumps({"frames": 3, "sha256": digest}))
        self.assertEqual(runner.facts_of(self.clip)["frames"], 3)
        for wrong in ({"frames": 4, "sha256": digest}, {"frames": 3, "sha256": "0" * 64}):
            with self.subTest(wrong=wrong["frames"]):
                facts.write_text(json.dumps(wrong))
                with self.assertRaises(ValueError):
                    runner.facts_of(self.clip)

    def test_every_registered_fixture_on_this_machine_is_counted_as_its_facts_say(self):
        folder = ROOT / "tests/fixtures/pose/generated"
        clips = [c for c in folder.glob("*.mp4") if c.with_suffix(".facts.json").exists()]
        if not clips:
            self.skipTest("the generated fixtures are not on this machine")
        for clip in clips:
            with self.subTest(clip=clip.name):
                self.assertTrue(runner.facts_of(clip)["registered"])


class Verdict(unittest.TestCase):
    def passed(self):
        return {
            "test": "function",
            "build_mode": "debug",
            "cases": {name: {"passed": True} for name in runner.CASES},
        }

    def measured(self):
        return {
            "test": "benchmark",
            "build_mode": "profile",
            "complete": True,
            "runs": [{}],
            "failures": [],
        }

    def test_complete_runs_pass(self):
        self.assertEqual(runner.problems("function", self.passed(), 0, runner.PICTURES), [])
        self.assertEqual(runner.problems("benchmark", self.measured(), 0, []), [])

    def test_a_run_without_its_evidence_does_not_pass(self):
        pictures = runner.PICTURES
        missing_case = self.passed()
        del missing_case["cases"]["consent"]
        unfinished_case = self.passed()
        unfinished_case["cases"]["far"] = {}
        other_build = self.passed() | {"build_mode": "profile"}
        for name, report, code, seen in [
            ("drive failed", self.passed(), 1, pictures),
            ("no report", None, 0, pictures),
            ("a case did not run", missing_case, 0, pictures),
            ("a case without passed", unfinished_case, 0, pictures),
            ("another build", other_build, 0, pictures),
            ("another test", self.measured(), 0, pictures),
            ("a picture missing", self.passed(), 0, pictures[1:]),
        ]:
            with self.subTest(name):
                self.assertTrue(runner.problems("function", report, code, seen))

    def test_a_choice_of_cases_asks_for_those_and_their_pictures_only(self):
        report = self.passed()
        report["cases"] = {"main": {"passed": True}}
        pictures = [p for p in runner.PICTURES if p.startswith("p18-main-")]
        self.assertEqual(runner.problems("function", report, 0, pictures, ["main"]), [])
        self.assertTrue(runner.problems("function", report, 0, pictures[1:], ["main"]))
        self.assertTrue(runner.problems("function", report, 0, pictures, ["main", "far"]))
        self.assertTrue(runner.problems("function", report, 0, pictures))

    def test_a_measurement_that_is_not_whole_does_not_pass(self):
        for name, change, seen in [
            ("unfinished", {"complete": False}, []),
            ("nothing measured", {"runs": []}, []),
            ("a failure inside", {"failures": ["a session is left open"]}, []),
            ("a picture of a real person", {}, ["p18-main-home"]),
        ]:
            with self.subTest(name):
                self.assertTrue(runner.problems("benchmark", self.measured() | change, 0, seen))

    def test_every_case_of_the_dart_test_is_one_the_runner_asks_for(self):
        source = (ROOT / "frontend/integration_test/pose_trial_test.dart").read_text("utf-8")
        names = [part.split(":")[0] for part in source.split("trialCase('")[1:]]
        # `pair` is a test of its own, from another build.
        self.assertEqual(sorted(names), sorted([*runner.CASES, "pair"]))

    def test_two_videos_pass_only_with_their_time(self):
        timed = {"passed": True, "answer_to_result_ms": 1}
        report = {"test": "pair", "build_mode": "profile", "cases": {"pair": timed}}
        self.assertEqual(runner.problems("pair", report, 0, [], ["pair"]), [])
        for name, change, code in [
            ("drive failed", {}, 1),
            ("the debug build", {"build_mode": "debug"}, 0),
            ("no time", {"cases": {"pair": {"passed": True}}}, 0),
            ("did not pass", {"cases": {"pair": timed | {"passed": False}}}, 0),
            ("did not run", {"cases": {}}, 0),
        ]:
            with self.subTest(name):
                self.assertTrue(runner.problems("pair", report | change, code, [], ["pair"]))


class Clips(unittest.TestCase):
    def test_a_missing_clip_stops_the_run(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(FileNotFoundError):
            runner.find_clips(["rendered_run_a.mp4"], [Path(folder)])

    def test_the_measurement_takes_the_named_clips_only(self):
        self.assertEqual(len(runner.TESTS["benchmark"][2]), 16)
        self.assertEqual(runner.TESTS["function"][2], runner.RENDERED)
        self.assertIn(runner.CANCEL_CLIP, runner.TESTS["benchmark"][2])


class Scrub(unittest.TestCase):
    def test_no_folder_of_the_user_stays_however_its_slashes_lean(self):
        home = "C:\\Users\\somebody"
        text = (
            f"{home}\\work\\a | C:/Users/somebody/work/b | "
            '{"path": "C:\\\\Users\\\\somebody\\\\c"}'
        )
        clean = runner.scrub(text, {home: "<home>"})
        self.assertNotIn("somebody", clean)
        self.assertEqual(clean.count("<home>"), 3)

    def test_the_inner_folder_is_named_before_the_outer_one(self):
        hidden = {"D:\\u": "<home>", "D:\\u\\repo": "<repo>"}
        self.assertEqual(runner.scrub("D:\\u\\repo\\x", hidden), "<repo>\\x")


if __name__ == "__main__":
    unittest.main()
