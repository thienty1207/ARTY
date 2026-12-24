"""scripts/spike_bench.py must not report success for an incomplete or broken benchmark (W13).

No emulator: the result folders are written by hand in the layout the instrumentation test pulls.
"""

import argparse
import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "spike_bench.py"
spec = importlib.util.spec_from_file_location("spike_bench", SCRIPT)
assert spec is not None and spec.loader is not None
bench = importlib.util.module_from_spec(spec)
sys.modules["spike_bench"] = bench
spec.loader.exec_module(bench)

CLIP = "real_punt.mp4"
STAGES = (
    "total_ms", "open_ms", "model_init_ms", "decode_ms", "preprocess_ms", "copy_ms",
    "rotate_ms", "convert_ms", "bitmap_ms", "inference_ms", "landmark_ms", "serialize_ms",
    "first_inference_ms", "warm_inference_median_ms", "warm_inference_p95_ms",
    "pss_peak_kb", "pss_before_kb", "pss_after_kb", "native_heap_peak_kb",
    "java_heap_peak_kb", "graphics_peak_kb", "vm_hwm_kb", "gc_count", "gc_time_ms",
    "allocated_bytes",
)  # fmt: skip


def timings(converter: str) -> dict:
    values: dict = {stage: 10.0 for stage in STAGES}
    values.update(frames=97, converter_used=converter, converter_fallback_frames=0)
    return values


def legacy_run(converter: str, model: str, kind: str, clip: str = CLIP) -> dict:
    return {
        "clip": clip,
        "model": model,
        "kind": kind,
        "outcome": "ok",
        "wall_ms": 100.0,
        "timings": timings(converter),
    }


def write_report(folder: Path, converter: str, runs: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "bench.json").write_text(
        json.dumps({"converter": converter, "runs": runs}), encoding="utf-8"
    )


def summarise(out: Path) -> tuple[int, str]:
    """The command as it is run, so that its exit code is what a caller sees."""
    stream = io.StringIO()
    argv = ["spike_bench.py", "--summarise", str(out)]
    with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
        previous, sys.argv = sys.argv, argv
        try:
            code = bench.main()
        except SystemExit as error:
            code = error.code if isinstance(error.code, int) else 1
        finally:
            sys.argv = previous
    return code, stream.getvalue()


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.out = Path(tempfile.mkdtemp(prefix="arty-bench-test-"))
        self.addCleanup(shutil.rmtree, self.out, ignore_errors=True)


class LegacyFolders(Base):
    """Folders without a plan (Prompt 12 and before) can never be a verified pass."""

    def test_an_empty_folder_is_not_a_pass(self) -> None:
        code, output = summarise(self.out)
        self.assertNotEqual(code, 0, output)

    def test_one_run_without_timings_is_not_a_pass(self) -> None:
        run = legacy_run("kotlin", "lite", "single")
        del run["timings"]
        write_report(self.out / "release-kotlin-1", "kotlin", [run])
        code, output = summarise(self.out)
        self.assertNotEqual(code, 0, output)

    def test_a_missing_converter_is_not_a_pass(self) -> None:
        for number in (1, 2, 3):
            write_report(
                self.out / f"release-kotlin-{number}",
                "kotlin",
                [legacy_run("kotlin", "lite", "single")],
            )
        code, output = summarise(self.out)
        self.assertNotEqual(code, 0, output)

    def test_a_timing_that_is_not_a_number_is_not_a_pass(self) -> None:
        for converter in ("kotlin", "libyuv"):
            run = legacy_run(converter, "lite", "single")
            run["timings"]["inference_ms"] = float("nan")
            write_report(self.out / f"release-{converter}-1", converter, [run])
        code, output = summarise(self.out)
        self.assertNotEqual(code, 0, output)

    def test_a_negative_timing_is_not_a_pass(self) -> None:
        for converter in ("kotlin", "libyuv"):
            run = legacy_run(converter, "lite", "single")
            run["timings"]["decode_ms"] = -1.0
            write_report(self.out / f"release-{converter}-1", converter, [run])
        code, output = summarise(self.out)
        self.assertNotEqual(code, 0, output)


CLIPS = ["real_punt.mp4", "real_punt_hevc10.mp4", "real_punt_vfr.mp4"]
PAIRS = [("real_punt.mp4", "real_punt_vfr.mp4")]


def make_plan(**changes) -> dict:
    values = {
        "label": "release",
        "clips": CLIPS,
        "pairs": PAIRS,
        "models": ["lite", "full"],
        "rounds": 2,
        "expect": {},
        "hevc_main10": ["real_punt_hevc10.mp4"],
        "device": {"hevc_main10_decoder": False},
        "apk_sha256": "a" * 64,
        "assets": {name: {"sha256": name, "size_bytes": 1} for name in CLIPS},
    }
    values.update(changes)
    return bench.build_plan(**values)


