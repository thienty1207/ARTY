"""scripts/spike_bench.py must not report success for an incomplete or broken benchmark (W13).

No emulator: the result folders are written by hand in the layout the instrumentation test pulls.
"""

import argparse
import contextlib
import copy
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import math
import random
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "spike_bench.py"
spec = importlib.util.spec_from_file_location("spike_bench", SCRIPT)
if spec is None or spec.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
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


# Times the device could have measured: what a time contains adds up to no more than it, and the
# inference of 97 frames holds the first one and at least 49 warm ones of the median (W29).
POSSIBLE_MS = {
    "total_ms": 20.0, "open_ms": 0.5, "model_init_ms": 1.0, "decode_ms": 1.0,
    "preprocess_ms": 5.0, "copy_ms": 0.25, "rotate_ms": 0.25, "convert_ms": 2.0,
    "bitmap_ms": 0.25, "inference_ms": 2.0, "landmark_ms": 0.2, "serialize_ms": 0.5,
    "first_inference_ms": 0.5, "warm_inference_median_ms": 0.01, "warm_inference_p95_ms": 0.02,
}  # fmt: skip
# Two halves of 120 ms one after another, and what is done between them.
RUN_WALL_MS, PAIR_WALL_MS = 120.0, 270.0


def timings(converter: str) -> dict:
    values: dict = {stage: 10.0 for stage in STAGES} | POSSIBLE_MS  # memory and GC: 10
    values.update(frames=97, converter_used=converter, converter_fallback_frames=0)
    return values


def few_frames(times: dict, count: int) -> dict:
    """The inference times of a run of 1, 2 or 3 frames, which leave nothing to choose."""
    inference, first = times["inference_ms"], times["first_inference_ms"]
    if count == 1:  # the one inference is the first; there is no warm one
        inference_of_warm, first = None, inference
    else:
        inference_of_warm = (inference - first) / (count - 1)
    return {
        "first_inference_ms": first,
        "warm_inference_median_ms": inference_of_warm,
        "warm_inference_p95_ms": inference_of_warm,
    }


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


def summarise(out: Path, *extra: str) -> tuple[int, str]:
    """The command as it is run, so that its exit code is what a caller sees."""
    stream = io.StringIO()
    argv = ["spike_bench.py", "--summarise", str(out), *extra]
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


V1 = "arty.spike_bench.plan/1"
V2 = "arty.spike_bench.plan/2"
CLIPS = ["real_punt.mp4", "real_punt_hevc10.mp4", "real_punt_vfr.mp4"]
PAIRS = [("real_punt.mp4", "real_punt_vfr.mp4")]


def digest(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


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
        "assets": None,
    }
    values.update(changes)
    if values["assets"] is None:
        names = [*values["clips"], *(n for pair in values["pairs"] for n in pair)]
        values["assets"] = {n: {"sha256": digest(n), "size_bytes": 1} for n in names}
    return bench.build_plan(**values)


def pose_frame(index: int, status: str, pts: int | None) -> dict:
    frame = {"index": index, "source_pts_ms": 1000 + index * 33, "pts_ms": pts, "status": status}
    frame["poses_detected"] = {"pose": 1, "no_pose": 0, "multiple_people": 2}.get(status)
    if status == "pose":
        frame["landmarks"] = [[0.5, 0.5, 0.0, 0.9, 0.9] for _ in range(33)]
    return frame


def pose_document(model: str, clip: str, rows: list[dict]) -> dict:
    """A PoseSequence v1 as PoseExtractor writes it (backend/app/modules/pose/domain.py)."""
    status = [row["status"] for row in rows]
    analysed = [r["pts_ms"] for r in rows if r["status"] in ("pose", "no_pose", "multiple_people")]
    return {
        "schema_version": 1,
        "clip_id": Path(clip).stem,
        "role": "single",
        "source": "android_native",
        "model": {
            "model_id": f"pose_landmarker_{model}",
            "variant": model,
            "version": "float16/1",
            "sha256": "b" * 64,
            "runtime": "mediapipe-tasks-android",
            "runtime_version": "1.4.0",
        },
        "decoder": {
            "name": "android-mediacodec",
            "version": "api37 c2.goldfish.h264.decoder",
            "codec": "h264",
            "rotation_degrees": 0,
            "coded_width": 1280,
            "coded_height": 720,
        },
        "thresholds": {
            "version": 1,
            "min_visibility": 0.5,
            "min_presence": 0.5,
            "edge_margin": 0.02,
            "source": "synthetic",
        },
        "coordinate_space": "display_normalized",
        "landmark_set": "mediapipe_pose_33",
        "num_poses": 2,
        "display_width": 1280,
        "display_height": 720,
        "start_source_pts_ms": 1000,
        "duration_ms": max(analysed, default=0),
        "frames": rows,
        "coverage": {
            "frames_decoded": len(rows),
            "frames_analyzed": len(analysed),
            "frames_with_one_pose": status.count("pose"),
            "frames_no_pose": status.count("no_pose"),
            "frames_multiple_people": status.count("multiple_people"),
            "frames_without_usable_timestamp": len(rows) - len(analysed),
            "sampling": "all_frames",
            "pose_ratio": round(status.count("pose") / len(rows), 4) if rows else None,
        },
    }


def pose_of(model: str, clip: str, frames: int = 97) -> dict:
    rows = [pose_frame(0, "pose", 0)]
    rows += [pose_frame(i, "no_pose", i * 33) for i in range(1, frames)]
    return pose_document(model, clip, rows)


def make_runs(plan: dict, converter: str) -> list[dict]:
    checksums = {clip["name"]: clip["sha256"] for clip in plan["clips"]}
    runs = []
    for (kind, model, clip), outcome in bench.expected_runs(plan).items():
        entry: dict = {"kind": kind, "model": model, "clip": clip, "outcome": outcome}
        entry["wall_ms"] = PAIR_WALL_MS if kind == "pair" else RUN_WALL_MS
        if kind != "pair":
            entry["sha256"] = checksums[clip]
            if outcome == "ok":
                entry["timings"] = timings(converter) | {"debuggable": False}
        runs.append(entry)
    return runs


def write_session(out: Path, plan: dict, frames: dict[str, int] | None = None) -> None:
    (out / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    for converter in plan["converters"]:
        for number in range(1, plan["rounds"] + 1):
            folder = out / f"{plan['label']}-{converter}-{number}"
            folder.mkdir(parents=True)
            report = {"converter": converter, "session": plan["session"], "round": number}
            report["runs"] = make_runs(plan, converter)
            for run in report["runs"]:
                count = (frames or {}).get(run["clip"], 97)
                if "timings" in run:
                    run["timings"]["frames"] = count
                    if count <= 3:  # up to two warm frames: their median is their mean
                        run["timings"].update(few_frames(run["timings"], count))
                    run["coverage"] = pose_of(run["model"], run["clip"], count)["coverage"]
                if run["kind"] == "single" and run["outcome"] == "ok":
                    name = f"{run['model']}__{Path(run['clip']).stem}.json"
                    data = json.dumps(pose_of(run["model"], run["clip"], count)).encode()
                    (folder / name).write_bytes(data)
                    if plan["schema"] == V2:
                        run["pose"] = {"file": name, "sha256": digest(data), "frames": count}
            (folder / "bench.json").write_text(json.dumps(report), encoding="utf-8")


class Session(Base):
    """A complete planned session on disk, and the ways to damage it."""

    SCHEMA = V2

    def setUp(self) -> None:
        super().setUp()
        self.start()

    def start(self, frames: dict[str, int] | None = None, **changes) -> None:
        for item in self.out.iterdir():
            shutil.rmtree(item) if item.is_dir() else item.unlink()
        self.plan = make_plan(**changes)
        self.plan["schema"] = self.SCHEMA
        write_session(self.out, self.plan, frames)

    def report(self, name: str) -> dict:
        return json.loads((self.out / name / "bench.json").read_text(encoding="utf-8"))

    def change(self, name: str, edit) -> None:
        data = self.report(name)
        edit(data)
        (self.out / name / "bench.json").write_text(json.dumps(data), encoding="utf-8")

    def assert_fails(self, needle: str) -> str:
        code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_FAIL, output)
        self.assertIn(needle, output)
        self.assertEqual(self.verdict()["status"], "FAIL")
        return output

    def assert_accepted(self) -> None:
        """Nothing wrong: PASS with the pose link, UNVERIFIED for a plan/1 folder."""
        code, output = summarise(self.out)
        want = bench.EXIT_PASS if self.SCHEMA == V2 else bench.EXIT_UNVERIFIED
        self.assertEqual(code, want, output)
        verdict = self.verdict()
        self.assertEqual(verdict["valid_runs"], verdict["expected_runs"])
        self.assertEqual(verdict["problems"], [])

    def verdict(self) -> dict:
        return json.loads((self.out / "verdict.json").read_text(encoding="utf-8"))

    def change_plan(self, edit) -> None:
        data = json.loads((self.out / "plan.json").read_text(encoding="utf-8"))
        edit(data)
        (self.out / "plan.json").write_text(json.dumps(data), encoding="utf-8")

    def change_all(self, edit) -> None:
        for folder in self.out.iterdir():
            if folder.is_dir():
                self.change(folder.name, edit)

    def run_of(self, data: dict, kind: str, clip: str, model: str = "lite") -> dict:
        key = (kind, model, clip)
        return next(r for r in data["runs"] if (r["kind"], r["model"], r["clip"]) == key)

    def rewrite_pose(self, name: str, edit, model: str = "lite", clip: str = CLIP) -> None:
        """Change a pose file and its link together, so that only the content can be at fault. The
        run states the new coverage too, unless the change is one of the number of frames."""
        path = self.out / name / f"{model}__{Path(clip).stem}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        before = copy.deepcopy(document.get("coverage"))
        edit(document)
        data = json.dumps(document).encode()
        path.write_bytes(data)

        def relink(report: dict) -> None:
            run = self.run_of(report, "single", clip, model)
            after = document.get("coverage")
            if (
                run.get("coverage") == before
                and isinstance(after, dict)
                and after.get("frames_decoded") == run["timings"]["frames"]
            ):
                run["coverage"] = after
            if "pose" in run:
                run["pose"]["sha256"] = digest(data)

        self.change(name, relink)

    def single(self, data: dict, clip: str = "real_punt.mp4") -> dict:
        return next(r for r in data["runs"] if r["kind"] == "single" and r["clip"] == clip)


class Planned(Session):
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
        path = self.out / "release-kotlin-1" / "lite__real_punt.json"
        original = path.read_bytes()
        path.unlink()
        self.assert_fails("lite__real_punt.json: missing")
        path.write_bytes(original)
        self.rewrite_pose(
            "release-kotlin-1", lambda d: d["frames"][0]["landmarks"][0].__setitem__(0, 0.25)
        )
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
        self.assertTrue(
            bench.hevc_main10_decoder(dump.replace("1/524288 (Main/", "2/524288 (Main10/"))
        )


