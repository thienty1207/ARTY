"""The 18 cases of ``app.tools.subject_check``: what was expected, what it says, and what the engine
gives out today for the same poses (P14-22).

Run from ``backend/`` (the engine needs NumPy):

    uv run --with numpy==2.5.5 python -m tests.support.subject_eval \
        --criteria ../tests/evidence/SPEC-003/subject/prompt15-criteria.json \
        --out ../tests/evidence/SPEC-003/subject/prompt15-synthetic.json

The expected verdicts are read from the criteria file, which was written first. The bodies are
drawn, so this shows that the rules follow their definitions. It gives no rate for real video and
says nothing about a model's poses.
"""

import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence, Rotation
from app.modules.pose.extract import extract_pose
from app.modules.pose.ports import RawLandmark
from app.tools.subject_check import SCHEMA, VERSION, check_clip

from tests.support.pose_synthetic import TORSO, Body, kick, landmarks, smooth, standing, walking

type Foot = Literal["right", "left"]
type Motion = Callable[[float], Body]
SECONDS = 2.6
CHANGE = 1.2  # when the scenes with a change change: the kicking leg is drawn back


def never(_t: float) -> bool:
    return False


def during(start: float, end: float) -> Callable[[float], bool]:
    return lambda t: start <= t < end


@dataclass(frozen=True)
class Scene:
    """What is in the picture at each moment, in seconds. ``times`` turns the frame rate into the
    moments that were filmed and the times that were written down."""

    body: Motion
    size: tuple[int, int] = (1280, 720)
    seconds: float = SECONDS
    nobody: Callable[[float], bool] = never
    two: Callable[[float], bool] = never
    two_frames: Callable[[int], bool] = lambda _i: False
    lost_frames: Callable[[int], bool] = lambda _i: False
    jump_at: float | None = None
    hidden: dict[str, Callable[[float], bool]] = field(default_factory=dict[str, Any])
    rotation: Rotation = 0
    keep: Callable[[int, float], bool] = lambda _i, _t: True
    written: Callable[[int, list[int]], int | None] = lambda i, times: times[i]
    uneven: bool = False


