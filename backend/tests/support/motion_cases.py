"""Shared cases for the Python and Dart motion engines (tests/contract/motion_cases.v1.json.gz).

    python -m tests.support.motion_cases OUT.json.gz [--licensed NAME=POSE.json ...]
    python -m tests.support.motion_cases --add FILE.json.gz
    python -m tests.support.motion_cases --again FILE.json.gz
    python -m tests.support.motion_cases --medians OUT.json
    python -m tests.support.motion_cases --example OUT.json

Three kinds: ``geometry`` states the right answer itself (angles worked out by hand, missing or
unusable points); ``python`` records what the Python reference gives on synthetic skeletons, for
the Dart engine to reproduce; ``licensed`` does the same on PoseSequences the models produced from
licensed clips (numbers only). The Python tests recompute every case too.

``--medians`` writes the cases of the median trunk lean instead (P14-20,
tests/contract/motion_median_cases.v1.json). ``--add`` appends the cases that the file does not have
yet. ``--again`` records every answer anew, for a new version of a method, with the licensed poses
of the file itself. Each case names the versions it was recorded with; the whole file was last
recorded with version 3 of the phases (ADR-034). ``--example`` writes the synthetic session
tests/contract/pose_motion.v2.example.json.

Without a mark the engine gives no phases. The cases run with ``guess_without_mark``, so that both
engines are still compared on the rules behind it; one with ``"guess_without_mark": false`` runs as
the app does.
"""

import argparse
import gzip
import json
import math
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import PHASE_METHOD, PHASE_METHOD_VERSION, Side
from app.modules.motion.metrics import METHOD_VERSIONS
from app.modules.motion.phases import PhaseConfig
from app.modules.motion.reliability import assess
from app.modules.pose.domain import PoseSequence, Role
from app.modules.pose.ports import InputError, RawLandmark

from tests.support.pose_synthetic import (
    Body,
    bent_while_moving,
    clip,
    exactly,
    fast_twice,
    forward_and_back,
    heels_up,
    kick,
    kick_after_a_step,
    kick_and_flick,
    landmarks,
    leaning,
    mirrored,
    noisy,
    on_a_grid,
    quick_step_then_kick,
    sequence,
    side_view,
    slow_kick_after_a_step,
    smooth,
    standing,
    stepped,
    trunk_at,
    turned,
    two_kicks,
    upside_down,
    walking,
)

SCHEMA = "arty.motion_cases/1"
WIDTH, HEIGHT = 1280, 720
GUESS = PhaseConfig(guess_without_mark=True)
RECORDED_WITH = {**METHOD_VERSIONS, PHASE_METHOD: PHASE_METHOD_VERSION}


def config_of(case: dict[str, Any]) -> PhaseConfig:
    # The defaults themselves for a case of the app, so that a change of a default is seen there.
    return PhaseConfig() if case.get("guess_without_mark") is False else GUESS


def _times(fps: float, seconds: float = 2.6) -> list[int]:
    return [round(i * 1000 / fps) for i in range(int(seconds * fps))]


def _rounded_points(body: list[RawLandmark]) -> list[RawLandmark]:
    """5 decimals, as the Android producer writes them; keeps the file small and exact."""
    return [RawLandmark(round(p.x, 5), round(p.y, 5), p.z, p.visibility, p.presence) for p in body]


def _pose(
    motion: Callable[[float], Body],
    pts_ms: Sequence[int | None],
    *,
    hidden: dict[int, tuple[str, ...]] | None = None,
    people: dict[int, int] | None = None,
    size: tuple[int, int] = (WIDTH, HEIGHT),
    role: Role = "single",
    clip_id: str = "clip-synthetic",
    frame_time: Callable[[int], float] | None = None,
) -> PoseSequence:
    hidden, people = hidden or {}, people or {}
    bodies = []
    for i, t in enumerate(pts_ms):
        at = frame_time(i) if frame_time else (t or 0) / 1000
        points = _rounded_points(landmarks(motion(at), *size, hidden=hidden.get(i, ())))
        bodies.append([points] * people.get(i, 1))
    return sequence(bodies, pts_ms, width=size[0], height=size[1], role=role, clip_id=clip_id)


def _mirrored(motion: Callable[[float], Body]) -> Callable[[float], Body]:
    swap = {"left": "right", "right": "left"}

    def body(t: float) -> Body:
        return {f"{swap[k.split('_')[0]]}_{k.split('_', 1)[1]}": v for k, v in motion(t).items()}

    return body


# --- independent geometry ---------------------------------------------------------------------


def _leg_body(ankle: tuple[float, float]) -> Body:
    """Right hip 100 px above the knee; the knee angle is set by where the ankle is."""
    return {"right_hip": (600.0, 300.0), "right_knee": (600.0, 400.0), "right_ankle": ankle}


def _angle_body(degrees: float) -> Body:
    radians = math.radians(degrees)
    return _leg_body((600 + 100 * math.sin(radians), 400 - 100 * math.cos(radians)))


def _still(body: Body, *, edit: Callable[[list[RawLandmark]], None] | None = None) -> PoseSequence:
    points = landmarks(body, WIDTH, HEIGHT)
    if edit:
        edit(points)
    return sequence([[points]] * 3, [0, 33, 66])


def _set(name: str, **changes: float) -> Callable[[list[RawLandmark]], None]:
    from app.modules.pose.landmarks import INDEX

    def edit(points: list[RawLandmark]) -> None:
        p = points[INDEX[name]]
        points[INDEX[name]] = RawLandmark(
            changes.get("x", p.x), changes.get("y", p.y), p.z,
            changes.get("visibility", p.visibility), changes.get("presence", p.presence),
        )  # fmt: skip

    return edit


def geometry_pose(degrees: float) -> PoseSequence:
    """Three frames with the right knee at an exact angle."""
    return _still(_angle_body(degrees))