class PlannedFromPrompt13(Planned):
    """Every attack again on a plan/1 session, which gets every check except the pose link."""

    SCHEMA = V1

    def test_a_complete_session_passes(self) -> None:
        """Nothing wrong, but nothing ties the pose files to the session: never a PASS."""
        code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_UNVERIFIED, output)
        verdict = self.verdict()
        self.assertEqual(verdict["status"], "UNVERIFIED")
        self.assertEqual((verdict["valid_runs"], verdict["expected_runs"]), (56, 56))
        self.assertIn("plan/1", verdict["reason"])
        self.assertIn(verdict["reason"], output)


# ---- how every JSON file is read ---------------------------------------------------------------

# name of the case, bytes of the file (None: a directory in its place), what must be said
DEEP = ("not valid JSON", "a JSON list, not an object")
CONTENTS = [
    ("unreadable", None, "unreadable"),
    ("empty file", b"", "the file is empty"),
    ("malformed", b'{"runs": [', "not valid JSON"),
    ("not UTF-8", b"\xff\xfe{}", "not valid JSON"),
    ("NaN", b'{"a": NaN}', "not valid JSON"),
    ("Infinity", b'{"a": -Infinity}', "not valid JSON"),
    # Whether 100,000 levels can be parsed depends on how the interpreter was built and on its C
    # stack (CI parses them, Windows does not): either way the file is refused, with its name.
    ("nested too deep", b"[" * 100_000 + b"]" * 100_000, DEEP),
    ("a key twice", b'{"a": 1, "a": 2}', "a key appears twice"),
    ("null", b"null", "JSON null"),
    ("number", b"5", "a JSON number, not an object"),
    ("string", b'"runs"', "a JSON string, not an object"),
    ("boolean", b"true", "a JSON boolean, not an object"),
    ("list", b"[1]", "a JSON list, not an object"),
    ("empty list", b"[]", "an empty list, not an object"),
    ("empty object", b"{}", "an empty object"),
]


class HowFilesAreRead(Session):
    def damage(self, path: Path, content: bytes | None) -> None:
        path.unlink()
        if content is None:
            path.mkdir()
        else:
            path.write_bytes(content)

    def check_file(self, relative: str) -> None:
        for case, content, needle in CONTENTS:
            with self.subTest(case=case):
                self.start()
                self.damage(self.out / relative, content)
                needles = (needle,) if isinstance(needle, str) else needle
                code, output = summarise(self.out)
                self.assertEqual(code, bench.EXIT_FAIL, output)
                self.assertEqual(self.verdict()["status"], "FAIL")
                said = [n for n in needles if f"{relative}: {n}" in output]
                self.assertEqual(len(said), 1, output)

    def test_bench_json(self) -> None:
        self.check_file("release-kotlin-1/bench.json")

    def test_pose_file(self) -> None:
        self.check_file("release-kotlin-1/lite__real_punt.json")

    def test_plan_json(self) -> None:
        self.check_file("plan.json")

    def test_a_parser_that_gives_up_on_depth_is_a_problem_not_a_crash(self) -> None:
        """The other half of "nested too deep", on any platform."""
        with mock.patch.object(bench.json, "loads", side_effect=RecursionError("too deep")):
            code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_FAIL, output)
        self.assertIn("plan.json: not valid JSON (too deep)", output)

    def test_a_plan_named_on_the_command_line_that_is_missing(self) -> None:
        code, output = summarise(self.out, "--plan", str(self.out / "nowhere.json"))
        self.assertEqual(code, bench.EXIT_FAIL, output)
        self.assertIn("nowhere.json: missing", output)

    def test_one_null_report_leaves_42_of_56_runs_and_is_a_failure(self) -> None:
        (self.out / "release-kotlin-1" / "bench.json").write_text("null", encoding="utf-8")
        self.assert_fails("release-kotlin-1/bench.json: JSON null")
        verdict = self.verdict()
        self.assertEqual((verdict["valid_runs"], verdict["expected_runs"]), (42, 56))


class HowFilesAreReadFromPrompt13(HowFilesAreRead):
    SCHEMA = V1


# ---- the plan ----------------------------------------------------------------------------------


def put(*path, value):
    def edit(plan: dict) -> None:
        for key in path[:-1]:
            plan = plan[key]
        plan[path[-1]] = value

    return edit


def drop(*path):
    def edit(plan: dict) -> None:
        for key in path[:-1]:
            plan = plan[key]
        del plan[path[-1]]

    return edit


def also_clip(name: str, measured: bool = True):
    def edit(plan: dict) -> None:
        plan["clips"].append({"name": name, "expected": "ok", "sha256": "c" * 64, "size_bytes": 1})
        if measured:
            plan["measured"].append(name)

    return edit


A, H, B = CLIPS
# name of the case, the damage, the word the problem line about plan.json must carry
BAD_PLANS = [
    ("schema of another version", put("schema", value="arty.spike_bench.plan/3"), "not a plan"),
    ("no schema", drop("schema"), "not a plan"),
    ("10-bit pipeline", put("pipeline_bit_depth", value=10), "pipeline_bit_depth"),
    ("no session", drop("session"), "session"),
    ("empty session", put("session", value=""), "session"),
    ("short session", put("session", value="abc"), "session"),
    ("session is a number", put("session", value=5), "session"),
    ("unknown label", put("label", value="profile"), "label"),
    ("no label", drop("label"), "label"),
    ("apk checksum", put("apk_sha256", value="x"), "apk_sha256"),
    ("no converters", put("converters", value=[]), "converters"),
    ("one converter", put("converters", value=["kotlin"]), "converters"),
    ("converter twice", put("converters", value=["kotlin", "libyuv", "kotlin"]), "converters"),
    ("unknown converter", put("converters", value=["kotlin", "rust"]), "converters"),
    ("converters not a list", put("converters", value="kotlin"), "converters"),
    ("no models", put("models", value=[]), "models"),
    ("model twice", put("models", value=["lite", "lite"]), "models"),
    ("unknown model", put("models", value=["heavy"]), "models"),
    ("empty model name", put("models", value=[""]), "models"),
    ("model not a string", put("models", value=[1]), "models"),
    ("models missing", drop("models"), "models"),
    ("no clips", put("clips", value=[]), "clips"),
    ("clips not a list", put("clips", value={}), "clips"),
    ("clip not an object", put("clips", 0, value=A), "clips"),
    ("clip twice", lambda p: p["clips"].append(dict(p["clips"][0])), "clips"),
    ("two clips with one stem", also_clip("real_punt.mov"), "clips"),
    ("empty clip name", also_clip(""), "name"),
    ("clip path", also_clip("../x.mp4"), "name"),
    ("plus in a clip name", also_clip("a+b.mp4"), "name"),
    ("comma in a clip name", also_clip("a,b.mp4"), "name"),
    ("clip without a suffix", also_clip("punt"), "name"),
    ("clip name is a number", put("clips", 0, "name", value=3), "name"),
    ("fake checksum", put("clips", 0, "sha256", value=A), "sha256"),
    ("63 hex digits", put("clips", 0, "sha256", value="a" * 63), "sha256"),
    ("upper-case checksum", put("clips", 0, "sha256", value="A" * 64), "sha256"),
    ("no checksum", drop("clips", 0, "sha256"), "sha256"),
    ("size zero", put("clips", 0, "size_bytes", value=0), "size_bytes"),
    ("size negative", put("clips", 0, "size_bytes", value=-1), "size_bytes"),
    ("size boolean", put("clips", 0, "size_bytes", value=True), "size_bytes"),
    ("size fraction", put("clips", 0, "size_bytes", value=1.5), "size_bytes"),
    ("no size", drop("clips", 0, "size_bytes"), "size_bytes"),
    ("misspelt outcome", put("clips", 0, "expected", value="decode_faild"), "expected"),
    ("pair outcome on a clip", put("clips", 0, "expected", value="failed"), "expected"),
    ("no outcome", drop("clips", 0, "expected"), "expected"),
    ("outcome is a list", put("clips", 0, "expected", value=["ok"]), "expected"),
    ("rounds zero", put("rounds", value=0), "rounds"),
    ("rounds negative", put("rounds", value=-1), "rounds"),
    ("rounds boolean", put("rounds", value=True), "rounds"),
    ("rounds fraction", put("rounds", value=1.5), "rounds"),
    ("rounds text", put("rounds", value="2"), "rounds"),
    ("rounds null", put("rounds", value=None), "rounds"),
    ("no rounds", drop("rounds"), "rounds"),
    ("nothing measured", put("measured", value=[]), "measured"),
    ("measured twice", put("measured", value=[A, H, B, A]), "measured"),
    ("measured but not declared", put("measured", value=[A, H, B, "x.mp4"]), "measured"),
    ("no measured list", drop("measured"), "measured"),
    ("declared but never run", also_clip("unused.mp4", measured=False), "unused.mp4"),
    ("pairs not a list", put("pairs", value="a+b"), "pairs"),
    ("no pairs key", drop("pairs"), "pairs"),
    ("pair of one", put("pairs", value=[[A]]), "pairs"),
    ("pair of three", put("pairs", value=[[A, B, A]]), "pairs"),
    ("pair of an unknown clip", put("pairs", value=[[A, "x.mp4"]]), "pairs"),
    ("pair of numbers", put("pairs", value=[[1, 2]]), "pairs"),
    ("pair twice", put("pairs", value=[[A, B], [A, B]]), "pairs"),
    ("two pairs start with one clip", put("pairs", value=[[A, B], [A, H]]), "pairs"),
    ("two pairs end with one clip", put("pairs", value=[[A, B], [H, B]]), "pairs"),
]


class BadPlans(Session):
    def test_every_invalid_plan_is_refused_before_the_folders_are_read(self) -> None:
        for case, edit, word in BAD_PLANS:
            with self.subTest(case=case):
                self.start()
                self.change_plan(edit)
                with mock.patch.object(
                    bench.Check, "run", side_effect=AssertionError("the folders were read")
                ):
                    output = self.assert_fails("PROBLEM: plan.json:")
                lines = [x for x in output.splitlines() if x.startswith("PROBLEM: plan.json:")]
                self.assertTrue(any(word in line for line in lines), f"{word!r} not in {lines}")
                self.assertIsNone(self.verdict()["expected_runs"])

    def test_zero_of_zero_runs_is_not_a_pass(self) -> None:
        self.change_plan(put("rounds", value=0))
        for folder in [p for p in self.out.iterdir() if p.is_dir()]:
            shutil.rmtree(folder)
        self.assert_fails("plan.json: rounds")


class BadPlansFromPrompt13(BadPlans):
    SCHEMA = V1


