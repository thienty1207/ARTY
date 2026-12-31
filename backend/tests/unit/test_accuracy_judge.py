"""The judge of prompt17-accuracy-criteria.json, on people and cameras whose geometry is known.

The made person moves in one plane and camera 0 looks straight at that plane, so a joint bent by k
degrees is seen as k degrees. ARTY's pose is that picture, changed by a known amount.
"""

import gzip
import json
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

import numpy as np
from app.modules.motion.domain import TRUNK_LEAN
from app.modules.pose.landmarks import INDEX

from tests.support import accuracy_judge as judge
from tests.support import research_data
from tests.support.pose_synthetic import landmarks, sequence

FRAMES = 160
"""4 seconds at 40 pictures a second."""
SIDES = ("left", "right")
Joints = dict[str, Any]
Change = Callable[[Joints, int], None]
"""Changes the points (pixels) ARTY reports, given the name of a joint -> (frames, 2)."""


# ---- a made person in space ----------------------------------------------------------------------


def person(
    left: Any, right: Any | None = None, *, x: Any = 0.0, thigh: Any | None = None, lean: float = 0
) -> Joints:
    """Metres, z up, facing +x. Knee angles by frame; the thigh leans half of the bend forward."""
    left = np.asarray(left, dtype=float)
    right = left if right is None else np.asarray(right, dtype=float)
    hip_x = np.zeros(len(left)) + x
    joints: Joints = {}
    for side, knee, y in (("left", left, 0.1), ("right", right, -0.1)):
        forward = np.radians((180 - knee) / 2 if thigh is None else np.zeros(len(knee)) + thigh)
        shank = forward - np.radians(180 - knee)

        def point(dx: Any, z: Any, y: float = y) -> Any:
            return np.stack([hip_x + dx, np.full(len(hip_x), y), np.zeros(len(hip_x)) + z], axis=1)

        reach = 0.5 * math.tan(math.radians(lean))
        joints[f"{side}_shoulder"] = point(reach, 1.5)
        joints[f"{side}_hip"] = point(0.0, 1.0)
        joints[f"{side}_knee"] = point(0.45 * np.sin(forward), 1.0 - 0.45 * np.cos(forward))
        joints[f"{side}_ankle"] = joints[f"{side}_knee"] + np.stack(
            [0.4 * np.sin(shank), np.zeros(len(shank)), -0.4 * np.cos(shank)], axis=1
        )
        joints[f"{side}_big_toe"] = point(0.1, 0.02)
    return joints


def bend(at: float, depth: float, frames: int = FRAMES, half: int = 20) -> Any:
    """Degrees taken off a straight knee: a smooth dip of ``half`` pictures to either side."""
    away = np.clip(np.abs(np.arange(frames) - at) / half, 0, 1)
    return depth * (1 + np.cos(np.pi * away)) / 2


def still(knee: float = 170.0) -> Joints:
    return person(np.full(FRAMES, knee))


def squat() -> Joints:
    return person(170 - bend(80, 80))


def jump() -> Joints:
    """Bends, flies (toes 20 cm up for 0.25 s), bends again on landing and stands up."""
    joints = person(170 - bend(50, 70) - bend(105, 60))
    for side in SIDES:
        joints[f"{side}_big_toe"][72:82, 2] += 0.2
    return joints


# ---- the folders of the dataset and of accuracy_run ----------------------------------------------

LOOKS_AT_THE_PLANE = ([[1, 0, 0], [0, 0, 1], [0, -1, 0]], [0, -4, 0.8])
CAMERA_K = (1000.0, 1000.0, 640.0, 360.0)


def write_camera(data: Path, who: str, number: int, d: Sequence[float] = (0, 0, 0, 0, 0)) -> None:
    folder = data / "cam_params" / who
    fx, fy, cx, cy = CAMERA_K
    inner = folder / "intrinsics" / f"camera_{number}_intrinsics.yaml"
    inner.parent.mkdir(parents=True, exist_ok=True)
    inner.write_text(
        "%YAML:1.0\n---\nK: !!opencv-matrix\n   rows: 3\n   cols: 3\n   dt: d\n"
        f"   data: [ {fx:e}, 0., {cx:e}, 0.,\n       {fy:e}, {cy:e}, 0., 0., 1. ]\n"
        "D: !!opencv-matrix\n   rows: 1\n   cols: 5\n   dt: d\n"
        f"   data: [ {d[0]:e}, {d[1]:e},\n       {d[2]:e}, {d[3]:e},\n       {d[4]:e} ]\n"
        "reproj: 2.4e-01\n",
        encoding="utf-8",
    )
    outer = folder / f"extrinsics/cam_to_world/camera_{number}/camera_{number}_extrinsics.yaml"
    outer.parent.mkdir(parents=True, exist_ok=True)
    rotation, translation = LOOKS_AT_THE_PLANE
    rows = "\n".join("    - [" + ", ".join(f"{v:.6f}" for v in row) + "]" for row in rotation)
    outer.write_text(
        "camera_extrinsics:\n  frame_from: camera_0\n  frame_to: world\n  rotation_matrix:\n"
        f"{rows}\n  translation_vector: [{', '.join(f'{v:.6f}' for v in translation)}]\n"
        "  scale_factor: 1.000000\n",
        encoding="utf-8",
    )