def geometry_cases() -> list[dict[str, Any]]:
    cases: list[tuple[str, PoseSequence, float | None]] = [
        (f"knee_{degrees}_degrees", geometry_pose(degrees), float(degrees))
        for degrees in (0, 45, 90, 135, 180)
    ]
    cases += [
        ("ankle_on_knee", _still(_leg_body((600.0, 400.0))), None),
        (
            "ankle_low_visibility",
            _still(_angle_body(90), edit=_set("right_ankle", visibility=0.2)),
            None,
        ),
        (
            "ankle_low_presence",
            _still(_angle_body(90), edit=_set("right_ankle", presence=0.2)),
            None,
        ),
        ("ankle_out_of_frame", _still(_angle_body(90), edit=_set("right_ankle", x=1.2)), None),
    ]
    missing = _still(_angle_body(90)).model_dump(mode="json")
    for frame in missing["frames"]:
        frame["landmarks"][28] = [None, None, 0.0, 0.99, 0.99]  # right ankle
    cases.append(("ankle_missing", PoseSequence.model_validate(missing), None))
    return [
        {
            "name": name,
            "kind": "geometry",
            "pose": pose.model_dump(mode="json"),
            "dominant_foot": "right",
            "contact_pts_ms": None,
            "right_knee_angle_degrees": truth,
        }
        for name, pose, truth in cases
    ]


# --- invented players (P17-QA-5) --------------------------------------------------------------


@dataclass(frozen=True)
class Run:
    """Stand, ``steps`` running steps (``hz`` strides a second), then a right-footed kick."""

    steps: int = 1
    hz: float = 1.4
    amp: float = 30.0  # thigh swing of a step, degrees
    step_knee: float = 60.0  # knee interior angle in a step, 180 is straight
    back_s: float = 0.35
    strike_s: float = 0.35
    back_thigh: float = 30.0
    knee: float = 80.0  # at the top of the backswing
    front_thigh: float = 70.0

    lead = 0.6

    @property
    def run_s(self) -> float:
        return self.lead + self.steps / (2 * self.hz)

    @property
    def start(self) -> float:
        return self.run_s + self.back_s

    @property
    def seconds(self) -> float:
        return self.start + self.strike_s + 1.2

    @property
    def top_ms(self) -> int:
        return round(self.start * 1000)

    def body(self, t: float) -> Body:
        run_s, lead = self.run_s, self.lead
        travel = 0.0
        if self.steps:
            travel = 110 * self.steps * min(1.0, max(0.0, (t - lead) / (run_s - lead)))
        hip_x = 200 + travel + 100 * smooth(t, run_s, self.start + 0.2)
        stride, bend, left = 0.0, 0.0, (0.0, 176.0)
        if self.steps and lead < t < run_s:
            phase = 2 * math.pi * self.hz * (t - run_s)
            fade = (1 - smooth(t, run_s - 0.15, run_s)) * smooth(t, lead, lead + 0.15)
            deep = 175 - self.step_knee
            stride = self.amp * math.sin(phase) * fade
            bend = deep * max(0.0, math.cos(phase)) ** 2 * fade
            left = (
                self.amp * math.sin(phase + math.pi) * fade,
                176 - deep * max(0.0, math.cos(phase + math.pi)) ** 2 * fade,
            )
        thigh = (
            stride
            - self.back_thigh * smooth(t, run_s, run_s + self.back_s)
            + (self.back_thigh + self.front_thigh)
            * smooth(t, self.start, self.start + self.strike_s)
        )
        knee = (
            175
            - bend
            - (175 - self.knee) * smooth(t, run_s + 0.04, run_s + self.back_s)
            + (170 - self.knee) * smooth(t, self.start, self.start + 0.6 * self.strike_s)
        )
        return side_view(hip_x, (thigh, knee), left)

    @property
    def contact_ms(self) -> int:
        for ms in range(self.top_ms, round(self.seconds * 1000)):
            body = self.body(ms / 1000)
            if body["right_ankle"][0] >= body["right_hip"][0]:
                return ms
        raise AssertionError("the ankle never passes the hip")


def run_pose(
    kick: Run, *, fps: float = 30, hidden_ms: tuple[int, int] | None = None, view: float = 0
) -> PoseSequence:
    """``hidden_ms``: the kicking ankle is out of sight, counted from the contact."""
    motion = turned(kick.body, view) if view else kick.body

    def hidden(frame: int) -> tuple[str, ...]:
        if hidden_ms is None:
            return ()
        ms = round(frame * 1000 / fps) - kick.contact_ms
        return ("right_ankle",) if hidden_ms[0] <= ms < hidden_ms[1] else ()

    return clip(motion, seconds=kick.seconds, fps=fps, hidden=hidden)


USELESS_MARK = Run(knee=110)
HIDDEN_TOP = Run(steps=0, knee=50, back_s=0.45, strike_s=0.25)


# --- python compatibility ---------------------------------------------------------------------