class BuildingAPlan(unittest.TestCase):
    def test_what_the_check_refuses_is_never_built(self) -> None:
        cases = {
            "rounds zero": {"rounds": 0},
            "rounds negative": {"rounds": -1},
            "rounds boolean": {"rounds": True},
            "no clips": {"clips": [], "pairs": [], "hevc_main10": []},
            "clip twice": {"clips": [*CLIPS, CLIPS[0]]},
            "no models": {"models": []},
            "model twice": {"models": ["lite", "lite"]},
            "unknown model": {"models": ["heavy"]},
            "unknown outcome": {"expect": {A: "decode_faild"}},
            "10-bit clip expected otherwise": {"expect": {H: "ok"}},
            "unknown label": {"label": "profile"},
            "bad clip name": {"clips": [*CLIPS, "a b.mp4"]},
            "one stem twice": {"clips": [*CLIPS, "real_punt.mov"]},
            "pair twice": {"pairs": [(A, B), (A, B)]},
            "pairs share a first clip": {"pairs": [(A, B), (A, H)]},
            "apk checksum": {"apk_sha256": "x"},
        }
        for case, changes in cases.items():
            with self.subTest(case=case), self.assertRaises(bench.Blocked):
                make_plan(**changes)

    def test_a_built_plan_is_of_the_linked_version(self) -> None:
        self.assertEqual(make_plan()["schema"], V2)

    def test_contradicting_or_unreadable_arguments_stop_before_the_device(self) -> None:
        cases = {
            "one clip expected twice": {"expect": [f"{A}=ok", f"{A}=decode_failed"]},
            "the same expectation twice": {"expect": [f"{A}=ok", f"{A}=ok"]},
            "expectation without a code": {"expect": [A]},
            "pair without a plus": {"pairs": A},
            "pair of three": {"pairs": f"{A}+{B}+{A}"},
        }
        for case, changes in cases.items():
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                values = {
                    "out": Path(folder) / "new", "clips": f"{A},{B}", "pairs": "",
                    "models": "lite", "rounds": 1, "expect": [], "hevc_main10": [],
                    "label": "release", "apk": Path(folder) / "none.apk",
                }  # fmt: skip
                values.update(changes)
                device = mock.patch.object(
                    bench, "Device", side_effect=AssertionError("device used")
                )
                with device, self.assertRaises(bench.Blocked):
                    bench.measure(argparse.Namespace(**values))

    def test_the_outcomes_are_those_pose_extractor_can_produce(self) -> None:
        # The extractor, and what it uses of the engine; PoseSession.kt is Dart's way in.
        android = ROOT / "frontend/android"
        engine = android / "pose_engine/src/main/kotlin/app/arty/pose"
        extractor = android / "pose_spike/src/androidTest/kotlin/app/arty/posespike/PoseExtractor.kt"
        used = [engine / f"{name}.kt" for name in ("ClipReader", "FrameConverter", "PoseModels")]
        code = "".join(file.read_text(encoding="utf-8") for file in (extractor, *used))
        found = re.findall(r'SpikeError\((?:if \(\w+\) )?"(\w+)"(?: else "(\w+)")?', code)
        codes = {name for pair in found for name in pair if name}
        self.assertEqual(bench.OUTCOMES, {"ok", *codes})

    def test_the_models_are_those_of_the_registry(self) -> None:
        registry = ROOT / "backend/app/modules/pose/model_registry.json"
        models = json.loads(registry.read_text(encoding="utf-8"))["models"]
        self.assertEqual(sorted(bench.MODELS), sorted(m["variant"] for m in models))


# ---- runs against the plan ---------------------------------------------------------------------


class RunsAgainstThePlan(Session):
    """The keys, the report's own claims and the pair rows."""

    def test_an_empty_or_unusable_list_of_runs(self) -> None:
        for value, needle in (([], "an empty list of runs"), ({}, "no list of runs"),
                              (None, "no list of runs"), ("x", "no list of runs")):  # fmt: skip
            with self.subTest(value=value):
                self.start()
                self.change("release-kotlin-1", lambda d, v=value: d.update(runs=v))
                self.assert_fails(needle)

    def test_a_round_that_only_looks_like_the_number(self) -> None:
        for value in (True, 1.0, "1", None):
            with self.subTest(value=value):
                self.start()
                self.change("release-kotlin-1", lambda d, v=value: d.update(round=v))
                self.assert_fails(f"round {value!r} in the report")
                self.assertEqual(self.verdict()["valid_runs"], 42)

    def test_a_report_of_another_converter(self) -> None:
        self.change("release-kotlin-1", lambda d: d.update(converter="libyuv"))
        self.assert_fails("converter 'libyuv' in the report")
        self.assertEqual(self.verdict()["valid_runs"], 42)

    def test_the_right_total_with_one_run_missing_and_one_repeated(self) -> None:
        def edit(data: dict) -> None:
            data["runs"].remove(self.run_of(data, "single", A))
            data["runs"].append(dict(self.run_of(data, "single", A, "full")))

        self.change("release-kotlin-1", edit)
        output = self.assert_fails("single lite real_punt.mp4 is missing")
        self.assertIn("single full real_punt.mp4 is repeated", output)

    def test_the_right_total_with_a_wrong_combination(self) -> None:
        def edit(data: dict) -> None:
            self.run_of(data, "single", A)["kind"] = "warm"

        self.change("release-kotlin-1", edit)
        output = self.assert_fails("warm lite real_punt.mp4 is not in the plan")
        self.assertIn("single lite real_punt.mp4 is missing", output)

    def test_a_repeat_that_contradicts_the_first(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: d["runs"].append(dict(d["runs"][0], outcome="decode_failed")),
        )
        self.assert_fails("cold lite real_punt.mp4 is repeated")

    def test_a_run_without_a_usable_key(self) -> None:
        for field, value in (("clip", None), ("model", 1), ("kind", "")):
            with self.subTest(field=field):
                self.start()
                self.change(
                    "release-kotlin-1",
                    lambda d, f=field, v=value: d["runs"][0].update({f: v}),
                )
                self.assert_fails("a run without a text kind, model and clip")

    def test_wall_time_of_every_kind(self) -> None:
        for kind, clip in (("cold", A), ("single", A), ("pair-first", A), ("pair-second", B),
                           ("pair", f"{A}+{B}")):  # fmt: skip
            for value in (0, -1, None, "120", True, 10**400):
                with self.subTest(kind=kind, value=value):
                    self.start()
                    self.change(
                        "release-kotlin-1",
                        lambda d, k=kind, c=clip, v=value: self.run_of(d, k, c).update(wall_ms=v),
                    )
                    self.assert_fails(f"{kind} lite {clip}: wall_ms is")

    def test_a_run_shorter_than_the_extraction_it_contains(self) -> None:
        # total_ms is timed inside the span that wall_ms times, on the same clock.
        for kind, clip in (("cold", A), ("single", A), ("pair-first", A), ("pair-second", B)):
            with self.subTest(kind=kind):
                self.start()
                self.change(
                    "release-kotlin-1",
                    lambda d, k=kind, c=clip: self.run_of(d, k, c)["timings"].update(
                        total_ms=1000.0
                    ),
                )
                self.assert_fails(f"{kind} lite {clip}: wall_ms")
                self.assert_fails("is shorter than its own total_ms 1000.0")

    def test_a_run_as_long_as_its_extraction_is_accepted(self) -> None:
        def level(report: dict) -> None:
            for run in report["runs"]:
                if "timings" in run:
                    run["timings"].update(total_ms=run["wall_ms"], serialize_ms=0.0)

        self.change_all(level)
        self.assert_accepted()

    def test_a_fallback_count_that_is_false_instead_of_zero(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: self.single(d)["timings"].update(converter_fallback_frames=False),
        )
        self.assert_fails("with False fallback")

    def test_a_pair_row_that_disagrees_with_its_halves(self) -> None:
        self.change(
            "release-kotlin-1",
            lambda d: self.run_of(d, "pair-second", B).update(outcome="decode_failed"),
        )
        self.assert_fails(
            "pair lite real_punt.mp4+real_punt_vfr.mp4: 'ok' disagrees with its halves"
        )

    def test_a_pair_shorter_than_either_half(self) -> None:
        for kind, clip in (("pair-first", A), ("pair-second", B)):
            with self.subTest(kind=kind):
                self.start()
                self.change(
                    "release-kotlin-1",
                    lambda d, k=kind, c=clip: self.run_of(d, k, c).update(wall_ms=270.01),
                )
                self.assert_fails("shorter than its longer half")

    def test_a_pair_longer_than_both_halves_is_accepted(self) -> None:
        self.change_all(lambda d: self.run_of(d, "pair", f"{A}+{B}").update(wall_ms=250.0))
        self.assert_accepted()

    def test_a_pair_with_an_expected_refusal_is_accepted(self) -> None:
        self.start(pairs=[(A, H), (B, B)])
        self.assert_accepted()

    def test_a_clip_of_one_frame_has_no_warm_times(self) -> None:
        self.start(frames={A: 1})

        def cold_and_warm(data: dict) -> None:
            for run in data["runs"]:
                if run["clip"] == A and "timings" in run:
                    run["timings"].update(warm_inference_median_ms=None, warm_inference_p95_ms=None)

        self.change_all(cold_and_warm)
        self.assert_accepted()

    def test_a_file_that_no_run_accounts_for(self) -> None:
        for name in ("lite__real_punt_hevc10.json", "full__old_clip.json", "stability.json"):
            with self.subTest(name=name):
                self.start()
                (self.out / "release-kotlin-1" / name).write_text("{}", encoding="utf-8")
                self.assert_fails(f"release-kotlin-1/{name}: a file the plan does not expect")

    def test_a_coverage_in_the_report_that_contradicts_the_frames(self) -> None:
        for value in ({"frames_decoded": 96}, {}, "97", None):
            with self.subTest(value=value):
                self.start()
                self.change(
                    "release-kotlin-1",
                    lambda d, v=value: self.single(d).update(coverage=v),
                )
                self.assert_fails("coverage in the report")


class RunsAgainstThePlanFromPrompt13(RunsAgainstThePlan):
    SCHEMA = V1


# ---- A2: an expected refusal -------------------------------------------------------------------


class ExpectedRefusal(Session):
    """A2: a refusal needs no inference timing, but its wall time and metadata are still checked."""

    def refusal(self, **changes) -> None:
        self.change("release-kotlin-1", lambda d: self.single(d, H).update(changes))

    def refused(self, needle: str = "single lite real_punt_hevc10.mp4: wall_ms is") -> None:
        self.assert_fails(needle)

    def test_a_refusal_with_a_wall_time_and_no_timings_is_accepted(self) -> None:
        self.refusal(wall_ms=140.96)
        self.assert_accepted()

    def test_wall_ms_negative(self) -> None:
        self.refusal(wall_ms=-1)
        self.refused()

    def test_wall_ms_zero(self) -> None:
        self.refusal(wall_ms=0)
        self.refused()

    def test_wall_ms_null(self) -> None:
        self.refusal(wall_ms=None)
        self.refused()

    def test_wall_ms_missing(self) -> None:
        self.change("release-kotlin-1", lambda d: self.single(d, H).pop("wall_ms"))
        self.refused()

    def test_wall_ms_text(self) -> None:
        self.refusal(wall_ms="120")
        self.refused()

    def test_wall_ms_boolean(self) -> None:
        self.refusal(wall_ms=True)
        self.refused()

    def test_wall_ms_nan(self) -> None:
        self.refusal(wall_ms=float("nan"))
        self.refused("release-kotlin-1/bench.json: not valid JSON")

    def test_wall_ms_infinity(self) -> None:
        self.refusal(wall_ms=float("inf"))
        self.refused("release-kotlin-1/bench.json: not valid JSON")

    def test_wall_ms_too_large_to_be_finite(self) -> None:
        self.refusal(wall_ms="HUGE")
        path = self.out / "release-kotlin-1" / "bench.json"
        path.write_text(path.read_text(encoding="utf-8").replace('"HUGE"', "1e999"))
        self.refused()

    def test_another_clip_checksum(self) -> None:
        self.refusal(sha256="d" * 64)
        self.refused("not the planned one")

    def test_a_refusal_that_reports_a_decode(self) -> None:
        for field, value in (("timings", {}), ("coverage", {}), ("pose", None)):
            with self.subTest(field=field):
                self.start()
                self.refusal(**{field: value})
                self.refused(f"a refusal that carries {field}")