def write_truth(data: Path, who: str, movement: str, joints: Joints) -> None:
    names = {name: "_".join(word.capitalize() for word in name.split("_")) for name in joints}
    header = [f"{names[name]}_{axis}[mm]" for name in joints for axis in "XYZ"]
    table = np.concatenate(list(joints.values()), axis=1) * 1000
    lines = [",".join(header)]
    lines += [",".join("" if math.isnan(v) else repr(float(v)) for v in row) for row in table]
    target = data / "mocap/aligned" / who / movement / "joint_center_positions.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def picture(joints: Joints) -> Joints:
    """Pixels, by similar triangles: the camera stands 4 m away at a height of 0.8 m."""
    return {
        name: np.stack(
            [640 + 1000 * p[:, 0] / (p[:, 1] + 4), 360 - 1000 * (p[:, 2] - 0.8) / (p[:, 1] + 4)],
            axis=1,
        )
        for name, p in joints.items()
        if not name.endswith("toe")
    }


def write_result(work: Path, kind: str, name: str, result: dict[str, Any]) -> None:
    target = work / "pose" / kind / f"{name}.json.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(gzip.compress(json.dumps(result).encode(), 1))


def write_pose(
    work: Path, kind: str, name: str, points: Joints, absent: Sequence[int] = ()
) -> None:
    frames = len(points["left_hip"])
    people = [
        []
        if i in absent
        else [landmarks({n: (p[i, 0], p[i, 1]) for n, p in points.items()}, 1280, 720)]
        for i in range(frames)
    ]
    pose = sequence(people, [25 * i for i in range(frames)])
    result = {"pose": pose.model_dump(mode="json"), "error": None, "over_60_s": False}
    write_result(work, kind, name, result)


class World:
    """People, camera 0, every movement; ``change`` is what ARTY gets wrong. Full stays unreadable
    unless its own change is given: a second model says nothing new and doubles the time."""

    def __init__(self, folder: Path, people: Sequence[str] = ("1001",)) -> None:
        self.data, self.work = folder / "comfi", folder / "work"
        self.people = people

    def make(
        self,
        change: Change | None = None,
        *,
        absent: Sequence[int] = (),
        full: Change | None = None,
        **movements: Joints,
    ) -> World:
        made = {"StraightWalking": still(), "Jumping": jump(), "Squatting": squat()} | movements
        for who in self.people:
            write_camera(self.data, who, 0)
            for movement, joints in made.items():
                write_truth(self.data, who, movement, joints)
                name = f"{who}_{movement}_0"
                write_result(self.work, "full", name, {"pose": None, "error": "decode_failed"})
                for kind, wrong in (("lite", change), ("full", full)):
                    points = picture(joints)
                    if wrong is not None:
                        wrong(points, len(points["left_hip"]))
                    if kind == "lite" or full is not None:
                        write_pose(self.work, kind, name, points, absent)
        return self

    def judge(self, *, partial: bool = False) -> dict[str, Any]:
        return judge.judge(self.data, self.work, partial=partial, workers=1)


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def nothing(_points: Joints, _frames: int) -> None:
    """A change that changes nothing."""


def rows(table: dict[str, Any], **where: Any) -> list[dict[str, Any]]:
    named = [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]
    return [row for row in named if all(row[key] == value for key, value in where.items())]


def one(table: dict[str, Any], **where: Any) -> dict[str, Any]:
    (row,) = rows(table, **where)
    return row


def verdicts(report: dict[str, Any], model: str = "lite") -> dict[str, str]:
    return {
        name.split("_")[0]: (level.get(model) or level["truth"])["verdict"]
        for name, level in report["levels"].items()
    }


def turned(points: Joints, joint: str, about: str, degrees: Any) -> None:
    """Turns a joint about another, in the picture."""
    angle = np.radians(degrees)
    d = points[joint] - points[about]
    points[joint] = points[about] + np.stack(
        [
            d[:, 0] * np.cos(angle) - d[:, 1] * np.sin(angle),
            d[:, 0] * np.sin(angle) + d[:, 1] * np.cos(angle),
        ],
        axis=1,
    )