def _python_specs() -> list[dict[str, Any]]:
    fifteen, thirty = _times(15), _times(30)
    duplicated = list(fifteen)
    for i in (5, 6, 20):
        duplicated[i] = duplicated[i - 1]
    missing: list[int | None] = list(fifteen)
    for i in (7, 8, 25):
        missing[i] = None
    backwards = list(fifteen)
    backwards[12], backwards[28] = backwards[10], backwards[3]
    vfr = [t for i, t in enumerate(thirty) if i % 3 != 2]
    nobody = dict.fromkeys(range(39), 0)
    crowded = dict.fromkeys(range(0, 39, 3), 2)
    arm = dict.fromkeys(range(34, 39), ("right_elbow",))
    leg = dict.fromkeys(range(21, 25), ("right_ankle",))

    def at_15(frame: int) -> float:
        return frame / 15

    def case(
        name: str, pose: PoseSequence, foot: str | None = "right", **extra: Any
    ) -> dict[str, Any]:
        return {"name": name, "pose": pose, "foot": foot, **extra}

    return [
        case("right_kick_30fps", _pose(kick, thirty), reliability=True),
        case("right_kick_inferred_side", _pose(kick, fifteen), None),
        case("left_kick", _pose(_mirrored(kick), fifteen), "left"),
        case("wrong_foot_answer", _pose(kick, fifteen), "left"),
        case("variable_frame_rate", _pose(kick, vfr), reliability=True),
        case("portrait_display", _pose(kick, fifteen, size=(720, 1280))),
        case("two_kicks", _pose(two_kicks, _times(15, 4.2))),
        case("walking", _pose(walking, fifteen), None, reliability=True),
        case("standing", _pose(standing, fifteen), None),
        case("nobody", _pose(kick, fifteen, people=nobody)),
        case("mostly_two_people", _pose(kick, fifteen, people=crowded)),
        case("second_person_in_swing", _pose(kick, thirty, people={44: 2}), reliability=True),
        case("no_approach", _pose(lambda t: kick(t + 1.0), _times(15, 1.6))),
        case("contact_at_peak", _pose(kick, thirty), contact=1600, reliability=True),
        case("contact_before_backswing", _pose(kick, fifteen), contact=500),
        case("contact_after_settling", _pose(kick, fifteen), contact=2400),
        case("one_or_two_frames_per_phase", _pose(kick, _times(8)), reliability=True),
        case("arm_hidden_in_preparation", _pose(kick, thirty, hidden=arm), reliability=True),
        case("leg_hidden_in_swing", _pose(kick, fifteen, hidden=leg)),
        case("duplicate_timestamps", _pose(kick, duplicated, frame_time=at_15)),
        case("missing_timestamps", _pose(kick, missing, frame_time=at_15), reliability=True),
        case("backwards_timestamps", _pose(kick, backwards, frame_time=at_15)),
        case("long_clip_600_frames", _pose(kick, _times(30, 20.0))),
        case("fps_24", _pose(kick, _times(24))),
        case("fps_60", _pose(kick, _times(60))),
        # P14-18: a lean of 179 and one of -179 degrees are 2 degrees apart, not 358.
        case(
            "upside_down_sway",
            _pose(lambda t: upside_down(round(t * 30)), _times(30, 2.5)),
            None,
            reliability=True,
        ),
        *_unclear_specs(),
    ]


def _unclear_specs() -> list[dict[str, Any]]:
    """P17-01: the ankle between walking and a kick seen from the side. ``stepped`` says its speed:
    3 units are exactly 6 torso lengths a second, 5 are exactly 10; the fastest frame is at 875."""
    front = _pose(turned(kick, 70), _times(30))
    walk = _pose(walking, _times(30, 3.0))
    specs: list[tuple[str, PoseSequence, Side | None, int | None, bool]] = [
        ("front_kick_without_a_mark", front, None, None, True),
        ("front_kick_with_a_mark", front, None, 1600, True),
        ("front_kick_with_a_mark_and_a_foot", front, "right", 1600, False),
        ("front_kick_of_the_other_foot_with_a_mark", front, "left", 1600, False),
        ("front_kick_with_a_mark_far_away", front, None, 300, False),
        ("walking_with_a_mark", walk, None, 1500, False),
        ("walking_with_a_mark_and_a_foot", walk, "right", 1500, False),
        ("just_below_6_with_a_mark", stepped(3, step_ms=126), "right", 876, False),
        ("exactly_6_without_a_mark", stepped(3), "right", None, False),
        ("exactly_6_with_a_mark", stepped(3), None, 875, False),
        ("exactly_6_mark_500_ms_before", stepped(3), "right", 375, False),
        ("exactly_6_mark_501_ms_before", stepped(3), "right", 374, False),
        ("exactly_6_mark_500_ms_after", stepped(3), "right", 1375, False),
        ("exactly_6_mark_501_ms_after", stepped(3), "right", 1376, False),
        ("just_below_10_without_a_mark", stepped(5, step_ms=126), "right", None, False),
        ("exactly_10_without_a_mark", stepped(5), "right", None, False),
        ("exactly_10_with_a_mark", stepped(5), "right", 875, False),
        ("both_legs_between_with_a_mark", stepped(4, 3), None, 875, False),
        ("exactly_10_on_the_other_leg_with_a_mark", stepped(4, 5), "right", 875, False),
        *_turned_specs(),
        *_marked_specs(),
    ]
    return [
        {"name": name, "pose": pose, "foot": foot, "contact": mark, "reliability": judged}
        for name, pose, foot, mark, judged in specs
    ] + _as_in_the_app_specs()  # fmt: skip


def _as_in_the_app_specs() -> list[dict[str, Any]]:
    """P17-AI-7: no mark, no phases; a mark that no strike is near; a top near a gap."""
    shot, gap = _pose(kick, _times(30)), run_pose(HIDDEN_TOP, hidden_ms=(-250, 0))
    run, early = run_pose(USELESS_MARK), HIDDEN_TOP.contact_ms - 80
    step = _pose(kick_after_a_step(70, 45), _times(30))
    quick = _pose(quick_step_then_kick, _times(60, 2.1))
    late = _pose(kick, _times(30), hidden=dict.fromkeys(range(29, 34), ("right_knee",)))
    specs: list[tuple[str, PoseSequence, Side | None, int | None, bool, bool]] = [
        ("app_kick_without_a_mark", shot, "right", None, True, False),
        ("app_kick_without_a_mark_or_a_foot", shot, None, None, False, False),
        ("app_kick_with_a_mark", shot, "right", 1600, True, False),
        # Also where the movement would say more: without a mark nobody asks which leg kicked.
        ("app_walking_without_a_mark", _pose(walking, _times(30)), "right", None, False, False),
        ("app_two_kicks_without_a_mark", _pose(two_kicks, _times(15, 4.2)), "right", None, False,
         False),
        ("app_step_then_kick_without_a_mark", step, "right", None, False, False),
        ("mark_at_the_start_of_a_run", run, "right", 0, False, False),
        ("mark_at_the_end_of_a_run", run, "right", run.duration_ms, False, False),
        ("hidden_top_with_a_mark", gap, "right", early, False, False),
        ("hidden_top_without_a_mark", gap, "right", None, False, True),
        # The knee is bent most on frame 6. "exactly_600_ms_after_the_top" has 100 ms a frame.
        ("top_101_ms_from_the_next_frame", forward_and_back(1, 101), "right", 1200, False, False),
        # P17-QA-6: the follow-through of a step would run on into the kick.
        ("mark_on_a_run_up_step", quick, "right", 846, False, False),
        ("mark_on_the_kick_after_it", quick, "right", 1352, False, False),
        ("bend_starts_out_of_sight", late, "right", 1600, False, False),
        *_kicking_leg_specs(),
        *_edge_specs(),
        *_lost_ankle_specs(),
    ]  # fmt: skip
    return [
        {"name": name, "pose": pose, "foot": foot, "contact": mark, "reliability": judged,
         **({} if guess else {"guess_without_mark": False})}
        for name, pose, foot, mark, judged, guess in specs
    ]  # fmt: skip