class ExpectedRefusalFromPrompt13(ExpectedRefusal):
    SCHEMA = V1


# ---- pose files --------------------------------------------------------------------------------


def frame_at(position: int, /, **changes):
    def edit(document: dict) -> None:
        document["frames"][position].update(changes)

    return edit


def coverage(**changes):
    def edit(document: dict) -> None:
        document["coverage"].update(changes)

    return edit


def rows(value):
    return lambda document: document["frames"][0].update(landmarks=value)


GOOD_ROW = [0.5, 0.5, 0.0, 0.9, 0.9]
# name of the case, the damage, what the problem must say
BAD_POSES = [
    ("schema version 2", put("schema_version", value=2), "schema_version"),
    ("schema version true", put("schema_version", value=True), "schema_version"),
    ("another clip", put("clip_id", value="real_punt_vfr"), "clip_id"),
    ("the Python reference", put("source", value="python_reference"), "source"),
    ("another model", put("model", "variant", value="full"), "model variant"),
    ("no model", drop("model"), "model variant"),
    ("other coordinates", put("coordinate_space", value="pixels"), "coordinate_space"),
    ("other landmarks", put("landmark_set", value="coco_17"), "landmark_set"),
    ("no frames key", drop("frames"), "no frames"),
    ("frames empty", put("frames", value=[]), "no frames"),
    ("frames not a list", put("frames", value={"0": 1}), "no frames"),
    ("frame not an object", put("frames", 3, value=3), "frame 3: not an object"),
    ("frame index repeated", frame_at(3, index=2), "frame 3: index"),
    ("frame index boolean", frame_at(1, index=True), "frame 1: index"),
    ("unknown status", frame_at(3, status="skipped"), "frame 3: status"),
    ("no source time", drop("frames", 3, "source_pts_ms"), "frame 3: source_pts_ms"),
    ("time is text", frame_at(3, pts_ms="99"), "frame 3: pts_ms"),
    ("analysed without a time", frame_at(3, pts_ms=None), "frame 3: pts_ms"),
    ("poses detected is text", frame_at(3, poses_detected="0"), "frame 3: poses_detected"),
    ("first time not 0", frame_at(0, pts_ms=1), "start at 0 and increase"),
    ("time repeated", frame_at(3, pts_ms=66), "start at 0 and increase"),
    ("time goes back", frame_at(3, pts_ms=1), "start at 0 and increase"),
    ("32 landmarks", rows([GOOD_ROW] * 32), "frame 0: landmarks"),
    ("row of 4", rows([GOOD_ROW] * 32 + [GOOD_ROW[:4]]), "frame 0: landmarks"),
    ("text in a landmark", rows([GOOD_ROW] * 32 + [["x", 0, 0, 0, 0]]), "frame 0: landmarks"),
    ("pose without landmarks", drop("frames", 0, "landmarks"), "frame 0: landmarks"),
    ("no_pose with landmarks", frame_at(3, landmarks=[GOOD_ROW] * 33), "frame 3: landmarks"),
    ("no_pose with unusable", frame_at(3, unusable={}), "frame 3: landmarks"),
    ("unknown unusable reason", frame_at(0, unusable={"tired": [1]}), "frame 0: unusable"),
    ("duration too long", put("duration_ms", value=4000), "duration_ms"),
    ("duration text", put("duration_ms", value="3168"), "duration_ms"),
    ("no coverage", drop("coverage"), "coverage"),
    ("decoded count", coverage(frames_decoded=98), "coverage frames_decoded"),
    ("analysed count", coverage(frames_analyzed=96), "coverage frames_analyzed"),
    ("one-pose count", coverage(frames_with_one_pose=2), "coverage frames_with_one_pose"),
    ("no-pose count", coverage(frames_no_pose=95), "coverage frames_no_pose"),
    ("several count", coverage(frames_multiple_people=1), "coverage frames_multiple_people"),
    ("untimed count", coverage(frames_without_usable_timestamp=1), "coverage frames_without"),
    ("ratio wrong", coverage(pose_ratio=0.5), "pose_ratio"),
    ("ratio null", coverage(pose_ratio=None), "pose_ratio"),
    ("ratio boolean", coverage(pose_ratio=False), "pose_ratio"),
    ("a personal role", put("role", value="personal"), "role"),
    ("no decoder", drop("decoder"), "decoder"),
    ("thresholds not an object", put("thresholds", value=0.5), "thresholds"),
    ("width is text", put("display_width", value="1280"), "display_width"),
    ("no start time", drop("start_source_pts_ms"), "start_source_pts_ms"),
    ("no sampling", drop("coverage", "sampling"), "sampling"),
    ("no model id", drop("model", "model_id"), "model.model_id"),
    ("no decoder name", drop("decoder", "name"), "decoder.name"),
    ("rotation of 45", put("decoder", "rotation_degrees", value=45), "rotation_degrees"),
    ("no edge margin", drop("thresholds", "edge_margin"), "thresholds.edge_margin"),
    ("a video path", put("video_path", value="clip.mp4"), "video_path"),
    ("unknown frame field", frame_at(3, note="x"), "frame 3: unknown fields"),
    ("unknown coverage field", coverage(extra=1), "coverage.extra"),
    ("cut to 1 frame", lambda d: d.update(pose_of("lite", A, 1)), "1 frames, the run timed 97"),
    ("one frame short", lambda d: d.update(pose_of("lite", A, 96)), "96 frames, the run timed 97"),
    ("one frame long", lambda d: d.update(pose_of("lite", A, 98)), "98 frames, the run timed 97"),
]


class PoseFiles(Session):
    def test_every_broken_pose_file_is_refused(self) -> None:
        for case, edit, needle in BAD_POSES:
            with self.subTest(case=case):
                self.start()
                self.rewrite_pose("release-kotlin-1", edit)
                output = self.assert_fails(needle)
                self.assertIn("release-kotlin-1/lite__real_punt.json", output)
                self.assertEqual(self.verdict()["valid_runs"], 55)

    def test_every_round_cut_to_one_frame_the_same_way(self) -> None:
        for name in [p.name for p in self.out.iterdir() if p.is_dir()]:
            self.rewrite_pose(name, lambda d: d.update(pose_of("lite", A, 1)))
            if self.SCHEMA == V2:
                self.change(name, lambda d: self.single(d)["pose"].update(frames=1))
        self.assert_fails("1 frames, the run timed 97")

    def test_every_status_the_spike_writes_is_accepted(self) -> None:
        mixed = [
            pose_frame(0, "pose", 0),
            pose_frame(1, "multiple_people", 33),
            pose_frame(2, "bad_timestamp", None),
            pose_frame(3, "no_timestamp", None),
            pose_frame(4, "no_pose", 132),
        ]
        # A document PoseSequence accepts: the refused time repeats the first one, a frame without
        # a time has none, and every flag is what its row shows.
        mixed[2]["source_pts_ms"], mixed[3]["source_pts_ms"] = 1000, None
        mixed[0]["unusable"] = {"non_finite": [1], "out_of_frame": [2], "low_presence": [3]}
        mixed[0]["landmarks"][1] = [None, None, None, 0.0, 0.0]
        mixed[0]["landmarks"][2] = [1.5, 0.5, 0.0, 0.9, 0.9]
        mixed[0]["landmarks"][3] = [0.5, 0.5, 0.0, 0.9, 0.0]
        self.assertEqual(bench.pose_problems(pose_document("lite", A, mixed), "lite", A), [])
        self.start(frames={A: 5})

        def written(document: dict, model: str) -> None:
            document.update(pose_document(model, A, mixed))
            document["decoder"]["codec"] = None
            document["thresholds"]["edge_margin"] = 0  # Android writes a whole double as 0

        for name in [p.name for p in self.out.iterdir() if p.is_dir()]:
            for model in ("lite", "full"):
                self.rewrite_pose(name, lambda d, m=model: written(d, m), model)

        def three_analysed(data: dict) -> None:  # of the five frames: the times are those of three
            for run in data["runs"]:
                if run["kind"] == "single" and run["clip"] == A:
                    run["timings"].update(few_frames(run["timings"], 3))

        self.change_all(three_analysed)
        self.assert_accepted()

    def test_a_ratio_rounded_up_or_to_even_at_a_tie(self) -> None:
        """1/32 = 0.03125: Android rounds half up (0.0313), Python half to even (0.0312)."""
        for ratio in (0.0312, 0.0313):
            with self.subTest(ratio=ratio):
                self.start(frames={A: 32})
                for name in [p.name for p in self.out.iterdir() if p.is_dir()]:
                    for model in ("lite", "full"):
                        self.rewrite_pose(name, coverage(pose_ratio=ratio), model)
                self.assert_accepted()


class PoseFilesFromPrompt13(PoseFiles):
    SCHEMA = V1


class PoseLink(Session):
    """plan/2: bench.json vouches for the exact bytes of each pose file."""

    def link(self, **changes) -> None:
        self.change("release-kotlin-1", lambda d: self.single(d)["pose"].update(changes))

    def test_a_link_that_is_missing_or_wrong(self) -> None:
        cases = [
            ("no link", lambda d: self.single(d).pop("pose"), "no pose link"),
            ("null link", lambda d: self.single(d).update(pose=None), "no pose link"),
            ("link is a list", lambda d: self.single(d).update(pose=[]), "no pose link"),
        ]
        for field, value, needle in (
            ("file", "full__real_punt.json", "links 'full__real_punt.json'"),
            ("file", None, "links None"),
            ("sha256", "e" * 64, "sha256 differs"),
            ("sha256", None, "sha256 differs"),
            ("frames", 96, "linked frames is 96"),
            ("frames", True, "linked frames is True"),
            ("frames", None, "linked frames is None"),
        ):
            cases.append(
                (f"{field}={value}",
                 lambda d, f=field, v=value: self.single(d)["pose"].update({f: v}), needle)
            )  # fmt: skip
        for case, edit, needle in cases:
            with self.subTest(case=case):
                self.start()
                self.change("release-kotlin-1", edit)
                self.assert_fails(needle)
                self.assertEqual(self.verdict()["valid_runs"], 55)

    def test_a_pose_file_with_other_bytes_than_the_run_wrote(self) -> None:
        """The same frames, as a file left over from another run could hold."""
        path = self.out / "release-kotlin-1" / "lite__real_punt.json"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assert_fails("sha256 differs")


