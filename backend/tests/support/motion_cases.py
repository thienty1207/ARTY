"""Shared cases for the Python and Dart motion engines (tests/contract/motion_cases.v1.json.gz).

    python -m tests.support.motion_cases OUT.json.gz [--licensed NAME=POSE.json ...]

Three kinds: ``geometry`` states the right answer itself (angles worked out by hand, missing or
unusable points); ``python`` records what the Python reference gives on synthetic skeletons, for
the Dart engine to reproduce; ``licensed`` does the same on PoseSequences the models produced from
licensed clips (numbers only). The Python tests recompute every case too.
"""

import argparse
import gzip
import json
import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import Side
from app.modules.motion.reliability import assess
from app.modules.pose.domain import PoseSequence, Role
from app.modules.pose.ports import InputError, RawLandmark

from tests.support.pose_synthetic import (
    Body,
    kick,
    landmarks,
    sequence,
    standing,
    two_kicks,
    walking,
)

SCHEMA = "arty.motion_cases/1"
WIDTH, HEIGHT = 1280, 720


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


def geometry_cases() -> list[dict[str, Any]]:
    cases: list[tuple[str, PoseSequence, float | None]] = [
        (f"knee_{degrees}_degrees", _still(_angle_body(degrees)), float(degrees))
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

    def at(fps: float) -> Callable[[int], float]:
        return lambda i: i / fps

    return [
        {"name": "right_kick_30fps", "pose": _pose(kick, thirty), "foot": "right", "reliability": True},
        {"name": "right_kick_inferred_side", "pose": _pose(kick, fifteen), "foot": None},
        {"name": "left_kick", "pose": _pose(_mirrored(kick), fifteen), "foot": "left"},
        {"name": "wrong_foot_answer", "pose": _pose(kick, fifteen), "foot": "left"},
        {"name": "variable_frame_rate", "pose": _pose(kick, vfr), "foot": "right", "reliability": True},
        {"name": "portrait_display", "pose": _pose(kick, fifteen, size=(720, 1280)), "foot": "right"},
        {"name": "two_kicks", "pose": _pose(two_kicks, _times(15, 4.2)), "foot": "right"},
        {"name": "walking", "pose": _pose(walking, fifteen), "foot": None, "reliability": True},
        {"name": "standing", "pose": _pose(standing, fifteen), "foot": None},
        {"name": "nobody", "pose": _pose(kick, fifteen, people=dict.fromkeys(range(39), 0)), "foot": "right"},
        {"name": "mostly_two_people", "pose": _pose(kick, fifteen, people=dict.fromkeys(range(0, 39, 3), 2)), "foot": "right"},
        {"name": "second_person_in_swing", "pose": _pose(kick, thirty, people={44: 2}), "foot": "right", "reliability": True},
        {"name": "no_approach", "pose": _pose(lambda t: kick(t + 1.0), _times(15, 1.6)), "foot": "right"},
        {"name": "contact_at_peak", "pose": _pose(kick, thirty), "foot": "right", "contact": 1600, "reliability": True},
        {"name": "contact_before_backswing", "pose": _pose(kick, fifteen), "foot": "right", "contact": 500},
        {"name": "contact_after_settling", "pose": _pose(kick, fifteen), "foot": "right", "contact": 2400},
        {"name": "one_or_two_frames_per_phase", "pose": _pose(kick, _times(8)), "foot": "right", "reliability": True},
        {"name": "arm_hidden_in_preparation", "pose": _pose(kick, thirty, hidden=dict.fromkeys(range(34, 39), ("right_elbow",))), "foot": "right", "reliability": True},
        {"name": "leg_hidden_in_swing", "pose": _pose(kick, fifteen, hidden=dict.fromkeys(range(21, 25), ("right_ankle",))), "foot": "right"},
        {"name": "duplicate_timestamps", "pose": _pose(kick, duplicated, frame_time=at(15)), "foot": "right"},
        {"name": "missing_timestamps", "pose": _pose(kick, missing, frame_time=at(15)), "foot": "right", "reliability": True},
        {"name": "backwards_timestamps", "pose": _pose(kick, backwards, frame_time=at(15)), "foot": "right"},
        {"name": "long_clip_600_frames", "pose": _pose(kick, _times(30, 20.0)), "foot": "right"},
        {"name": "fps_24", "pose": _pose(kick, _times(24)), "foot": "right"},
        {"name": "fps_60", "pose": _pose(kick, _times(60)), "foot": "right"},
    ]  # fmt: skip


def _expected(
    pose: PoseSequence, foot: Side | None, contact: int | None, reliability: bool
) -> dict[str, Any]:
    motion = analyze_clip(pose, dominant_foot=foot, contact_pts_ms=contact)
    result: dict[str, Any] = {"expected": motion.model_dump(mode="json")}
    if reliability:
        verdicts = assess(pose, motion)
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
                **_expected(pose, foot, contact, bool(spec.get("reliability"))),
            }
        )
    return cases


def licensed_cases(files: dict[str, Path]) -> list[dict[str, Any]]:
    cases = []
    for name, path in sorted(files.items()):
        data = json.loads(path.read_bytes())
        pose = (
            PoseMotionResult.model_validate(data).clips[0].pose
            if "clips" in data
            else PoseSequence.model_validate(data)
        )
        foot: Side | None = "right" if "punt" in name else None
        cases.append(
            {
                "name": name,
                "kind": "licensed",
                "pose": pose.model_dump(mode="json"),
                "dominant_foot": foot,
                "contact_pts_ms": None,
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
        motions = [
            analyze_clip(personal, dominant_foot="right", contact_pts_ms=contacts.get("clip-personal")),
            analyze_clip(reference, dominant_foot=None, contact_pts_ms=contacts.get("clip-reference")),
        ]  # fmt: skip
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


def build(licensed: dict[str, Path]) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "cases": geometry_cases() + python_cases() + licensed_cases(licensed),
        "sessions": session_cases(),
        "refusals": refusal_cases(),
    }


def read(path: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(path.read_bytes()))


def write(path: Path, document: dict[str, Any]) -> None:
    text = json.dumps(document, separators=(",", ":")) + "\n"
    path.write_bytes(gzip.compress(text.encode(), mtime=0))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("out", type=Path)
    parser.add_argument("--licensed", action="append", default=[], metavar="NAME=FILE")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    licensed = {name: Path(f) for name, _, f in (s.partition("=") for s in args.licensed)}
    document = build(licensed)
    write(args.out, document)
    print(f"{len(document['cases'])} cases, {args.out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
