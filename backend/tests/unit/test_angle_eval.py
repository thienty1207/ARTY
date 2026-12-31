"""The judge of prompt18-angles-criteria.json, on athletes and cameras whose geometry is known.

The made athlete moves in planes that camera "left" looks straight at, so a joint bent by k degrees
is seen as k degrees. ARTY's pose is that picture, changed by a known amount.
"""

import csv
import gzip
import json
import math
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.domain import TRUNK_LEAN
from app.modules.motion.geometry import np
from app.modules.pose.landmarks import INDEX

from tests.support import angle_eval as tool
from tests.support.pose_synthetic import landmarks, sequence

NAMES = ("RHJC", "RKJC", "RAJC", "RSJC", "REJC", "LHJC", "LKJC", "LAJC", "LSJC", "LEJC")
JOINT = {"HJC": "hip", "KJC": "knee", "AJC": "ankle", "SJC": "shoulder"}
COLUMNS = [
    "clip",
    "sport",
    "fps",
    "pictures",
    "videos",
    "height",
    "bmi",
    "figure",
    "azimuth",
    "side",
]
FOCAL, FAR = 1000.0, 4.0
FRAMES = 60


def athlete(lean: float, left: float, right: float) -> dict[str, tuple[float, float, float]]:
    """x to the athlete's left, y up, z ahead. The trunk leans ahead; the thighs hang straight down
    and each shank goes back, so that the knee's inner angle is ``left`` or ``right``."""
    made: dict[str, tuple[float, float, float]] = {}
    for side, x, knee in (("L", 0.1, left), ("R", -0.1, right)):
        back = math.radians(180 - knee)
        tilt = math.radians(lean)
        made[f"{side}HJC"] = (x, 1.0, 0.0)
        made[f"{side}KJC"] = (x, 0.6, 0.0)
        made[f"{side}AJC"] = (x, 0.6 - 0.4 * math.cos(back), -0.4 * math.sin(back))
        made[f"{side}SJC"] = (x, 1 + 0.5 * math.cos(tilt), 0.5 * math.sin(tilt))
        made[f"{side}EJC"] = (x, 1.2, 0.0)
    return made


def camera(azimuth: float) -> tuple[Any, Any]:
    """Level, at the height of the hips, ``azimuth`` degrees from ahead towards the left."""
    a = math.radians(azimuth)
    away = np.array([math.sin(a), 0.0, math.cos(a)])
    rotation = np.array([[math.cos(a), 0, -math.sin(a)], [0, -1, 0], -away])
    return rotation, FAR * away + np.array([0, 1.0, 0])


def write_clip(
    data: Path, name: str, poses: list[dict[str, Any]], azimuth: float = 90, fps: float = 30,
    body: str = "1.7,20,0.1", sport: str = "squat",
) -> None:  # fmt: skip
    rotation, position = camera(azimuth)
    k = [[FOCAL, 0, 640], [0, FOCAL, 360], [0, 0, 1]]
    space = np.array([[pose[n] for n in NAMES] for pose in poses], dtype=float)
    seen = (space - position) @ rotation.T
    pixels = seen[..., :2] / seen[..., 2:] * FOCAL + [640, 360]
    folder = data / "data" / name
    folder.mkdir(parents=True)
    (folder / "video.mp4").write_bytes(name.encode())
    np.savez(folder / "points.npz", names=np.array(NAMES), points_3d=space, points_2d=pixels)
    count = len(poses)
    (folder / "camera.json").write_text(
        json.dumps(
            {
                "width": 1280,
                "height": 720,
                "fps": fps,
                "camera_matrix": k,
                "position": [position.tolist()] * count,
                "rotation": [rotation.tolist()] * count,
            }
        ),
        encoding="utf-8",
    )
    add_to_index(data, [name, sport, fps, count, 1, *body.split(","), azimuth, "left"])


