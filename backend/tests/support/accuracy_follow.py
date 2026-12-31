"""Does the selection prototype stay with a real person? Judged with the markers of COMFI.

COMFI is excluded since 31/12/2026 (sources.json), so this does not run any more.

The criteria are ``tests/evidence/SPEC-003/accuracy/prompt17-follow-criteria.json``, written before
the prototype had run on any of these videos. From backend/, beside ``accuracy_run``:

    P="uv run --offline --with numpy==2.5.5 python -m tests.support.accuracy_follow"
    $P taps --data DATA --out TAPS.json
    (accuracy_run --kinds lite, and accuracy_run --kinds lite --taps TAPS.json)
    $P judge --data DATA --work WORK --taps TAPS.json --out FILE.json [--rows FILE.json]

``taps`` is the simulated user: one point and one time for each video, from the markers. ``--out``
says nothing about one person and may go into Git. ``--rows`` holds counts and means for each
person, movement and camera: data about a person (docs/agents/data-privacy.md) that stays on this
computer, as the taps do.
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from app.modules.pose.landmarks import INDEX
from app.tools.private_data import refuse_agent

from tests.support import research_data
from tests.support.accuracy_judge import (
    CAMERAS,
    HEIGHT,
    STEP_MS,
    WIDTH,
    Truth,
    _load,
    look,
    read_camera,
    read_joints,
    truth_in_picture,
)

MOVEMENTS = ("StraightWalking", "Jumping")
TRUNK = [INDEX[f"{side}_{joint}"] for side in ("left", "right") for joint in ("shoulder", "hip")]
KNEES = ("left_knee_angle", "right_knee_angle")
AWAY_MS = 500
NEAR = 0.5
MOST_WRONG = 0.1
LEAST_KEPT = 0.8
WORSE_KNEE = 0.5


def middle(points: Any) -> Any:
    """Of the trunk, NaN unless all four points are there."""
    return points[:, TRUNK].mean(axis=1)


def stretch(truth: Truth) -> tuple[int, int] | None:
    """First picture with the whole trunk, and the end of what is judged."""
    inside = np.isfinite(middle(truth.points)).all(axis=1)
    if not inside.any():
        return None
    start = int(np.argmax(inside))
    away = 0
    for i in range(start, len(inside)):
        away = 0 if inside[i] else away + 1
        if away * STEP_MS > AWAY_MS:
            return start, i - away + 1
    return start, len(inside)


def clips(data: Path) -> list[tuple[str, str, int, Truth]]:
    found = []
    for path in sorted(data.glob("mocap/aligned/*/*/joint_center_positions.csv")):
        person, movement = path.parts[-3:-1]
        if movement not in MOVEMENTS:
            continue
        joints = read_joints(path)
        for number in CAMERAS:
            camera = read_camera(data, person, number)
            if camera is not None:
                found.append((person, movement, number, truth_in_picture(joints, camera)))
    return found


def taps(data: Path) -> dict[str, Any]:
    chosen = {}
    for person, movement, number, truth in clips(data):
        part = stretch(truth)
        if part is None:
            continue
        x, y = middle(truth.points)[part[0]]
        point = {"x": round(float(x) / WIDTH, 5), "y": round(float(y) / HEIGHT, 5)}
        chosen[f"{person}_{movement}_{number}"] = {"time_ms": part[0] * STEP_MS, "point": point}
    return chosen


def judge_clip(truth: Truth, points: Any, values: dict[str, Any]) -> dict[str, Any]:
    """``points`` and ``values`` are what one engine says on every picture."""
    part = stretch(truth)
    assert part is not None
    span = slice(*part)
    ours, true = middle(points)[span], middle(truth.points)[span]
    judged = np.isfinite(true).all(axis=1)
    off = np.linalg.norm(ours - true, axis=1) / truth.size[span]
    known = judged & np.isfinite(off)
    wrong = known & (off > NEAR)
    return {
        "judged": int(judged.sum()),
        "right": int((known & ~wrong).sum()),
        "wrong": int(wrong.sum()),
        "knee": {m: np.abs(values[m] - truth.angles[m])[span] for m in KNEES},
    }


def judge(data: Path, work: Path, chosen: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    left_out = []
    for person, movement, number, truth in clips(data):
        name = f"{person}_{movement}_{number}"
        if name not in chosen:
            left_out.append({"clip": name, "reason": "the whole trunk is never in the picture"})
            continue
        found: dict[str, Any] = {}
        for kind in ("lite", "lite-followed"):
            count = len(truth.points)
            result, sequence, reason = _load(work / "pose" / kind / f"{name}.json.gz", count)
            if reason is not None:
                left_out.append({"clip": name, "reason": f"{kind}: {reason}"})
                break
            seen = look(sequence, count)
            found[kind] = judge_clip(truth, seen.points, seen.values)
            if kind != "lite":
                states = [state for state, _ in result.get("steps", [])]
                last = result["steps"][-1] if result.get("steps") else ["failed", result["error"]]
                found["ended"] = last if "following" not in states[-1:] else None
        if "lite-followed" not in found:
            continue
        pairs = [
            np.stack([found["lite"]["knee"][m], found["lite-followed"]["knee"][m]]) for m in KNEES
        ]
        both = np.concatenate(pairs, axis=1)
        both = both[:, np.isfinite(both).all(axis=0)]
        row = {"person": person, "movement": movement, "camera": number, "ended": found["ended"]}
        for kind, title in (("lite", "today"), ("lite-followed", "followed")):
            row[title] = {k: found[kind][k] for k in ("judged", "right", "wrong")}
        row["knee_pairs"] = both.shape[1]
        row["knee_error_today"], row["knee_error_followed"] = (
            [round(float(v), 4) for v in both.sum(axis=1)] if both.size else [0.0, 0.0]
        )
        rows.append(row)
    return {"clips": rows, "left_out": left_out} | verdict(rows)


def somebody_else(row: dict[str, Any], kind: str) -> bool:
    seen = row[kind]["right"] + row[kind]["wrong"]
    return seen > 0 and row[kind]["wrong"] > MOST_WRONG * seen


def _mean_of_people(rows: Sequence[dict[str, Any]], kind: str) -> float:
    sums: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for row in rows:
        sums[row["person"]][0] += row[kind]["right"]
        sums[row["person"]][1] += row[kind]["judged"]
    return float(np.mean([right / judged for right, judged in sums.values()]))


def verdict(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    other = {
        kind: [
            f"{r['person']}_{r['movement']}_{r['camera']}" for r in rows if somebody_else(r, kind)
        ]
        for kind in ("today", "followed")
    }
    kept = {kind: round(_mean_of_people(rows, kind), 4) for kind in ("today", "followed")}
    pairs = sum(row["knee_pairs"] for row in rows)
    knee = {
        kind: round(sum(row[f"knee_error_{kind}"] for row in rows) / pairs, 3)
        for kind in ("today", "followed")
    }
    by_camera = {
        str(number): {
            kind: round(_mean_of_people([r for r in rows if r["camera"] == number], kind), 4)
            for kind in ("today", "followed")
        }
        for number in sorted({row["camera"] for row in rows})
    }
    ended = Counter("/".join(map(str, row["ended"])) for row in rows if row["ended"])
    return {
        "levels": {
            "F1_nobody_else": {"holds": not other["followed"], "clips": other},
            "F2_stays": {"holds": kept["followed"] >= LEAST_KEPT, "right_of_judged": kept},
            "F3_angles": {
                "holds": knee["followed"] <= knee["today"] + WORSE_KNEE,
                "knee_error": knee,
                "pairs": pairs,
            },
        },
        "wrong_pictures": {k: sum(r[k]["wrong"] for r in rows) for k in ("today", "followed")},
        "judged_pictures": sum(r["followed"]["judged"] for r in rows),
        "right_of_judged_by_camera": by_camera,
        "ended_early": dict(ended),
        "people": len({row["person"] for row in rows}),
    }


def published(report: dict[str, Any]) -> dict[str, Any]:
    """The report with counts where it names the videos."""
    first = report["levels"]["F1_nobody_else"]
    counts = {kind: len(names) for kind, names in first["clips"].items()}
    return {key: value for key, value in report.items() if key != "clips"} | {
        "videos": len(report["clips"]),
        "left_out": dict(Counter(row["reason"] for row in report["left_out"])),
        "levels": report["levels"] | {"F1_nobody_else": first | {"clips": counts}},
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=("taps", "judge"))
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--taps", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rows", type=Path, help="everything, by participant: not for Git")
    args = parser.parse_args(argv)
    refuse_agent([args.out])
    made = args.out if args.what == "taps" else None  # the taps are about single people
    research_data.allow("comfi", (args.data, args.work, args.taps, args.rows, made))
    if args.what == "taps":
        report = taps(args.data)
    else:
        if args.work is None or args.taps is None:
            parser.error("judge needs --work and --taps")
        chosen = json.loads(args.taps.read_text(encoding="utf-8"))
        report = {"schema": "arty.follow/2"} | judge(args.data, args.work, chosen)
        if args.rows:
            args.rows.write_text(
                json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n"
            )
        report = published(report)
        print(json.dumps(report, indent=1))
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
