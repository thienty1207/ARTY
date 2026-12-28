"""The match of one pose to one mark on drawn scenes with a known answer, and how its three measures
compare. The scenes and what was expected of them are in prompt16-match-criteria.json, which was
written first. Drawn bodies: no evidence about real video, and no limit is approved by this.

Run from ``backend/``:

    uv run python -m tests.support.performer_eval \
        --criteria ../tests/evidence/SPEC-003/subject/prompt16-match-criteria.json \
        --out ../tests/evidence/SPEC-003/subject/prompt16-match.json
"""

import argparse
import json
import math
import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseFrame
from app.modules.pose.extract import extract_pose
from app.modules.pose.landmarks import POSE_LANDMARKS
from app.tools.dataset import PerformerBox
from app.tools.performer import (
    LIMITS,
    METHOD,
    METHOD_STATUS,
    VERSION,
    Measures,
    match,
    measure,
)

from tests.support.pose_synthetic import Body, Point, kick, landmarks, standing, walking

MOTIONS = {"standing": standing, "kick": kick, "walking": walking}
STATURE = 360 / (0.818 - 0.039)
FACE = POSE_LANDMARKS[:11]
MEASURES = ("inside", "iou", "centre_distance")


def _named(group: str) -> tuple[str, ...]:
    if group == "face":
        return FACE
    side, _, part = group.rpartition("_")
    parts = {"hand": ("pinky", "index", "thumb"), "foot": ("heel", "foot_index")}.get(part, (part,))
    return tuple(f"{s}_{p}" for s in ([side] if side else ["left", "right"]) for p in parts)


def _along(a: Point, b: Point) -> Point:
    long = math.hypot(b[0] - a[0], b[1] - a[1])
    return (b[0] - a[0]) / long, (b[1] - a[1]) / long


@dataclass(frozen=True)
class Drawn:
    joints: Body
    landmarks: Body
    """All 33, with the 12 joints among them."""
    head: list[Point]
    """The outline that no landmark marks: top, back and front of the head."""


def draw(person: dict[str, Any]) -> Drawn:
    joints = MOTIONS[person["motion"]](person.get("t", 0.0))
    hips = joints["left_hip"], joints["right_hip"]
    middle = (hips[0][0] + hips[1][0]) / 2, (hips[0][1] + hips[1][1]) / 2
    neck = middle[0], joints["left_shoulder"][1]
    whole = dict(joints)
    # Facing right: the nose and mouth ahead of the ears, around the height of the eyes.
    for i, name in enumerate(FACE):
        ahead = 0.05 if name == "nose" else 0.0 if "ear" in name else 0.03
        up = 0.09 if "mouth" in name else 0.118
        whole[name] = neck[0] + (ahead + 0.001 * i) * STATURE, neck[1] - up * STATURE
    for side in ("left", "right"):
        wrist, ankle = joints[f"{side}_wrist"], joints[f"{side}_ankle"]
        x, y = _along(joints[f"{side}_elbow"], wrist)
        for finger, long in (("index", 0.108), ("pinky", 0.09), ("thumb", 0.06)):
            whole[f"{side}_{finger}"] = wrist[0] + x * long * STATURE, wrist[1] + y * long * STATURE
        x, y = _along(joints[f"{side}_knee"], ankle)
        for part, ahead in (("heel", -0.04), ("foot_index", 0.112)):  # 0.152 from heel to toe
            whole[f"{side}_{part}"] = (
                ankle[0] + (0.039 * x + ahead * y) * STATURE,
                ankle[1] + (0.039 * y - ahead * x) * STATURE,
            )
    head = [(0.0, 0.182), (-0.065, 0.12), (0.065, 0.12)]
    outline = [(neck[0] + a * STATURE, neck[1] - up * STATURE) for a, up in head]
    turn, scale = math.radians(person.get("turn", 0.0)), person.get("scale", 1.0)
    across = -scale if person.get("mirrored") else scale

    def put(point: Point) -> Point:
        x, y = across * (point[0] - middle[0]), scale * (point[1] - middle[1])
        return (
            person["place"][0] + x * math.cos(turn) - y * math.sin(turn),
            person["place"][1] + x * math.sin(turn) + y * math.cos(turn),
        )

    return Drawn(
        {name: put(point) for name, point in joints.items()},
        {name: put(point) for name, point in whole.items()},
        [put(point) for point in outline],
    )


def _box(
    scene: dict[str, Any], kind: str, person: Drawn, size: tuple[int, int]
) -> PerformerBox | None:
    """None: one joint alone has no box."""
    seen = scene.get("seen", "all")
    names = POSE_LANDMARKS if seen == "all" else [n for group in seen for n in _named(group)]
    if kind == "joints":
        points, margin = [p for n, p in person.joints.items() if n in names], 0.0
    else:
        points = [p for n, p in person.landmarks.items() if n in names]
        points += person.head if "nose" in names else []
        margin = 0.02 * STATURE * scene["performer"].get("scale", 1.0)
    if len(points) < 2:
        return None
    sides: list[float] = []
    for axis, length in enumerate(size):
        low, high = min(p[axis] for p in points) - margin, max(p[axis] for p in points) + margin
        more = 0.08 * (high - low) if kind == "loose" else 0.0
        sides += [max(0.0, low - more) / length, min(length, high + more) / length]
    left, right, top, bottom = (round(side, 6) for side in sides)
    return PerformerBox(left=left, top=top, right=right, bottom=bottom)


