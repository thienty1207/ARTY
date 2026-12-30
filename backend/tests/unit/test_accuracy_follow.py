"""The judge of following a real person, on the invented people of ``test_accuracy_judge``."""

import gzip
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

import numpy as np

from tests.support import accuracy_follow as follow
from tests.unit.test_accuracy_judge import (
    FRAMES,
    Joints,
    jump,
    person,
    picture,
    still,
    write_camera,
    write_pose,
    write_truth,
)

WALK = "1001_StraightWalking_0"
Change = Callable[[Joints], None]


def _aside(torsos: float, frames: slice = slice(None)) -> Change:
    """Everything ARTY reports lies that many trunk lengths (125 px here) to the right."""

    def change(points: Joints) -> None:
        for p in points.values():
            p[frames, 0] += torsos * 125

    return change


def _world(
    folder: Path,
    followed: Change | None = None,
    *,
    absent: Sequence[int] = (),
    walk: Joints | None = None,
    steps: list[list[str | None]] | None = None,
) -> dict[str, Any]:
    data, work = folder / "comfi", folder / "work"
    write_camera(data, "1001", 0)
    for movement, joints in (("StraightWalking", walk or still()), ("Jumping", jump())):
        write_truth(data, "1001", movement, joints)
        name = f"1001_{movement}_0"
        write_pose(work, "lite", name, picture(joints))
        points = picture(joints)
        if followed is not None and movement == "StraightWalking":
            followed(points)
        gone = absent if movement == "StraightWalking" else ()
        write_pose(work, "lite-followed", name, points, gone)
        file = work / "pose" / "lite-followed" / f"{name}.json.gz"
        result = json.loads(gzip.decompress(file.read_bytes()))
        result["steps"] = steps or [["following", None]]
        file.write_bytes(gzip.compress(json.dumps(result).encode()))
    return follow.judge(data, work, follow.taps(data))


def _walk(report: dict[str, Any]) -> dict[str, Any]:
    (row,) = (r for r in report["clips"] if r["movement"] == "StraightWalking")
    return dict(row)


def test_the_tap_is_the_middle_of_the_trunk_on_the_first_picture_that_shows_it(
    tmp_path: Path,
) -> None:
    x = np.where(np.arange(FRAMES) < 10, 9.0, 0.0)  # outside at first
    _world(tmp_path, walk=person(np.full(FRAMES, 170.0), x=x))
    tap = follow.taps(tmp_path / "comfi")[WALK]
    # Shoulders at 1.5 m and hips at 1 m, 3.9 and 4.1 m from a camera 0.8 m high: by hand.
    middle = 360 - 1000 * np.mean([0.7 / 4.1, 0.7 / 3.9, 0.2 / 4.1, 0.2 / 3.9])
    assert tap["time_ms"] == 250
    assert tap["point"]["x"] == pytest.approx(0.5, abs=1e-4)
    assert tap["point"]["y"] == pytest.approx(middle / 720, abs=1e-4)


def test_the_right_person_all_the_time_holds_every_level(tmp_path: Path) -> None:
    report = _world(tmp_path)
    assert [level["holds"] for level in report["levels"].values()] == [True, True, True]
    assert _walk(report)["followed"] == {"judged": FRAMES, "right": FRAMES, "wrong": 0}
    assert (report["people"], report["left_out"], report["ended_early"]) == (1, [], {})


@pytest.mark.parametrize(("torsos", "wrong"), [(0.45, 0), (0.55, FRAMES)])
def test_half_a_trunk_away_is_another_body(tmp_path: Path, torsos: float, wrong: int) -> None:
    report = _world(tmp_path, _aside(torsos))
    assert _walk(report)["followed"]["wrong"] == wrong
    assert report["levels"]["F1_nobody_else"]["holds"] == (wrong == 0)
    assert report["levels"]["F1_nobody_else"]["clips"]["today"] == []


@pytest.mark.parametrize(("pictures", "holds"), [(16, True), (17, False)])
def test_a_tenth_of_the_pictures_may_be_wrong(tmp_path: Path, pictures: int, holds: bool) -> None:
    report = _world(tmp_path, _aside(2, slice(0, pictures)))
    assert _walk(report)["followed"]["wrong"] == pictures
    assert report["levels"]["F1_nobody_else"]["holds"] is holds


def test_stopping_early_is_not_wrong_but_costs_coverage(tmp_path: Path) -> None:
    ended: list[list[str | None]] = [["following", None], ["lost", "not_seen"]]
    report = _world(tmp_path, absent=range(80, FRAMES), steps=ended)
    assert _walk(report)["followed"] == {"judged": FRAMES, "right": 80, "wrong": 0}
    assert report["levels"]["F2_stays"]["right_of_judged"] == {"today": 1.0, "followed": 0.75}
    assert not report["levels"]["F2_stays"]["holds"]
    assert report["ended_early"] == {"lost/not_seen": 2}


def test_after_half_a_second_outside_the_picture_nothing_is_judged(tmp_path: Path) -> None:
    def outside(pictures: int) -> Joints:
        x = np.zeros(FRAMES)
        x[40 : 40 + pictures] = 9.0
        return person(np.full(FRAMES, 170.0), x=x)

    assert _walk(_world(tmp_path / "a", walk=outside(20)))["followed"]["judged"] == FRAMES - 20
    assert _walk(_world(tmp_path / "b", walk=outside(21)))["followed"]["judged"] == 40


def test_the_knee_is_compared_on_pictures_that_both_have(tmp_path: Path) -> None:
    def bent(points: Joints) -> None:
        points["left_ankle"][:, 0] += 60

    report = _world(tmp_path, bent, absent=range(100, FRAMES))
    row = _walk(report)
    assert row["knee_pairs"] == 200  # two knees on 100 pictures
    assert row["knee_error_today"] / 200 == pytest.approx(0, abs=0.01)  # the rows hold sums
    assert row["knee_error_followed"] / 200 > 1
    assert not report["levels"]["F3_angles"]["holds"]


def test_what_may_go_into_git_names_no_video_and_no_person(tmp_path: Path) -> None:
    report = _world(tmp_path, _aside(0.55))
    assert report["levels"]["F1_nobody_else"]["clips"]["followed"] == [WALK]
    out = follow.published(report)
    assert out["levels"]["F1_nobody_else"] == {"holds": False, "clips": {"today": 0, "followed": 1}}
    assert (out["videos"], out["left_out"]) == (2, {})
    assert "1001" not in json.dumps(out)
