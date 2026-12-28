"""Why a pose sequence cannot be trusted to show one performer (P14-22). An experiment:

    python -m app.tools.subject_check RESULT.json [--out REPORT.json]

RESULT.json is an ``arty.pose_motion`` result; only its poses are read. Nothing in the app uses
this check, and its limits are not approved.

What it can never say: a model that steadily follows ONE wrong person gives a normal pose
sequence. The best answer is therefore "one consistent body", never "the right person". It does not
look at the video, so it cannot tell a moving camera from a moving person, see who stands in the
background, or know that there was a kick. It picks nobody: not the largest, the most central, the
fastest or the most confident.

The definitions, the limits with their arithmetic and the expected answers were written before the
first run: tests/evidence/SPEC-003/subject/prompt15-criteria.json. Version 1 counts the jumps of one
frame, which version 0 removed without a word; ``changes_after_first_run`` there says why.
"""

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from itertools import groupby, pairwise
from pathlib import Path
from statistics import median
from typing import Any

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.domain import DEGENERATE_PX
from app.modules.pose.domain import PoseFrame, PoseSequence
from app.modules.pose.landmarks import INDEX
from app.tools.dataset import clear_report
from app.tools.private_data import keep_private, refuse_agent

SCHEMA = "arty.subject_check"
VERSION = 1
STATUS = "experimental_not_approved"

NOT_CHECKED = {
    "identity": "Who this is. A steadily followed wrong person looks the same as the right one.",
    "camera_movement": "A camera and a person who move look alike in a pose sequence.",
    "background": "People the model did not report are not in a pose sequence.",
    "kick": "Whether, when and with which foot anybody kicks.",
}


@dataclass(frozen=True, slots=True)
class SubjectLimits:
    """Each value, its unit and its arithmetic are in the criteria file. None is validated."""

    max_multiple_ratio: float = 0.1  # of frames_decoded; the engine's (PhaseConfig)
    min_seen_ratio: float = 0.6  # of the frames between entry and exit; the engine's
    min_leg_ratio: float = 0.6  # of the one-pose frames, for each leg
    min_body_px: float = 186.0  # standing height in display pixels
    min_body_share: float = 0.14  # standing height / longer side of the picture
    max_gap_ms: int = 500  # between two readable frames
    jump_floor: float = 0.25  # body lengths, at any speed
    max_speed: float = 7.2  # body lengths a second
    size_floor: float = 0.25  # ln of the size ratio, at any speed
    max_size_rate: float = 4.0  # ln of the size ratio a second
    min_frames: int = 6
    min_seen_ms: int = 300
    max_one_frame_jump_ratio: float = 0.1  # of the one-pose frames

    def as_dict(self) -> dict[str, float | int]:
        return asdict(self)


LIMITS = SubjectLimits()

VERDICTS: tuple[tuple[str, tuple[str, ...], bool], ...] = (
    ("not_enough_evidence", ("no_usable_timestamp",), True),
    ("not_enough_landmarks", ("no_person",), True),
    ("several_people", ("multiple_people",), True),
    ("changed_during_clip", ("body_changed",), True),
    ("too_small", ("body_too_small",), True),
    ("not_enough_landmarks", ("insufficient_coverage",), True),
    ("hidden", ("leg_hidden",), True),
    (
        "not_enough_evidence",
        ("one_person_asked", "too_short", "long_gap", "unexplained_jump", "repeated_jumps"),
        True,
    ),
    ("leaves_or_enters", ("entered_frame", "left_frame"), False),
)
"""Verdict, its reasons, and whether to withhold every measurement; the first that applies wins."""
CONSISTENT = "one_consistent_body"

SIDES = ("left", "right")
JOINTS = ("shoulder", "hip", "knee", "ankle")
BODY = tuple((f"{side}_{joint}", INDEX[f"{side}_{joint}"]) for side in SIDES for joint in JOINTS)
PARTS = (("shoulder", "hip", 0.288), ("hip", "knee", 0.245), ("knee", "ankle", 0.246))
"""Ends of a part and its share of the standing height (Drillis and Contini, an average body)."""

type Point = tuple[float, float]
type Points = dict[str, Point]
type Signal = dict[str, float | int | str | None]


@dataclass(frozen=True, slots=True)
class Readable:
    """A one-pose frame that shows where a body is and how large."""

    pts_ms: int
    position: Point
    parts: dict[str, float]
    """Length in pixels of each part that is seen, the longer of left and right."""
    height: float