def standing_leg_swings_early(t: float) -> Body:
    """The left leg swings fast at 0.25 to 0.55 s; the right-footed shot starts at 1 s."""
    if t >= 1.0:
        return kick(t - 1.0)
    up = smooth(t, 0.35, 0.45) - smooth(t, 0.45, 0.55)
    bend = smooth(t, 0.25, 0.35) - smooth(t, 0.45, 0.55)
    return side_view(200, (0.0, 175.0), (130 * up, 176 - 130 * bend))


def kick_after_a_step_of_the_other_leg(
    gap_ms: int, swing_deg: float = 55
) -> Callable[[float], Body]:
    """The shot, whose foot is fastest at about 1600 ms. The left thigh swings forward by 55 degrees
    in 200 ms, fastest ``gap_ms`` before that (after it when negative): 0.96 rad x pi / 0.4 s x
    210/150 torso lengths, about 10.6 torso lengths a second. That is more than the shot's (about
    13) over ``side_ratio``."""
    middle = 1.6 - gap_ms / 1000

    def body(t: float) -> Body:
        shot = kick(t)
        swing = swing_deg * smooth(t, middle - 0.1, middle + 0.1)
        rest = smooth(t, middle - 0.35, middle - 0.1) + smooth(t, middle + 0.1, middle + 0.35)
        step = side_view(
            shot["left_hip"][0] + 4, (0.0, 176.0), (swing - swing_deg / 2 * rest, 170.0)
        )
        return shot | {name: step[name] for name in ("left_knee", "left_ankle")}

    return body


def running_in_place(hz: float) -> Callable[[float], Body]:
    """Both legs do the same, half a stride apart."""

    def leg(phase: float) -> tuple[float, float]:
        return 40 * math.sin(phase), 175 - 60 * max(0.0, math.cos(phase))

    def body(t: float) -> Body:
        phase = 2 * math.pi * hz * t
        return side_view(400, leg(phase), leg(phase + math.pi))

    return body


def _cut_around_the_strike(lead_ms: int, tail_ms: int, swing_deg: float) -> PoseSequence:
    """The shot from ``lead_ms`` before its fastest moment to ``tail_ms`` after it, a frame every
    10 ms. The other leg takes its step where the clip still shows it: 200 ms after the strike when
    the clip starts late, 250 ms before it when it ends early. 39 degrees are 0.55 of the speed of
    the strike, 28 are 0.4."""
    motion = kick_after_a_step_of_the_other_leg(-200 if lead_ms < tail_ms else 250, swing_deg)
    start_s = (1600 - lead_ms) / 1000
    return _pose(lambda t: motion(start_s + t), range(0, lead_ms + tail_ms + 1, 10))


def _edge_specs() -> list[tuple[str, PoseSequence, Side | None, int | None, bool, bool]]:
    """ADR-034: near an edge of the clip a step of the other leg may be cut off. Then the kicking
    leg must be 2 times as fast, not 1.5, and with less than 200 ms before the strike there is no
    leg at all."""
    cuts = {
        "starts_150_ms_before": (150, 600),
        "starts_250_ms_before": (250, 600),
        "ends_100_ms_after": (700, 100),
        "ends_170_ms_after": (700, 170),
    }
    return [
        (
            f"{name}_the_strike_other_leg_{percent}",
            _cut_around_the_strike(lead, tail, swing),
            None,
            lead,
            False,
            False,
        )
        for name, (lead, tail) in cuts.items()
        for percent, swing in ((55, 39), (40, 28))
    ]


def _lost_ankle_specs() -> list[tuple[str, PoseSequence, Side | None, int | None, bool, bool]]:
    """W40, W41: an ankle lost from sight when it could have struck is no evidence for the other
    leg. The step is the left leg's, every kick the right leg's."""

    def cut(
        motion: Callable[[float], Body], start_s: float, times: list[int], joint: str, *lost: int
    ) -> PoseSequence:
        hidden = {i % len(times): (joint,) for i in lost}
        return _pose(lambda t: motion(start_s + t), times, hidden=hidden)

    def swing(t: float) -> Body:
        return side_view(200, (70 * smooth(t, 0.35, 0.5), 176.0), (0.0, 176.0))

    near_step, far_step = (kick_after_a_step_of_the_other_leg(gap, 70) for gap in (150, 400))
    at_50 = [20 * i for i in range(51)]  # 1 s, and the strike is at 600 ms
    poses = {
        "kicking_ankle_lost_until_the_end": (
            cut(near_step, 1.15, _times(30, 0.57), "right_ankle", *range(-5, 0)),
            350,
        ),
        "kicking_ankle_lost_while_it_strikes": (
            cut(far_step, 0.9, _times(30, 1.3), "right_ankle", 20, 21, 22),
            300,
        ),
        "standing_ankle_lost_for_the_last_80_ms": (
            cut(kick, 1.0, at_50, "left_ankle", *range(-4, 0)),
            600,
        ),
        "standing_ankle_lost_for_the_last_100_ms": (
            cut(kick, 1.0, at_50, "left_ankle", *range(-5, 0)),
            600,
        ),
        "standing_ankle_lost_for_the_first_100_ms": (
            cut(kick, 1.2, at_50, "left_ankle", *range(5)),
            400,
        ),
        "ankle_in_no_picture_of_a_very_short_clip": (
            cut(running_in_place(1.3), 1.4, _times(25, 0.24), "left_ankle", *range(6)),
            200,
        ),
        "swing_out_of_sight": (
            cut(swing, 0.0, _times(30, 1.0), "right_ankle", 11, 12, 13, 14),
            433,
        ),
        # The step is fastest at 300 ms, so 800 ms is the end of what is compared.
        "strike_where_the_clip_has_no_picture": (
            cut(far_step, 0.9, [t for t in _times(30, 1.3) if not 633 < t < 1000], ""),
            300,
        ),
        "standing_ankle_back_after_300_ms": (
            cut(kick, 1.0, [20 * i for i in range(71)], "left_ankle", *range(48, 62)),
            600,
        ),
    }
    return [(name, pose, None, mark, False, False) for name, (pose, mark) in poses.items()]