def at(motion: Motion, scale: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> Motion:
    def body(t: float) -> Body:
        return {n: (x * scale + dx, y * scale + dy) for n, (x, y) in motion(t).items()}

    return body


def moved(motion: Motion, offset: Callable[[float], tuple[float, float]]) -> Motion:
    """The whole picture moves: a camera, or a body that does so."""

    def body(t: float) -> Body:
        dx, dy = offset(t)
        return {n: (x + dx, y + dy) for n, (x, y) in motion(t).items()}

    return body


def zoomed(motion: Motion, zoom: Callable[[float], float]) -> Motion:
    """About the middle of a 1280x720 picture."""

    def body(t: float) -> Body:
        k = zoom(t)
        return {n: (640 + k * (x - 640), 360 + k * (y - 360)) for n, (x, y) in motion(t).items()}

    return body


def then(first: Motion, other: Motion, change: float = CHANGE) -> Motion:
    return lambda t: first(t) if t < change else other(t)


def turning(t: float) -> Body:
    """Shoulders 135 px and hips 100 px wide (0.26 and 0.19 of the height) facing the camera."""
    aside = math.cos(math.pi / 2 * smooth(t, 1.0, 1.4))
    half = {"shoulder": 67.5, "elbow": 75.0, "wrist": 75.0}
    result: Body = {}
    for name, (_, y) in standing(t).items():
        side, joint = name.split("_")
        result[name] = (640 + (1 if side == "left" else -1) * half.get(joint, 50.0) * aside, y)
    return result


def bending(t: float, *, to_camera: bool = False) -> Body:
    """Down in 0.4 s and up in 0.4 s: across the picture, or towards the camera (the trunk is
    drawn a fifth as long)."""
    down = smooth(t, 1.0, 1.4) - smooth(t, 1.4, 1.8)
    result = dict(standing(t))
    for name in ("left_shoulder", "right_shoulder"):
        x, y = result[name.replace("shoulder", "hip")]
        lean = 0.0 if to_camera else math.pi / 2 * down
        long = TORSO * (1 - 0.8 * down if to_camera else 1)
        result[name] = (x + long * math.sin(lean), y - long * math.cos(lean))
    return result


def quarter_rates(i: int, t: float) -> bool:
    """The full rate, a half and a quarter of it, by thirds of 1.2 s."""
    return i % (1, 2, 4)[int(t * 1000) // 400 % 3] == 0


KICKING = ("right_knee", "right_ankle")
PORTRAIT = (1080, 1920)
WIDE = (1920, 1080)
upright = at(kick, 1.2, 0, 600)  # 625 px in a portrait picture


def _hide(names: Sequence[str], when: Callable[[float], bool]) -> dict[str, Any]:
    return dict.fromkeys(names, when)


SCENES: dict[str, Scene] = {
    "full_body_near": Scene(at(kick, 1.5), WIDE),
    "fast_kick": Scene(lambda t: kick(1.5 * t), seconds=SECONDS / 1.5),
    "turning": Scene(turning),
    "bending": Scene(bending),
    "bending_to_camera": Scene(lambda t: bending(t, to_camera=True)),
    "running_at_camera": Scene(
        zoomed(at(walking, 1, 240, -40), lambda t: 0.5 + 0.5 * min(t / 1.5, 1.0))
    ),
    "far": Scene(at(kick, 0.3, 700, 500), WIDE),
    "far_but_readable": Scene(at(kick, 0.577, 600, 400), WIDE),
    "two_people": Scene(kick, two=lambda _t: True),
    "second_person_one_frame": Scene(kick, two_frames=lambda i: i == 20),
    "crossing": Scene(kick, two=during(0.9, 1.7)),
    "brief_crossing": Scene(kick, two=during(1.2, 1.35)),
    "crossing_then_the_other": Scene(then(kick, at(kick, 1, 208), 1.3), two=during(1.2, 1.35)),
    "leaving": Scene(
        moved(kick, lambda t: (1200 * max(0.0, t - 1.9), 0)),
        seconds=3.6,
        nobody=lambda t: 600 + 1200 * max(0.0, t - 1.9) >= 1280,
    ),
    "entering": Scene(lambda t: at(kick, 1, -200)(t - 0.8), seconds=3.4, nobody=lambda t: t < 0.8),
    "run_across": Scene(moved(kick, lambda t: (-120 + 500 * min(t, 1.0), 0))),
    "replaced": Scene(then(kick, at(standing, 0.55, 880, 250))),
    "replaced_same_size": Scene(then(kick, at(standing, 1, 700))),
    "landmark_jump": Scene(kick, jump_at=1.0),
    "knee_hidden": Scene(kick, hidden=_hide(KICKING[:1], lambda _t: True)),
    "knee_hidden_briefly": Scene(kick, hidden=_hide(KICKING[:1], during(0.3, 0.6))),
    "leg_hidden": Scene(kick, hidden=_hide(KICKING, during(0.8, 9))),
    "leg_hidden_briefly": Scene(kick, hidden=_hide(KICKING, during(0.3, 0.55))),
    "leg_hidden_in_strike": Scene(kick, hidden=_hide(KICKING, during(1.35, 1.65))),
    "often_lost": Scene(kick, nobody=lambda t: int(t * 1000) // 200 % 2 == 1),
    "short_gap": Scene(kick, nobody=during(0.4, 0.6)),
    "camera_jerk": Scene(moved(kick, lambda t: (400.0 if t >= CHANGE else 0.0, 0))),
    "hand_shake": Scene(
        moved(
            kick,
            lambda t: (
                12 * math.sin(14 * math.pi * t) + 5 * math.sin(22 * math.pi * t),
                12 * math.cos(14 * math.pi * t) + 5 * math.cos(22 * math.pi * t),
            ),
        )
    ),
    "lens_change": Scene(zoomed(kick, lambda t: 0.6 if t < CHANGE else 1.0)),
    "smooth_zoom": Scene(zoomed(kick, lambda t: 0.6 + 0.4 * min(1, max(0, (t - 0.8) / 0.8)))),
    "pan": Scene(moved(kick, lambda t: (300 - 250 * t, 0))),
    "portrait": Scene(upright, PORTRAIT),
    "portrait_smaller": Scene(at(kick, 0.7, 200, 800), PORTRAIT),
    "portrait_far": Scene(at(kick, 0.4, 300, 900), PORTRAIT),
    "landscape": Scene(kick),
    "landscape_smaller": Scene(at(kick, 0.5, 300, 250)),
    "strong_vfr": Scene(kick, keep=quarter_rates),
    "light_vfr": Scene(kick, uneven=True),
    "vfr_replaced": Scene(then(kick, at(standing, 0.55, 880, 250), 1.3), keep=quarter_rates),
    "rotation_90": Scene(upright, PORTRAIT, rotation=90),
    "rotation_270": Scene(upright, PORTRAIT, rotation=270),
    "rotation_replaced": Scene(then(upright, at(standing, 0.66, 640, 300)), PORTRAIT, rotation=90),
    "half_the_times_bad": Scene(kick, written=lambda i, times: times[i - i % 2]),
    "clock_jumps": Scene(
        kick, written=lambda i, times: times[i] + (3000 if times[i] >= 1000 * CHANGE else 0)
    ),
    "no_times": Scene(kick, written=lambda _i, _times: None),
    "few_times_bad": Scene(kick, written=lambda i, times: times[i - (i % 20 == 7)]),
    "walking": Scene(walking),
    "standing": Scene(standing),
    "background": Scene(kick, two_frames=lambda i: i % 20 == 7, lost_frames=lambda i: i % 25 == 11),
    "background_once": Scene(kick, two_frames=lambda i: i == 20, lost_frames=lambda i: i == 30),
    "background_often": Scene(kick, two_frames=lambda i: i % 6 == 3),
    "wrong_person_all_clip": Scene(walking),
}


def _filmed(scene: Scene, fps: int) -> list[int]:
    """The frame times in ms. ``uneven``: every interval is up to a quarter off, in a fixed way."""
    step, times, now = 1000 / fps, list[int](), 0.0
    for i in range(math.ceil(scene.seconds * fps)):
        if scene.keep(i, now / 1000):
            times.append(round(now))
        now += step * (1 + (0.25 * math.sin(2.4 * i) if scene.uneven else 0.0))
    return times


def _left(person: Body, width: int) -> Body:
    other = {"left": "right", "right": "left"}
    return {
        f"{other[side]}_{joint}": (width - x, y)
        for name, (x, y) in person.items()
        for side, joint in [name.split("_")]
    }


def build(scene: Scene, fps: int, foot: Foot) -> PoseSequence:
    width, height = scene.size
    times = _filmed(scene, fps)
    jump = (
        min(range(len(times)), key=lambda i: abs(times[i] - 1000 * scene.jump_at))
        if scene.jump_at is not None
        else None
    )
    people: list[list[list[RawLandmark]]] = []
    for i, ms in enumerate(times):
        t = ms / 1000
        body = dict(scene.body(t))
        if i == jump:
            for name in ("right_hip", "right_ankle"):
                body[name] = (body[name][0] + 200, body[name][1] - 200)
        hidden = [name for name, when in scene.hidden.items() if when(t)]
        if foot == "left":
            body = _left(body, width)
            hidden = [name.replace("right", "left") for name in hidden]
        person = landmarks(body, width, height, hidden=hidden)
        if scene.nobody(t) or scene.lost_frames(i):
            people.append([])
        else:
            people.append([person] * (2 if scene.two(t) or scene.two_frames(i) else 1))
    pose, _ = extract_pose(
        clip_id="clip-synthetic",
        role="single",
        source_kind="fake",
        source=FakeFrameSource(
            [scene.written(i, times) for i in range(len(times))],
            width=width,
            height=height,
            rotation=scene.rotation,
        ),
        estimator=FakeEstimator(lambda position: people[position]),
    )
    return pose


def runs(criteria: dict[str, Any]) -> Iterator[tuple[dict[str, Any], int, Foot]]:
    for item in criteria["matrix"]:
        for fps in criteria["grid"]["fps"]:
            for foot in criteria["grid"]["foot"]:
                yield item, fps, foot


def withholds(criteria: dict[str, Any], verdict: str) -> bool:
    [stop] = {
        v["withhold"] for v in criteria["verdicts_in_order_of_priority"] if v["verdict"] == verdict
    }
    return stop


def as_expected(criteria: dict[str, Any], item: dict[str, Any], report: dict[str, Any]) -> bool:
    expected = item["expected"]
    return (report["verdict"], report["withhold"]) == (expected, withholds(criteria, expected))


def outcome(truth: str, withhold: bool, role: str = "case") -> str:
    """How a run counts, by the ``counting`` rules of the criteria."""
    if truth == "undecidable":
        return "undecidable"
    if truth == "honest":
        return "false_rejection" if withhold else "accepted"
    if withhold:
        return "withheld"
    return "known_limit" if role == "limit" else "wrong_acceptance"


def engine_today(pose: PoseSequence, foot: Foot | None) -> dict[str, Any]:
    """What the unchanged engine gives out for these poses, told the foot as a user would."""
    from app.modules.motion.analyze import analyze_clip

    motion = analyze_clip(pose, dominant_foot=foot)
    return {
        "measurements": sum(o.value is not None for o in motion.observations),
        "phases": [p.phase_id for p in motion.phases if p.status == "observed"],
        "kicking_side": motion.kicking_side.side,
    }


def earlier_honest_clips(fps_criteria: dict[str, Any]) -> Iterator[tuple[str, PoseSequence]]:
    """The clips of the reliability and the FPS experiments, as those build them."""
    from tests.support import fps_eval, reliability_eval

    for i, scenario in enumerate(reliability_eval.synthetic_scenarios()):
        yield f"reliability {i}: {scenario['name']}", reliability_eval.build(scenario)
    for split, clips in (
        ("tuning", fps_eval.tuning_clips(fps_criteria["tuning"])),
        ("held_out", fps_eval.held_out_clips(fps_criteria["held_out"])),
    ):
        for clip in clips:
            yield f"{split}: {clip.name}", fps_eval.build(clip)


def evaluate(criteria: dict[str, Any], fps_criteria: dict[str, Any]) -> dict[str, Any]:
    items: dict[str, dict[str, Any]] = {}
    counts: Counter[str] = Counter()
    for item, fps, foot in runs(criteria):
        pose = build(SCENES[item["item"]], fps, foot)
        report = check_clip(pose)
        counted = outcome(item["truth"], report["withhold"], item["role"])
        counts[counted] += 1
        row = items.setdefault(item["item"], {**item, "as_expected": True, "runs": []})
        row["as_expected"] &= as_expected(criteria, item, report)
        row["runs"].append(
            {
                "fps": fps,
                "foot": foot,
                "frames": pose.coverage.frames_decoded,
                "verdict": report["verdict"],
                "reasons": report["reasons"],
                "withhold": report["withhold"],
                "counted_as": counted,
                "engine_today": engine_today(pose, foot),
            }
        )
    earlier: Counter[str] = Counter()
    refused: list[dict[str, Any]] = []
    for name, pose in earlier_honest_clips(fps_criteria):
        report = check_clip(pose)
        earlier[name.split()[0].strip(":")] += 1
        if report["withhold"]:
            refused.append({"clip": name, "reasons": report["reasons"]})
    unsafe = [run for row in items.values() if row["truth"] == "unsafe" for run in row["runs"]]
    return {
        "summary": {
            "items": len(items),
            "runs": sum(counts.values()),
            "items_as_expected": sum(row["as_expected"] for row in items.values()),
            "counted_as": dict(sorted(counts.items())),
            "earlier_honest_clips": dict(earlier),
            "earlier_honest_clips_withheld": len(refused),
            "unsafe_runs": len(unsafe),
            "unsafe_runs_with_engine_measurements_today": sum(
                run["engine_today"]["measurements"] > 0 for run in unsafe
            ),
        },
        "earlier_honest_clips_withheld": refused,
        "items": list(items.values()),
    }


def seconds_for(frames: int) -> float:
    """Wall time of one check of an honest walk of ``frames`` frames at 60 fps, best of three."""
    pose = build(Scene(standing, seconds=frames / 60), 60, "right")
    taken: list[float] = []
    for _ in range(3):
        start = time.perf_counter()
        check_clip(pose)
        taken.append(time.perf_counter() - start)
    return min(taken)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--criteria", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    content = args.criteria.read_bytes()
    earlier = args.criteria.parent.parent / "reliability/prompt14-fps-criteria.json"
    report = {
        "schema": "arty.subject_check_synthetic/1",
        "check": {"schema": SCHEMA, "version": VERSION},
        "criteria_sha256": hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest(),
        "what_this_is": "Drawn bodies, no video and no model. Truth is how each scene was drawn.",
        **evaluate(json.loads(content), json.loads(earlier.read_text(encoding="utf-8"))),
    }
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["summary"], indent=1))
    print(f"3600 frames checked in {seconds_for(3600):.3f} s (not in the file: it varies)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