@dataclass(frozen=True, slots=True)
class Move:
    start: Readable
    end: Readable
    distance: float
    """Body lengths."""
    log_size: float | None
    """ln(size after / size before); None when fewer than two parts are seen in both frames."""

    @property
    def ms(self) -> int:
        return self.end.pts_ms - self.start.pts_ms


def _points(pose: PoseSequence, frame: PoseFrame) -> Points:
    usable, rows = set(frame.usable_landmarks()), frame.landmarks or []
    points: Points = {}
    for name, index in BODY:
        x, y = rows[index][:2]
        if index in usable and x is not None and y is not None:
            points[name] = (x * pose.display_width, y * pose.display_height)
    return points


def _without_one_frame_jumps(frames: Sequence[Points]) -> list[Points]:
    """Every point as the median of itself and its neighbours in time, where all three exist.
    What this hides is counted by ``_frames_elsewhere``."""
    if len(frames) < 3:
        return list(frames)
    result: list[Points] = []
    for i, points in enumerate(frames):
        first = min(max(i - 1, 0), len(frames) - 3)
        window = frames[first : first + 3]
        steady = dict(points)
        for name in points:
            if all(name in one for one in window):
                x, y = (median(one[name][axis] for one in window) for axis in (0, 1))
                steady[name] = (x, y)
        result.append(steady)
    return result


def _middle(points: Sequence[Point]) -> Point:
    return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)


def _readable(pts_ms: int, points: Points) -> Readable | None:
    ends = [
        [points[name] for side in SIDES if (name := f"{side}_{joint}") in points]
        for joint in ("shoulder", "hip")
    ]
    parts: dict[str, float] = {}
    height = 0.0
    for upper, lower, share in PARTS:
        lengths = [
            math.dist(points[a], points[b])
            for side in SIDES
            if (a := f"{side}_{upper}") in points and (b := f"{side}_{lower}") in points
        ]
        if lengths and max(lengths) > DEGENERATE_PX:
            parts[lower] = max(lengths)
            height = max(height, max(lengths) / share)
    if not all(ends) or not parts:
        return None
    return Readable(pts_ms, _middle([_middle(end) for end in ends]), parts, height)


def _move(a: Readable, b: Readable) -> Move:
    both = [math.log(b.parts[part] / a.parts[part]) for part in a.parts if part in b.parts]
    distance = math.dist(a.position, b.position) / max(a.height, b.height)
    return Move(a, b, distance, median(both) if len(both) >= 2 else None)


def _jump(move: Move, centre: Point, limits: SubjectLimits) -> str | None:
    """``body_changed``, ``unexplained_jump`` (one act of the camera could do it), or None."""
    seconds = move.ms / 1000
    reach = limits.jump_floor + limits.max_speed * seconds
    size_reach = limits.size_floor + limits.max_size_rate * seconds
    if move.log_size is None or abs(move.log_size) <= size_reach:
        return "unexplained_jump" if move.distance > reach else None
    # A zoom keeps the middle of the picture where it is: would it put the body there?
    zoom = math.exp(move.log_size)
    x, y = (c + zoom * (p - c) for c, p in zip(centre, move.start.position, strict=True))
    off = math.dist((x, y), move.end.position) / max(move.start.height, move.end.height)
    return "body_changed" if off > reach else "unexplained_jump"