def make_runs(plan: dict, converter: str) -> list[dict]:
    runs = []
    for (kind, model, clip), outcome in bench.expected_runs(plan).items():
        entry: dict = {"kind": kind, "model": model, "clip": clip, "outcome": outcome}
        entry["wall_ms"] = 120.0
        if kind != "pair":
            entry["sha256"] = clip
            if outcome == "ok":
                entry["timings"] = timings(converter) | {"debuggable": False}
        runs.append(entry)
    return runs


def write_session(out: Path, plan: dict) -> None:
    (out / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    for converter in plan["converters"]:
        for number in range(1, plan["rounds"] + 1):
            folder = out / f"{plan['label']}-{converter}-{number}"
            folder.mkdir(parents=True)
            report = {"converter": converter, "session": plan["session"], "round": number}
            report["runs"] = make_runs(plan, converter)
            (folder / "bench.json").write_text(json.dumps(report), encoding="utf-8")
            for run in report["runs"]:
                if run["kind"] == "single" and run["outcome"] == "ok":
                    name = f"{run['model']}__{Path(run['clip']).stem}.json"
                    (folder / name).write_text('{"frames": [1, 2, 3]}', encoding="utf-8")


class Planned(Base):
    def setUp(self) -> None:
        super().setUp()
        self.plan = make_plan()
        write_session(self.out, self.plan)

    def report(self, name: str) -> dict:
        return json.loads((self.out / name / "bench.json").read_text(encoding="utf-8"))

    def change(self, name: str, edit) -> None:
        data = self.report(name)
        edit(data)
        (self.out / name / "bench.json").write_text(json.dumps(data), encoding="utf-8")

    def assert_fails(self, needle: str) -> None:
        code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_FAIL, output)
        self.assertIn(needle, output)

    def single(self, data: dict, clip: str = "real_punt.mp4") -> dict:
        return next(r for r in data["runs"] if r["kind"] == "single" and r["clip"] == clip)

    def test_a_complete_session_passes(self) -> None:
        code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_PASS, output)
        verdict = json.loads((self.out / "verdict.json").read_text(encoding="utf-8"))
        self.assertEqual(verdict["status"], "PASS")
        self.assertEqual(verdict["valid_runs"], verdict["expected_runs"])
        records = json.loads((self.out / "runs.json").read_text(encoding="utf-8"))
        self.assertEqual(len(records), verdict["expected_runs"])

    def test_a_missing_bench_file(self) -> None:
        (self.out / "release-libyuv-2" / "bench.json").unlink()
        self.assert_fails("release-libyuv-2/bench.json: missing")

    def test_a_truncated_bench_file(self) -> None:
        path = self.out / "release-kotlin-1" / "bench.json"
        path.write_text(path.read_text(encoding="utf-8")[:200], encoding="utf-8")
        self.assert_fails("not valid JSON")

    def test_a_missing_round_and_a_missing_converter(self) -> None:
        shutil.rmtree(self.out / "release-kotlin-2")
        shutil.rmtree(self.out / "release-libyuv-1")
        shutil.rmtree(self.out / "release-libyuv-2")
        self.assert_fails("release-kotlin-2: the round is missing")

    def test_a_round_copied_over_another(self) -> None:
        source = self.report("release-kotlin-1")
        (self.out / "release-kotlin-2" / "bench.json").write_text(json.dumps(source))
        self.assert_fails("round 1 in the report")

    def test_a_folder_the_plan_does_not_expect(self) -> None:
        shutil.copytree(self.out / "release-kotlin-1", self.out / "release-kotlin-3")
        self.assert_fails("release-kotlin-3: a result folder the plan does not expect")

    def test_results_of_another_session(self) -> None:
        self.change("release-libyuv-1", lambda d: d.update(session="0" * 32))
        self.assert_fails("from another session")

    def test_a_missing_model_clip_or_kind(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: d.update(runs=[r for r in d["runs"] if r["model"] != "full"]),
        )
        self.assert_fails("single full real_punt.mp4 is missing")

    def test_a_repeated_result(self) -> None:
        self.change("release-kotlin-1", lambda d: d["runs"].append(d["runs"][0]))
        self.assert_fails("is repeated")

    def test_an_unplanned_result(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: d["runs"].append(dict(d["runs"][0], clip="other.mp4")),
        )
        self.assert_fails("is not in the plan")

    def test_missing_or_unusable_timings(self) -> None:
        for value in (None, -0.5, "12", True, float("inf")):
            with self.subTest(value=value):
                write_value = value

                def edit(data: dict, value=write_value) -> None:
                    run = self.single(data)
                    if value is None:
                        del run["timings"]["inference_ms"]
                    else:
                        run["timings"]["inference_ms"] = value

                self.change("release-kotlin-1", edit)
                self.assert_fails("release-kotlin-1")

    def test_a_missing_frame_count(self) -> None:
        self.change("release-kotlin-1", lambda d: self.single(d)["timings"].pop("frames"))
        self.assert_fails("frames is None")

    def test_frame_counts_that_differ_between_runs(self) -> None:
        self.change("release-libyuv-2", lambda d: self.single(d)["timings"].update(frames=96))
        self.assert_fails("frame counts differ")

    def test_another_converter_or_a_fallback(self) -> None:
        self.change(
            "release-libyuv-1",
            lambda d: self.single(d)["timings"].update(converter_used="kotlin"),
        )
        self.assert_fails("converter 'kotlin'")
        self.change(
            "release-libyuv-1",
            lambda d: self.single(d)["timings"].update(
                converter_used="libyuv", converter_fallback_frames=3
            ),
        )
        self.assert_fails("with 3 fallback")

    def test_a_missing_pose_file_and_a_changed_pose(self) -> None:
        (self.out / "release-kotlin-1" / "lite__real_punt.json").unlink()
        self.assert_fails("lite__real_punt.json: missing")
        (self.out / "release-kotlin-1" / "lite__real_punt.json").write_text('{"frames": [9]}')
        self.assert_fails("the pose differs between rounds")

    def test_a_clip_other_than_the_planned_one(self) -> None:
        self.change("release-kotlin-1", lambda d: self.single(d).update(sha256="x"))
        self.assert_fails("not the planned one")

    def test_a_debuggable_build_in_a_release_session(self) -> None:
        self.change("release-kotlin-1", lambda d: self.single(d)["timings"].update(debuggable=True))
        self.assert_fails("debuggable build")

    def test_the_expected_refusal_must_happen_with_that_code(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: self.single(d, "real_punt_hevc10.mp4").update(outcome="decode_failed"),
        )
        self.assert_fails("expected 'decode_unsupported'")

    def test_an_expected_refusal_that_decodes_instead_is_a_failure(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: self.single(d, "real_punt_hevc10.mp4").update(outcome="ok"),
        )
        self.assert_fails("'ok', expected 'decode_unsupported'")

    def test_stale_results_are_never_reused(self) -> None:
        arguments = argparse.Namespace(out=self.out)
        with self.assertRaises(bench.Blocked):
            bench.measure(arguments)