# ---- the verdict -------------------------------------------------------------------------------


class Verdict(Session):
    def test_a_check_that_reads_nothing_cannot_pass(self) -> None:
        with mock.patch.object(bench.Check, "run", lambda check: None):
            self.assert_fails("0 of 56 expected runs verified")

    def test_the_right_count_of_the_wrong_runs_cannot_pass(self) -> None:
        original = bench.Check.run

        def one_twice(check) -> None:
            original(check)
            check.records[1] = dict(check.records[0])

        with mock.patch.object(bench.Check, "run", one_twice):
            self.assert_fails("55 of 56 expected runs verified")

    def test_an_extra_record_cannot_pass(self) -> None:
        original = bench.Check.run

        def extra(check) -> None:
            original(check)
            check.records.append(dict(check.records[0]))

        with mock.patch.object(bench.Check, "run", extra):
            self.assert_fails("56 of 56 expected runs verified, 57 records")

    def test_an_earlier_verdict_does_not_survive_a_check_that_breaks(self) -> None:
        self.assert_accepted()
        broken = mock.patch.object(bench.Check, "run", side_effect=RuntimeError("broken"))
        with broken, self.assertRaises(RuntimeError):
            summarise(self.out)
        for name in ("verdict.json", "summary.json", "runs.json", "summary.csv"):
            self.assertFalse((self.out / name).exists(), name)

    def test_a_pass_gives_no_reason(self) -> None:
        self.assert_accepted()
        self.assertIsNone(self.verdict()["reason"])


class VerdictFromPrompt13(Verdict):
    SCHEMA = V1

    def test_a_pass_gives_no_reason(self) -> None:
        """There is no pass for plan/1, so there is always a reason."""
        self.assert_accepted()
        self.assertIn("plan/1", self.verdict()["reason"])


class FoldersWithoutAPlan(Base):
    def write(self, edit=None) -> None:
        for converter in ("kotlin", "libyuv"):
            folder = self.out / f"release-{converter}-1"
            run = legacy_run(converter, "lite", "single")
            write_report(folder, converter, [run])
            data = json.dumps(pose_of("lite", CLIP)).encode()
            (folder / "lite__real_punt.json").write_bytes(data)
            if edit:
                edit(folder, converter)

    def test_complete_historical_folders_are_unverified_and_say_why(self) -> None:
        self.write()
        code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_UNVERIFIED, output)
        verdict = json.loads((self.out / "verdict.json").read_text(encoding="utf-8"))
        self.assertEqual(verdict["status"], "UNVERIFIED")
        self.assertIn("no plan.json", verdict["reason"])
        self.assertIn(verdict["reason"], output)

    def test_reports_with_nothing_in_them(self) -> None:
        for text in ("null", "[]", "{}", '{"converter": "kotlin", "runs": []}'):
            with self.subTest(text=text):
                self.write(lambda f, c, t=text: (f / "bench.json").write_text(t))
                code, output = summarise(self.out)
                self.assertEqual(code, bench.EXIT_FAIL, output)

    def test_a_cut_pose_file(self) -> None:
        cut = json.dumps(pose_of("lite", CLIP, 1))
        self.write(lambda f, c: (f / "lite__real_punt.json").write_text(cut))
        code, output = summarise(self.out)
        self.assertEqual(code, bench.EXIT_FAIL, output)
        self.assertIn("1 frames, the run timed 97", output)


