"""Does looking at fewer pictures away from the mark (S4, ``sampling``) change what ARTY says of a
kick? Synthetic clips of 12 s: a kick, or none, amid standing, walking or running. The engine
measures each twice, with all its pictures and with those that S4 looks at, and the criterion "kick"
of prompt19-speed-criteria.json compares the two.

From backend/:  uv run --locked --extra worker python -m tests.support.sampling_kicks [--out FILE]

Nobody doubts whom to follow here, so as many pictures are skipped as the rule allows. It says
whether two answers agree, and nothing about whether either is right about a real kick.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from random import Random
from typing import Any

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion
from app.modules.motion.reliability import assess, gate
from app.modules.pose.domain import PoseSequence
from app.modules.pose.extract import frame_coverage

from tests.support import sampling
from tests.support.motion_cases import Run, running_in_place
from tests.support.pose_synthetic import (
    Body,
    heels_up,
    kick,
    landmarks,
    noisy,
    quick_step_then_kick,
    sequence,
    smooth,
    standing,
    walking,
)

Motion = Callable[[float], Body]
SECONDS = 12.0
STARTS = 6.0
WIDTH, HEIGHT = 3840, 720
RATES = ("24", "25", "30", "50", "60", "uneven")
CLOSE = ("preparation", "swing", "follow_through")
START_MS, MEDIAN_DEGREES = 67, 1.0

AMID: dict[str, tuple[Motion, float]] = {
    "standing": (standing, 0),
    "running in place": (running_in_place(1.4), 0),
    "walking": (walking, 140),
    "running": (running_in_place(1.4), 300),
}
"""What he does before and after, and how fast his hips travel then (150 px are one trunk)."""
KICKS: dict[str, tuple[Motion, float]] = {
    "shot": (kick, 2.3),
    "step and kick": (Run().body, Run().seconds - 0.6),
    "three steps, low": (Run(steps=3, knee=70).body, Run(steps=3, knee=70).seconds - 0.6),
    "quick step": (quick_step_then_kick, 2.3),
}
"""The movement, and after how many seconds it goes over into what he did before."""


def _hips(body: Body) -> float:
    return (body["right_hip"][0] + body["left_hip"][0]) / 2


def contact_ms(motion: Motion) -> int:
    """The ankle passes under the hip after it was furthest behind it, as ``Run.contact_ms``."""

    def ahead(ms: int) -> float:
        body = motion(ms / 1000)
        return body["right_ankle"][0] - body["right_hip"][0]

    back = min(range(900, 2600), key=ahead)
    return next(ms for ms in range(back, 2600) if ahead(ms) >= 0)


def amid(base: str, parts: Sequence[tuple[float, Motion, float]]) -> Motion:
    """``parts``: (when it starts, the movement, how long it lasts). The body goes over into it in
    the 250 ms before and out of it in the 500 ms after, and the hips never jump."""
    around, speed = AMID[base]

    def body(t: float) -> Body:
        now = around(t)
        middle, x = _hips(now), 150 + speed * t
        for start, motion, lasts in parts:
            u = min(max(t - start, 0.0), lasts)
            part = motion(u)
            share = smooth(t, start - 0.25, start) - smooth(t, start + lasts, start + lasts + 0.5)
            x += _hips(part) - _hips(motion(0.0)) - speed * u
            here = _hips(part)
            now = {
                name: (
                    (1 - share) * (px - middle) + share * (part[name][0] - here) + middle,
                    (1 - share) * py + share * part[name][1],
                )
                for name, (px, py) in now.items()
            }
        return {name: (px - middle + x, py) for name, (px, py) in now.items()}

    return body


def _mirrored(motion: Motion) -> Motion:
    other = {"left": "right", "right": "left"}

    def body(t: float) -> Body:
        return {
            f"{other[name.split('_')[0]]}_{name.split('_')[1]}": (WIDTH - x, y)
            for name, (x, y) in motion(t).items()
        }

    return body


def times_at(rate: str) -> list[int]:
    if rate != "uneven":
        return [round(i * 1000 / int(rate)) for i in range(int(SECONDS * int(rate)))]
    random, times = Random(19), [0]  # noqa: S311 - the same clip every time
    while times[-1] < SECONDS * 1000:
        times.append(times[-1] + random.choice((8, 17, 17, 33, 33, 34, 42, 50, 75)))
    return times


def recorded(motion: Motion, times: Sequence[int], noise: int | None) -> PoseSequence:
    bodies = [[landmarks(motion(t / 1000), WIDTH, HEIGHT)] for t in times]
    pose = sequence(bodies, times, width=WIDTH, height=HEIGHT)
    return pose if noise is None else noisy(pose, noise)


def thinned(pose: PoseSequence, mark_ms: int | None) -> PoseSequence:
    """The recording without the pictures that S4 skips: uneven times, and nothing in between."""
    times = [frame.pts_ms for frame in pose.frames]
    known = [t for t in times if t is not None]
    if len(known) != len(times):
        raise ValueError("a picture without a time")
    frames = [
        pose.frames[place].model_copy(update={"index": i})
        for i, place in enumerate(sampling.looked_at(known, mark_ms=mark_ms))
    ]
    made = pose.model_copy(update={"frames": frames, "coverage": frame_coverage(frames)})
    return PoseSequence.model_validate(made.model_dump(mode="json"))


def answers(pose: PoseSequence, mark_ms: int) -> dict[str, ClipMotion]:
    """``engine``: as measured. ``shown``: after the reliability rules, which the app shows."""
    motion = analyze_clip(pose, dominant_foot=None, contact_pts_ms=mark_ms)
    return {"engine": motion, "shown": gate(motion, assess(pose, motion))}


def differences(full: ClipMotion, fewer: ClipMotion) -> dict[str, Any]:
    """What the criterion compares: names of what is not equal near the mark, and the approach."""
    found: list[str] = []
    if full.kicking_side != fewer.kicking_side:
        found.append("kicking leg")
    if full.contact != fewer.contact:
        found.append("check of the mark")
    phases = [{p.phase_id: p for p in motion.phases} for motion in (full, fewer)]
    found += [name for name in CLOSE if phases[0][name] != phases[1][name]]
    values = [
        {(o.phase_id, o.statistic, o.metric_id): o for o in motion.observations}
        for motion in (full, fewer)
    ]
    for key in sorted(values[0].keys() | values[1].keys(), key=str):
        phase, statistic, metric = key
        near = statistic == "at_mark" or phase in CLOSE
        if near and values[0].get(key) != values[1].get(key):
            found.append(f"{phase or statistic} {metric}")

    def worst(of: str | None) -> float | None:
        """The largest change of a median; infinite when only one of the two has a value."""
        keys = [k for k in values[0].keys() | values[1].keys() if k[:2] == (of, "median")]
        pairs = [[v[k].value if k in v else None for v in values] for k in keys]
        changes = [
            float("inf") if a is None or b is None else abs(a - b)
            for a, b in pairs
            if not (a is None and b is None)
        ]
        return max(changes, default=None)

    starts = [found_in["approach"].start_pts_ms for found_in in phases]
    moved = None
    if starts != [None, None]:
        moved = float("inf") if None in starts else abs(starts[0] - starts[1])
    return {
        "near_the_mark": found,
        "approach_start_ms": moved,
        "approach_degrees": worst("approach"),
        "clip_degrees": worst(None),
    }


def breaks(found: dict[str, Any]) -> list[str]:
    """The parts of the criterion that one clip does not meet."""
    broken = ["near the mark"] if found["near_the_mark"] else []
    if (found["approach_start_ms"] or 0) > START_MS:
        broken.append("approach start")
    if (found["approach_degrees"] or 0) > MEDIAN_DEGREES:
        broken.append("approach medians")
    return broken


@dataclass(frozen=True)
class Scene:
    kind: str
    """``kick``, ``second kick`` or ``no kick``"""
    base: str
    movement: str
    leg: str
    motion: Motion
    marks_ms: tuple[int, ...]


def scenes() -> Iterator[Scene]:
    for base in AMID:
        wanted: list[tuple[str, str, Motion, tuple[int, ...]]] = []
        for name, (motion, lasts) in KICKS.items():
            at = round(STARTS * 1000) + contact_ms(motion)
            marks = (at, at + 100, at - 400)
            wanted.append(("kick", name, amid(base, [(STARTS, motion, lasts)]), marks))
        shot, lasts = KICKS["shot"]
        at = round(STARTS * 1000) + contact_ms(shot)
        twice = amid(base, [(1.0, shot, lasts), (STARTS, shot, lasts)])
        wanted.append(("second kick", "two shots", twice, (at,)))
        wanted.append(("no kick", "nothing else", amid(base, []), (5600, 6000, 6250)))
        wanted.append(("no kick", "heels up", amid(base, [(5.0, heels_up, 2.0)]), (6200, 6300)))
        for kind, name, motion, marks in wanted:
            yield Scene(kind, base, name, "right", motion, marks)
            yield Scene(kind, base, name, "left", _mirrored(motion), marks)


def compared(
    wanted: Iterable[Scene], rates: Sequence[str] = RATES, noises: Sequence[int | None] = (None, 1)
) -> Iterator[dict[str, Any]]:
    grid = cache(times_at)
    for number, scene in enumerate(wanted):
        for rate in rates:
            for noise in noises:
                seed = None if noise is None else noise + number
                pose = recorded(scene.motion, grid(rate), seed)
                for aim in scene.marks_ms:
                    mark = min(grid(rate), key=lambda t, aim=aim: abs(t - aim))
                    fewer = thinned(pose, mark)
                    both = answers(pose, mark), answers(fewer, mark)
                    yield {
                        "kind": scene.kind,
                        "base": scene.base,
                        "movement": scene.movement,
                        "leg": scene.leg,
                        "rate": rate,
                        "noise_px": 0 if noise is None else 1,
                        "mark_ms": mark,
                        "decoded": len(pose.frames),
                        "looked_at": len(fewer.frames),
                        "check": both[0]["engine"].contact.motion_check,
                        "leg_found": both[0]["engine"].kicking_side.side,
                        "approach_seen": any(
                            p.phase_id == "approach" and p.status == "observed"
                            for p in both[0]["engine"].phases
                        ),
                        **{k: differences(both[0][k], both[1][k]) for k in ("engine", "shown")},
                    }


def table(found: Sequence[dict[str, Any]]) -> str:
    heads = ("rate", "kind", "noise_px")
    lines = [
        "marks = clips times marks; ok = check of the mark supported, appr = approach seen, both "
        "with all pictures;",
        "broken: near the mark / approach start / approach medians, engine and then as shown",
        f"{'rate':8}{'kind':13}{'px':>3}{'marks':>6}{'ok':>5}{'appr':>5}{'looked at':>11}"
        f"{'broken':>12}{'shown':>12}{'start ms':>9}{'appr deg':>9}{'clip deg':>9}",
    ]
    for key in dict.fromkeys(tuple(f[h] for h in heads) for f in found):
        mine = [f for f in found if tuple(f[h] for h in heads) == key]

        def most(name: str, mine: list[dict[str, Any]] = mine) -> float:
            return max((f["engine"][name] or 0 for f in mine), default=0)

        counted = {k: Counter(b for f in mine for b in breaks(f[k])) for k in ("engine", "shown")}
        told = {
            k: "/".join(str(c[b]) for b in ("near the mark", "approach start", "approach medians"))
            for k, c in counted.items()
        }
        share = sum(f["looked_at"] for f in mine) / sum(f["decoded"] for f in mine)
        lines.append(
            f"{key[0]:8}{key[1]:13}{key[2]:3}{len(mine):6}"
            f"{sum(f['check'] == 'supported' for f in mine):5}"
            f"{sum(f['approach_seen'] for f in mine):5}{share:11.3f}"
            f"{told['engine']:>12}{told['shown']:>12}{most('approach_start_ms'):9.0f}"
            f"{most('approach_degrees'):9.2f}{most('clip_degrees'):9.2f}"
        )
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="a new file for every comparison")
    parser.add_argument("--rates", default=",".join(RATES))
    args = parser.parse_args(argv)
    found = list(compared(scenes(), args.rates.split(",")))
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as file:
            json.dump({"rate": sampling.stamp(), "compared": found}, file, indent=1)
    print(table(found), end="")
    return int(any(breaks(f[k]) for f in found for k in ("engine", "shown")))


if __name__ == "__main__":
    sys.exit(main())