def _kicking_leg_specs() -> list[tuple[str, PoseSequence, Side | None, int | None, bool, bool]]:
    """ADR-034: the movement around the mark says which leg kicked and whether there was a kick."""
    shot, left = _pose(kick, _times(30)), _pose(mirrored(kick), _times(30))
    early = _pose(standing_leg_swings_early, _times(15, 3.6))
    after_a_step = _pose(kick_after_a_step_of_the_other_leg(250), _times(30))
    run = _pose(running_in_place(1.6), _times(30, 2.0))

    def without(joint: str, first: int, last: int) -> PoseSequence:
        return _pose(kick, _times(30), hidden=dict.fromkeys(range(first, last + 1), (joint,)))

    return [
        ("foot_left_kick_right", shot, "left", 1600, True, False),
        ("foot_right_kick_left", left, "right", 1600, True, False),
        ("foot_left_kick_left", left, "left", 1600, False, False),
        ("mark_167_ms_before_the_strike", shot, None, 1433, True, False),
        ("mark_167_ms_after_the_strike", shot, None, 1767, True, False),
        ("mark_off_the_kick", shot, "right", 0, True, False),
        ("mark_on_a_walk", _pose(walking, _times(30)), "right", 1600, True, False),
        ("standing_leg_swings_early", early, "left", 2600, False, False),
        ("step_of_the_standing_leg_just_before", after_a_step, None, 1600, False, False),
        ("running_in_place", run, "right", 1000, False, False),
        ("running_in_place_at_the_start", run, None, 0, False, False),
        ("running_in_place_at_the_end", run, None, run.duration_ms, False, False),
        # Frames 33 ms apart: 5 hidden ones leave 200 ms without a speed or more.
        ("standing_leg_hidden_near_the_mark", without("left_ankle", 44, 52), None, 1600, True,
         False),
        ("standing_leg_hidden_for_one_frame", without("left_ankle", 48, 48), None, 1600, False,
         False),
        ("kicking_leg_hidden_near_the_mark", without("right_ankle", 34, 64), "right", 1600, False,
         False),
    ]  # fmt: skip


def _turned_specs() -> list[tuple[str, PoseSequence, Side | None, int | None, bool]]:
    """P17-12: from the front the foot goes back about as fast as it strikes. The knee is bent most
    at 1.4 s; straight from the front that is not seen."""
    at_30, longer = _times(30), _times(30, 2.8)
    return [
        ("turned_45_without_a_mark", _pose(turned(kick, 45), at_30), None, None, False),
        ("turned_45_with_a_mark", _pose(turned(kick, 45), at_30), "right", 1600, False),
        ("turned_60_with_a_mark", _pose(turned(kick, 60), at_30), None, 1600, True),
        ("turned_70_with_a_mark", _pose(turned(kick, 70), at_30), None, 1600, True),
        ("turned_60_at_15_fps", _pose(turned(kick, 60), _times(15)), "right", 1600, False),
        ("turned_60_at_60_fps", _pose(turned(kick, 60), _times(60)), "right", 1600, False),
        ("turned_60_left_foot", _pose(turned(mirrored(kick), 60), at_30), None, 1600, False),
        ("turned_60_a_pixel_of_noise", noisy(_pose(turned(kick, 60), at_30), 1), None, 1600, False),
        ("turned_90_top_not_seen", _pose(turned(kick, 90), at_30), None, 1600, False),
        ("strike_then_deeper_bend", _pose(kick_and_flick, longer), None, 1600, False),
        ("two_kicks_turned_60", _pose(turned(two_kicks, 60), _times(30, 3.6)), None, 1600, False),
    ]


BENT_MOST_MS = 1100


def _through_the_turn(t: float, turn: float) -> Body:
    """A right-footed kick on the spot. The thigh swings forward from 1.0 to 1.3 s, and the knee is
    bent most (80 degrees) at ``turn``, while the foot already moves."""
    thigh = -30 * smooth(t, 0.7, 1.0) + 100 * smooth(t, 1.0, 1.3)
    knee = 176 - 96 * smooth(t, 0.75, turn) + 92 * smooth(t, turn, 1.4)
    return side_view(400, (thigh, knee), (0.0, 176.0))


def flying_turn(t: float) -> Body:
    """At the deepest knee bend the foot is at 0.56 of its top speed, at the last moment within 5
    degrees of it (1144 ms) at 0.81: as in the kicks measured with markers (0.55 and 0.77)."""
    return _through_the_turn(t, BENT_MOST_MS / 1000)


def turning_late(t: float) -> Body:
    """The knee is bent most when the foot is already in the fast part of the strike."""
    return _through_the_turn(t, 1.2)


def bend_then_travel(step_ms: int) -> PoseSequence:
    """The knee stays at 90 degrees on frames 4 to 6, and between 4 and 5 the foot moves by half a
    trunk. Frame 4 is two steps before the top. The foot is fastest on frame 8 alone, so that
    rounding does not choose between equal frames."""
    bent = [(0, 4, -4, 4)] + [(0, 4, -6, 4)] * 2
    start = [(0, 4, 0, 8)] * 3 + [(0, 4, -2, 6)]
    end = [(0, 4, 0, 8), (3, 4, 6, 8), *[(7, 4, 14, 8)] * 5]
    return on_a_grid([*start, *bent, *end], step_ms)


