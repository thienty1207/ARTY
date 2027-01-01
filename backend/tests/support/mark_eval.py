"""How much an angle at the strike changes when the mark is a moment off.

    uv run --locked --extra worker python -m tests.support.mark_eval DATA OUT

``DATA`` is the folder of ``kick_eval`` (Zenodo 3732988, CC BY 4.0). The angles are those of the
markers as a camera would show them, without a pose model, noise or a frame rate: what is left is
the movement alone. Nothing is chosen from these numbers, so all 11 people count. The strike is the
fastest ankle, not a measured contact. The output holds numbers over the group only.
"""

import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np
from app.modules.motion.geometry import angle_at

from tests.support.kick_eval import (
    MOVEMENTS,
    SIDES,
    VIEWS,
    Body,
    Camera,
    _at_times,  # pyright: ignore[reportPrivateUsage]
    as_text,
    moments,
    read_person,
    shoulders,
)
from tests.support.research_data import allow, over_people

OFF_MS = (-100, -50, -33, -17, 17, 33, 50, 100)
"""17 and 33 ms: one picture of a clip with 60 and with 30 of them a second."""
Changes = dict[tuple[str, str, int], list[float]]


def changes(body: Body, side: str, strike_s: float, camera: Camera) -> dict[tuple[str, int], float]:
    """Degrees that each angle of the picture is away from its own value at the strike."""
    times = strike_s + np.array([0, *OFF_MS]) / 1000
    last = (len(body.pelvis_up) - 1) / body.rate
    other = next(s for s in SIDES if s != side)
    paths = dict(body.joints) | {f"{s}_shoulder": p for s, p in shoulders(body, "base").items()}
    chains = {
        "knee_kicking": [f"{side}_hip", f"{side}_knee", f"{side}_ankle"],
        "knee_standing": [f"{other}_hip", f"{other}_knee", f"{other}_ankle"],
        "hip_kicking_with_invented_trunk": [f"{side}_shoulder", f"{side}_hip", f"{side}_knee"],
    }
    found: dict[tuple[str, int], float] = {}
    for name, chain in chains.items():
        shown = [camera.picture(_at_times(paths[joint], body.rate, times)) for joint in chain]
        angles = [float(angle_at(*(path[i] for path in shown))) for i in range(len(times))]
        for off, second, angle in zip(OFF_MS, times[1:], angles[1:], strict=True):
            if 0 <= second <= last and np.isfinite(angle) and np.isfinite(angles[0]):
                found[name, off] = angle - angles[0]
    return found


def one_person(folder: Path) -> Changes:
    found: Changes = {}
    for trial, body in read_person(folder).items():
        if MOVEMENTS[(trial - 1) // 3] != "kick":
            continue
        truth = moments(body)
        for view in VIEWS:
            seen = changes(body, truth.side, truth.strike_s, Camera.for_kick(body, truth, view))
            for (angle, off), degrees in seen.items():
                found.setdefault((view, angle, off), []).append(degrees)
    return found


def over_the_group(people: Sequence[Changes]) -> dict[str, Any]:
    """Of every person the middle size of his kicks, then the mean and the median of the people."""
    result: dict[str, Any] = {}
    for view, angle, off in sorted({key for one in people for key in one}):
        own = [one.get((view, angle, off), []) for one in people]
        result.setdefault(view, {}).setdefault(angle, {})[f"{off:+d} ms"] = over_people(
            [median(map(abs, one)) if one else None for one in own], 1
        )
    return result


def main(argv: Sequence[str]) -> None:
    data, out = Path(argv[0]), Path(argv[1])
    source = allow("kicks", [data])
    with ProcessPoolExecutor(4) as pool:
        people = list(pool.map(one_person, sorted(data.glob("PP*"))))
    document = {
        "schema": "arty.mark_error/1",
        "source": {key: source[key] for key in ("page", "license") if key in source},
        "quantity": "degrees between an angle of the picture at the strike and the same angle when "
        "the mark is off by so much: of every person the middle size, then over the people",
        "says_nothing_about": "a pose model, a measured contact, real pictures",
        "change": over_the_group(people),
    }
    out.write_text(as_text(document), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1:])