def add_to_index(data: Path, row: list[Any]) -> None:
    data.mkdir(parents=True, exist_ok=True)
    index = data / "index.csv"
    rows = [] if index.is_file() else [COLUMNS]
    with index.open("a", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([*rows, row])


def pose_of(truth: Any, fps: float = 30, change: Any = None, **options: Any) -> Any:
    """What the app's model would write if it saw every joint where it is, then ``change``."""
    bodies: list[Any] = []
    for i, points in enumerate(truth.points):
        body = {
            name: tuple(points[INDEX[name]])
            for name in (f"{s}_{j}" for s in ("left", "right") for j in JOINT.values())
        }
        if change is not None:
            change(body, i)
        bodies.append([landmarks(body, 1280, 720, **options)])
    return sequence(bodies, [round(1000 * i / fps) for i in range(len(bodies))])


def only(data: Path) -> tool.Video:
    (video,) = tool.listed(data)
    return video


def still(data: Path, azimuth: float = 90, **options: Any) -> tuple[tool.Video, Any]:
    pose = athlete(20, 120, 150)
    write_clip(data, "squat_random_01", [pose] * FRAMES, azimuth, **options)
    video = only(data)
    return video, tool.read_truth(data, video)


# ---- the athletes and the two parts --------------------------------------------------------------


def index_of(data: Path, rows: list[tuple[str, str, str]]) -> list[tool.Video]:
    for clip, sport, body in rows:
        (data / "data" / clip).mkdir(parents=True)
        videos = 8 if clip.startswith("lab") else 1
        add_to_index(data, [clip, sport, 30, 10, videos, *body.split(","), 90, "left"])
        if videos == 8:
            (data / "data" / clip / "videos").mkdir()
            for name in ("front", "left"):
                (data / "data" / clip / "videos" / f"{name}.mp4").write_bytes(b"x")
    return tool.listed(data)


def test_an_athlete_is_never_on_both_sides(tmp_path: Path) -> None:
    rows = [(f"squat_view_01_{a}", "squat", "1.7,20,0.1") for a in (30, 50, 70)]
    rows += [(f"squat_view_02_{a}", "squat", "1.8,21,0.2") for a in (30, 50, 70)]
    rows += [("running_random_01", "running", "1.7,20,0.1")]
    rows += [("lab_squat_01", "squat", "1.9,25,0.3"), ("cycling_random_01", "cycling", "2,20,0")]
    videos = index_of(tmp_path, rows)
    parts = tool.split(videos)
    sides = {v.name: parts[v.athlete] for v in videos}
    assert "cycling_random_01" not in sides
    assert {"lab_squat_01@front", "lab_squat_01@left"} <= set(sides)
    assert (
        len({sides[f"squat_view_01_{a}"] for a in (30, 50, 70)} | {sides["running_random_01"]}) == 1
    )
    assert sorted(parts.values()).count("develop") == 2  # of three athletes


def test_the_two_parts_do_not_depend_on_the_order_of_the_index(tmp_path: Path) -> None:
    rows = [(f"squat_random_{n:02}", "squat", f"1.{n},20,0") for n in range(10, 20)]
    videos = index_of(tmp_path, rows)
    assert tool.split(videos) == tool.split(videos[::-1])
    assert sorted(tool.split(videos).values()) == ["develop"] * 5 + ["kept_back"] * 5


def test_a_clip_that_the_index_names_must_be_there(tmp_path: Path) -> None:
    add_to_index(tmp_path, ["squat_random_01", "squat", 30, 10, 1, 1.7, 20, 0, 90, "left"])
    with pytest.raises(ValueError, match="squat_random_01"):
        tool.listed(tmp_path)


def test_the_criteria_name_every_video_once() -> None:
    named = tool.criteria()["split"]
    assert not set(named["develop"]) & set(named["kept_back"])
    assert len(named["develop"]) + len(named["kept_back"]) == 100


# ---- the truth -----------------------------------------------------------------------------------


def test_joints_seen_from_the_side_have_the_angles_they_were_made_with(tmp_path: Path) -> None:
    _, truth = still(tmp_path)
    assert truth.angles["left_knee_angle"] == pytest.approx(120)
    assert truth.angles["right_knee_angle"] == pytest.approx(150)
    # The trunk leans 20 degrees ahead of a thigh that hangs straight down.
    assert truth.angles["left_hip_angle"] == pytest.approx(160)
    # The camera on the athlete's left sees ahead as the left of the picture.
    assert truth.angles[TRUNK_LEAN] == pytest.approx(-20)
    assert truth.space[TRUNK_LEAN] == pytest.approx(-20)
    assert truth.ahead == pytest.approx(-1)
    assert truth.view == pytest.approx(90)
    assert truth.near == pytest.approx(1)
    # 1.7 m seen from 4 m with a focal length of 1000 pixels, in a picture of 720.
    assert truth.size == pytest.approx(1.7 * 1000 / 4 / 720)


def test_an_oblique_view_shows_another_angle_than_the_one_in_space(tmp_path: Path) -> None:
    _, truth = still(tmp_path, azimuth=30)
    assert truth.space["left_knee_angle"] == pytest.approx(120)
    # Only half of the shank's way back is seen: atan(sin 60 * 0.5 / cos 60) = 40.9 degrees,
    # apart from the perspective, which is a few degrees here.
    assert truth.angles["left_knee_angle"] == pytest.approx(180 - 40.9, abs=5)
    assert truth.view == pytest.approx(30)


def test_a_lean_ahead_cannot_be_seen_from_the_front(tmp_path: Path) -> None:
    _, truth = still(tmp_path, azimuth=0)
    assert np.isnan(truth.space[TRUNK_LEAN]).all()
    assert not truth.near.any()


def test_a_joint_outside_the_picture_leaves_no_truth_there(tmp_path: Path) -> None:
    pose = athlete(20, 120, 150)
    gone = pose | {"LAJC": (0.1, 0.2, -3.0)}
    write_clip(tmp_path, "squat_random_01", [pose, gone])
    truth = tool.read_truth(tmp_path, only(tmp_path))
    assert np.isfinite(truth.angles["left_knee_angle"]).tolist() == [True, False]
    assert np.isfinite(truth.everywhere["left_knee_angle"]).all()
    assert np.isfinite(truth.angles["left_hip_angle"]).all()


def test_a_camera_that_does_not_give_the_published_pixels_is_refused(tmp_path: Path) -> None:
    video, _ = still(tmp_path)
    file = tmp_path / "data" / video.clip / "camera.json"
    told = json.loads(file.read_text(encoding="utf-8"))
    told["camera_matrix"][0][0] = 1100
    file.write_text(json.dumps(told), encoding="utf-8")
    with pytest.raises(ValueError, match="camera"):
        tool.read_truth(tmp_path, video)


def test_a_laboratory_camera_is_read_in_its_own_axes(tmp_path: Path) -> None:
    """The laboratory writes X to the right, Y ahead, Z up; the points are x left, y up, z ahead."""
    data = tmp_path
    space = np.array([[athlete(20, 120, 150)[n] for n in NAMES]] * 3)
    rotation, position = camera(90)
    seen = (space - position) @ rotation.T
    pixels = seen[..., :2] / seen[..., 2:] * FOCAL + [640, 360]
    folder = data / "data" / "lab_squat_01"
    (folder / "videos").mkdir(parents=True)
    (folder / "calibration").mkdir()
    (folder / "videos" / "left.mp4").write_bytes(b"x")
    np.savez(
        folder / "points.npz", names=np.array(NAMES), points_3d=space, points_2d=pixels[None],
        cameras=np.array(["left"]),
    )  # fmt: skip
    # The same camera by hand: right of the picture = back, down = down, away = to the right.
    outer = np.array([[0.0, -1, 0], [0, 0, -1], [1, 0, 0]])
    centre = np.array([-FAR, 0, 1.0])
    one = {
        "name": "left", "size": [1280, 720], "R": outer.tolist(), "t": (-outer @ centre).tolist(),
        "K": [[FOCAL, 0, 640], [0, FOCAL, 360], [0, 0, 1]], "distortion": [0] * 5, "delay_s": 0,
    }  # fmt: skip
    (folder / "calibration" / "cameras.json").write_text(json.dumps({"cameras": [one]}))
    add_to_index(data, ["lab_squat_01", "squat", 30, 3, 8, 1.7, 20, 0.1, "", ""])
    truth = tool.read_truth(data, only(data))
    assert truth.angles["left_knee_angle"] == pytest.approx(120)
    assert truth.view == pytest.approx(90)
    assert truth.near == pytest.approx(1)


# ---- what ARTY says against it -------------------------------------------------------------------


def rows_of(data: Path, video: tool.Video, truth: Any, pose: Any) -> Any:
    return tool.compare(video, truth, pose).frames


def where(table: Any, metric: str) -> Any:
    return table["metric"] == metric


def test_a_pose_on_the_true_joints_has_no_error(tmp_path: Path) -> None:
    video, truth = still(tmp_path)
    table = rows_of(tmp_path, video, truth, pose_of(truth))
    assert table["judged"].all()
    assert np.abs(table["error"]).max() < 0.01
    # 60 pictures are one window of 1.5 s (45); the other 15 are in none, so nothing judged them.
    assert table["in_window"].sum() == 5 * 45
    assert table["kept"].sum() == 5 * 45


def test_errors_are_ours_minus_true_and_a_lean_is_counted_ahead(tmp_path: Path) -> None:
    video, truth = still(tmp_path)

    def bend_more(body: dict[str, Any], _: int) -> None:
        kx, ky = body["left_knee"]
        length = math.dist(body["left_knee"], body["left_ankle"])
        a = math.radians(180 - 100)  # the shank goes back, which is the right of this picture
        body["left_ankle"] = (kx + length * math.sin(a), ky + length * math.cos(a))
        for side in ("left", "right"):  # 30 degrees ahead instead of 20
            hx, hy = body[f"{side}_hip"]
            up = math.dist(body[f"{side}_hip"], body[f"{side}_shoulder"])
            lean = math.radians(30)
            body[f"{side}_shoulder"] = (hx - up * math.sin(lean), hy - up * math.cos(lean))

    table = rows_of(tmp_path, video, truth, pose_of(truth, change=bend_more))
    assert table["error"][where(table, "left_knee_angle")] == pytest.approx(-20, abs=0.01)
    assert table["error"][where(table, TRUNK_LEAN)] == pytest.approx(10, abs=0.01)
    assert table["leg"][where(table, "left_knee_angle")][0] == "near"
    assert table["leg"][where(table, "right_knee_angle")][0] == "far"


def test_a_joint_the_model_does_not_see_is_missing_and_not_zero(tmp_path: Path) -> None:
    video, truth = still(tmp_path)
    table = rows_of(tmp_path, video, truth, pose_of(truth, hidden=("left_ankle",)))
    knee = where(table, "left_knee_angle")
    assert np.isnan(table["error"][knee]).all()
    assert table["judged"][knee].all()
    assert np.isfinite(table["error"][where(table, "right_knee_angle")]).all()
    found = tool.compare(video, truth, pose_of(truth, hidden=("left_ankle",))).summaries
    left = found["metric"] == "left_knee_angle"
    assert (
        left.sum() == 1 and np.isnan(found["error"][left]).all() and not found["kept"][left].any()
    )


def test_a_pose_of_another_length_or_time_is_not_compared(tmp_path: Path) -> None:
    video, truth = still(tmp_path)
    short = pose_of(SimpleNamespace(points=truth.points[:-1]))
    with pytest.raises(tool.Mismatch, match="pictures"):
        tool.compare(video, truth, short)
    with pytest.raises(tool.Mismatch, match="time"):
        tool.compare(video, truth, pose_of(truth, fps=25))


def test_legs_that_are_exchanged_are_told_apart_from_legs_that_are_wrong(tmp_path: Path) -> None:
    video, truth = still(tmp_path)

    def swap(body: dict[str, Any], i: int) -> None:
        if i < 15:
            for joint in ("hip", "knee", "ankle"):
                left, right = f"left_{joint}", f"right_{joint}"
                body[left], body[right] = body[right], body[left]
        elif i < 20:
            body["left_ankle"] = (body["left_ankle"][0], body["left_ankle"][1] - 90)

    found = tool.compare(video, truth, pose_of(truth, change=swap))
    knee = where(found.frames, "left_knee_angle")
    assert not found.frames["told"][knee].any()  # the ankles alone are not far enough apart here

    data = tmp_path / "second"
    stride = athlete(20, 90, 175)
    write_clip(data, "squat_random_01", [stride] * FRAMES)
    video = only(data)
    truth = tool.read_truth(data, video)
    found = tool.compare(video, truth, pose_of(truth, change=swap))
    knee = where(found.frames, "left_knee_angle")
    assert found.frames["told"][knee].all()
    assert np.flatnonzero(found.frames["exchanged"][knee]).tolist() == list(range(15))


def test_a_late_pose_is_found_as_a_shift(tmp_path: Path) -> None:
    bends = [130 + 40 * math.sin(i / 5) for i in range(FRAMES)]
    write_clip(tmp_path, "squat_random_01", [athlete(20, b, 300 - b) for b in bends])
    video = only(tmp_path)
    truth = tool.read_truth(tmp_path, video)

    def late(body: dict[str, Any], i: int) -> None:
        for name in body:
            body[name] = tuple(truth.points[max(i - 2, 0)][INDEX[name]])

    assert tool.compare(video, truth, pose_of(truth)).shift == 0
    assert tool.compare(video, truth, pose_of(truth, change=late)).shift == 2


# ---- the measures and the levels -----------------------------------------------------------------


def made_table(errors: list[float], athletes: list[str], weight: float = 1.0) -> dict[str, Any]:
    n = len(errors)
    return {
        "error": np.array(errors, dtype=float),
        "judged": np.ones(n, dtype=bool),
        "weight": np.full(n, weight),
        "athlete": np.array(athletes),
    }


def test_the_measures_of_a_hand_made_list() -> None:
    table = made_table([2, -4, 12, math.nan], ["a", "a", "b", "b"])
    found = tool.measures(table)
    assert found["values"] == 3 and found["athletes"] == 2
    assert found["coverage"] == 0.75
    assert found["bias"] == pytest.approx(10 / 3, abs=1e-3)
    assert found["mae"] == 6
    assert found["p95"] == 12
    assert found["over_10"] == pytest.approx(1 / 3, abs=1e-4)
    assert found["worst_athlete_mae"] == 12


def test_exactly_ten_degrees_is_not_over_ten() -> None:
    assert tool.measures(made_table([10, -10], ["a", "b"]))["over_10"] == 0


def test_a_picture_counts_by_the_time_it_stands_for() -> None:
    table = made_table([0, 0, 9], ["a", "a", "b"])
    table["weight"] = np.array([1 / 60, 1 / 60, 1 / 30])
    found = tool.measures(table)
    assert found["mae"] == 4.5
    assert found["seconds"] == pytest.approx(1 / 15, abs=0.1)


def test_no_value_gives_null_and_not_zero() -> None:
    found = tool.measures(made_table([math.nan] * 3, ["a"] * 3))
    assert found["coverage"] == 0 and found["values"] == 0
    assert found["mae"] is None and found["bias"] is None and found["over_10"] is None
    assert tool.level(found, tool.criteria()["levels"]) == "too_little_data"


@pytest.mark.parametrize(
    ("error", "wrong_in_100", "missing", "expected"),
    [
        (3, 0, 0, "met"),
        (3, 1, 0, "met"),
        (6, 0, 0, "not_met"),  # the mean
        (3, 4, 0, "not_met"),  # four of a hundred are wrong
        (3, 0, 60, "not_met"),  # refuses most
    ],
)
def test_the_levels_of_the_owner(
    error: float, wrong_in_100: int, missing: int, expected: str
) -> None:
    errors = [20.0] * wrong_in_100 + [math.nan] * missing
    errors += [error] * (100 - len(errors))
    table = made_table(errors * 8, [f"a{n}" for n in range(8) for _ in range(100)])
    assert tool.level(tool.measures(table), tool.criteria()["levels"]) == expected


def test_a_level_met_thanks_to_some_athletes_is_not_certain() -> None:
    errors = [1.0] * 700 + [3.0] * 88 + [20.0] * 12  # 1.5 % over 10, all of one athlete
    table = made_table(errors, [f"a{n}" for n in range(8) for _ in range(100)])
    assert tool.level(tool.measures(table), tool.criteria()["levels"]) == "met_not_certain"


# ---- the gates -----------------------------------------------------------------------------------


def test_the_signals_come_from_the_pose_alone(tmp_path: Path) -> None:
    video, truth = still(tmp_path)

    def jump(body: dict[str, Any], i: int) -> None:
        if i == 30:
            kx, ky = body["left_knee"]
            ax, ay = body["left_ankle"]
            body["left_ankle"] = ((kx + ax) / 2, (ky + ay) / 2)  # half as long, the same angle
        if i == 40:
            body["right_ankle"] = (body["right_knee"][0], body["right_knee"][1] + 100)

    table = rows_of(tmp_path, video, truth, pose_of(truth, change=jump, visibility=0.8))
    left, right = where(table, "left_knee_angle"), where(table, "right_knee_angle")
    assert table["visibility"][left] == pytest.approx(0.8)
    assert table["limb_length"][left][30] == pytest.approx(0.5, abs=0.03)
    assert table["limb_length"][left][29] == pytest.approx(1, abs=0.05)
    # 150 degrees, then 180 for one picture, then 150: 30 from the middle of its neighbours.
    assert table["jitter"][right][40] == pytest.approx(30, abs=0.1)
    assert table["jitter"][right][30] == pytest.approx(0, abs=0.1)
    assert np.isnan(table["jitter"][right][0])  # no picture before it
    # Half a metre from 4 m away, in a picture of 720.
    assert table["body_size"][left] == pytest.approx(0.5 * 1000 / 4 / 720, rel=0.03)


def test_a_gate_is_measured_by_what_it_keeps_and_what_it_loses() -> None:
    n = 800
    wrong = np.arange(n) % 10 == 0
    table = made_table(np.where(wrong, 20.0, 1.0).tolist(), [f"a{i // 100}" for i in range(n)])
    table |= {
        "visibility": np.where(wrong, 0.6, 0.95),
        "jitter": np.where(np.arange(n) < 80, np.nan, 1.0),
    }
    grid = {
        "visibility": {"keep": "at_least", "values": [0.5, 0.9]},
        "jitter": {"keep": "at_most", "values": [5]},
    }
    singles, best = tool.gates(table, grid, tool.criteria()["levels"])
    by_name = {row["gate"]: row for row in singles}
    assert by_name["none"]["coverage"] == 1 and by_name["none"]["over_10"] == 0.1
    assert by_name["visibility>=0.5"]["over_10"] == 0.1
    assert by_name["visibility>=0.9"]["coverage"] == 0.9
    assert by_name["visibility>=0.9"]["over_10"] == 0
    assert by_name["jitter<=5"]["coverage"] == 0.9  # an unknown signal keeps nothing
    assert best[0]["gate"] == "visibility>=0.9" and best[0]["level"] == "met"
    assert best[1]["gate"] == "visibility>=0.9 and jitter<=5"
    assert best[1]["coverage"] == pytest.approx(0.81)


# ---- the commands --------------------------------------------------------------------------------


@pytest.fixture
def small(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "synth"
    for number in range(4):
        pose = athlete(20, 120, 150)
        body = f"1.{number + 5},20,0"
        write_clip(data, f"squat_random_0{number}", [pose] * FRAMES, body=body)
    parts = tool.split(tool.listed(data))
    named = {p: [v.name for v in tool.listed(data) if parts[v.athlete] == p] for p in tool.PARTS}
    told = tool.criteria() | {"split": named}
    monkeypatch.setattr(tool, "criteria", lambda: told)
    return data


def test_the_container_sees_the_videos_of_one_part_and_no_truth(
    small: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []

    def run(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, 7)

    monkeypatch.setattr(tool.subprocess, "run", run)
    work, models = tmp_path / "work", tmp_path / "models"
    models.mkdir()
    call = ["run", "--data", str(small), "--work", str(work), "--models", str(models)]
    assert tool.main([*call, "--part", "develop", "--dry-run"]) == 0
    assert seen == []
    assert tool.main([*call, "--part", "develop"]) == 7
    (command,) = seen
    text = " ".join(command)
    assert "--network none" in text and "--read-only" in text and "--pull never" in text
    mounted = [Path(a.rsplit(":/", 1)[0]) for a in command if ":/" in a and "tmp:" not in a]
    files = {f.name for folder in mounted for f in folder.rglob("*") if f.is_file()}
    assert not {"points.npz", "camera.json", "index.csv"} & files
    named = tool.criteria()["split"]["develop"]
    assert {f"{name}.mp4" for name in named} == {f for f in files if f.endswith(".mp4")}


def test_a_trial_takes_its_videos_from_the_whole_list() -> None:
    assert tool.spread(list("abcdefgh"), 2) == ["a", "e"]
    assert tool.spread(list("abc"), 9) == list("abc")
    assert tool.spread(list("abc"), None) == list("abc")


def test_the_judge_reads_the_poses_and_says_what_is_missing(small: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    here, gone = tool.criteria()["split"]["develop"]
    video = next(v for v in tool.listed(small) if v.name == here)
    pose = pose_of(tool.read_truth(small, video))
    target = work / "pose" / "lite" / f"{here}.json.gz"
    target.parent.mkdir(parents=True)
    result = {"pose": pose.model_dump(mode="json"), "error": None}
    target.write_bytes(gzip.compress(json.dumps(result).encode()))
    out = tmp_path / "out.json"
    call = ["judge", "--data", str(small), "--work", str(work), "--part", "develop"]
    assert tool.main([*call, "--kinds", "lite", "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["complete"] is False
    assert report["missing"] == {"lite": [gone]}
    (knee,) = [
        r for r in report["frames"]
        if (r["sport"], r["angle"], r["by"], r["values_of"]) == ("squat", "knee", "all", "given")
    ]  # fmt: skip
    assert knee["mae"] == pytest.approx(0, abs=0.01) and knee["values"] == 2 * FRAMES
    assert report["gates"]
    assert all(row["mae"] == 0 for row in report["space"] if row["view"] == "80-100")


def test_the_part_kept_back_gets_no_table_of_gates(small: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    call = ["judge", "--data", str(small), "--work", str(tmp_path), "--out", str(out)]
    assert tool.main([*call, "--part", "kept_back"]) == 0
    assert "gates" not in json.loads(out.read_text(encoding="utf-8"))


# ---- corrections (amendment P18-B2) --------------------------------------------------------------


def leg(flexion: float, facing: int = 1, hip: float = 0.0, scale: float = 1.0) -> Any:
    """One picture: an upright trunk, a thigh and shank of 100 pixels each, the thigh swung ahead by
    ``hip`` degrees and the knee bent by ``flexion``; facing 1 is to the right of the picture."""
    points = np.full((33, 2), np.nan)
    thigh, shank = math.radians(hip), math.radians(hip - flexion)
    at, up = np.array([400.0, 300.0]), np.array([0, -120 * scale])
    for side in ("left", "right"):
        points[INDEX[f"{side}_shoulder"]] = at + up
        points[INDEX[f"{side}_hip"]] = at
        knee = at + scale * 100 * np.array([facing * math.sin(thigh), math.cos(thigh)])
        points[INDEX[f"{side}_knee"]] = knee
        points[INDEX[f"{side}_ankle"]] = knee + scale * 100 * np.array(
            [facing * math.sin(shank), math.cos(shank)]
        )
    return points


def times(count: int, fps: float = 30) -> Any:
    return np.array([round(1000 * i / fps) for i in range(count)], dtype=float)


@pytest.mark.parametrize("facing", [1, -1])
@pytest.mark.parametrize("scale", [1.0, 0.4])
def test_the_corner_of_a_bent_limb_moves_out_of_the_bend(facing: int, scale: float) -> None:
    # Two equal limbs: the tangent of half the flexion grows by 1 + c, whatever the size or side.
    points = np.stack([leg(90, facing, scale=scale), leg(0, facing, scale=scale)])
    found = tool.corrected(points, times(2), "corner", {"knee": 0.5, "hip": 0.0})
    expected = 180 - 2 * math.degrees(math.atan(1.5))  # 67.38
    assert found["left_knee_angle"] == pytest.approx([expected, 180], abs=1e-4)
    assert found["left_hip_angle"] == pytest.approx([180, 180], abs=1e-4)


def test_the_corner_of_the_hip_uses_its_own_number() -> None:
    points = leg(0, hip=60)[None]
    found = tool.corrected(points, times(1), "corner", {"knee": 0.5, "hip": 0.0})
    assert found["right_hip_angle"] == pytest.approx([120], abs=1e-4)
    # Seen from the hip: shoulder (0, -120), knee (86.60, 50), their middle (43.30, -35). With
    # c = 0.2 the hip goes to (-8.66, 7): shoulder (8.66, -127), knee (95.26, 43) from there.
    to_shoulder, to_knee = math.atan2(-127, 8.66), math.atan2(43, 95.26)
    found = tool.corrected(points, times(1), "corner", {"knee": 0.0, "hip": 0.2})
    assert found["right_hip_angle"] == pytest.approx(
        [math.degrees(to_knee - to_shoulder)], abs=0.01
    )


def test_the_median_takes_out_one_wrong_picture_and_fills_no_gap() -> None:
    points = np.stack([leg(40)] * 9)
    points[3] = leg(100)
    points[6, INDEX["left_ankle"]] = np.nan
    zero = {"knee": 0.0, "hip": 0.0}
    alone = tool.corrected(points, times(9), "corner", zero)["left_knee_angle"]
    calm = tool.corrected(points, times(9), "corner_median", zero)["left_knee_angle"]
    assert alone[3] == pytest.approx(80) and calm[3] == pytest.approx(140)
    assert np.isnan(calm).tolist() == [i == 6 for i in range(9)]


def test_the_median_looks_a_thirtieth_of_a_second_to_either_side() -> None:
    points = np.stack([leg(40)] * 9)
    points[3:5] = leg(100)
    zero = {"knee": 0.0, "hip": 0.0}
    at_30 = tool.corrected(points, times(9), "corner_median", zero)["left_knee_angle"]
    at_60 = tool.corrected(points, times(9, 60), "corner_median", zero)["left_knee_angle"]
    assert at_30[3] == pytest.approx(80)  # two of three pictures
    assert at_60[3] == pytest.approx(140)  # two of five


OFFSET = {"knee_along": 0.05, "knee_ahead": 0.03, "hip_along": -0.02, "hip_ahead": -0.04,
          "shoulder_ahead": -0.02}  # fmt: skip


@pytest.mark.parametrize("facing", [1, -1])
def test_an_offset_moves_each_landmark_in_the_frame_of_the_leg(facing: int) -> None:
    points = np.stack([leg(90, facing)] * 3)
    found = tool.corrected(points, times(3), "offset", OFFSET)
    # Leg length 200. The thigh hangs down, the shank points back: hip (0,0) -> (-8,-4), knee
    # (0,100) -> (6,110), ankle (-100,100) stays, shoulder (0,-120) -> (-4,-120), x is ahead.
    thigh = math.degrees(math.atan2(-14, -114))
    shank = math.degrees(math.atan2(-106, -10))
    assert found["left_knee_angle"] == pytest.approx([abs(thigh - shank)] * 3, abs=1e-3)
    up, down = math.degrees(math.atan2(4, -116)), math.degrees(math.atan2(14, 114))
    assert found["left_hip_angle"] == pytest.approx([up - down] * 3, abs=1e-3)


def test_an_offset_ahead_does_nothing_where_the_knees_bend_to_both_sides() -> None:
    points = np.stack([leg(30, 1), leg(30, -1)])
    found = tool.corrected(points, times(2), "offset", OFFSET | {"knee_along": 0, "hip_along": 0})
    assert found["left_knee_angle"] == pytest.approx([150, 150], abs=1e-4)


def test_no_correction_makes_a_value_out_of_nothing() -> None:
    points = np.full((4, 33, 2), np.nan)
    for form, numbers in (("corner", {"knee": 0.2, "hip": 0.2}), ("offset", OFFSET)):
        found = tool.corrected(points, times(4), form, numbers)
        assert all(np.isnan(values).all() for values in found.values())
        assert TRUNK_LEAN not in found


def case(athlete: str, points: Any, true: Any, sport: str = "running", fps: float = 30) -> Any:
    """A clip with ARTY's landmarks and the true joints, both given as points."""
    count = len(points)
    video = tool.Video(
        name=f"{sport}_{athlete}", clip=f"{sport}_{athlete}", camera=None, sport=sport, fps=fps,
        pictures=count, height=1.8, fit="", athlete=athlete, family="random",
    )  # fmt: skip
    truth = tool.Truth(
        points=true, angles=tool.metric_arrays(true), everywhere=tool.metric_arrays(true),
        space=tool.metric_arrays(true), ahead=np.ones(count), view=np.full(count, 90.0),
        near=np.ones(count), size=np.full(count, 0.6), height=720,
    )  # fmt: skip
    yes = np.ones(count, dtype=bool)
    ours = tool.Measured(
        values=tool.metric_arrays(points),
        signals={m: {name: np.ones(count) for name in tool.SIGNALS} for m in tool.ANGLES},
        points=points, times=times(count, fps), in_window=yes,
        kept=dict.fromkeys(tool.ANGLES, yes), parts=[],
    )  # fmt: skip
    return tool.Case(video, truth, ours)


def cut_corner(c: float) -> Any:
    """Legs whose knee landmark lies so far inside the bend that ``c`` puts it back."""
    true = np.stack([leg(bend) for bend in range(20, 100, 2)])
    ours = true.copy()
    for side in ("left", "right"):
        hip, knee, ankle = (INDEX[f"{side}_{joint}"] for joint in ("hip", "knee", "ankle"))
        middle = (true[:, hip] + true[:, ankle]) / 2
        ours[:, knee] = middle + (true[:, knee] - middle) / (1 + c)
    return ours, true


def test_the_corner_is_fitted_without_the_athlete_it_is_used_for() -> None:
    cases = [case(name, *cut_corner(c)) for name, c in (("a", 0.2), ("b", 0.2), ("c", 0.5))]
    fits = tool.fitted(cases, "corner")
    assert fits["c"]["knee"] == pytest.approx(0.2)  # c's own 0.5 is not seen
    assert fits[None]["knee"] == pytest.approx(0.2)
    assert set(fits) == {None, "a", "b", "c"}


def test_an_athlete_with_many_clips_counts_once() -> None:
    many = [case("a", *cut_corner(0.4)) for _ in range(5)]
    few = [case(name, *cut_corner(0.1)) for name in ("b", "c")]
    assert tool.fitted(many + few, "corner")[None]["knee"] == pytest.approx(0.1)


def test_the_offset_is_where_the_joints_lie_from_the_landmarks() -> None:
    ours = np.stack([leg(50)] * 40)
    moved = ours.copy()
    for side in ("left", "right"):  # of 200 pixels: down the thigh is +y, ahead is +x
        moved[:, INDEX[f"{side}_knee"]] += [6, 10]
        moved[:, INDEX[f"{side}_hip"]] += [-8, -4]
        moved[:, INDEX[f"{side}_shoulder"]] += [-4, 3]
    found = tool.fitted([case(name, ours, moved) for name in "ab"], "offset")
    assert found["a"] == pytest.approx(OFFSET, abs=1e-6)


def gate_table(rows: list[tuple[str, str, float, float]]) -> Any:
    """sport, athlete, error, visibility"""
    sport, athletes, error, visibility = zip(*rows, strict=True)
    n = len(rows)
    return {
        "sport": np.array(sport), "athlete": np.array(athletes), "error": np.array(error),
        "visibility": np.array(visibility), "weight": np.ones(n), "judged": np.ones(n, dtype=bool),
        "in_window": np.ones(n, dtype=bool), "kept": np.ones(n, dtype=bool),
    }  # fmt: skip


GRID = {"visibility": {"keep": "at_least", "values": [0.5, 0.9]}}


def test_one_gate_must_keep_half_in_each_sport() -> None:
    rows = [("running", a, 1.0, 0.95) for a in "ab"] * 6 + [("running", "a", 30.0, 0.6)] * 2
    rows += [("squat", s, 1.0, 0.95) for s in "cd"] * 6
    levels = tool.criteria()["levels"]
    assert tool.gate_without(gate_table(rows), GRID, levels, None) == [["visibility", 0.9]]
    # Now 0.9 would leave a squat with a third: no gate may do that.
    rows += [("squat", s, 1.0, 0.6) for s in "cd"] * 12
    assert tool.gate_without(gate_table(rows), GRID, levels, None) == []


def test_a_gate_is_chosen_without_the_athlete_it_is_used_for() -> None:
    rows = [("running", a, 1.0, v) for a in "ab" for v in (0.95, 0.95, 0.6)]
    rows += [("squat", a, 1.0, v) for a in "cd" for v in (0.95, 0.95, 0.6)]
    rows += [("running", "e", 40.0, 0.6)]
    levels = tool.criteria()["levels"]
    assert tool.gate_without(gate_table(rows), GRID, levels, None) == [["visibility", 0.9]]
    assert tool.gate_without(gate_table(rows), GRID, levels, "e") == []


def option(form: str | None, gate: bool, met: int, wrong: float, harm: bool = False) -> Any:
    return {"form": form, "gate": gate, "cells_within": met, "mean_over_10": wrong,
            "harm": ["x"] if harm else []}  # fmt: skip


@pytest.mark.parametrize(
    ("others", "expected"),
    [
        ([option("corner", False, 0, 0.11)], (None, False)),  # 0.01 better is not better
        ([option("corner", False, 0, 0.09)], ("corner", False)),
        ([option("corner", False, 0, 0.09), option("offset", False, 0, 0.08)], ("corner", False)),
        ([option("corner", False, 0, 0.09), option("offset", False, 0, 0.07)], ("offset", False)),
        ([option("corner", False, 0, 0.09), option("offset", False, 1, 0.1)], ("offset", False)),
        ([option("corner", False, 3, 0.02, harm=True)], (None, False)),
        ([option("corner", False, 0, 0.09), option("corner", True, 0, 0.06)], ("corner", True)),
        ([option("corner", False, 0, 0.09), option("corner", True, 0, 0.08)], ("corner", False)),
    ],
)
def test_the_simplest_correction_wins_unless_another_is_clearly_better(
    others: list[Any], expected: tuple[str | None, bool]
) -> None:
    found = tool.choose([option(None, False, 0, 0.12), *others])
    assert (found["form"], found["gate"]) == expected


def test_a_constant_bias_does_not_touch_the_change_of_an_angle() -> None:
    true = np.stack([leg(bend) for bend in range(20, 100, 2)])
    ours = np.stack([leg(bend - 8) for bend in range(20, 100, 2)])
    one = case("a", ours, true)
    table = tool.changes([(one, one.ours.values)])
    knee = table["error"][table["angle"] == "knee"]
    assert knee == pytest.approx([0, 0], abs=1e-6)
    half = np.stack([leg(bend / 2) for bend in range(20, 100, 2)])
    one = case("a", half, true)
    table = tool.changes([(one, one.ours.values)])
    # 5th to 95th percentile of 20, 22 .. 98 is 0.9 * 78 = 70.2; half of it is lost.
    assert table["error"][table["angle"] == "knee"] == pytest.approx([-35.1] * 2, abs=1e-6)


def test_changes_are_also_given_without_the_clips_that_look_like_front_or_back() -> None:
    true = np.stack([leg(bend) for bend in range(20, 100, 2)])
    pair: list[Any] = []
    for name, turned, ours in (("a", 0.1, true), ("b", 0.6, true[::-1] * [0.1, 1])):
        one = case(name, ours, true)
        for signals in one.ours.signals.values():
            signals["turned"] = np.full(len(true), turned)
        pair.append((one, one.ours.values))
    everything = tool.changes(pair)
    assert set(everything["athlete"]) == {"a", "b"}
    side = tool.without_front(everything, [0, 0.22, 0.33, 0.47, 9])
    assert set(side["athlete"]) == {"a"}
    assert side["error"] == pytest.approx([0] * 4, abs=1e-9)


@pytest.fixture
def moved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[list[str], dict[str, Any]]:
    """Four athletes who run and squat; both models put the knee 30 % of the thigh too high."""
    data, work = tmp_path / "synth", tmp_path / "work"
    for number in range(4):
        for sport in tool.SPORTS:
            poses = [athlete(20, 120 + i, 150 - i) for i in range(FRAMES)]
            body = f"1.{number + 5},20,0"
            write_clip(data, f"{sport}_random_0{number}", poses, body=body, sport=sport)
    videos = tool.listed(data)
    parts = tool.split(videos)
    named = {p: [v.name for v in videos if parts[v.athlete] == p] for p in tool.PARTS}

    def higher(body: dict[str, Any], _: int) -> None:
        for side in ("left", "right"):
            hip, knee = np.array(body[f"{side}_hip"]), np.array(body[f"{side}_knee"])
            body[f"{side}_knee"] = tuple(knee + 0.3 * (hip - knee))

    for video in videos:
        pose = pose_of(tool.read_truth(data, video), change=higher)
        result = {"pose": pose.model_dump(mode="json"), "error": None}
        for kind in tool.KINDS:
            target = work / "pose" / kind / f"{video.name}.json.gz"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(gzip.compress(json.dumps(result).encode()))
    told = json.loads(json.dumps(tool.criteria() | {"split": named}))
    told["amendments"][0]["choice"] = None
    monkeypatch.setattr(tool, "criteria", lambda: told)
    out = tmp_path / "out.json"
    call = ["correct", "--data", str(data), "--work", str(work), "--out", str(out)]
    return call, told


def cells_of(variant: dict[str, Any], angle: str) -> list[dict[str, Any]]:
    return [cell for cell in variant["frames"] if cell["angle"] == angle]


def test_a_knee_that_sits_too_high_is_found_and_moved_back(moved: Any) -> None:
    call, _ = moved
    assert tool.main([*call, "--part", "develop"]) == 0
    found = json.loads(Path(call[-1]).read_text(encoding="utf-8"))["develop"]
    assert found["choice"]["form"] == "corner"  # all forms repair it: the simplest one
    for kind in tool.KINDS:
        assert set(found["choice"]["numbers"][kind])
        variants = {(v["form"], v["gate"]): v for v in found["models"][kind]["variants"]}
        assert len(variants) == 2 * (1 + len(tool.FORMS))
        before = cells_of(variants[None, False], "knee")
        after = cells_of(variants["offset", False], "knee")
        assert len(before) == len(after) == 2
        for old, new in zip(before, after, strict=True):
            assert old["over_10"] > 0.02 and abs(new["bias"]) < 0.5 and new["mae"] < 0.5
        trunks = [cells_of(v, "trunk") for v in variants.values() if not v["gate"]]
        assert all(trunk == trunks[0] for trunk in trunks)
        assert all(("summaries" in v) == (not v["gate"]) for v in variants.values())
        detailed = {key for key, v in variants.items() if "conditions" in v}
        assert detailed == {(None, False)} | {(found["choice"]["form"], g) for g in (False, True)}


def test_the_part_kept_back_is_closed_without_a_choice_and_opened_once(moved: Any) -> None:
    call, told = moved
    out = Path(call[-1])
    with pytest.raises(SystemExit, match="no choice"):
        tool.main([*call, "--part", "kept_back"])
    assert not out.is_file()
    assert tool.main([*call, "--part", "develop"]) == 0
    develop = json.loads(out.read_text(encoding="utf-8"))["develop"]
    told["amendments"][0]["choice"] = develop["choice"]
    with pytest.raises(SystemExit):  # half of the choice would use up the only look
        tool.main([*call, "--part", "kept_back", "--kinds", "lite"])
    assert tool.main([*call, "--part", "kept_back"]) == 0
    whole = json.loads(out.read_text(encoding="utf-8"))
    assert whole["develop"] == develop
    assert whole["kept_back"]["choice"] == develop["choice"]
    assert "options" not in whole["kept_back"]
    for about in whole["kept_back"]["models"].values():
        old, new = about["variants"][0], about["variants"][1]
        assert old["form"] is None and new["form"] == develop["choice"]["form"]
        assert abs(cells_of(new, "knee")[0]["bias"]) < cells_of(old, "knee")[0]["bias"]
    before = out.read_bytes()
    with pytest.raises(SystemExit):
        tool.main([*call, "--part", "kept_back"])
    assert out.read_bytes() == before