def _marked_specs() -> list[tuple[str, PoseSequence, Side | None, int | None, bool]]:
    """P17-13 to P17-18: a step before the kick, a hidden strike, and legs that move together. In
    ``kick_after_a_step`` the leg is furthest back at 1150 ms and the foot passes the hip at the
    mark."""
    low, straight = kick_after_a_step(70, 20), kick_after_a_step(156, 60)
    middle, high = kick_after_a_step(70, 45), kick_after_a_step(70, 90)
    hidden = dict.fromkeys(range(16, 20), ("right_ankle",))
    jump = _pose(heels_up, _times(60, 2.0))
    still = noisy(_pose(standing, _times(120, 1.0)), 0, 3.0)
    return [
        ("step_then_kick_with_a_mark", _pose(low, _times(30)), "right", 1368, True),
        ("step_then_kick_at_15_fps", _pose(low, _times(15)), "right", 1368, False),
        ("step_then_straight_knee", _pose(straight, _times(30)), "right", 1274, False),
        ("step_then_hidden_strike", _pose(low, _times(15), hidden=hidden), "right", 1368, False),
        ("exactly_a_quarter_back", forward_and_back(1), "right", 720, False),
        ("foot_goes_back_a_half", forward_and_back(2), "right", 720, False),
        ("exactly_a_quarter_while_bent", bent_while_moving(1), "right", 1000, False),
        ("bent_and_moves_a_half", bent_while_moving(2), "right", 1000, False),
        ("exactly_600_ms_after_the_top", forward_and_back(1, 100), "right", 1200, False),
        ("exactly_601_ms_after_the_top", forward_and_back(1, 100), "right", 1201, False),
        ("other_foot_goes_along_1_25", stepped(5, 4, step_ms=100), "right", None, False),
        ("both_heels_up", jump, "right", None, False),
        ("both_heels_up_with_a_mark", jump, "right", 1300, False),
        ("standing_with_jitter_at_120_fps", still, "right", None, False),
        ("exactly_10_on_the_other_leg", stepped(4, 5), "right", None, False),
        ("step_then_slow_kick", _pose(slow_kick_after_a_step, _times(30)), "right", 1800, False),
        # Without a mark: two movements that could both be the strike, and one that is the kick.
        ("step_then_kick_without_a_mark", _pose(middle, _times(30)), "right", None, False),
        ("step_then_high_kick_without_a_mark", _pose(high, _times(30)), "right", None, False),
        ("fast_again_at_3_quarters", fast_twice(4, 3, 3), "right", None, False),
        ("fast_again_at_3_quarters_with_a_mark", fast_twice(4, 3, 3), "right", 1440, False),
        ("fast_again_at_2_thirds", fast_twice(3, 2, 3), "right", None, False),
        ("fast_again_after_a_shallow_bend", fast_twice(4, 3, 2), "right", None, False),
        # P18-B3c: the top of the backswing is the deepest bend, not the last frame near it.
        ("foot_flies_through_the_turn", _pose(flying_turn, _times(30)), "right", 1200, True),
        (
            "foot_flies_through_the_turn_at_60_fps",
            _pose(flying_turn, _times(60)),
            "right",
            1200,
            False,
        ),
        (
            "foot_flies_through_the_turn_without_a_mark",
            _pose(flying_turn, _times(30)),
            "right",
            None,
            False,
        ),
        ("foot_flies_mark_while_bent", _pose(flying_turn, _times(60)), "right", 1117, False),
        ("deepest_in_the_fast_part", _pose(turning_late, _times(30)), "right", 1250, False),
        ("travels_exactly_100_ms_before_the_top", bend_then_travel(50), "right", 400, False),
        ("travels_102_ms_before_the_top", bend_then_travel(51), "right", 408, False),
    ]


def _expected(
    pose: PoseSequence,
    foot: Side | None,
    contact: int | None,
    reliability: bool,
    config: PhaseConfig = GUESS,
) -> dict[str, Any]:
    motion = analyze_clip(pose, dominant_foot=foot, contact_pts_ms=contact, config=config)
    result: dict[str, Any] = {"expected": motion.model_dump(mode="json")}
    if reliability:
        verdicts = assess(pose, motion, config=config)
        result["expected_reliability"] = [
            {**asdict(v), "reasons": list(v.reasons)} for v in verdicts
        ]
    return result


def python_cases() -> list[dict[str, Any]]:
    cases = []
    for spec in _python_specs():
        pose: PoseSequence = spec["pose"]
        foot: Side | None = spec["foot"]
        contact: int | None = spec.get("contact")
        cases.append(
            {
                "name": spec["name"],
                "kind": "python",
                "pose": pose.model_dump(mode="json"),
                "dominant_foot": foot,
                "contact_pts_ms": contact,
                "recorded_with": RECORDED_WITH,
                **{k: spec[k] for k in ("guess_without_mark",) if k in spec},
                **_expected(pose, foot, contact, bool(spec.get("reliability")), config_of(spec)),
            }
        )
    return cases


def _licensed_pose(path: Path) -> PoseSequence:
    data = json.loads(path.read_bytes())
    if "clips" in data:
        return PoseMotionResult.model_validate(data).clips[0].pose
    return PoseSequence.model_validate(data)


def licensed_cases(poses: dict[str, PoseSequence]) -> list[dict[str, Any]]:
    cases = []
    for name, pose in sorted(poses.items()):
        foot: Side | None = "right" if "punt" in name else None
        cases.append(
            {
                "name": name,
                "kind": "licensed",
                "pose": pose.model_dump(mode="json"),
                "dominant_foot": foot,
                "contact_pts_ms": None,
                "recorded_with": RECORDED_WITH,
                **_expected(pose, foot, None, True),
            }
        )
    return cases