class CommittedPrompt13Data(Base):
    """The real shapes of the emulator run: no rule added later may refuse them."""

    EVIDENCE = ROOT / "tests" / "evidence" / "SPEC-003" / "benchmarks"
    PROMPT, CODE = 13, bench.EXIT_UNVERIFIED

    def test_its_plan_and_all_168_records_pass_every_check(self) -> None:
        name = f"prompt{self.PROMPT}-android-release-" + "{}.json"
        plan = json.loads((self.EVIDENCE / name.format("plan")).read_text(encoding="utf-8"))
        records = json.loads((self.EVIDENCE / name.format("runs")).read_text(encoding="utf-8"))
        checksums = {clip["name"]: clip["sha256"] for clip in plan["clips"]}
        (self.out / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        reports: dict = {}
        for record in records:
            values = dict(record)
            converter, number = values.pop("converter"), values.pop("round")
            entry = {k: values.pop(k) for k in ("kind", "model", "clip", "outcome", "wall_ms")}
            if entry["kind"] != "pair":
                entry["sha256"] = checksums[entry["clip"]]
            if values:
                entry["timings"] = values | {
                    "converter_used": converter,
                    "converter_fallback_frames": 0,
                    "debuggable": False,
                }
            reports.setdefault((converter, number), []).append(entry)
        for (converter, number), runs in reports.items():
            folder = self.out / f"release-{converter}-{number}"
            folder.mkdir()
            report = {"converter": converter, "session": plan["session"], "round": number}
            for run in runs:
                if run["kind"] == "single" and run["outcome"] == "ok":
                    frames = run["timings"]["frames"]
                    pose = pose_of(run["model"], run["clip"], frames)
                    file = f"{run['model']}__{Path(run['clip']).stem}.json"
                    data = json.dumps(pose).encode()
                    (folder / file).write_bytes(data)
                    if plan["schema"] == V2:
                        run["pose"] = {"file": file, "sha256": digest(data), "frames": frames}
                if plan["schema"] == V2 and "timings" in run:
                    frames = run["timings"]["frames"]
                    run["coverage"] = pose_of(run["model"], run["clip"], frames)["coverage"]
            (folder / "bench.json").write_text(json.dumps(report | {"runs": runs}))
        code, output = summarise(self.out)
        self.assertEqual(code, self.CODE, output)
        verdict = json.loads((self.out / "verdict.json").read_text(encoding="utf-8"))
        self.assertEqual(
            (verdict["valid_runs"], verdict["expected_runs"], verdict["rows"]), (168, 168, 56)
        )


class CommittedPrompt14Data(CommittedPrompt13Data):
    """The same for plan/2. Its pose files are gone: synthetic ones of as many frames stand in."""

    PROMPT, CODE = 14, bench.EXIT_PASS


# ---- W29: times that cannot come from the way the device measures them --------------------------
#
# PoseExtractor.kt and PoseBenchmark.kt time everything on one thread and one clock, one part after
# another, and write each time rounded to 2 decimals: a sum of n written numbers is at most
# 0.005 ms x n away from what it would be unrounded.

PAIR = f"{A}+{B}"
STAGE_FIELDS = ("open_ms", "model_init_ms", "decode_ms", "preprocess_ms", "inference_ms",
                "landmark_ms")  # fmt: skip


class ImpossibleTimes(Session):
    def edit(self, kind: str = "single", clip: str = A, wall: float | None = None, **times) -> None:
        """One run of one round, from the possible sample with some of its times replaced."""
        self.start(**self.shape)

        def apply(data: dict) -> None:
            run = self.run_of(data, kind, clip)
            if wall is not None:
                run["wall_ms"] = wall
            if times:
                run["timings"].update(times)

        self.change("release-kotlin-1", apply)

    def setUp(self) -> None:
        self.shape: dict = {}
        super().setUp()

    def boundary(self, needle: str, at: dict, beyond: dict, **run) -> None:
        """``at`` is exactly as far as rounding reaches; ``beyond`` is 0.001 ms further."""
        self.edit(**run, **at)
        self.assert_accepted()
        self.edit(**run, **beyond)
        self.assert_fails(needle)

    # the two reproductions

    def test_a_pair_shorter_than_its_halves_in_sequence(self) -> None:
        self.edit("pair", PAIR, wall=130.0)
        self.assert_fails(f"pair lite {PAIR}: wall_ms 130.0")
        self.assert_fails("pair-first wall_ms 120.0 + pair-second wall_ms 120.0")

    def test_an_inference_longer_than_the_whole_extraction(self) -> None:
        for kind, clip in (("cold", A), ("single", A), ("pair-first", A), ("pair-second", B)):
            with self.subTest(kind=kind):
                self.edit(kind, clip, inference_ms=9999, total_ms=10)
                output = self.assert_fails(f"release-kotlin-1: {kind} lite {clip}: ")
                self.assertIn("inference_ms 9999", output)
                self.assertIn("total_ms 10", output)

    # each rule, at the rounding limit and just beyond it

    def test_the_extraction_holds_its_stages_one_after_another(self) -> None:
        # 0.5 + 1 + 1 + 5 + 2 + 0.2 = 9.7; seven written numbers: 0.035
        self.boundary("total_ms 9.664", at={"total_ms": 9.665}, beyond={"total_ms": 9.664})

    def test_each_stage_counts_in_the_extraction(self) -> None:
        for field in STAGE_FIELDS:
            with self.subTest(field=field):
                self.edit(**{field: 100.0})
                output = self.assert_fails(f"{field} 100.0")
                self.assertIn("total_ms 20.0", output)

    def test_preprocessing_holds_the_conversion_steps(self) -> None:
        # 0.25 + 0.25 + 2 + 0.25 = 2.75; five written numbers: 0.025
        self.boundary(
            "preprocess_ms 2.724",
            at={"preprocess_ms": 2.725},
            beyond={"preprocess_ms": 2.724},
        )
        for field in ("copy_ms", "rotate_ms", "convert_ms", "bitmap_ms"):
            with self.subTest(field=field):
                self.edit(**{field: 4.9})
                self.assert_fails(f"{field} 4.9")

    def test_the_wall_time_holds_the_extraction_and_the_serialisation(self) -> None:
        # 100 + 10 = 110; three written numbers: 0.015
        self.boundary(
            "wall_ms 109.984",
            at={"wall": 109.985},
            beyond={"wall": 109.984},
            total_ms=100.0,
            serialize_ms=10.0,
        )

    def test_the_inference_holds_the_first_frame_and_the_warm_p95_one(self) -> None:
        # 0.5 + p95 <= 2; three written numbers: 0.015
        self.boundary(
            "warm_inference_p95_ms 1.516",
            at={"warm_inference_p95_ms": 1.515},
            beyond={"warm_inference_p95_ms": 1.516},
        )
        self.edit(first_inference_ms=2.1)
        self.assert_fails("first_inference_ms 2.1")

    def test_the_median_is_not_above_the_95th_percentile(self) -> None:
        # two written numbers: 0.01
        self.boundary(
            "warm_inference_median_ms 0.031",
            at={"warm_inference_median_ms": 0.03},
            beyond={"warm_inference_median_ms": 0.031},
        )

    def test_half_of_the_warm_frames_take_at_least_the_median(self) -> None:
        # 97 frames: 96 warm, of which 49 take the median or longer. 0.5 + 49 x 0.1 = 5.4;
        # the numbers counted, 1 + 49 + 1: 0.255
        self.boundary(
            "49 x warm_inference_median_ms 0.1",
            at={"inference_ms": 5.145},
            beyond={"inference_ms": 5.144},
            warm_inference_median_ms=0.1,
            warm_inference_p95_ms=0.2,
        )

    def test_an_odd_number_of_warm_frames(self) -> None:
        # 4 frames: 3 warm, 2 of them the median or longer. 0.5 + 2 x 1 = 2.5; 0.02
        self.shape = {"frames": {A: 4}}
        self.boundary(
            "2 x warm_inference_median_ms 1.0",
            at={"inference_ms": 2.48},
            beyond={"inference_ms": 2.479},
            warm_inference_median_ms=1.0,
            warm_inference_p95_ms=1.5,
        )
        self.edit(
            total_ms=40.0, inference_ms=15.0, warm_inference_median_ms=1.0,
            warm_inference_p95_ms=1.5,
        )  # fmt: skip
        self.assert_accepted()  # a third warm frame may take any time

    def test_the_inference_of_one_frame_is_the_first_one(self) -> None:
        self.shape = {"frames": {A: 1}}
        self.boundary(
            "first_inference_ms 1.989",
            at={"first_inference_ms": 1.99},
            beyond={"first_inference_ms": 1.989},
        )
        self.boundary(
            "first_inference_ms 2.011",
            at={"first_inference_ms": 2.01},
            beyond={"first_inference_ms": 2.011},
        )

    def test_one_frame_cannot_have_a_warm_time(self) -> None:
        self.shape = {"frames": {A: 1}}
        for field in ("warm_inference_median_ms", "warm_inference_p95_ms"):
            with self.subTest(field=field):
                self.edit(**{field: 0.0})
                self.assert_fails(f"{field} 0.0")

    def test_one_warm_frame_is_the_rest_of_the_inference(self) -> None:
        # 2 frames: inference = first + the median; three written numbers: 0.015
        self.shape = {"frames": {A: 2}}
        warm = {"warm_inference_median_ms": 1.5, "warm_inference_p95_ms": 1.5}
        self.boundary(
            "inference_ms 2.016",
            at={"inference_ms": 2.015},
            beyond={"inference_ms": 2.016},
            **warm,
        )

    def test_two_warm_frames_are_the_rest_of_the_inference(self) -> None:
        # 3 frames: inference = first + 2 x the median; four written numbers: 0.02
        self.shape = {"frames": {A: 3}}
        warm = {"warm_inference_median_ms": 0.75, "warm_inference_p95_ms": 0.75}
        self.boundary(
            "inference_ms 2.021",
            at={"inference_ms": 2.02},
            beyond={"inference_ms": 2.021},
            **warm,
        )

    def test_the_frames_counted_are_those_the_coverage_says_were_analysed(self) -> None:
        # 97 frames, 3 of them with a usable time: inference = 0.5 + 2 x 0.5
        def three_analysed(inference: float) -> None:
            self.start()

            def apply(data: dict) -> None:
                run = self.run_of(data, "cold", A)
                run["coverage"].update(
                    frames_analyzed=3, frames_no_pose=2, frames_without_usable_timestamp=94
                )
                run["timings"].update(
                    inference_ms=inference,
                    warm_inference_median_ms=0.5,
                    warm_inference_p95_ms=0.5,
                )

            self.change("release-kotlin-1", apply)

        three_analysed(1.5)
        self.assert_accepted()
        three_analysed(2.0)
        self.assert_fails(f"cold lite {A}: first_inference_ms 0.5 + 2 x warm_inference_median_ms")
        self.assert_fails("is shorter than inference_ms 2.0")

    def test_a_pair_holds_its_halves_one_after_another(self) -> None:
        # 120 + 120 = 240; three written numbers: 0.015
        self.boundary(
            f"pair lite {PAIR}: wall_ms 239.984",
            at={"wall": 239.985},
            beyond={"wall": 239.984},
            kind="pair",
            clip=PAIR,
        )

    def test_a_pair_with_its_own_overhead(self) -> None:
        for wall in (240.0, 263.0, 309.0):
            with self.subTest(wall=wall):
                self.edit("pair", PAIR, wall=wall)
                self.assert_accepted()

    def test_a_refused_half_takes_its_time_in_the_pair_too(self) -> None:
        self.shape = {"pairs": [(A, H), (B, B)]}
        self.boundary(
            f"pair lite {A}+{H}: wall_ms 239.984",
            at={"wall": 239.985},
            beyond={"wall": 239.984},
            kind="pair",
            clip=f"{A}+{H}",
        )


    def test_a_clip_with_one_usable_frame_has_no_warm_time(self) -> None:
        """P15-02: the device writes null when only one of many frames had a usable time."""

        def apply(data: dict, analysed: int, warm: float | None) -> None:
            run = self.run_of(data, "cold", A)
            run["coverage"].update(
                frames_analyzed=analysed,
                frames_with_one_pose=1,
                frames_no_pose=analysed - 1,
                frames_without_usable_timestamp=97 - analysed,
            )
            run["timings"].update(
                inference_ms=run["timings"]["first_inference_ms"],
                warm_inference_median_ms=warm,
                warm_inference_p95_ms=warm,
            )

        self.start()
        self.change("release-kotlin-1", lambda data: apply(data, 1, None))
        self.assert_accepted()
        self.start()
        self.change("release-kotlin-1", lambda data: apply(data, 1, 0.0))
        self.assert_fails("although only one frame was analysed")
        self.start()  # two analysed frames have one warm time, and it cannot be left out
        self.change("release-kotlin-1", lambda data: apply(data, 2, None))
        self.assert_fails("warm_inference_median_ms is None")
        self.start()  # true is not one frame
        self.change("release-kotlin-1", lambda data: apply(data, True, None))
        self.assert_fails("warm_inference_median_ms is None")


class ImpossibleTimesFromPrompt13(Session):
    SCHEMA = V1

    def test_without_coverage_the_analysed_frames_are_unknown(self) -> None:
        # 97 frames of which maybe only 3 had a usable time: no count can be held against this.
        def apply(data: dict) -> None:
            run = self.run_of(data, "cold", A)
            del run["coverage"]
            run["timings"].update(
                inference_ms=1.5, warm_inference_median_ms=0.5, warm_inference_p95_ms=0.5
            )

        self.change("release-kotlin-1", apply)
        self.assert_accepted()


def round2(value: float) -> float:
    return math.floor(value * 100 + 0.5) / 100  # Math.round(value * 100) / 100.0 of Kotlin


def percentile(ordered: list[float], share: float) -> float | None:
    if not ordered:
        return None
    position = share * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


class DeviceClock:
    """elapsedRealtimeNanos() / 1e6, and a benchmark timed with it as the two Kotlin files do."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.ns = rng.randrange(10**15)  # up to 11 days after boot

    def now(self) -> float:
        return self.ns / 1e6

    def gap(self) -> None:
        """Untimed work, mostly none: the tightest case."""
        self.ns += self.rng.choice((0, 0, 0, self.rng.randrange(10**6)))

    def spend(self) -> float:
        """A timed part, often at half a written step, where rounding moves it furthest."""
        rng = self.rng
        step = rng.choice((rng.randrange(5), rng.randrange(3000))) * 10_000
        started = self.now()
        self.ns += rng.choice((0, step + 4_999, step + 5_000, rng.randrange(10**7)))
        return self.now() - started

    def extraction(self, frames: int) -> tuple[dict, float]:
        """The times of one run as written, and its wall_ms."""
        ms = dict.fromkeys(POSSIBLE_MS, 0.0)
        each = []
        began = self.now()
        self.gap()
        started = self.now()
        self.spend()
        ms["open_ms"] = self.now() - started
        self.gap()
        ms["model_init_ms"] = self.spend()
        for _ in range(frames):
            self.gap()
            ms["decode_ms"] += self.spend()
            converting = self.now()
            for step in ("copy_ms", "rotate_ms", "convert_ms", "bitmap_ms"):
                self.gap()
                ms[step] += self.spend()
            self.gap()
            ms["preprocess_ms"] += self.now() - converting
            each.append(self.spend())
            ms["inference_ms"] += each[-1]
            self.gap()
            ms["landmark_ms"] += self.spend()
        ms["total_ms"] = self.now() - started
        for _ in range(2):  # building the sequence, then writing it as text
            self.gap()
            ms["serialize_ms"] += self.spend()
        self.gap()
        wall = self.now() - began
        warm = sorted(each[1:])
        ms["first_inference_ms"] = each[0]
        ms["warm_inference_median_ms"] = percentile(warm, 0.5)
        ms["warm_inference_p95_ms"] = percentile(warm, 0.95)
        return {k: None if v is None else round2(v) for k, v in ms.items()}, round2(wall)


class TimesAsTheDeviceMeasuresThem(Session):
    """Property: whatever the stages take, times measured that way are never refused."""

    def measure(self, data: dict, clock: DeviceClock, frames: dict[str, int]) -> None:
        began = 0.0
        for run in data["runs"]:  # cold, singles, then pair-first, pair-second, pair
            if run["kind"] == "pair":
                clock.gap()
                run["wall_ms"] = round2(clock.now() - began)
                continue
            if run["kind"] == "pair-first":
                began = clock.now()
                clock.gap()
            if "timings" in run:
                times, run["wall_ms"] = clock.extraction(frames.get(run["clip"], 97))
                run["timings"].update(times)
            else:
                run["wall_ms"] = round2(clock.spend() + 0.01)

    def test_they_are_always_accepted(self) -> None:
        rng = random.Random(20261227)  # noqa: S311 - a fixed seed, to repeat a case
        for case in range(48):
            count = (97, 97, 1, 2, 3, 4)[case % 6]
            frames = {A: count}
            with self.subTest(case=case, frames=count):
                self.start(frames=frames, rounds=1)
                clock = DeviceClock(rng)
                self.change_all(lambda data, c=clock, f=frames: self.measure(data, c, f))
                self.assert_accepted()


# ---- no field is left unchecked ----------------------------------------------------------------

DELETE = object()
WRONG = [DELETE, None, "x", -1, True, [], {}]


def paths(value, prefix=()):
    items = value.items() if isinstance(value, dict) else enumerate(value)
    for key, child in items:
        yield (*prefix, key)
        if isinstance(child, dict):
            yield from paths(child, (*prefix, key))


class NoFieldIsUnchecked(Session):
    """Every field of one run of each kind, replaced by each wrong value in turn, must fail."""

    def test_every_field_of_a_report(self) -> None:
        self.start(rounds=1, models=["lite"], clips=[A, H], pairs=[(A, A)])
        self.assert_accepted()  # or every mutation "fails" for a reason of its own
        name = "release-kotlin-1"
        path = self.out / name / "bench.json"
        original = self.report(name)
        targets = [(key,) for key in original]
        chosen = {("cold", A), ("single", A), ("single", H), ("pair", f"{A}+{A}")}
        for index, run in enumerate(original["runs"]):
            if (run["kind"], run["clip"]) not in chosen:
                continue
            for target in paths(run, ("runs", index)):
                timing = "timings" in target and len(target) > 3
                if timing and run["kind"] != "single":
                    continue
                targets.append(target)
        accepted = []
        for target in targets:
            for value in WRONG:
                data = copy.deepcopy(original)
                parent = data
                for key in target[:-1]:
                    parent = parent[key]
                if value is DELETE:
                    del parent[target[-1]]
                else:
                    parent[target[-1]] = value
                path.write_text(json.dumps(data), encoding="utf-8")
                code, _ = summarise(self.out)
                if code != bench.EXIT_FAIL:
                    accepted.append((target, "deleted" if value is DELETE else value, code))
        self.assertGreater(len(targets), 50)
        self.assertEqual(accepted, [])


# ---- A3: the statistics ------------------------------------------------------------------------


class Statistics(Session):
    """Every expected number is worked out by hand from the values written into the folders."""

    def fill(self, rounds: int, edit, **changes) -> dict:
        """``edit(entry, converter, round)`` on every run; returns the rows of summary.json."""
        self.start(rounds=rounds, **changes)
        for converter in ("kotlin", "libyuv"):
            for number in range(1, rounds + 1):
                self.change(
                    f"release-{converter}-{number}",
                    lambda d, c=converter, n=number: [edit(r, c, n) for r in d["runs"]],
                )
        self.assert_accepted()
        return self.rows()

    def rows(self) -> dict:
        summary = json.loads((self.out / "summary.json").read_text(encoding="utf-8"))
        return {(r["converter"], r["model"], r["clip"], r["kind"]): r for r in summary}

    def timed(self, rounds: int, **series) -> dict:
        """The row of kotlin lite single real_punt, its stage values given round by round."""

        def edit(run: dict, converter: str, number: int) -> None:
            if "timings" in run:
                run["timings"].update({k: v[number - 1] for k, v in series.items()})

        return self.fill(rounds, edit)["kotlin", "lite", A, "single"]

    def test_median_min_max_of_an_odd_number_of_samples(self) -> None:
        row = self.timed(3, total_ms=[30.0, 10.0, 20.0])
        self.assertEqual(row["total_ms"], {"n": 3, "median": 20.0, "min": 10.0, "max": 30.0})
        self.assertEqual((row["runs"], row["frames"]), (3, 97))

    def test_median_of_an_even_number_is_the_mean_of_the_middle_two(self) -> None:
        # sorted 10, 20, 30, 40: (20 + 30) / 2 = 25
        row = self.timed(4, total_ms=[40.0, 10.0, 30.0, 20.0])
        self.assertEqual(row["total_ms"], {"n": 4, "median": 25.0, "min": 10.0, "max": 40.0})

    def test_repeated_values_are_each_counted(self) -> None:
        # sorted 5, 5, 5, 9: the middle two are 5 and 5
        row = self.timed(4, decode_ms=[9.0, 5.0, 5.0, 5.0])
        self.assertEqual(row["decode_ms"], {"n": 4, "median": 5.0, "min": 5.0, "max": 9.0})

    def test_decimals_are_rounded_to_two_places(self) -> None:
        # sorted 1.001, 2.002, 3.006, 4.004: (2.002 + 3.006) / 2 = 2.504
        row = self.timed(4, convert_ms=[4.004, 1.001, 3.006, 2.002])
        self.assertEqual(row["convert_ms"], {"n": 4, "median": 2.5, "min": 1.0, "max": 4.0})

    def test_one_sample(self) -> None:
        row = self.timed(1, total_ms=[42.25])
        self.assertEqual(row["total_ms"], {"n": 1, "median": 42.25, "min": 42.25, "max": 42.25})

    def test_a_percentile_of_a_run_is_summarised_as_a_value(self) -> None:
        # The device computes each run's p95; the script takes median, min and max of those.
        row = self.timed(
            3, warm_inference_p95_ms=[50.0, 10.0, 90.0],
            inference_ms=[100.0] * 3, total_ms=[110.0] * 3,  # a p95 is one of the inference times
        )  # fmt: skip
        self.assertEqual(
            row["warm_inference_p95_ms"], {"n": 3, "median": 50.0, "min": 10.0, "max": 90.0}
        )

    def test_units_are_passed_through(self) -> None:
        row = self.timed(1, total_ms=[99.5], pss_peak_kb=[120000], gc_count=[4])
        self.assertEqual(row["total_ms"]["median"], 99.5)  # ms, not turned into seconds
        self.assertEqual(row["pss_peak_kb"]["median"], 120000)  # kB, not MiB
        self.assertEqual(row["gc_count"]["median"], 4)

    def test_nested_stage_times_are_not_added_up(self) -> None:
        # copy + rotate + convert + bitmap = 50 = preprocess, which is part of total = 90.
        row = self.timed(
            1, total_ms=[90.0], preprocess_ms=[50.0], copy_ms=[5.0], rotate_ms=[10.0],
            convert_ms=[15.0], bitmap_ms=[20.0],
        )  # fmt: skip
        self.assertEqual(
            {k: row[k]["median"] for k in ("total_ms", "preprocess_ms", "copy_ms", "rotate_ms",
                                           "convert_ms", "bitmap_ms")},
            {"total_ms": 90.0, "preprocess_ms": 50.0, "copy_ms": 5.0, "rotate_ms": 10.0,
             "convert_ms": 15.0, "bitmap_ms": 20.0},
        )  # fmt: skip

    def test_a_time_a_run_cannot_have_is_absent_not_zero(self) -> None:
        def edit(run: dict, converter: str, number: int) -> None:
            if run["clip"] == A and "timings" in run:
                run["timings"].update(
                    frames=1, warm_inference_median_ms=None, warm_inference_p95_ms=None
                )

        self.start(frames={A: 1}, rounds=2)
        for converter in ("kotlin", "libyuv"):
            for number in (1, 2):
                self.change(
                    f"release-{converter}-{number}",
                    lambda d, c=converter, n=number: [edit(r, c, n) for r in d["runs"]],
                )
        self.assert_accepted()
        row = self.rows()["kotlin", "lite", A, "single"]
        self.assertNotIn("warm_inference_median_ms", row)
        self.assertNotIn("warm_inference_p95_ms", row)
        self.assertEqual((row["runs"], row["frames"], row["total_ms"]["n"]), (2, 1, 2))

    def test_a_run_with_a_missing_time_is_left_out_of_the_statistics(self) -> None:
        self.start(rounds=3)
        for number, total in ((1, 30.0), (2, 99.0), (3, 20.0)):
            self.change(
                f"release-kotlin-{number}",
                lambda d, t=total: self.single(d)["timings"].update(total_ms=t),
            )
        self.change("release-kotlin-2", lambda d: self.single(d)["timings"].pop("decode_ms"))
        self.assert_fails("decode_ms is None")
        row = self.rows()["kotlin", "lite", A, "single"]
        # rounds 1 and 3 only: (20 + 30) / 2 = 25
        self.assertEqual(row["total_ms"], {"n": 2, "median": 25.0, "min": 20.0, "max": 30.0})
        self.assertEqual(row["runs"], 2)

    def grouped(self) -> dict:
        """wall_ms = converter (1000, 2000) + model (100, 200) + kind (1..4); pair rows 9000 up."""
        base = {"kotlin": 1000, "libyuv": 2000, "lite": 100, "full": 200}
        kinds = {"cold": 1, "single": 2, "pair-first": 3, "pair-second": 4, "pair": 9000}

        def edit(run: dict, converter: str, number: int) -> None:
            run["wall_ms"] = base[converter] + base[run["model"]] + kinds[run["kind"]] + number

        return self.fill(3, edit)

    def test_converter_model_clip_and_kind_are_never_mixed(self) -> None:
        rows = self.grouped()
        self.assertEqual(len(rows), 28)  # 14 keys for each of 2 converters
        # rounds 1, 2, 3 add 1, 2, 3, so the median is the value of round 2
        expected = {
            ("kotlin", "lite", A, "cold"): 1103,
            ("kotlin", "lite", A, "single"): 1104,
            ("kotlin", "full", A, "single"): 1204,
            ("libyuv", "lite", A, "single"): 2104,
            ("kotlin", "lite", B, "single"): 1104,
            ("kotlin", "lite", A, "pair-first"): 1105,
            ("kotlin", "lite", B, "pair-second"): 1106,
            ("libyuv", "full", f"{A}+{B}", "pair"): 11202,
        }
        for key, median in expected.items():
            with self.subTest(key=key):
                self.assertEqual(
                    rows[key]["wall_ms"],
                    {"n": 3, "median": median, "min": median - 1, "max": median + 1},
                )
                self.assertEqual(rows[key]["runs"], 3)

    def test_a_pair_row_has_only_its_wall_time(self) -> None:
        row = self.grouped()["kotlin", "lite", f"{A}+{B}", "pair"]
        self.assertNotIn("total_ms", row)
        self.assertIsNone(row["frames"])

    def test_an_expected_refusal_has_only_its_wall_time(self) -> None:
        def edit(run: dict, converter: str, number: int) -> None:
            if run["clip"] == H:
                run["wall_ms"] = [140.0, 100.0, 120.0][number - 1]

        row = self.fill(3, edit)["kotlin", "lite", H, "single"]
        self.assertEqual(row["wall_ms"], {"n": 3, "median": 120.0, "min": 100.0, "max": 140.0})
        self.assertEqual((row["runs"], row["frames"]), (3, None))
        self.assertNotIn("total_ms", row)

    def test_the_csv_says_the_same(self) -> None:
        self.timed(4, total_ms=[40.0, 10.0, 30.0, 20.0])
        with (self.out / "summary.csv").open(encoding="utf-8", newline="") as handle:
            table = list(csv.DictReader(handle))
        row = next(
            r for r in table
            if (r["converter"], r["model"], r["clip"], r["kind"]) == ("kotlin", "lite", A, "single")
        )  # fmt: skip
        self.assertEqual(
            [row[k] for k in ("runs", "frames", "total_ms_median", "total_ms_min", "total_ms_max")],
            ["4", "97", "25.0", "10.0", "40.0"],
        )


# ---- a pose file is held to the rules of its readers (P14-04) ---------------------------------


def contract(name: str) -> dict:
    data = (ROOT / "tests" / "contract" / name).read_bytes()
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


def edited(document: dict, edit: dict) -> None:
    """One edit of pose_input_cases.v1.json, as its "about" describes it."""
    *path, last = edit.get("set", edit.get("remove")).split(".")

    def walk(node, parts: list[str]) -> list:
        if not parts:
            return [node]
        part, rest = parts[0], parts[1:]
        if part == "*":
            return [n for item in node if item["status"] == "pose" for n in walk(item, rest)]
        if isinstance(node, list):
            return walk(node[int(part)], rest)
        if node.get(part) is None:
            if "remove" in edit:
                return []
            node[part] = {}
        return walk(node[part], rest)

    for node in walk(document, path):
        if "remove" in edit:
            node.pop(last, None)
        else:
            node[int(last) if isinstance(node, list) else last] = copy.deepcopy(edit["value"])


class SharedContractCases(unittest.TestCase):
    """The cases Python and Dart share, so that the script's rules cannot drift from theirs."""

    def documents(self):
        shared = contract("pose_input_cases.v1.json")
        bases = {c["name"]: c["pose"] for c in contract(shared["base_file"])["cases"]}
        for case in shared["cases"]:
            document = copy.deepcopy(bases[case["base"]])
            # What differs between any producer and the spike, not what the case is about.
            document.update(source="android_native", role="single")
            document["model"]["variant"] = "lite"
            clip = f"{document['clip_id']}.mp4"
            for edit in case["edits"]:
                edited(document, edit)
            yield case, document, clip

    def test_every_refused_case_is_refused_with_its_code(self) -> None:
        seen = 0
        for case, document, clip in self.documents():
            if "refused" not in case:
                continue
            seen += 1
            with self.subTest(case=case["name"]):
                found = bench.pose_problems(document, "lite", clip)
                self.assertTrue(found, "accepted")
                if case["refused"]:
                    self.assertIn(case["refused"], " | ".join(found))
        self.assertGreater(seen, 80)

    def test_every_accepted_case_is_accepted(self) -> None:
        seen = 0
        for case, document, clip in self.documents():
            if "accepted" not in case:
                continue
            seen += 1
            with self.subTest(case=case["name"]):
                self.assertEqual(bench.pose_problems(document, "lite", clip), [])
        self.assertGreater(seen, 35)


def first(document: dict) -> dict:
    return document["frames"][0]


def backwards(document: dict) -> None:
    for frame in document["frames"]:
        frame["source_pts_ms"] = 100_000 - frame["index"]
    document["start_source_pts_ms"] = 100_000


def nulls_flagged_low_visibility(document: dict) -> None:
    first(document)["landmarks"] = [[None] * 5 for _ in range(33)]
    first(document)["unusable"] = {"low_visibility": list(range(33))}


def trunk(document: dict, shoulders: float, hips: float, unusable: dict | None) -> list:
    """Every landmark in sight at mid height, but the shoulders (11, 12) and hips (23, 24)."""
    heights = {11: shoulders, 12: shoulders, 23: hips, 24: hips}
    rows = [[0.5, heights.get(i, 0.5), 0.0, 0.9, 0.9] for i in range(33)]
    first(document).update(landmarks=rows, unusable=unusable)
    return rows


def hidden_hips(document: dict) -> None:
    rest = [i for i in range(33) if i not in (23, 24)]
    rows = trunk(document, 0.7, 0.3, {"low_visibility": [23, 24], "upside_down": rest})
    rows[23][3] = rows[24][3] = 0.2


# the field or code the problem must name, and the contradiction
CONTRADICTIONS = {
    "no poses asked for": ("num_poses", lambda d: d.update(num_poses=0)),
    "negative display": ("display", lambda d: d.update(display_width=-1280)),
    "no coded size": ("coded", lambda d: d["decoder"].update(coded_width=0)),
    "visibility threshold 7": (
        "invalid_thresholds",
        lambda d: d["thresholds"].update(min_visibility=7),
    ),
    "margin past 64 bits": (
        "invalid_integer",
        lambda d: d["thresholds"].update(edge_margin=10**400),
    ),
    "negative margin": ("invalid_thresholds", lambda d: d["thresholds"].update(edge_margin=-1)),
    "every tenth frame": ("sampling", lambda d: d["coverage"].update(sampling="every_10th_frame")),
    "wrong start": ("start_source_pts_ms", lambda d: d.update(start_source_pts_ms=999_999)),
    "backward source times": ("source_time_mismatch", backwards),
    "nobody on a pose frame": ("pose_count_mismatch", lambda d: first(d).update(poses_detected=0)),
    "five on a no_pose frame": (
        "pose_count_mismatch",
        lambda d: d["frames"][1].update(poses_detected=5),
    ),
    "visibility 42": (
        "invalid_confidence",
        lambda d: first(d)["landmarks"][0].__setitem__(3, 42),
    ),
    "low visibility unflagged": (
        "unusable_mismatch",
        lambda d: first(d)["landmarks"][0].__setitem__(3, 0.0),
    ),
    "unusable index 99": (
        "invalid_unusable",
        lambda d: first(d).update(unusable={"low_visibility": [99]}),
    ),
    "null rows called low visibility": ("unusable_mismatch", nulls_flagged_low_visibility),
    "upright called upside down": (
        "unusable_mismatch",
        lambda d: trunk(d, 0.3, 0.7, {"upside_down": list(range(33))}),
    ),
    "part of a pose upside down": (
        "unusable_mismatch",
        lambda d: trunk(d, 0.7, 0.3, {"upside_down": [11, 12, 23, 24]}),
    ),
    "upside down without a hip": ("unusable_mismatch", hidden_hips),
}


class UpsideDown(unittest.TestCase):
    """P17-19: the script reads the flag by the rule of the Python and Dart readers."""

    def problems(self, edit) -> list[str]:
        shared = contract("pose_input_cases.v1.json")
        document = copy.deepcopy(contract(shared["base_file"])["cases"][0]["pose"])
        document.update(source="android_native", role="single")
        document["model"]["variant"] = "lite"
        self.assertEqual(first(document)["status"], "pose")
        edit(document)
        return bench.pose_problems(document, "lite", f"{document['clip_id']}.mp4")

    def test_what_a_producer_can_write_is_accepted(self) -> None:
        every = {"upside_down": list(range(33))}
        for case, shoulders, hips, unusable in (
            ("above", 0.7, 0.3, every),
            ("one unit above", 0.4, 0.39999, every),
            ("level, before rounding above", 0.4, 0.4, every),
            ("one unit below, before rounding above", 0.4, 0.40001, every),
            ("written before the rule", 0.7, 0.3, None),
            ("an empty list", 0.7, 0.3, {"upside_down": []}),
        ):
            with self.subTest(case=case):
                self.assertEqual(self.problems(lambda d: trunk(d, shoulders, hips, unusable)), [])

    def test_one_hip_and_one_shoulder_are_enough(self) -> None:
        def edit(document: dict) -> None:
            rest = [i for i in range(33) if i not in (11, 24)]
            rows = trunk(document, 0.7, 0.3, {"low_visibility": [11, 24], "upside_down": rest})
            rows[11][1], rows[11][3] = 0.0, 0.2  # counted, they would turn the body upright
            rows[24][1], rows[24][3] = 1.0, 0.2

        self.assertEqual(self.problems(edit), [])

    def test_two_units_below_is_refused(self) -> None:
        found = self.problems(lambda d: trunk(d, 0.4, 0.40002, {"upside_down": list(range(33))}))
        self.assertIn("unusable_mismatch", " | ".join(found))


class ContradictoryPoseFiles(Session):
    def test_each_one_is_refused_naming_file_and_field(self) -> None:
        for case, (needle, edit) in CONTRADICTIONS.items():
            with self.subTest(case=case):
                self.start()
                # In every round and converter, so that no comparison between runs can notice.
                for folder in [f.name for f in self.out.iterdir() if f.is_dir()]:
                    self.rewrite_pose(folder, edit)
                code, output = summarise(self.out)
                self.assertEqual(code, bench.EXIT_FAIL, output)
                lines = [
                    line
                    for line in self.verdict()["problems"]
                    if line.startswith("release-kotlin-1/lite__real_punt.json: ")
                ]
                self.assertTrue(any(needle in line for line in lines), output)


class ContradictoryPoseFilesFromPrompt13(ContradictoryPoseFiles):
    SCHEMA = V1


# ---- what is compared as one measurement (P14-05) ---------------------------------------------


def shifted(document: dict) -> None:
    """The same frames read 1 ms later: consistent in itself, other times than the other runs."""
    for frame in document["frames"][1:]:
        frame["source_pts_ms"] += 1
        frame["pts_ms"] += 1
    document["duration_ms"] += 1


OTHER_MEASUREMENT = {
    "model": lambda d: d["model"].update(sha256="c" * 64),
    "model runtime": lambda d: d["model"].update(runtime_version="9.9.9"),
    "thresholds": lambda d: d["thresholds"].update(min_visibility=0.1),
    "num_poses": lambda d: d.update(num_poses=3),
    "display size": lambda d: d.update(display_width=640, display_height=360),
    "coded size": lambda d: d["decoder"].update(coded_width=640, coded_height=360),
    "rotation": lambda d: d["decoder"].update(rotation_degrees=180),
    "decoder": lambda d: d["decoder"].update(version="api37 c2.android.avc.decoder"),
    "frame times": shifted,
}
NAMED = {
    "model": "model",
    "model runtime": "model",
    "thresholds": "thresholds",
    "num_poses": "num_poses",
    "display size": "display size",
    "coded size": "decoder",
    "rotation": "decoder",
    "decoder": "decoder",
    "frame times": "frame times",
}


class OneMeasurement(Session):
    def folders(self, pattern: str = "*") -> list[str]:
        return sorted(f.name for f in self.out.glob(f"release-{pattern}") if f.is_dir())

    def check(self, pattern: str) -> None:
        for case, edit in OTHER_MEASUREMENT.items():
            with self.subTest(case=case):
                self.start()
                for folder in self.folders(pattern):
                    self.rewrite_pose(folder, edit)
                code, output = summarise(self.out)
                self.assertEqual(code, bench.EXIT_FAIL, output)
                wanted = f"lite {CLIP}: {NAMED[case]} "
                self.assertTrue(
                    any(line.startswith(wanted) for line in self.verdict()["problems"]), output
                )

    def test_one_round_that_is_another_measurement(self) -> None:
        self.check("kotlin-1")

    def test_one_converter_that_is_another_measurement(self) -> None:
        """Its rounds agree with each other: only the other converter contradicts them."""
        self.check("libyuv-*")

    def test_converters_may_see_different_things(self) -> None:
        """Their pixels differ slightly, so landmarks and even statuses may differ."""

        def other(document: dict) -> None:
            first(document)["landmarks"][0][0] = 0.50001
            last = document["frames"][-1]
            last.update(status="multiple_people", poses_detected=2)
            document["coverage"]["frames_no_pose"] -= 1
            document["coverage"]["frames_multiple_people"] += 1

        for folder in self.folders("libyuv-*"):
            self.rewrite_pose(folder, other)
        self.assert_accepted()

    def test_lite_and_full_are_two_measurements(self) -> None:
        for folder in self.folders():
            self.rewrite_pose(folder, lambda d: d["model"].update(sha256="c" * 64), model="full")
        self.assert_accepted()


class OneMeasurementFromPrompt13(OneMeasurement):
    SCHEMA = V1


# ---- the coverage of a run (P14-12) ------------------------------------------------------------


class RunCoverage(Session):
    def test_a_successful_run_without_coverage_is_not_complete(self) -> None:
        for kind in ("cold", "single", "pair-first", "pair-second"):
            clip = "real_punt_vfr.mp4" if kind == "pair-second" else CLIP
            with self.subTest(kind=kind):
                self.start()
                self.change(
                    "release-kotlin-1",
                    lambda d, kind=kind, clip=clip: self.run_of(d, kind, clip).pop("coverage"),
                )
                self.assert_fails(f"release-kotlin-1: {kind} lite {clip}: no coverage")

    def test_a_saved_prompt_13_session_keeps_its_rules(self) -> None:
        self.SCHEMA = V1
        self.start()
        for folder in [f.name for f in self.out.iterdir() if f.is_dir()]:
            self.change(folder, lambda d: [r.pop("coverage", None) for r in d["runs"]])
        self.assert_accepted()


if __name__ == "__main__":
    unittest.main()