def _pose(scene: dict[str, Any], count: int, person: Drawn, size: tuple[int, int]) -> PoseFrame:
    """Through the extraction, which decides what may be measured and rounds the numbers."""
    sees = scene.get("model_sees", "all")
    sees = scene.get("seen", "all") if sees == "seen" else sees
    body = person.joints if count == 12 else person.landmarks
    shown = body if sees == "all" else {n for group in sees for n in _named(group)}
    people = [landmarks(body, *size, hidden=[name for name in body if name not in shown])]
    pose, _ = extract_pose(
        clip_id="clip-synthetic",
        role="single",
        source_kind="fake",
        source=FakeFrameSource([0], width=size[0], height=size[1], rotation=scene["rotation"]),
        estimator=FakeEstimator(lambda _position: people),
    )
    return pose.frames[0]


@dataclass(frozen=True)
class Row:
    scene: dict[str, Any]
    variant: str
    overlapped: bool
    measures: Measures


def rows(criteria: dict[str, Any]) -> Iterator[Row]:
    for given in criteria["scenes"]:
        scene = {"picture": [1280, 720], "rotation": 0} | given
        size = (scene["picture"][0], scene["picture"][1])
        performer = draw(scene["performer"])
        shown = performer if scene["pose_on"] == "performer" else draw(scene["other"])
        for variant in criteria["variants"]:
            count = variant["landmarks"]
            if scene.get("only_landmarks", count) != count:
                continue
            box = _box(scene, variant["box"], performer, size)
            if box is None:
                continue
            frame = _pose(scene, count, shown, size)
            tall = STATURE * scene["performer"].get("scale", 1.0)
            unsure = [share * tall for share in variant["uncertainty_of_stature"]]
            for pixels in [scene["uncertainty_px"]] if "uncertainty_px" in scene else unsure:
                yield Row(
                    scene,
                    variant["id"],
                    scene.get("overlapped", False),
                    measure(frame, box, pixels, size),
                )


def _span(values: Sequence[float]) -> list[float] | None:
    return [round(min(values), 3), round(max(values), 3)] if values else None


def _alone(found: Sequence[Row], name: str) -> dict[str, Any]:
    """The best that one measure and one cut can do to tell the performer from somebody else.

    Of all cuts the one with the fewest rows on the wrong side; of equal ones the first."""
    sign = -1 if name == "centre_distance" else 1  # near is alike
    known = [
        (sign * value, row.scene["pose_on"] == "performer", row.scene["id"])
        for row in found
        if (value := getattr(row.measures, name)) is not None
    ]

    def errors(cut: float) -> list[tuple[bool, str]]:
        return [(own, scene) for value, own, scene in known if (value >= cut) != own]

    best = min(sorted({value for value, _, _ in known}), key=lambda cut: len(errors(cut)))
    missed = errors(best)
    return {
        "performer": _span([sign * v for v, own, _ in known if own]),
        "somebody_else": _span([sign * v for v, own, _ in known if not own]),
        "best_single_cut": round(sign * best, 3),
        "rows": len(known),
        "somebody_else_taken_for_the_performer": sum(not own for own, _ in missed),
        "performer_taken_for_somebody_else": sum(own for own, _ in missed),
        "in_scenes": sorted({scene for _, scene in missed}),
    }


def evaluate(criteria: dict[str, Any]) -> dict[str, Any]:
    found = list(rows(criteria))
    scenes: dict[str, Any] = {}
    wrong_correct = wrong_wrong = unexpected = 0
    for scene in criteria["scenes"]:
        mine = [row for row in found if row.scene["id"] == scene["id"]]
        said = [match(row.measures, overlapped=row.overlapped) for row in mine]
        own = scene["pose_on"] == "performer"
        wrong_correct += 0 if own else said.count("correct")
        wrong_wrong += said.count("wrong") if own else 0
        unexpected += sum(answer != scene["expected"] for answer in said)
        scenes[scene["id"]] = {
            "pose_on": scene["pose_on"],
            "expected": scene["expected"],
            "found": {answer: said.count(answer) for answer in sorted(set(said))},
            "joints": min(row.measures.joints for row in mine),
        } | {
            name: _span([v for r in mine if (v := getattr(r.measures, name)) is not None])
            for name in ("inside", "well_inside", "extent", "iou", "centre_distance")
        }
    free = [row for row in found if not row.overlapped]
    return {
        "schema_name": "arty.performer_match_evaluation",
        "schema_version": 1,
        "method": METHOD,
        "version": VERSION,
        "status": METHOD_STATUS,
        "about": "drawn bodies only: nothing here is a rate for real video",
        "limits": LIMITS,
        "rule": {
            "rows": len(found),
            "correct_on_somebody_else": wrong_correct,
            "wrong_on_the_performer": wrong_wrong,
            "not_as_expected": unexpected,
        },
        "each_measure_alone": {
            "all_scenes": {name: _alone(found, name) for name in MEASURES},
            "nobody_else_said_to_be_in_the_box": {name: _alone(free, name) for name in MEASURES},
        },
        "scenes": scenes,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--criteria", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args(argv)
    report = evaluate(json.loads(arguments.criteria.read_text(encoding="utf-8")))
    text = json.dumps(report, indent=1)
    # One range on one line, so that a scene can be read at a glance.
    text = re.sub(r"\[\s+([-0-9.]+),\s+([-0-9.]+)\s+\]", r"[\1, \2]", text)
    arguments.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(report["rule"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