# ---- the truth in the picture --------------------------------------------------------------------


def camera(**changes: Any) -> judge.Camera:
    values: dict[str, Any] = {
        "fx": 1000.0, "fy": 800.0, "cx": 640.0, "cy": 360.0, "lens": (0.0, 0.0, 0.0, 0.0, 0.0),
        "rotation": np.eye(3), "translation": np.zeros(3),
    }  # fmt: skip
    return judge.Camera(**(values | changes))


def test_a_point_is_seen_where_a_calculation_by_hand_puts_it() -> None:
    # x = 0.2, y = -0.1, r^2 = 0.05; radial = 1 + 0.1 r^2 + 0.2 r^4 + 0.4 r^6 = 1.00555
    # x' = 0.20111 + 2(0.01)(-0.02) + 0.02(0.05 + 0.08) = 0.20331 -> 640 + 203.31
    # y' = -0.100555 + 0.01(0.05 + 0.02) + 2(0.02)(-0.02) = -0.100655 -> 360 - 80.524
    seen, space = camera(lens=(0.1, 0.2, 0.01, 0.02, 0.4)).see(np.array([[0.4, -0.2, 2.0]]))
    assert seen[0] == pytest.approx([843.31, 279.476], abs=1e-9)
    assert space[0, 2] == 2.0


def test_the_camera_stands_where_its_file_says(tmp_path: Path) -> None:
    write_camera(tmp_path, "1001", 2, (0.1, 0.2, 0.01, 0.02, 0.4))
    found = judge.read_camera(tmp_path, "1001", 2)
    assert found is not None
    assert (found.fx, found.fy, found.cx, found.cy) == CAMERA_K
    assert found.lens == (0.1, 0.2, 0.01, 0.02, 0.4)
    # 4 m in front of it, 0.4 m to its right and 0.2 m above it
    assert found.space(np.array([[0.4, 0.0, 1.0]]))[0] == pytest.approx([0.4, -0.2, 4.0])
    assert judge.read_camera(tmp_path, "1001", 4) is None


@pytest.mark.parametrize(
    ("point", "seen"),
    [
        ([0.0, 0.0, 2.0], True),
        ([0.0, 0.0, -2.0], False),  # behind the camera, though the formula gives a point
        ([1.279, 0.0, 2.0], True),  # x = 1279.5
        ([1.281, 0.0, 2.0], False),  # x = 1280.5
        ([0.0, 0.91, 2.0], False),  # y = 724
        ([-1.281, 0.0, 2.0], False),
    ],
)
def test_only_what_is_in_front_and_inside_the_picture_counts(
    point: list[float], seen: bool
) -> None:
    pixels, _ = camera().see(np.array([point]))
    assert np.isfinite(pixels[0]).all() == seen


def test_a_lens_formula_does_not_fold_a_far_point_back_into_the_picture() -> None:
    # r(1 - 0.3 r^2) grows until r = 1.054; at r = 1.8 it gives 0.0504, near the centre.
    folding = camera(lens=(-0.3, 0.0, 0.0, 0.0, 0.0))
    pixels, _ = folding.see(np.array([[1.8, 0.0, 1.0], [0.5, 0.0, 1.0]]))
    assert np.isnan(pixels[0]).all()
    assert pixels[1] == pytest.approx([640 + 1000 * 0.5 * 0.925, 360])


# ---- errors --------------------------------------------------------------------------------------


def test_a_perfect_pose_has_no_error_and_every_level_holds(tmp_path: Path) -> None:
    report = World(tmp_path, ("1001", "1002")).make(full=nothing).judge()
    results = rows(report["results"], camera="all")
    assert len(results) == 2 * 3 * 3
    for row in results:
        assert row["mean"] == pytest.approx(0, abs=0.05)
        assert (row["people"], row["coverage"]) == (2, 1.0)
    assert {row["pictures"] for row in results if row["angle"] == "trunk"} == {2 * FRAMES}
    assert {row["pictures"] for row in results if row["angle"] == "knee"} == {4 * FRAMES}
    assert set(verdicts(report).values()) == {"holds"} == set(verdicts(report, "full").values())
    assert report["missing"] == []


