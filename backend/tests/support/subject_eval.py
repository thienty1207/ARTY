"""The 18 cases of ``app.tools.subject_check``: what was expected, what it says, and what the engine
gives out today for the same poses (P14-22).

Run from ``backend/`` (the engine needs NumPy):

    uv run --with numpy==2.5.5 python -m tests.support.subject_eval \
        --criteria ../tests/evidence/SPEC-003/subject/prompt15-criteria.json \
        --out ../tests/evidence/SPEC-003/subject/prompt15-synthetic.json

``--out`` is a new file: one that is there is not replaced, so to make a committed report again,
write it under another name and compare.

The expected verdicts are read from the criteria file, which was written first. The bodies are
drawn, so this shows that the rules follow their definitions. It gives no rate for real video and
says nothing about a model's poses.

With ``--work`` instead: MediaPipe on licensed clips that were shrunk and composed (see
``subject_clips``), counted by the rules of prompt15-criteria-video.json. WORK is a folder on a
drive Docker can mount; videos and poses stay there, and a pose that is there is not made again.
Needs the licensed clips, the models and the image arty-p3-dev:local:

    uv run --with numpy==2.5.5 python -m tests.support.subject_eval --work WORK \
        --out ../tests/evidence/SPEC-003/subject/prompt15-video.json

``--recount`` starts no container: it counts the poses in WORK again, for a new version of the
check. The cost stays that of the run which made the poses and names the version it timed.
WORK is new, empty or one that this tool or ``select_clips`` made before.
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
from statistics import median
from typing import Any, Literal

from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence, Rotation
from app.modules.pose.extract import extract_pose
from app.modules.pose.ports import RawLandmark
from app.tools.private_data import is_protected
from app.tools.subject_check import LIMITS, SCHEMA, VERSION, check_clip

from tests.support import select_work, subject_clips
from tests.support.pose_synthetic import TORSO, Body, kick, landmarks, smooth, standing, walking
from tests.support.subject_clips import Placed, Rect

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
    from app.modules.motion.phases import PhaseConfig

    motion = analyze_clip(pose, dominant_foot=foot, config=PhaseConfig(guess_without_mark=True))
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


# ---- licensed clips, shrunk and composed ---------------------------------------------------------

NOTHING_SAID = ("not_enough_evidence", "not_enough_landmarks")
STEADY_ONE_POSE = 0.6
STEADY_ON_OTHER = 0.9


def on_whom(
    pose: PoseSequence, frames: Sequence[Sequence[Placed]], max_wrong_share: float
) -> dict[str, Any]:
    """Criteria: who_a_pose_is_on, clip_truth and counting."""
    size = (pose.display_width, pose.display_height)
    on, switches, last = Counter[str](), 0, None
    shown = wrong_while_shown = 0
    for frame, placed in zip(pose.frames, frames, strict=True):
        hidden = subject_clips.covered(placed, "performer")
        is_shown = hidden is not None and hidden < 0.5
        shown += is_shown
        point = subject_clips.trunk(frame, size)
        if point is None:
            continue
        who = subject_clips.who_is_at(placed, *point)
        on[who] += 1
        wrong_while_shown += is_shown and who == "other"
        if who != "neither":
            switches += last not in (None, who)
            last = who
    total, one = len(pose.frames), sum(on.values())
    elsewhere = on["other"] + on["neither"]
    truth = "empty" if not one else "wrong" if elsewhere > max_wrong_share * one else "right"
    steady = None
    if shown == total:
        steady = one >= max(1, STEADY_ONE_POSE * total) and on["other"] >= STEADY_ON_OTHER * one
    return {
        "frames": total,
        "one_pose": one,
        "no_pose": pose.coverage.frames_no_pose,
        "several": pose.coverage.frames_multiple_people,
        "on": {who: on[who] for who in ("performer", "other", "neither")},
        "switches": switches,
        "truth": truth,
        "performer_shown": shown,
        "one_pose_on_other_while_shown": wrong_while_shown,
        "steadily_on_other_while_shown": steady,
    }


def at_reference(
    pose: PoseSequence, frames: Sequence[Sequence[Placed]], original: PoseSequence, height_px: float
) -> list[bool]:
    """Per frame: is the pose where the same model saw the body in the unchanged clip?"""
    size = (pose.display_width, pose.display_height)
    source_size = (original.display_width, original.display_height)
    result: list[bool] = []
    for frame, placed in zip(pose.frames, frames, strict=True):
        same = False
        point = subject_clips.trunk(frame, size)
        for one in placed:
            if one.who != "performer":
                continue
            first = subject_clips.trunk(original.frames[one.frame], source_size)
            if point is not None and first is not None:
                scale = one.rect.height / one.crop.height
                there = (
                    one.rect.x + (first[0] - one.crop.x) * scale,
                    one.rect.y + (first[1] - one.crop.y) * scale,
                )
                same = math.dist(point, there) <= 0.25 * height_px * scale
        result.append(same)
    return result


def angle_changes(
    pose: PoseSequence, original: PoseSequence, same: Sequence[bool]
) -> dict[str, dict[str, Any]]:
    """Degrees between the model's angles here and in the unchanged clip, frame by frame.
    ``frames`` counts the pairs compared out of the values the unchanged clip has."""
    from app.modules.motion.geometry import pixel_points, turn
    from app.modules.motion.metrics import metric_arrays

    here, there = (metric_arrays(pixel_points(p)) for p in (pose, original))
    result: dict[str, dict[str, Any]] = {}
    for joint in ("knee", "hip", "trunk_lean"):
        changes: list[float] = []
        possible = 0
        for metric in here:
            if joint not in metric:
                continue
            for a, b, usable in zip(here[metric], there[metric], same, strict=True):
                possible += math.isfinite(b)
                if usable and math.isfinite(a) and math.isfinite(b):
                    changes.append(abs(turn(float(b), float(a))))
        result[joint] = {"changes": changes, "frames": [len(changes), possible]}
    return result


def spread(values: Sequence[float]) -> dict[str, float | int | None]:
    ordered = sorted(values)
    if not ordered:
        return {"median_deg": None, "p95_deg": None, "n": 0}
    high = ordered[math.ceil(0.95 * len(ordered)) - 1]
    return {"median_deg": round(median(ordered), 2), "p95_deg": round(high, 2), "n": len(ordered)}


def video_rates(rows: Sequence[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Criteria: counting. Every rate is a pair of counts; over nothing it is null."""

    def total(name: str, among: Sequence[dict[str, Any]] = rows) -> int:
        return sum(row[name] for row in among)

    def held(among: Sequence[dict[str, Any]]) -> int:
        return total("withhold", among)

    def accepted(among: Sequence[dict[str, Any]], *, check: bool) -> int:
        return sum(
            row["engine_measurements"] > 0 and not (check and row["withhold"]) for row in among
        )

    wrong = [row for row in rows if row["truth"] == "wrong"]
    right = [row for row in rows if row["truth"] == "right"]
    alone = [row for row in right if row["group"] == "distance"]
    large = [row for row in alone if row["large_enough"]]
    small = [row for row in alone if not row["large_enough"]]
    beside = [row for row in right if row["group"] == "another_person"]
    shown = [row for row in rows if row["steadily_on_other_while_shown"] is not None]
    steady = [row for row in shown if row["steadily_on_other_while_shown"]]
    one = total("one_pose")
    counts = {
        "correct_subject_frames": (sum(row["on"]["performer"] for row in rows), one),
        "correct_subject_clips": (len(right), len(right) + len(wrong)),
        "wrong_accepted_today": (accepted(wrong, check=False), len(wrong)),
        "wrong_accepted_with_check": (accepted(wrong, check=True), len(wrong)),
        "wrong_not_withheld_by_check": (len(wrong) - held(wrong), len(wrong)),
        "rejected": (held(rows), len(rows)),
        "false_rejection": (held(large), len(large)),
        "small_withheld": (held(small), len(small)),
        "right_withheld_beside_another": (held(beside), len(beside)),
        "unknown": (sum(row["verdict"] in NOTHING_SAID for row in rows), len(rows)),
        "coverage": (one, total("frames")),
        "clips_with_a_switch": (sum(row["switches"] > 0 for row in rows), len(rows)),
        "one_pose_wrong_person_frames": (
            total("one_pose_on_other_while_shown"),
            total("performer_shown"),
        ),
        "one_pose_wrong_person_clips": (len(steady), len(shown)),
        "one_pose_wrong_person_accepted_today": (accepted(steady, check=False), len(steady)),
        "one_pose_wrong_person_accepted_with_check": (accepted(steady, check=True), len(steady)),
    }
    return {
        name: {"counts": [part, whole], "rate": round(part / whole, 4) if whole else None}
        for name, (part, whole) in counts.items()
    }