def session_cases() -> list[dict[str, Any]]:
    personal = _pose(kick, _times(15), role="personal", clip_id="clip-personal")
    reference = _pose(_mirrored(kick), _times(24), role="reference", clip_id="clip-reference")
    sessions = []
    for name, contacts in (
        ("two_different_clips", {}),
        ("contact_on_both", {"clip-personal": 1600, "clip-reference": 1583}),
    ):
        mine = contacts.get("clip-personal")
        theirs = contacts.get("clip-reference")
        motions = [
            analyze_clip(personal, dominant_foot="right", contact_pts_ms=mine, config=GUESS),
            analyze_clip(reference, dominant_foot=None, contact_pts_ms=theirs, config=GUESS),
        ]
        sessions.append(
            {
                "name": name,
                "personal": personal.model_dump(mode="json"),
                "reference": reference.model_dump(mode="json"),
                "dominant_foot": "right",
                "contacts": contacts,
                "expected": [m.model_dump(mode="json") for m in motions],
            }
        )
    return sessions


def refusal_cases() -> list[dict[str, Any]]:
    pose = _pose(kick, _times(15))
    refusals = []
    for name, contact in (("contact_past_the_end", 9_999), ("contact_negative", -1)):
        try:
            analyze_clip(pose, dominant_foot="right", contact_pts_ms=contact)
        except InputError as error:
            refusals.append(
                {
                    "name": name,
                    "pose": pose.model_dump(mode="json"),
                    "contact_pts_ms": contact,
                    "code": error.code,
                }
            )
    return refusals


# --- the median trunk lean ---------------------------------------------------------------------

MEDIAN_SCHEMA = "arty.motion_median_cases/1"
NO_MEDIAN = "no_unique_median_direction"
FEW = "insufficient_coverage"

# Worked out by hand from the definition; the tests ask an exhaustive search as well.
# name -> (lean on each frame, the median or None, the reason when there is none)
MEDIANS: dict[str, tuple[list[float | None], float | None, str | None]] = {
    "either_side_of_straight_down": ([-179.0, 179.0], 180.0, None),
    "minus_180_and_180": ([-180.0, 180.0], 180.0, None),
    "written_as_minus_180": ([-179.9996, -179.9997], 180.0, None),
    "either_side_of_upright": ([-1.0, 1.0], 0.0, None),
    "around_upright": ([-2.0, 3.0, -1.0], -1.0, None),
    "one_value": ([-179.5], -179.5, None),
    "one_value_repeated": ([-179.0, -179.0, -179.0, -179.0], -179.0, None),
    "two_of_three_the_same": ([179.0, -179.0, 179.0], 179.0, None),
    "odd_count": ([170.0, -175.0, 178.0], 178.0, None),
    # 170, 178, 185 and 190 on one side: between 178 and 185.
    "even_count": ([170.0, -175.0, 178.0, -170.0], -178.5, None),
    # 85 + 15 + 0 + 5 + 155 = 260 from -175; 265 from -170 and 275 from 170.
    "wider_than_half_a_circle": ([-170.0, 170.0, 100.0, -20.0, -175.0], -175.0, None),
    # From -10 to 10 every direction is 20 + 180 away in all, and nothing is nearer.
    "a_pair_of_opposites_changes_nothing": ([-10.0, 10.0, 0.0, 180.0], 0.0, None),
    "most_values_win_over_the_opposite": ([0.0, 180.0, 0.0], 0.0, None),
    "opposite_directions": ([90.0, -90.0], None, NO_MEDIAN),
    "up_and_down": ([0.0, 180.0], None, NO_MEDIAN),
    "three_directions_120_apart": ([0.0, 120.0, -120.0], None, NO_MEDIAN),
    # 460 in all from 0 and from 100, 560 from the middle between them.
    "two_groups_as_near_as_each_other": (
        [0.0, 0.0, 100.0, 100.0, -130.0, -130.0], None, NO_MEDIAN),
    "opposite_but_for_a_little_below": ([90.0, -90.002], 179.999, None),
    "opposite_but_for_a_little_above": ([90.0, -89.998], 0.001, None),
    "opposite_as_written": ([90.0004, -90.0004], None, NO_MEDIAN),
    # 240 from -120.001, 240.001 from 0, 239.999 from 120.
    "three_directions_almost_120_apart": ([0.0, 120.0, -120.001], 120.0, None),
    "half_of_the_frames_missing": ([-179.0, None, 179.0, None], 180.0, None),
    "more_than_half_of_the_frames_missing": ([90.0, None, -90.0, None, None], None, FEW),
}  # fmt: skip


def _kick_with_the_trunk_down() -> tuple[PoseSequence, list[float | None]]:
    """The legs of ``kick`` at 15 frames a second, so its phases, and a trunk of its own."""
    leans: list[float | None] = [-179.0 if i % 2 == 0 else 179.0 for i in range(17)]
    leans += [178.0, None, None, -178.0]
    leans += [90.0, -90.0, 90.0, -90.0]
    leans += [0.0, 10.0, 20.0, 100.0, 10.0]
    leans += [179.0] * 9
    times = _times(15)
    bodies = []
    for t, lean in zip(times, leans, strict=True):
        body = {k: v for k, v in kick(t / 1000).items() if k.endswith(("hip", "knee", "ankle"))}
        hips = ((body["left_hip"][0] + body["right_hip"][0]) / 2, body["left_hip"][1])
        shoulders = trunk_at(hips, lean or 0.0)
        body |= {k: v for k, v in shoulders.items() if k.endswith("shoulder")}
        hidden = () if lean is not None else ("left_shoulder", "right_shoulder")
        bodies.append([landmarks(body, WIDTH, HEIGHT, hidden=hidden)])
    return exactly(sequence(bodies, times, width=WIDTH, height=HEIGHT), bodies), leans