def test_a_shank_turned_by_12_degrees_is_an_error_of_12_at_that_knee_only(world: World) -> None:
    def wrong(points: Joints, _: int) -> None:
        turned(points, "left_ankle", "left_knee", -12)  # the front of the knee opens or closes

    report = world.make(wrong, StraightWalking=person(np.full(FRAMES, 140.0))).judge()
    cells = {
        row["metric"]: row
        for row in rows(report["cells"], person="1001", movement="StraightWalking", model="lite")
    }
    assert cells["left_knee_angle"]["error_sum"] / FRAMES == pytest.approx(12, abs=0.05)
    assert abs(cells["left_knee_angle"]["signed_sum"]) / FRAMES == pytest.approx(12, abs=0.05)
    for other in ("right_knee_angle", "left_hip_angle", "right_hip_angle", TRUNK_LEAN):
        assert cells[other]["error_sum"] / FRAMES == pytest.approx(0, abs=0.05)
    knee = one(
        report["results"], angle="knee", movement="StraightWalking", camera="all", model="lite"
    )
    assert knee["mean"] == pytest.approx(6, abs=0.05)  # half of the knees
    assert knee["p95"] == pytest.approx(12, abs=0.05)


def test_the_sign_says_which_way_the_trunk_is_read_wrong(world: World) -> None:
    def wrong(points: Joints, _: int) -> None:
        for side in SIDES:
            points[f"{side}_shoulder"][:, 0] = points[f"{side}_hip"][:, 0]  # reads it upright

    report = world.make(wrong, StraightWalking=person(np.full(FRAMES, 170.0), lean=20)).judge()
    trunk = one(
        report["results"], angle="trunk", movement="StraightWalking", camera="all", model="lite"
    )
    assert trunk["signed_mean"] == pytest.approx(-20, abs=0.1)
    assert trunk["mean"] == pytest.approx(20, abs=0.1)


def test_a_picture_angle_can_differ_from_the_angle_of_the_body(world: World) -> None:
    # The shank points at the camera: 130 degrees in space, straight in the picture.
    towards = still(180.0)
    for side in SIDES:
        ankle = towards[f"{side}_knee"].copy()
        ankle[:, 1] -= 0.4 * math.sin(math.radians(50))
        ankle[:, 2] -= 0.4 * math.cos(math.radians(50))
        towards[f"{side}_ankle"] = ankle
    report = world.make(StraightWalking=towards).judge()
    row = one(report["body_difference"], angle="knee", movement="StraightWalking", camera=0)
    assert row["signed_mean"] == pytest.approx(50, abs=0.1)
    assert one(
        report["results"], angle="knee", movement="StraightWalking", camera="all", model="lite"
    )["mean"] == pytest.approx(0, abs=0.05)
    tilts = rows(report["by_tilt"], angle="knee", movement="StraightWalking", model="lite")
    assert [row["bin"] for row in tilts if row["pictures"]] == ["45-60"]


def test_a_missing_pose_lowers_coverage_and_is_no_error(world: World) -> None:
    report = world.make(absent=range(100, 140)).judge()
    row = one(report["results"], angle="hip", movement="Squatting", camera=0, model="lite")
    assert row["coverage"] == 0.75
    assert (row["pictures"], row["values"]) == (320, 240)
    assert row["mean"] == pytest.approx(0, abs=0.05)
    assert verdicts(report)["A3"] == "does not hold"
    assert verdicts(report)["A1"] == "holds"


def test_a_person_outside_the_picture_is_not_counted(world: World) -> None:
    walk = person(np.full(FRAMES, 180.0), x=0.02 * np.arange(FRAMES))
    report = world.make(StraightWalking=walk).judge()
    right = one(
        report["cells"], person="1001", movement="StraightWalking", model="lite",
        metric="right_knee_angle",
    )  # fmt: skip
    left = one(
        report["cells"], person="1001", movement="StraightWalking", model="lite",
        metric="left_knee_angle",
    )  # fmt: skip
    # right: 1000 * 0.02 i / 3.9 < 640 -> i < 124.8; left: 1000 * 0.02 i / 4.1 < 640 -> i < 131.2
    assert (right["pictures"], left["pictures"]) == (125, 132)


def test_a_pose_that_is_late_is_an_error_and_its_delay_is_found(world: World) -> None:
    def late(points: Joints, frames: int) -> None:
        for name, p in points.items():
            points[name] = p[np.maximum(np.arange(frames) - 3, 0)]

    report = world.make(late).judge()
    clip = one(report["clips"], person="1001", movement="Squatting", model="lite")
    assert clip["best_shift_ms"] == 75
    assert clip["error_best_shift"] == pytest.approx(0, abs=0.05)
    assert clip["error_no_shift"] > 1
    row = one(report["results"], angle="knee", movement="Squatting", camera="all", model="lite")
    assert row["mean"] > 1  # the main number uses no shift