def _frames_elsewhere(hidden: Sequence[bool]) -> int:
    """The fewest frames that explain these jumps between neighbours: one frame elsewhere is a jump
    there and a jump back, so half of every run of jumps, rounded up."""
    return sum((len(list(run)) + 1) // 2 for jump, run in groupby(hidden) if jump)


def _at_the_edge(pose: PoseSequence, frame: PoseFrame) -> bool:
    outside = set((frame.unusable or {}).get("out_of_frame", []))
    margin = pose.thresholds.edge_margin
    if any(index in outside for _, index in BODY):
        return True
    size = (pose.display_width, pose.display_height)
    return any(
        not margin < value / full < 1 - margin
        for point in _points(pose, frame).values()
        for value, full in zip(point, size, strict=True)
    )


def _signal(
    value: float | None, unit: str, frames: int, of_frames: int, **more: float | int | None
) -> Signal:
    rounded = round(value, 4) if isinstance(value, float) else value
    return {"value": rounded, "unit": unit, "frames": frames, "of_frames": of_frames, **more}


def _share(count: int, total: int, unit: str) -> Signal:
    return _signal(count / total if total else None, unit, count, total)


def _longest_hidden_ms(shown: Sequence[tuple[int, bool]]) -> int | None:
    """From the first frame without the leg to the next frame that shows it, or to the last one."""
    longest, since = 0, None
    for pts_ms, seen in shown:
        since = since if since is not None else pts_ms
        longest = max(longest, pts_ms - since)
        if seen:
            since = None
    return longest if shown else None


def check_clip(pose: PoseSequence, limits: SubjectLimits = LIMITS) -> dict[str, Any]:
    """The verdict on one clip, every reason found, and the signals behind them."""
    frames, coverage = pose.frames, pose.coverage
    total, one = coverage.frames_decoded, coverage.frames_with_one_pose
    seen = [(f, f.pts_ms) for f in frames if f.status == "pose" and f.pts_ms is not None]
    points = [_points(pose, f) for f, _ in seen]
    readable: list[Readable] = []
    unsmoothed: list[Readable] = []
    for (_, pts), raw, smooth in zip(seen, points, _without_one_frame_jumps(points), strict=True):
        model, steady = _readable(pts, raw), _readable(pts, smooth)
        if model and steady:
            unsmoothed.append(model)
            readable.append(steady)
    moves = [_move(a, b) for a, b in pairwise(readable)]
    raw_moves = [_move(a, b) for a, b in pairwise(unsmoothed)]

    # Entering and leaving: nobody at all before the first or after the last pose, at the edge.
    before = frames[: seen[0][0].index] if seen else []
    after = frames[seen[-1][0].index + 1 :] if seen else []
    start_ms = seen[0][1] if seen else None
    end_ms = pose.duration_ms - seen[-1][1] if seen else None
    edge = [_at_the_edge(pose, f) for f, _ in seen]
    found: set[str] = set()
    absent = 0
    for reason, ms, lost, at_edge in (
        ("entered_frame", start_ms, before, edge[:1]),
        ("left_frame", end_ms, after, edge[-1:]),
    ):
        nobody = not any(f.status == "multiple_people" for f in lost)
        if ms is not None and ms > limits.max_gap_ms and nobody and any(at_edge):
            found.add(reason)
            absent += sum(f.status == "no_pose" for f in lost)

    heights = [r.height for r in readable]
    height = median(heights) if heights else None
    as_given = [r.height for r in unsmoothed]
    long_side = max(pose.display_width, pose.display_height)
    legs = {
        side: [
            (pts, {INDEX[f"{side}_{j}"] for j in JOINTS[1:]} <= set(f.usable_landmarks()))
            for f, pts in seen
        ]
        for side in SIDES
    }
    leg_frames = {side: sum(shown for _, shown in legs[side]) for side in SIDES}

    if not coverage.frames_analyzed:
        found.add("no_usable_timestamp")
    elif not one and not coverage.frames_multiple_people:
        found.add("no_person")
    if coverage.frames_multiple_people > limits.max_multiple_ratio * total:
        found.add("multiple_people")
    if found.isdisjoint({"no_usable_timestamp", "no_person"}):
        if len(readable) < limits.min_seen_ratio * (total - absent):
            found.add("insufficient_coverage")
        if pose.num_poses < 2:
            found.add("one_person_asked")
    if height is not None and (
        height < limits.min_body_px or height < limits.min_body_share * long_side
    ):
        found.add("body_too_small")
    if one and min(leg_frames.values()) < limits.min_leg_ratio * one:
        found.add("leg_hidden")
    if readable and (
        len(readable) < limits.min_frames
        or readable[-1].pts_ms - readable[0].pts_ms < limits.min_seen_ms
    ):
        found.add("too_short")
    if any(move.ms > limits.max_gap_ms for move in moves):
        found.add("long_gap")
    centre = (pose.display_width / 2, pose.display_height / 2)
    kinds = [_jump(move, centre, limits) for move in moves]
    # A jump of the model that the median took out of the moves.
    hidden = [
        None if kind else _jump(move, centre, limits)
        for kind, move in zip(kinds, raw_moves, strict=True)
    ]
    elsewhere = _frames_elsewhere([why is not None for why in hidden])
    found |= {why for why in kinds if why}
    if elsewhere > limits.max_one_frame_jump_ratio * one:
        found.add("repeated_jumps")

    order = [reason for _, reasons, _ in VERDICTS for reason in reasons]
    verdict, withhold = next(
        ((name, stop) for name, reasons, stop in VERDICTS if not found.isdisjoint(reasons)),
        (CONSISTENT, False),
    )
    pairs = max(0, one - 1)
    furthest = max(moves, key=lambda m: m.distance, default=None)
    sizes = [(abs(m.log_size), m) for m in moves if m.log_size is not None]
    grown = max(sizes, key=lambda s: s[0], default=None)
    longest = max(moves, key=lambda m: m.ms, default=None)
    raw_move = max((m.distance for m in raw_moves), default=None)
    raw_size = max((abs(m.log_size) for m in raw_moves if m.log_size is not None), default=None)

    def between(move: Move | None) -> dict[str, int | None]:
        return {
            "from_pts_ms": move.start.pts_ms if move else None,
            "to_pts_ms": move.end.pts_ms if move else None,
        }

    signals: dict[str, Signal] = {
        "one_pose": _share(one, total, "share of the decoded frames"),
        "no_pose": _share(coverage.frames_no_pose, total, "share of the decoded frames"),
        "several_people": _share(
            coverage.frames_multiple_people, total, "share of the decoded frames"
        ),
        "without_a_time": _share(
            coverage.frames_without_usable_timestamp, total, "share of the decoded frames"
        ),
        "readable": _share(
            len(readable), total - absent, "share of the frames between entry and exit"
        ),
        "body_height": _signal(height, "display px of standing height, median", len(heights), one),
        "body_share_of_long_side": _signal(
            None if height is None else height / long_side,
            "standing height / longer side of the picture",
            len(heights),
            one,
        ),
        "body_height_range": _signal(
            max(heights) / min(heights) if heights else None,
            "largest / smallest standing height",
            len(heights),
            one,
            before_smoothing=round(max(as_given) / min(as_given), 4) if as_given else None,
        ),
        "largest_move": _signal(
            furthest.distance if furthest else None,
            "body lengths between two readable frames",
            len(moves),
            pairs,
            body_lengths_per_second=(
                round(furthest.distance * 1000 / furthest.ms, 4) if furthest else None
            ),
            **between(furthest),
        ),
        "largest_size_change": _signal(
            math.exp(grown[0]) if grown else None,
            "factor between two readable frames",
            len(sizes),
            pairs,
            **between(grown[1] if grown else None),
        ),
        "longest_gap": _signal(
            longest.ms if longest else None,
            "ms between two readable frames",
            len(moves),
            pairs,
            **between(longest),
        ),
        "one_frame_jumps": _signal(
            elsewhere / one if one else None,
            "share of the one-pose frames",
            elsewhere,
            one,
            largest_body_lengths=None if raw_move is None else round(raw_move, 4),
            largest_size_factor=None if raw_size is None else round(math.exp(raw_size), 4),
        ),
        "no_single_pose_at_start": _signal(start_ms, "ms", len(before), total),
        "no_single_pose_at_end": _signal(end_ms, "ms", len(after), total),
        "at_the_edge": _share(sum(edge), one, "share of the one-pose frames"),
    }
    for side in SIDES:
        signals[f"{side}_leg_usable"] = _share(
            leg_frames[side], one, "share of the one-pose frames"
        )
        signals[f"{side}_leg_longest_hidden"] = _signal(
            _longest_hidden_ms(legs[side]), "ms", one - leg_frames[side], one
        )

    def listed(some: Sequence[Move], why: Sequence[str | None]) -> list[dict[str, Any]]:
        return [
            {
                "reason": reason,
                **between(move),
                "body_lengths": round(move.distance, 4),
                "size_ratio": None if move.log_size is None else round(math.exp(move.log_size), 4),
            }
            for move, reason in zip(some, why, strict=True)
            if reason
        ]

    return {
        "clip_id": pose.clip_id,
        "role": pose.role,
        "pose_model": {"model_id": pose.model.model_id, "variant": pose.model.variant},
        "identity": "not_checked",
        "verdict": verdict,
        "reasons": [reason for reason in order if reason in found],
        "withhold": withhold,
        "signals": signals,
        "jumps": listed(moves, kinds),
        "one_frame_jumps": listed(raw_moves, hidden),
    }


def check(result: PoseMotionResult) -> dict[str, Any]:
    """Each clip on its own; clips are never compared with each other."""
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "status": STATUS,
        "identity": "not_checked",
        "not_checked": NOT_CHECKED,
        "limits": LIMITS.as_dict(),
        "clips": [check_clip(clip.pose) for clip in result.clips],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("result", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        made = [args.out] if args.out else []
        refuse_agent([args.result, *made])
        keep_private([args.result], made)
        clear_report(args.out, [args.result], {"identity", "not_checked", "clips"})
        content = args.result.read_bytes()
        report = check(PoseMotionResult.model_validate_json(content))
        report["input_sha256"] = hashlib.sha256(content).hexdigest()
        text = json.dumps(report, indent=2)
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    except (ValueError, OSError) as error:
        # What the system says of a file names its whole path, and with it whose clip it is.
        said = f"file_error ({type(error).__name__})" if isinstance(error, OSError) else error
        print(f"refused: {said}", file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