def by_size_and_motion(rows: Sequence[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The clips with somebody else in them, over both performers."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row["group"] == "another_person":
            name = f"{row['model']}, bystander x{row['size_ratio']}, {row['motion']}"
            groups.setdefault(name, []).append(row)
    wanted = (
        "correct_subject_clips",
        "wrong_accepted_today",
        "wrong_accepted_with_check",
        "one_pose_wrong_person_clips",
        "one_pose_wrong_person_accepted_with_check",
    )
    result: dict[str, dict[str, Any]] = {}
    for name, some in sorted(groups.items()):
        rates = video_rates(some)
        result[name] = {"clips": len(some), **{rate: rates[rate]["counts"] for rate in wanted}}
    return result


def _truth(path: Path) -> list[list[Placed]]:
    return [
        [
            Placed(p["who"], p["clip"], p["frame"], Rect(**p["crop"]), Rect(**p["rect"]))
            for p in frame["people"]
        ]
        for frame in json.loads(path.read_text(encoding="utf-8"))
    ]


def _verdict(pose: PoseSequence, foot: Foot | None) -> dict[str, Any]:
    report, today = check_clip(pose), engine_today(pose, foot)
    signals = report["signals"]
    names = ("left_leg_usable", "right_leg_usable", "largest_move", "body_height", "readable")
    flicker = signals["one_frame_jumps"]
    return {
        "verdict": report["verdict"],
        "reasons": report["reasons"],
        "withhold": report["withhold"],
        "signals": {name: signals[name]["value"] for name in names},
        "jumps": report["jumps"],
        "one_frame_jumps": [flicker["frames"], flicker["of_frames"]],
        "engine_measurements": today["measurements"],
        "engine_phases": today["phases"],
        "engine_kicking_side": today["kicking_side"],
    }


def _timing(folder: Path, variant: str, name: str) -> dict[str, Any]:
    return json.loads((folder / "timings" / variant / f"{name}.json").read_text(encoding="utf-8"))


def _cost(times: Sequence[dict[str, Any]]) -> dict[str, Any]:
    frames = sum(one["frames"] for one in times)
    inference = sum(one["inference_ms"] for one in times)
    check = sum(one["check_ms_best_of_3"] for one in times)
    longest = max(times, key=lambda one: one["check_ms_best_of_3"])
    return {
        "clips": len(times),
        "frames": frames,
        "inference_ms_per_frame": round(inference / frames, 2),
        "check_ms_per_frame": round(check / frames, 4),
        "check_share_of_inference": round(check / inference, 5),
        "slowest_check": {"ms": round(longest["check_ms_best_of_3"], 2), "of": longest["frames"]},
        "check_version": sorted({one.get("check_version", 0) for one in times}),
        "largest_check_peak_kib": round(max(one["check_peak_bytes"] for one in times) / 1024, 1),
    }


def evaluate_videos(folder: Path, criteria: dict[str, Any]) -> dict[str, Any]:
    """``folder`` is what the container wrote."""
    sources, limit = criteria["sources"], criteria["clip_truth"]["max_wrong_share"]
    references = json.loads((folder / "references.json").read_text(encoding="utf-8"))
    left_out = json.loads((folder / "left_out.json").read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []
    changes: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    times: dict[str, list[dict[str, Any]]] = {"lite": [], "full": []}

    def load(variant: str, name: str) -> PoseSequence:
        path = folder / "poses" / variant / f"{name}.json"
        return PoseSequence.model_validate_json(path.read_bytes())

    for clip in subject_clips.plan(criteria):
        if clip.name in left_out:
            continue
        both = clip.full_model or clip.group == "unchanged"
        for variant in ("lite", "full") if both else ("lite",):
            pose = load(variant, clip.name)
            times[variant].append(_timing(folder, variant, clip.name))
            said = _verdict(pose, sources[clip.performer]["foot"])
            what = {"clip": clip.name, "model": variant}
            if clip.canvas is None:
                counted = {
                    "frames": len(pose.frames),
                    "one_pose": pose.coverage.frames_with_one_pose,
                    "no_pose": pose.coverage.frames_no_pose,
                    "several": pose.coverage.frames_multiple_people,
                }
                unchanged.append({**what, **counted, **said})
                continue
            frames = _truth(folder / "truth" / f"{clip.name}.json")
            mine = next(p for frame in frames for p in frame if p.who == "performer")
            height = references[clip.performer]["height_px"]
            drawn = height * mine.rect.height / mine.crop.height
            share = drawn / max(clip.canvas)
            original = load(variant, f"unchanged-{clip.performer}")
            same = at_reference(pose, frames, original, height)
            seen = said["signals"]["body_height"]
            rows.append(
                {
                    **what,
                    "group": clip.group,
                    "performer": clip.performer,
                    "bystander": clip.bystander,
                    "canvas": list(clip.canvas),
                    "motion": clip.motion,
                    "size_ratio": clip.ratio,
                    "side": clip.side,
                    "added": clip.added,
                    "drawn_px": round(drawn, 1),
                    "drawn_share": round(share, 4),
                    "large_enough": drawn >= LIMITS.min_body_px and share >= LIMITS.min_body_share,
                    **on_whom(pose, frames, limit),
                    "at_the_reference": sum(same),
                    "seen_height_over_drawn": None if seen is None else round(seen / drawn, 3),
                    **said,
                }
            )
            if clip.group == "distance":
                size = str(clip.share) if isinstance(clip.share, str) else f"{clip.share:.3f}"
                moved = angle_changes(pose, original, same)
                changes.setdefault((variant, clip.performer, size), []).append(moved)

    rates: dict[str, Any] = {}
    for variant in ("lite", "full"):
        for performer in ("real_single_kick", "real_punt"):
            for name, group, added in (
                ("distance", "distance", False),
                ("another person, as registered", "another_person", False),
                ("another person, added later", "another_person", True),
            ):
                key = (variant, performer, group, added)
                some = [
                    row
                    for row in rows
                    if (row["model"], row["performer"], row["group"], row["added"]) == key
                ]
                if some:
                    rates[f"{variant}, {performer}, {name}"] = {
                        "clips": len(some),
                        "switches": sum(row["switches"] for row in some),
                        **video_rates(some),
                    }
    angles = [
        {
            "model": variant,
            "performer": performer,
            "share": size,
            "clips": len(some),
            **{
                joint: {
                    **spread([c for one in some for c in one[joint]["changes"]]),
                    "possible": sum(one[joint]["frames"][1] for one in some),
                }
                for joint in ("knee", "hip", "trunk_lean")
            },
        }
        for (variant, performer, size), some in changes.items()
    ]
    return {
        "rates": rates,
        "another_person_by_size_and_motion": by_size_and_motion(rows),
        "angles_against_the_unchanged_clip": angles,
        "cost": {variant: _cost(some) for variant, some in times.items()},
        "left_out_because_of_their_size": left_out,
        "reference_height_px": {name: r["height_px"] for name, r in references.items()},
        "unchanged": unchanged,
        "clips": rows,
    }


def video_report(work: Path, *, recount: bool = False) -> dict[str, Any]:
    if not recount:
        subject_clips.run_container(work)
    log = (work / "out/log.jsonl").read_text(encoding="utf-8").splitlines()
    criteria = subject_clips.CRITERIA
    return {
        "schema": "arty.subject_check_video/1",
        "check": {"schema": SCHEMA, "version": VERSION},
        "criteria_sha256": subject_clips.sha256_of_text(criteria),
        "what_this_is": "Licensed clips, shrunk and composed by us, and real MediaPipe. Truth is "
        "where each picture was placed. Three shot groups, so these are trials and no "
        "independent videos. Not filmed from far away.",
        "correct_subject_rate_on_unmodified_video": "NOT EVALUATED: no human label",
        "container_log": [json.loads(line) for line in log],
        **evaluate_videos(work / "out", json.loads(criteria.read_text(encoding="utf-8"))),
    }


def rows_on_lines(report: dict[str, Any]) -> str:
    """JSON with one line for each clip."""
    long = {"unchanged", "clips", "angles_against_the_unchanged_clip", "container_log"}
    parts = [
        f" {json.dumps(name)}: "
        + (
            "[\n" + ",\n".join(f"  {json.dumps(row)}" for row in value) + "\n ]"
            if name in long
            else json.dumps(value, indent=1).replace("\n", "\n ")
        )
        for name, value in report.items()
    ]
    return "{\n" + ",\n".join(parts) + "\n}\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument("--criteria", type=Path, help="the drawn bodies")
    what.add_argument("--work", type=Path, help="the licensed clips")
    parser.add_argument("--recount", action="store_true", help="with --work: only count its poses")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if any(is_protected(path) for path in (args.work or args.criteria, args.out)):
        parser.error("this is for licensed clips and drawn bodies, not for a protected folder")
    try:
        select_work.new_outputs([args.out])
        if args.work:
            text = rows_on_lines(video_report(args.work.resolve(), recount=args.recount))
            select_work.write_new(args.out, text)
            return 0
    except select_work.WorkError as error:
        parser.error(str(error))
    content = args.criteria.read_bytes()
    earlier = args.criteria.parent.parent / "reliability/prompt14-fps-criteria.json"
    report = {
        "schema": "arty.subject_check_synthetic/1",
        "check": {"schema": SCHEMA, "version": VERSION},
        "criteria_sha256": hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest(),
        "what_this_is": "Drawn bodies, no video and no model. Truth is how each scene was drawn.",
        **evaluate(json.loads(content), json.loads(earlier.read_text(encoding="utf-8"))),
    }
    select_work.write_new(args.out, json.dumps(report, indent=1) + "\n")
    print(json.dumps(report["summary"], indent=1))
    print(f"3600 frames checked in {seconds_for(3600):.3f} s (not in the file: it varies)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