def test_left_and_right_exchanged_are_counted(world: World) -> None:
    def swapped(points: Joints, _: int) -> None:
        for joint in ("shoulder", "hip", "knee", "ankle"):
            left, right = points[f"left_{joint}"], points[f"right_{joint}"]
            left[20:30], right[20:30] = right[20:30].copy(), left[20:30].copy()

    # Knees of 170 and 120 degrees: far apart in the picture and in angle.
    legs = person(np.full(FRAMES, 170.0), np.full(FRAMES, 120.0))
    report = world.make(swapped, StraightWalking=legs).judge()
    cells = rows(report["cells"], person="1001", movement="StraightWalking", model="lite")
    found = {row["metric"]: (row["exchange_judged"], row["exchanged"]) for row in cells}
    assert found["left_knee_angle"] == found["right_knee_angle"] == (FRAMES, 10)
    assert found[TRUNK_LEAN] == (0, 0)
    assert (
        one(report["results"], angle="knee", movement="Squatting", camera="all", model="lite")[
            "exchanged"
        ]
        == 0
    )  # both legs do the same there


def test_lite_and_full_are_compared_on_the_pictures_both_have(world: World) -> None:
    def lite(points: Joints, _: int) -> None:
        for side in SIDES:
            turned(points, f"{side}_ankle", f"{side}_knee", 8)
            points[f"{side}_hip"][:40] = -5000  # out of the picture: no value

    def full(points: Joints, _: int) -> None:
        for side in SIDES:
            turned(points, f"{side}_ankle", f"{side}_knee", 3)

    bent = person(np.full(FRAMES, 140.0))
    report = world.make(lite, full=full, StraightWalking=bent).judge()
    row = one(report["lite_against_full"], angle="knee", movement="StraightWalking", camera="all")
    assert row["pictures"] == 2 * (FRAMES - 40)
    assert row["lite_mean"] == pytest.approx(8, abs=0.05)
    assert row["full_mean"] == pytest.approx(3, abs=0.05)
    assert row["full_minus_lite"] == pytest.approx(-5, abs=0.05)


def test_the_distance_of_the_points_is_in_torso_lengths(world: World) -> None:
    def wrong(points: Joints, _: int) -> None:
        points["left_knee"][:, 0] += 12.5  # the torso is 0.5 m at 4 m: 125 pixels

    report = world.make(wrong).judge()
    row = one(report["distance"], joint="knee", movement="Squatting", camera="all", model="lite")
    assert row["mean"] == pytest.approx(0.05, abs=0.001)  # 0.1 at one of two knees
    hip = one(report["distance"], joint="hip", movement="Squatting", camera="all", model="lite")
    assert hip["mean"] == pytest.approx(0, abs=0.001)
    sizes = rows(report["by_size"], angle="knee", movement="Squatting", model="lite")
    assert [row["bin"] for row in sizes if row["pictures"]] == ["100-150"]


# ---- the levels ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("degrees", "verdict"), [(9.9, "holds"), (10.1, "does not hold")])
def test_a1_holds_up_to_ten_degrees(world: World, degrees: float, verdict: str) -> None:
    def wrong(points: Joints, _: int) -> None:
        for side in SIDES:
            turned(points, f"{side}_ankle", f"{side}_knee", degrees)

    bent = person(np.full(FRAMES, 150.0))
    report = world.make(wrong, StraightWalking=bent, Jumping=bent, Squatting=bent).judge()
    assert verdicts(report)["A1"] == verdict
    failed = [
        item for item in report["levels"]["A1_knee_and_hip"]["lite"]["items"] if not item["ok"]
    ]
    assert {item["angle"] for item in failed} == (set() if verdict == "holds" else {"knee"})
    assert verdicts(report)["A2"] == "holds"


@pytest.mark.parametrize(("degrees", "verdict"), [(9.9, "holds"), (10.1, "does not hold")])
def test_a2_holds_up_to_ten_degrees(world: World, degrees: float, verdict: str) -> None:
    def wrong(points: Joints, _: int) -> None:
        for side in SIDES:
            turned(points, f"{side}_shoulder", f"{side}_hip", degrees)

    assert verdicts(world.make(wrong).judge())["A2"] == verdict


def test_the_limit_is_for_the_upper_end_of_the_interval() -> None:
    mean, low, high = judge.interval([4.0, 12.0])
    assert (mean, low, high) == (8.0, 4.0, 12.0)  # a quarter of the draws take one person twice
    assert judge.interval([4.0, 12.0]) == (mean, low, high)
    assert judge.interval([7.0]) == (7.0, 7.0, 7.0)
    assert judge.interval([]) == (None, None, None)


@pytest.mark.parametrize(("absent", "verdict"), [(32, "holds"), (33, "does not hold")])
def test_a3_holds_from_four_fifths_of_the_pictures(world: World, absent: int, verdict: str) -> None:
    assert verdicts(world.make(absent=range(absent)).judge())["A3"] == verdict