class Plans(unittest.TestCase):
    def test_every_combination_is_expected_once(self) -> None:
        runs = bench.expected_runs(make_plan())
        self.assertEqual(runs["cold", "lite", "real_punt.mp4"], "ok")
        self.assertEqual(runs["single", "full", "real_punt_hevc10.mp4"], "decode_unsupported")
        self.assertEqual(runs["pair", "lite", "real_punt.mp4+real_punt_vfr.mp4"], "ok")
        # 2 cold + 3 clips x 2 models + 2 models x 1 pair x 3 entries
        self.assertEqual(len(runs), 2 + 6 + 6)

    def test_a_main10_decoder_does_not_make_the_8_bit_pipeline_read_10_bit(self) -> None:
        plan = make_plan(device={"hevc_main10_decoder": True})
        runs = bench.expected_runs(plan)
        self.assertEqual(plan["pipeline_bit_depth"], 8)
        self.assertEqual(runs["single", "lite", "real_punt_hevc10.mp4"], "decode_unsupported")

    def test_an_expectation_for_a_clip_not_measured_is_refused(self) -> None:
        with self.assertRaises(bench.Blocked):
            make_plan(expect={"typo.mp4": "ok"})

    def test_main10_support_is_read_from_the_codec_list(self) -> None:
        dump = (
            "Media type 'video/hevc':\n  Decoder \"c2.goldfish.hevc.decoder\" supports\n"
            "    profile/levels: [\n          1/524288 (Main/High 5.2) ]\n"
            "Media type 'video/avc':\n  Decoder \"x\" supports\n    2/8 (Main/1.1)\n"
        )
        self.assertFalse(bench.hevc_main10_decoder(dump))
        self.assertTrue(bench.hevc_main10_decoder(dump.replace("1/524288 (Main/", "2/524288 (Main10/")))


if __name__ == "__main__":
    unittest.main()