def _trunk(
    phase: str | None, start: int, end: int, used: int, total: int, value: float | None,
    *, statistic: str = "median",
) -> dict[str, Any]:  # fmt: skip
    return {
        "metric_id": "trunk_lean_image_plane",
        "clip_id": "clip-synthetic",
        "phase_id": phase,
        "statistic": statistic,
        "value": value,
        "unit": "deg",
        "method": "trunk_lean_image_plane",
        "method_version": 2,
        "source": "pose_landmarks_2d",
        "start_pts_ms": start,
        "end_pts_ms": end,
        "coverage": {
            "numerator": used,
            "denominator": total,
            "ratio": round(used / total, 4),
        },
        "min_visibility": 0.99,
        "validity": "unknown" if value is None else "measured",
        "uncertainty_reason": NO_MEDIAN if value is None else None,
    }


def median_clips() -> list[dict[str, Any]]:
    """Whole clips with every summary of the trunk, worked out by hand from the leans; the phases
    of the kick are the recorded ones of ``right_kick_inferred_side``, whose legs it has."""
    kicking, kick_leans = _kick_with_the_trunk_down()
    handstand: list[float | None] = [179.0 if i % 2 else -179.0 for i in range(20)]
    turning: list[float | None] = [0.0, 120.0, -120.0] * 3
    specs: list[tuple[str, PoseSequence, list[float | None], int | None, list[dict[str, Any]]]] = [
        (
            "kick_with_the_trunk_down", kicking, kick_leans, 1600,
            [
                # 17 times 179; going round, 8 values come before it and 12 after it.
                _trunk(None, 0, 2533, 37, 39, 179.0),
                _trunk("approach", 67, 1067, 16, 16, 180.0),
                # 90, 178, 181 and 182 on one side.
                _trunk("preparation", 1067, 1400, 4, 6, 179.5),
                _trunk("swing", 1400, 1600, 4, 4, None),
                # -90, 0, 10, 10, 20, 100.
                _trunk("follow_through", 1600, 1933, 6, 6, 10.0),
                _trunk(None, 1600, 1600, 1, 1, -90.0, statistic="at_mark"),
            ],
        ),
        (
            "handstand_even_count", leaning(handstand), handstand, 167,
            [
                _trunk(None, 0, 633, 20, 20, 180.0),
                _trunk(None, 167, 167, 1, 1, 179.0, statistic="at_mark"),
            ],
        ),
        (
            "three_ways_as_often", leaning(turning), turning, None,
            [_trunk(None, 0, 267, 9, 9, None)],
        ),
    ]  # fmt: skip
    return [
        {
            "name": name,
            "leans": leans,
            "pose": pose.model_dump(mode="json"),
            "dominant_foot": "right",
            "contact_pts_ms": mark,
            "expected_trunk": expected,
        }
        for name, pose, leans, mark, expected in specs
    ]


def median_document() -> dict[str, Any]:
    return {
        "schema": MEDIAN_SCHEMA,
        "expected_values": "worked out by hand from the definition; not from an engine",
        "values": [
            {"name": name, "leans": leans, "median": median, "reason": reason}
            for name, (leans, median, reason) in MEDIANS.items()
        ],
        "clips": median_clips(),
    }


def build(licensed: dict[str, PoseSequence]) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "cases": geometry_cases() + python_cases() + licensed_cases(licensed),
        "sessions": session_cases(),
        "refusals": refusal_cases(),
    }


def example() -> PoseMotionResult:
    """A session as the app makes it: a kick with a mark on it, and a reference clip in which nobody
    moves, with a mark that the movement does not support."""
    kicks = stepped(5).model_copy(
        update={"clip_id": "c1f1f4a0-0000-4000-8000-000000000001", "role": "personal"}
    )
    still = _pose(
        standing, [0, 40, 80], role="reference", clip_id="c1f1f4a0-0000-4000-8000-000000000002"
    )
    return PoseMotionResult(
        session_id="0b0a7a2e-6f0e-4c2f-9d0e-5d7d1d6a1c11",
        skill="shooting_basic",
        clips=[
            ClipAnalysis(
                pose=kicks, motion=analyze_clip(kicks, dominant_foot="left", contact_pts_ms=875)
            ),
            ClipAnalysis(
                pose=still, motion=analyze_clip(still, dominant_foot=None, contact_pts_ms=40)
            ),
        ],
    )


def read(path: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(path.read_bytes()))


def write(path: Path, document: dict[str, Any]) -> None:
    text = json.dumps(document, separators=(",", ":")) + "\n"
    path.write_bytes(gzip.compress(text.encode(), mtime=0))


def add_missing(document: dict[str, Any]) -> list[str]:
    """Append the synthetic cases the file does not have; what it has is not touched."""
    known = {case["name"] for case in document["cases"]}
    new = [case for case in python_cases() if case["name"] not in known]
    document["cases"] += new
    return [case["name"] for case in new]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("out", type=Path)
    parser.add_argument("--licensed", action="append", default=[], metavar="NAME=FILE")
    parser.add_argument("--medians", action="store_true")
    parser.add_argument("--example", action="store_true")
    parser.add_argument("--add", action="store_true")
    parser.add_argument("--again", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.medians:
        text = json.dumps(median_document(), separators=(",", ":")) + "\n"
        args.out.write_text(text, encoding="utf-8", newline="\n")
        return 0
    if args.example:
        text = json.dumps(example().model_dump(mode="json"), indent=1)
        numbers = re.compile(r"\[[^][{}\"]*\]")  # one landmark or series a line
        text = numbers.sub(lambda found: " ".join(found[0].split()), text) + "\n"
        args.out.write_text(text, encoding="utf-8", newline="\n")
        return 0
    if args.add:
        document = read(args.out)
        added = add_missing(document)
        write(args.out, document)
        print(f"{len(added)} cases added, {args.out.stat().st_size} bytes")
        return 0
    given = (s.partition("=") for s in args.licensed)
    licensed = {name: _licensed_pose(Path(f)) for name, _, f in given}
    if args.again:
        licensed |= {
            case["name"]: PoseSequence.model_validate(case["pose"])
            for case in read(args.out)["cases"]
            if case["kind"] == "licensed"
        }
    document = build(licensed)
    write(args.out, document)
    print(f"{len(document['cases'])} cases, {args.out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