@pytest.mark.parametrize(("pictures", "verdict"), [(4, "holds"), (5, "does not hold")])
def test_a4_holds_up_to_100_ms(world: World, pictures: int, verdict: str) -> None:
    def late(points: Joints, frames: int) -> None:
        for name, p in points.items():
            points[name] = p[np.maximum(np.arange(frames) - pictures, 0)]

    report = world.make(late).judge()
    level = report["levels"]["A4_time"]["lite"]
    assert level["verdict"] == verdict
    # One squat and one jump. The landing is not before a jump.
    assert level["moments"] == 2
    squats = one(report["moments"], person="1001", kind="squat", model="lite")
    assert squats["late_ms_sum"] == 25 * pictures
    landing = one(report["moments"], person="1001", kind="not_before_a_jump", model="lite")
    assert landing["moments"] == 1


def test_a4_counts_a_moment_without_a_value_against_the_level(world: World) -> None:
    report = world.make(absent=range(55, 106)).judge()  # the whole second about the squat
    squats = one(report["moments"], person="1001", kind="squat", model="lite")
    assert (squats["moments"], squats["with_value"], squats["within_100_ms"]) == (1, 0, 0)
    assert verdicts(report)["A4"] == "does not hold"


@pytest.mark.parametrize(
    ("angle", "expected"),
    [
        (170 - bend(80, 41), [80]),
        (170 - bend(80, 39), []),  # not 40 below the straightest tenth
        (170 - bend(40, 80) - bend(100, 80), [40, 100]),
        (np.where(np.arange(FRAMES) <= 80, 170 - bend(80, 80), 109), []),  # back by 19 only
        (np.where(np.arange(FRAMES) <= 80, 170 - bend(80, 80), 111), [80]),
        # one bend with a small step on the way up, still 40 below: no second bend
        (np.minimum(170 - bend(60, 90), np.where(np.arange(FRAMES) < 90, 110, 170)), [60]),
    ],
)
def test_a_bend_is_40_degrees_down_and_20_back(angle: Any, expected: list[int]) -> None:
    assert judge.bends(angle) == expected


@pytest.mark.parametrize(("metres_a_second", "verdict"), [(2.9, "holds"), (3.1, "does not hold")])
def test_a5_reads_the_speed_of_the_ankle_in_torso_lengths(
    world: World, metres_a_second: float, verdict: str
) -> None:
    walk = still(180.0)
    step = np.abs((np.arange(FRAMES) + 10) % 40 - 20) - 10  # to and fro over 20 pictures
    for side, way in (("left", 1), ("right", -1)):
        walk[f"{side}_ankle"][:, 0] += way * step * metres_a_second / 40
    report = world.make(StraightWalking=walk).judge()
    level = report["levels"]["A5_walking"]["truth"]
    assert level["verdict"] == verdict  # the torso is 0.5 m: 5.8 and 6.2 lengths a second
    peak = one(report["walking"], person="1001", camera=0)["largest_speed"]
    # The leg nearer to the camera (3.9 m) looks 4 / 3.9 times as large as the middle of the body.
    assert peak == pytest.approx(2 * metres_a_second * 4 / 3.9, rel=0.01)


def test_a6_counts_kept_values_that_are_wrong(world: World) -> None:
    def wrong(points: Joints, _: int) -> None:
        turned(points, "left_ankle", "left_knee", 11)

    bent = person(np.full(FRAMES, 150.0))
    level = world.make(wrong, StraightWalking=bent, Jumping=bent, Squatting=bent).judge()[
        "levels"]["A6_knows"]["lite"]  # fmt: skip
    # 4 s hold two whole windows of 1.5 s; one of five angles is 11 degrees off in each.
    assert (level["kept"], level["kept_far"]) == (3 * 2 * 5, 3 * 2)
    assert level["share_far"] == 0.2
    assert level["verdict"] == "does not hold"
    assert level["withheld"] == 0


def test_a6_reports_withheld_values_that_were_right(world: World) -> None:
    def shaking(points: Joints, frames: int) -> None:
        # Every other picture 40 degrees off, less than half of them: the median stays right.
        off = np.where(np.arange(frames) % 5 == 1, 40.0, 0.0)
        turned(points, "left_ankle", "left_knee", off)

    bent = person(np.full(FRAMES, 120.0))
    level = world.make(shaking, StraightWalking=bent, Jumping=bent, Squatting=bent).judge()[
        "levels"]["A6_knows"]["lite"]  # fmt: skip
    assert (level["withheld"], level["withheld_close"]) == (6, 6)
    assert level["share_withheld"] == 0.2
    assert level["verdict"] == "holds"


def document(**tables: list[dict[str, Any]]) -> dict[str, Any]:
    """A result file by hand, with its levels; a table that is not given is empty."""
    names = ("cells", "moments", "windows", "walking")
    report: dict[str, Any] = {"partial": False} | {
        name: {
            "columns": list(tables[name][0]) if name in tables else [],
            "rows": [list(row.values()) for row in tables.get(name, [])],
        }
        for name in names
    }
    return report | {"levels": judge.levels(report)}


@pytest.mark.parametrize(("on_time", "verdict"), [(18, "holds"), (17, "does not hold")])
def test_a4_needs_nine_of_ten_moments(on_time: int, verdict: str) -> None:
    counts = dict.fromkeys(judge.MOMENT_COUNTS, 0) | {"moments": 10, "with_value": 10}
    row = {"person": "1001", "movement": "Squatting", "camera": 0, "model": "lite"}
    squats = row | {"kind": "squat"} | counts | {"within_100_ms": 10}
    jumps = row | {"kind": "before_a_jump"} | counts | {"within_100_ms": on_time - 10}
    landings = row | {"kind": "not_before_a_jump"} | counts  # none on time, and not in the level
    assert verdicts(document(moments=[squats, jumps, landings]))["A4"] == verdict


@pytest.mark.parametrize(("clips", "verdict"), [(20, "holds"), (19, "does not hold")])
def test_a5_needs_95_of_100_clips_below_six(clips: int, verdict: str) -> None:
    speeds = [6.0] + [5.9] * (clips - 1)  # 6 is not below 6
    walks: list[dict[str, Any]] = [
        {"person": str(i), "camera": 0, "largest_speed": v} for i, v in enumerate(speeds)
    ]
    walks.append({"person": "none", "camera": 0, "largest_speed": None})
    level = document(walking=walks)["levels"]["A5_walking"]["truth"]
    assert (level["verdict"], level["clips"], level["clips_without_speed"]) == (verdict, clips, 1)


@pytest.mark.parametrize(("far", "verdict"), [(5, "holds"), (6, "does not hold")])
def test_a6_allows_five_of_a_hundred_kept_values(far: int, verdict: str) -> None:
    row = {"person": "1001", "movement": "Squatting", "camera": 0, "model": "lite"}
    counts = dict.fromkeys(judge.WINDOW_COUNTS, 0) | {"kept": 100, "kept_far": far}
    windows = [row | {"metric": "left_knee_angle"} | counts | {"withheld": 25, "part_kept_far": 9}]
    report = document(windows=windows)
    assert verdicts(report)["A6"] == verdict
    assert report["levels"]["A6_knows"]["lite"]["share_withheld"] == 0.2


def test_nothing_measured_is_not_a_level_that_holds() -> None:
    assert set(verdicts(document()).values()) == {"not evaluated"}


def test_a_window_has_valid_times_and_only_whole_ones_count() -> None:
    # Pictures 0 and 70 have no time; 160 pictures of 25 ms hold two windows of 1.5 s.
    body = landmarks({"left_hip": (600, 300)}, 1280, 720)
    times = [None if i in (0, 70) else 400 + 25 * i for i in range(FRAMES)]
    found = judge.windows(sequence([[body]] * FRAMES, times))
    assert [(inside.start, inside.stop) for inside, _ in found] == [(1, 61), (61, 121)]
    for _, window in found:
        assert window.frames[0].pts_ms == 0
        assert window.duration_ms == 59 * 25
        assert window.start_source_pts_ms == window.frames[0].source_pts_ms
    assert found[1][1].coverage.frames_without_usable_timestamp == 1


def test_a_window_with_part_of_the_truth_is_counted_apart(world: World) -> None:
    lost = still()
    lost["left_ankle"][10:20] = np.nan  # a sixth of the first window
    lost["right_ankle"][60:100] = np.nan  # two thirds of the second
    report = world.make(StraightWalking=lost).judge()
    found = {
        row["metric"]: (row["kept"], row["part_kept"], row["without_truth"])
        for row in rows(report["windows"], movement="StraightWalking")
    }
    assert found["left_knee_angle"] == (1, 1, 0)
    assert found["right_knee_angle"] == (1, 0, 1)
    assert found["left_hip_angle"] == (2, 0, 0)


# ---- what is left out, missing or repeated -------------------------------------------------------


def test_what_cannot_be_compared_is_named(tmp_path: Path) -> None:
    world = World(tmp_path, ("1001", "1002")).make(full=nothing)
    write_result(world.work, "lite", "1001_Squatting_0", {"pose": None, "error": "decode_failed"})
    write_result(world.work, "full", "1001_Jumping_0", {"pose": None, "error": "inference_failed"})
    write_pose(world.work, "full", "1002_Squatting_0", picture(person(np.full(FRAMES - 1, 170.0))))
    report = world.judge()
    named = {(row["clip"], row["model"]): row["reason"] for row in report["left_out"]}
    assert named["1001_Squatting_0", "lite"] == "cannot be read: decode_failed"
    assert named["1002_Squatting_0", "full"] == "159 pictures, 160 rows of truth"
    assert named["1001_Squatting_2", None] == "no calibration of this camera"
    # The model failing on a video that can be read is a missing value of ARTY.
    assert ("1001_Jumping_0", "full") not in named
    row = one(report["results"], angle="knee", movement="Jumping", camera=0, model="full")
    assert row["coverage"] == 0.5
    assert row["people"] == 1 and row["people_without_value"] == 1


def test_missing_results_stop_the_judge_unless_partial(world: World) -> None:
    world.make()
    (world.work / "pose/full/1001_Squatting_0.json.gz").unlink()
    with pytest.raises(judge.Incomplete, match="1 result"):
        world.judge()
    report = world.judge(partial=True)
    assert report["missing"] == ["full/1001_Squatting_0"]
    assert set(verdicts(report).values()) == {"partial"}


def test_a_marker_that_was_lost_is_no_truth(world: World) -> None:
    lost = still()
    lost["left_knee"][10:20] = np.nan
    report = world.make(StraightWalking=lost).judge()
    cells = rows(report["cells"], person="1001", movement="StraightWalking", model="lite")
    counted = {row["metric"]: row["pictures"] for row in cells}
    assert counted["left_knee_angle"] == FRAMES - 10
    assert counted["right_knee_angle"] == counted[TRUNK_LEAN] == FRAMES


@pytest.fixture
def registered(monkeypatch: pytest.MonkeyPatch) -> None:
    """As if the dataset were allowed; that it is not is in test_research_data."""
    monkeypatch.setattr(research_data, "source", lambda *_: {})


@pytest.mark.usefixtures("registered")
def test_the_levels_follow_from_the_file_alone(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.make(absent=range(10))
    out = world.work / "report.json"
    folders = ["--data", str(world.data), "--work", str(world.work), "--rows", str(out)]
    assert judge.main([*folders, "--out", str(world.work / "all.json"), "--workers", "1"]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert judge.levels(report) == report["levels"]
    printed = capsys.readouterr().out
    assert all(name in printed for name in ("A1", "A2", "A3", "A4", "A5", "A6"))
    assert str(world.data) not in out.read_text(encoding="utf-8")
    assert INDEX["left_hip"] == 23  # the truth is laid out as the landmarks of the engine


@pytest.mark.usefixtures("registered")
def test_what_may_go_into_git_says_nothing_about_one_person(world: World) -> None:
    world.make(absent=range(10))
    out = world.work / "all.json"
    folders = ["--data", str(world.data), "--work", str(world.work), "--out", str(out)]
    assert judge.main([*folders, "--workers", "1"]) == 0
    text = out.read_text(encoding="utf-8")
    report = json.loads(text)
    assert "1001" not in text
    assert not set(judge.PERSONAL) & set(report)
    assert report["levels"] == json.loads(json.dumps(world.judge()["levels"]))
    # One person is all there is, so every row about people is about her: only the count is left.
    for name in ("results", "by_size", "by_tilt", "distance"):
        table = report[name]
        after = table["columns"].index("people") + 1
        assert table["rows"], name
        assert all(set(row[after:]) == {None} for row in table["rows"] if row[after - 1]), name


@pytest.mark.parametrize(("people", "stated"), [(0, True), (1, False), (4, False), (5, True)])
def test_a_row_about_a_few_people_keeps_their_number_only(people: int, stated: bool) -> None:
    row = ["lite", "knee", people, 100, 2.5]
    table = {"columns": ["model", "angle", "people", "pictures", "mean"], "rows": [row]}
    left = [{"clip": f"100{i}_Jumping_0", "model": None, "reason": "no camera"} for i in range(3)]
    report = {"missing": [], "left_out": left, "over_60_s": ["lite/1001_Squatting_0"], "t": table}
    out = judge.published(report)
    assert out["t"]["rows"] == [row if stated else ["lite", "knee", people, None, None]]
    assert out["left_out"] == [{"model": "both", "reason": "no camera", "clips": 3}]
    assert (out["missing"], out["over_60_s"]) == (0, 1)
    assert table["rows"] == [row]  # the full report is as it was
