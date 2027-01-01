"""The judge of phases against optical markers, on made-up files and made-up movement.

No recording of a person is needed or read here. The bytes follow the C3D format description
(c3d.org): a header of 512 bytes, parameters in blocks of 512, then for every frame each point as
x, y, z and a fourth word, followed by the frame's analog values.
"""

import struct
from collections.abc import Callable
from typing import Any

import pytest

pytest.importorskip("numpy")

import numpy as np
from app.modules.motion.analyze import analyze_clip

from tests.support import kick_eval as judge
from tests.support import motion_cases
from tests.support import pose_synthetic as synthetic

Frames = list[list[tuple[float, float, float, float]]]  # [frame][point] = x, y, z, fourth word


def _parameter(group: int, name: str, kind: int, dims: list[int], data: bytes) -> bytes:
    """Lengths and offset as in the format: the offset counts from its own first byte."""
    body = struct.pack("<bB", kind, len(dims)) + bytes(dims) + data + b"\x00"  # no description
    return (
        struct.pack("<bb", len(name), group)
        + name.encode()
        + struct.pack("<h", len(body) + 2)
        + body
    )


def c3d_bytes(
    names: list[str],
    frames: Frames,
    *,
    rate: float = 250.0,
    scale: float = -1.0,
    units: str = "mm",
    analog: int = 0,
    processor: int = 84,
) -> bytes:
    width = 6
    group = struct.pack("<bb", 5, -1) + b"POINT" + struct.pack("<h", 3) + b"\x00"
    parameters = group
    parameters += _parameter(
        1, "LABELS", -1, [width, len(names)], "".join(n.ljust(width) for n in names).encode()
    )
    parameters += _parameter(1, "UNITS", -1, [len(units)], units.encode())
    parameters += struct.pack("<bb", 0, 0)
    section = b"\x00\x00\x01" + bytes([processor]) + parameters
    assert len(section) <= 512
    header = struct.pack("<BB", 2, 0x50)
    header += struct.pack("<5H", len(names), analog, 1, len(frames), 0)
    header += struct.pack("<f", scale)
    header += struct.pack("<HH", 3, 1)
    header += struct.pack("<f", rate)
    data = b""
    for frame in frames:
        for point in frame:
            if scale < 0:
                data += struct.pack("<4f", *point)
            else:
                x, y, z, fourth = point
                data += struct.pack("<4h", int(x), int(y), int(z), int(fourth))
        data += struct.pack("<f" if scale < 0 else "<h", 99) * analog
    return header.ljust(512, b"\x00") + section.ljust(512, b"\x00") + data


def test_reads_names_rate_and_positions_past_the_analog_values() -> None:
    data = c3d_bytes(
        ["LASIS", "RLM"],
        [[(1, 2, 3, 0), (4, 5, 6, 0)], [(7, 8, 9, 0), (10, 11, 12, 0)]],
        analog=3,
    )
    rate, markers = judge.read_c3d(data)
    assert rate == 250.0
    assert list(markers) == ["LASIS", "RLM"]
    assert markers["LASIS"].tolist() == [[1, 2, 3], [7, 8, 9]]
    assert markers["RLM"].tolist() == [[4, 5, 6], [10, 11, 12]]


def test_a_lost_marker_is_missing_and_not_at_the_origin() -> None:
    data = c3d_bytes(["A", "B"], [[(1, 2, 3, -1), (4, 5, 6, 0)], [(0, 0, 0, 0), (0, 0, 5, 0)]])
    _, markers = judge.read_c3d(data)
    assert np.isnan(markers["A"]).all()
    assert markers["B"].tolist() == [[4, 5, 6], [0, 0, 5]]


def test_whole_numbers_are_scaled() -> None:
    """Fourth word -1 is a lost point; 0x0302 is seen by two cameras with a residual of 2."""
    data = c3d_bytes(["A"], [[(10, -20, 30, 0x0302)], [(1, 1, 1, -1)]], scale=0.5, analog=2)
    _, markers = judge.read_c3d(data)
    assert markers["A"][0].tolist() == [5, -10, 15]
    assert np.isnan(markers["A"][1]).all()


@pytest.mark.parametrize(
    "broken",
    [
        b"PK\x03\x04" + bytes(600),
        b"",
        c3d_bytes(["A"], [[(1, 2, 3, 0)]])[:-4],
        c3d_bytes(["A"], [[(1, 2, 3, 0)]], units="cm"),
        c3d_bytes(["A"], [[(1, 2, 3, 0)]], processor=86),
        c3d_bytes(["A"], [[(1, 2, 3, 0)]], rate=0.0),
    ],
)
def test_a_file_it_cannot_read_rightly_is_refused(broken: bytes) -> None:
    with pytest.raises(judge.C3dError):
        judge.read_c3d(broken)


# --- a made-up kick with the right leg, facing +x, its left leg standing; mm and seconds ---------

THIGH, SHANK = 420.0, 400.0
UPRIGHT = np.array([0.0, 0.0, 1.0])
Curve = Callable[[Any], Any]


def ease(t: Any, start: float, end: float) -> Any:
    u = np.clip((np.asarray(t, dtype=float) - start) / (end - start), 0, 1)
    return (1 - np.cos(np.pi * u)) / 2


def thigh_deg(t: Any) -> Any:
    return -25 * ease(t, 1.0, 1.4) + 85 * ease(t, 1.4, 1.9)


def knee_deg(t: Any) -> Any:
    """160 to 175 until 1.0 s, 70 at 1.4 s (the top), 170 at 1.7 s; 180 is straight."""
    return 160 + 15 * ease(t, 0, 1.0) - 105 * ease(t, 1.0, 1.4) + 100 * ease(t, 1.4, 1.7)


def run_up(t: Any) -> Any:
    """The hips stand until 0.3 s, then go forward at 2 m/s until 1.2 s."""
    return 2000 * (np.clip(t, 0.3, 1.2) - 0.3)


def chain(hip: Any, thigh: Any, knee: Any) -> tuple[Any, Any]:
    """Knee and ankle in the plane y = constant. ``knee`` is the inner angle."""

    def down(degrees: Any) -> Any:
        angle = np.radians(np.broadcast_to(degrees, hip.shape[:1]))
        return np.stack([np.sin(angle), 0 * angle, -np.cos(angle)], axis=1)

    at_knee = hip + THIGH * down(thigh)
    return at_knee, at_knee + SHANK * down(np.asarray(thigh) - (180 - np.asarray(knee)))


def made_up(
    seconds: float = 2.6, rate: float = 250.0, *, thigh: Curve = thigh_deg, knee: Curve = knee_deg
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Markers and the true joints. The pelvis is 240 wide and 160 deep, so by hand the hips lie
    0.24 x 160 + 9.9 = 48.3 behind, 0.30 x 240 + 10.9 = 82.9 below and
    0.33 x 240 + 7.3 = 86.5 beside the middle of the ASIS markers."""
    t = np.arange(round(seconds * rate)) / rate
    front = np.stack([run_up(t), 0 * t, 0 * t + 1000], axis=1)
    side = np.array([0.0, 1.0, 0.0])  # to the left of somebody facing +x
    back = front - [160.0, 0, 0]
    markers = {
        "LASIS": front + 120 * side,
        "RASIS": front - 120 * side,
        "LPSIS": back + 50 * side,
        "RPSIS": back - 50 * side,
    }
    hip = front + np.array([-48.3, 0, -82.9])
    joints = {}
    for name, letter, sign in (("left", "L", 1), ("right", "R", -1)):
        joints[f"{name}_hip"] = hip + sign * 86.5 * side
        angles = (thigh(t), knee(t)) if name == "right" else (0.0, 176.0)
        at_knee, ankle = chain(joints[f"{name}_hip"], *angles)
        joints[f"{name}_knee"], joints[f"{name}_ankle"] = at_knee, ankle
        markers[f"{letter}LEK"] = at_knee + sign * 50 * side
        markers[f"{letter}MEK"] = at_knee - sign * 50 * side
        markers[f"{letter}LM"] = ankle + sign * 35 * side
        markers[f"{letter}MM"] = ankle - sign * 35 * side
    return markers, joints


def exact_ankle(t: Any, *, against_hip: bool) -> Any:
    hip = np.stack([run_up(t) * (not against_hip), 0 * t, 0 * t], axis=1)
    return chain(hip, thigh_deg(t), knee_deg(t))[1]


def exact_speed(against_hip: bool) -> tuple[Any, Any]:
    t = np.arange(0, 2.6, 1e-4)
    return t[:-1] + 5e-5, np.linalg.norm(
        np.diff(exact_ankle(t, against_hip=against_hip), axis=0), axis=1
    ) * 1e4


def test_joints_lie_where_they_were_put() -> None:
    markers, truth = made_up()
    body = judge.body_of(markers, 250.0)
    for name, places in truth.items():
        assert np.allclose(body.joints[name], places, atol=1e-6), name


def test_the_body_turned_and_moved_gives_the_same_moments() -> None:
    markers, _ = made_up()
    angle = np.radians(37)
    turn = np.array(
        [[np.cos(angle), -np.sin(angle), 0], [np.sin(angle), np.cos(angle), 0], [0, 0, 1]]
    )
    moved = {name: places @ turn.T + [500.0, -900.0, 0] for name, places in markers.items()}
    assert judge.moments(judge.body_of(moved, 250.0)) == judge.moments(
        judge.body_of(markers, 250.0)
    )


def test_moments_are_those_of_the_movement() -> None:
    markers, _ = made_up()
    found = judge.moments(judge.body_of(markers, 250.0))
    assert found.side == "right"
    assert found.clear
    t, speed = exact_speed(against_hip=False)
    assert found.strike_s == pytest.approx(t[np.argmax(speed)], abs=0.004)
    assert found.top_s == pytest.approx(1.4, abs=0.004)
    # 70 + 100 (1 - cos(pi u)) / 2 = 75 at cos = 0.9: u = 0.1436 of 0.3 s
    assert found.top_last_s == pytest.approx(1.4 + 0.1436 * 0.3, abs=0.005)
    assert found.onset_s == pytest.approx(1.0, abs=0.005)
    # 175 - 105 (1 - cos(pi u)) / 2 = 170 at cos = 0.9048: u = 0.1401 of 0.4 s
    assert found.onset_last_s == pytest.approx(1.0 + 0.1401 * 0.4, abs=0.005)
    assert found.hips_moving_s == pytest.approx(0.3, abs=0.02)
    t, speed = exact_speed(against_hip=True)
    slow = (t > found.strike_s) & (speed < 0.3 * speed.max())
    assert found.settled_s == pytest.approx(t[np.argmax(slow)], abs=0.006)


def test_a_start_or_an_end_outside_the_recording_is_missing() -> None:
    markers, _ = made_up()
    late = {name: places[100:425] for name, places in markers.items()}  # 0.4 s to 1.7 s
    found = judge.moments(judge.body_of(late, 250.0))
    assert found.hips_moving_s is None
    assert found.settled_s is None
    assert found.top_s == pytest.approx(1.0, abs=0.004)


def test_no_knee_bend_or_two_flying_feet_is_no_clear_kick() -> None:
    stiff, _ = made_up(knee=lambda t: 0 * t + 175.0)
    assert not judge.moments(judge.body_of(stiff, 250.0)).clear
    markers, _ = made_up()
    both = dict(markers)
    for name in ("LLM", "LMM", "LLEK", "LMEK"):
        both[name] = markers["R" + name[1:]] + [0, 173.0, 0]
    assert not judge.moments(judge.body_of(both, 250.0)).clear


def test_short_gaps_are_filled_and_long_ones_stay() -> None:
    markers, truth = made_up()
    markers["RLM"][300:310] = np.nan  # 40 ms
    markers["LLM"][300:311] = np.nan
    body = judge.body_of(markers, 250.0)
    assert np.allclose(body.joints["right_ankle"][300:310], truth["right_ankle"][300:310], atol=5)
    assert np.isnan(body.joints["left_ankle"][300:311]).all()
    assert np.isfinite(body.joints["left_ankle"][[299, 311]]).all()


# --- the virtual camera ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("view", "point", "pixel"),
    [
        # 1440 px focal length at 8 m: 180 px a metre. The camera is 1.2 m high.
        ("side", (0, 0, 1200), (960, 540)),
        ("side", (1000, 0, 200), (1140, 720)),  # ahead is image right from the right leg's side
        ("front", (0, 1000, 1200), (1140, 540)),  # facing the camera, the left is image right
        ("front", (4000, 1000, 1200), (1320, 540)),  # half as far away, twice as large
        ("diagonal", (1000, -1000, 1200), (960, 540)),  # on the line to the camera
    ],
)
def test_the_camera_shows_a_point_where_it_must_be(
    view: str, point: tuple[float, float, float], pixel: tuple[float, float]
) -> None:
    camera = judge.Camera.towards(np.zeros(3), np.array([1.0, 0, 0]), view, "right")
    assert camera.picture(np.array([point], dtype=float))[0] == pytest.approx(pixel)


def test_the_left_leg_is_filmed_from_the_left() -> None:
    camera = judge.Camera.towards(np.zeros(3), np.array([1.0, 0, 0]), "side", "left")
    assert camera.picture(np.array([[1000.0, 0, 1200]]))[0] == pytest.approx((780, 540))


def test_a_film_has_real_times_and_the_length_of_the_recording() -> None:
    body = judge.body_of(made_up()[0], 250.0)
    camera = judge.Camera.towards(np.zeros(3), np.array([1.0, 0, 0]), "side", "right")
    film = judge.film(body, camera, judge.Setting(fps=30, quarter=2, noise=0.0), seed=1)
    assert film.start_s == pytest.approx(2 / 4 / 30)
    assert [frame.pts_ms for frame in film.pose.frames][:4] == [0, 33, 67, 100]
    # 650 samples end at 2.596 s; the last picture is number floor((2.596 - 0.01667) x 30) = 77
    assert len(film.pose.frames) == 78


def test_a_lost_joint_and_one_outside_the_picture_are_hidden() -> None:
    body = judge.body_of(made_up()[0], 250.0)
    body.joints["left_knee"][:] = np.nan
    body.joints["right_ankle"][:] += [9000.0, 0, 0]
    camera = judge.Camera.towards(np.zeros(3), np.array([1.0, 0, 0]), "side", "right")
    film = judge.film(body, camera, judge.Setting(fps=30, quarter=0, noise=0.0), seed=1)
    usable = set(film.pose.frames[0].usable_landmarks())
    assert judge.INDEX["left_knee"] not in usable
    assert judge.INDEX["right_ankle"] not in usable
    assert judge.INDEX["right_knee"] in usable


def test_the_invented_trunk_has_the_stated_size() -> None:
    body = judge.body_of(made_up()[0], 250.0)
    for trunk, share in (("base", 1.0), ("short", 0.9), ("long", 1.1), ("vertical", 1.0)):
        shoulders = judge.shoulders(body, trunk)
        middle = (shoulders["left"] + shoulders["right"]) / 2
        hips = (body.joints["left_hip"] + body.joints["right_hip"]) / 2
        assert np.allclose(np.linalg.norm(middle - hips, axis=1), 0.587 * 820 * share)
        apart = np.linalg.norm(shoulders["left"] - shoulders["right"], axis=1)
        assert np.allclose(apart, 0.527 * 820)


def test_the_engine_finds_the_made_up_kick_and_the_errors_are_small() -> None:
    body = judge.body_of(made_up()[0], 250.0)
    truth = judge.moments(body)
    setting = judge.Setting(fps=60, quarter=1, noise=0.0)
    camera = judge.Camera.for_kick(body, truth, "side")
    seen = judge.ask(judge.film(body, camera, setting, seed=1), truth.strike_s, "right", 0)
    assert seen.side == "right"
    assert {"preparation", "swing", "follow_through"} <= seen.phases
    assert seen.top_s == pytest.approx(truth.top_s, abs=0.03)
    assert seen.onset_s == pytest.approx(truth.onset_last_s, abs=0.03)
    assert seen.settled_s == pytest.approx(truth.settled_s, abs=0.03)
    moved = judge.ask(judge.film(body, camera, setting, seed=1), truth.strike_s, "right", 3)
    assert seen.mark_s is not None and moved.mark_s is not None
    assert moved.mark_s - seen.mark_s == pytest.approx(3 / 60, abs=0.001)


# --- the group -----------------------------------------------------------------------------------

SMALL = judge.Grid(
    views=("side",),
    rates=(60,),
    quarters=(0, 2),
    noises=(0.0, 0.01),
    offsets=(0, 5),
    trunks=(),
    changed=(),
)


def person(speed: float = 1.0) -> dict[int, judge.Body]:
    """Three equal kicks, and one run-like trial without any fast foot."""
    kick = judge.body_of(made_up()[0], 250.0 * speed)
    calm = judge.body_of(made_up(thigh=lambda t: 0 * t, knee=lambda t: 0 * t + 176)[0], 250.0)
    return {16: kick, 17: kick, 18: kick, 1: calm}


def test_the_split_is_a_rule_and_nobody_is_in_both_parts() -> None:
    names = [f"PP{i:02d}" for i in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12)]
    develop, kept = judge.split(names), judge.split(names, kept_back=True)
    assert (len(develop), len(kept)) == (5, 6)
    assert sorted(develop + kept) == names
    assert judge.split(names[::-1]) == develop


def test_numbers_over_five_people_say_what_was_put_in() -> None:
    result = judge.over_the_group([judge.one_person(person(), SMALL)] * 5)
    assert result["reference"]["kick"]["clear"] == {"people": 5, "without_a_value": 0, "mean": 1.0,
                                                    "median": 1.0}  # fmt: skip
    row = result["a_mark_at_the_strike"]["side 60 fps noise 0.0"]
    assert row["swing"]["mean"] == 1.0
    assert row["kicking_side_right"]["mean"] == 1.0
    assert row["errors_ms"]["max_knee_flexion"]["median_abs"]["median"] < 17  # one picture
    # The last sample within 5 degrees comes 0.1436 x 300 = 43 ms after the deepest bend.
    late = row["errors_ms"]["max_knee_flexion_as_version_1_said_it"]["median"]["median"]
    assert late == pytest.approx(-43, abs=17)
    assert set(result["b_mark_moved"]) == {"side 60 fps"}
    assert set(result["b_mark_moved"]["side 60 fps"]) == {"0", "5"}
    calm = result["c_other_movements"]["run_faster"]["side 60 fps"]
    assert calm["called_a_kick"]["mean"] == 0.0
    # From the side, a leg that moves in the picture's plane keeps its knee angle.
    knee = result["d_angles"]["side"]["knee"]["max_knee_flexion"]
    assert knee["median_abs"]["median"] < 3


def test_fewer_than_five_people_give_no_number() -> None:
    result = judge.over_the_group([judge.one_person(person(), SMALL)] * 4)

    def numbers(node: Any) -> list[Any]:
        if isinstance(node, dict):
            if "people" in node:
                return [node.get("mean"), node.get("median")]
            return [n for value in node.values() for n in numbers(value)]
        return [node]

    assert set(numbers(result)) == {None}


def test_a_trial_is_cut_to_where_every_marker_is_seen() -> None:
    markers, _ = made_up()
    markers["LASIS"][:20] = np.nan
    markers["RLM"][600:] = np.nan
    markers["LMM"][300:320] = np.nan  # lost in between: stays, as a gap
    cut = judge.trimmed(markers)
    assert {len(places) for places in cut.values()} == {580}


def test_a_folder_is_read_by_person_and_trial(tmp_path: Any) -> None:
    markers, truth = made_up(seconds=0.4)
    names = list(markers)
    frames = [[(*markers[n][i], 0.0) for n in names] for i in range(100)]
    folder = tmp_path / "PP01" / "c3d"
    folder.mkdir(parents=True)
    (folder / "trial16.c3d").write_bytes(c3d_bytes(names, frames))
    bodies = judge.read_person(tmp_path / "PP01")
    assert set(bodies) == {16}
    assert np.allclose(bodies[16].joints["left_hip"], truth["left_hip"], atol=1e-3)


def test_the_speed_at_the_top_is_a_share_of_the_largest() -> None:
    body = judge.body_of(made_up()[0], 250.0)
    found = judge.moments(body)
    t, speed = exact_speed(against_hip=True)
    # At 1.4 s thigh and knee both turn round in the made-up kick: the foot stands still.
    assert found.top_speed_share == pytest.approx(0, abs=0.06)
    later = speed[np.argmin(np.abs(t - found.top_last_s))] / speed.max()
    assert found.top_last_speed_share == pytest.approx(later, abs=0.03)


def _row(value: float | None, people: int = 6) -> dict[str, Any]:
    return {"people": people, "without_a_value": 0, "mean": value, "median": value}


def _errors(size: float | None, p90: float | None) -> dict[str, Any]:
    return {"median": _row(size), "median_abs": _row(size), "p90_abs_within_a_person": _row(p90)}


def _group(**change: Any) -> dict[str, Any]:
    """Everything exactly at the limit of its level: all met."""
    at = {"swing": 0.8, "side": 0.95, "size": 67.0, "p90": 100.0, "drop": 0.1, "called": 0.1}
    at |= {"angle": 10.0, "kicks": 0.95, "others": 0.1} | change
    top = {"max_knee_flexion": _errors(at["size"], at["p90"])}
    moved = None if at["swing"] is None else round(at["swing"] - at["drop"], 3)
    case = {"swing": _row(at["swing"]), "kicking_side_right": _row(at["side"]), "errors_ms": top}
    return {
        "a_mark_at_the_strike": {"side 30 fps noise 0.01": case},
        "b_mark_moved": {
            "side 30 fps": {
                "0": {"swing": _row(at["swing"]), "errors_ms": top},
                "2": {"swing": _row(moved), "errors_ms": top},
            }
        },
        "c_other_movements": {"jump": {"side 30 fps": {"called_a_kick": _row(at["called"])}}},
        "d_angles": {"side": {"knee": {"strike": _errors(at["angle"], 20.0)}}},
        "e_speeds": {
            "kick": {"side 30 fps": {"share_at_10_or_more": _row(at["kicks"])}},
            "jump": {"side 30 fps": {"share_at_10_or_more": _row(at["others"])}},
        },
    }


def _met(result: dict[str, Any]) -> dict[str, bool | None]:
    found = judge.verdicts(result)
    return {level: next(iter(cases.values())) for level, cases in found.items()}


def test_a_value_at_its_level_meets_it() -> None:
    assert set(_met(_group()).values()) == {True}


@pytest.mark.parametrize(
    ("change", "level"),
    [
        ({"swing": 0.79}, "phases_found"),
        ({"side": 0.94}, "kicking_side"),
        ({"size": 67.1}, "boundary"),
        ({"p90": 100.1}, "boundary"),
        ({"drop": 0.11}, "mark_tolerance"),
        ({"called": 0.11}, "not_a_kick"),
        ({"angle": 10.1}, "angle"),
        ({"kicks": 0.94}, "speeds_kicks_reach_10"),
        ({"others": 0.11}, "speeds_others_stay_below_10"),
    ],
)
def test_a_value_beyond_its_level_does_not(change: dict[str, float], level: str) -> None:
    assert _met(_group(**change))[level] is False


def test_too_few_people_is_neither_met_nor_missed() -> None:
    assert _met(_group(size=None))["boundary"] is None
    assert _met(_group(swing=None))["phases_found"] is None


def test_the_kept_back_people_run_once_and_with_the_same_code_and_criteria() -> None:
    develop = {"code_sha256": "a", "criteria_sha256": "b"}
    judge.may_run("develop", {}, develop)
    judge.may_run("kept_back", {"develop": develop}, develop)
    for before, now in (
        ({}, develop),
        ({"develop": develop}, develop | {"code_sha256": "c"}),
        ({"develop": develop}, develop | {"criteria_sha256": "c"}),
        ({"develop": develop, "kept_back": {}}, develop),
    ):
        with pytest.raises(SystemExit):
            judge.may_run("kept_back", before, now)
    with pytest.raises(SystemExit):
        judge.may_run("develop", {"develop": develop, "kept_back": {}}, develop)
    with pytest.raises(SystemExit):
        judge.may_run("everybody", {}, develop)


# --- which rule finds the top of the backswing ---------------------------------------------------


def _tops(**change: Any) -> dict[str, Any]:
    at = {"side": 0.8, "front": 0.3, "error": 33.0, "harm": 0.05, "called": 0.15} | change
    return {
        "swing": {"side 30 fps": _row(at["side"]), "front 30 fps": _row(at["front"])},
        "errors_ms": {
            "side 30 fps": _errors(at["error"], None),
            "front 30 fps": _errors(None, None),
        },
        "harm": {"all": _row(at["harm"])},
        "others_no_foot_given": {
            "jump side 30 fps": {"called_a_kick": _row(at["called"]), "with_a_swing": _row(0.0)}
        },
    }


OLD_TOPS = _tops(side=0.5, called=0.1)
LEVELS = ("L1", "L2", "L3", "L4", "L5")


def test_a_rule_at_every_level_meets_it() -> None:
    levels = judge.backswing_levels(_tops(), OLD_TOPS)
    assert [levels[name] for name in LEVELS] == [True] * 5
    assert levels["points_above_version_1"]["others_no_foot_given: called_a_kick"] == 5.0


@pytest.mark.parametrize(
    ("change", "level"),
    [
        ({"side": 0.79}, "L1"),
        ({"front": 0.29}, "L2"),
        ({"error": 33.1}, "L3"),
        ({"harm": 0.051}, "L4"),
        ({"called": 0.16}, "L5"),
    ],
)
def test_a_rule_beyond_one_level_misses_that_one(change: dict[str, float], level: str) -> None:
    levels = judge.backswing_levels(_tops(**change), OLD_TOPS)
    assert [name for name in LEVELS if levels[name] is False] == [level]


def test_a_level_of_fewer_than_five_people_is_not_judged() -> None:
    nothing = _tops(side=None, front=None, error=None, harm=None, called=None)
    levels = judge.backswing_levels(nothing, OLD_TOPS)
    assert [levels[name] for name in LEVELS] == [None] * 5


def test_the_rules_are_compared_on_the_same_films_and_the_engine_is_put_back() -> None:
    own = judge.phases._marked_strike, judge.phases._bent_most
    rules = (judge.VERSION_1, "R1 deepest", judge.ENGINE)
    result = judge.compare_tops([{16: person()[16], 1: person()[1]}] * 5, rules, SMALL)
    assert (judge.phases._marked_strike, judge.phases._bent_most) == own
    assert result[judge.ENGINE] == result["R1 deepest"]  # what was chosen is what was built
    case = result["R1 deepest"]["swing"]["side 60 fps"]
    assert case == {"people": 5, "without_a_value": 0, "mean": 1.0, "median": 1.0}
    assert result["R1 deepest"]["harm"]["all"]["mean"] == 0.0
    # The deepest frame is the reference; the last one within 5 degrees comes after it.
    late = {rule: result[rule]["errors_ms"]["side 60 fps"]["median"]["median"] for rule in rules}
    assert abs(late["R1 deepest"]) < 17 < late[judge.VERSION_1]


def test_a_changed_engine_needs_the_first_group_again() -> None:
    first = {"code_sha256": "a", "criteria_sha256": "b", "phases_sha256": "c"}
    with pytest.raises(SystemExit):
        judge.may_run("kept_back", {"develop": first}, first | {"phases_sha256": "d"})


def test_the_shared_cases_tell_version_1_from_the_engine() -> None:
    told_apart = set()
    for name, pose, foot, mark, _ in motion_cases._marked_specs():
        answers = []
        for rule in (judge.VERSION_1, judge.ENGINE):
            with judge.top_rule(rule):
                answers.append(
                    analyze_clip(
                        pose, dominant_foot=foot, contact_pts_ms=mark, config=motion_cases.GUESS
                    ).phases
                )
        if answers[0] != answers[1]:
            told_apart.add(name)
    assert told_apart == {
        "foot_flies_through_the_turn",
        "foot_flies_through_the_turn_at_60_fps",
        "foot_flies_through_the_turn_without_a_mark",
        "foot_flies_mark_while_bent",
        "travels_exactly_100_ms_before_the_top",
    }


# --- every level of the register: versions 1 and 2 as they were, and the candidate ---------------

OLD_ENGINE_CLIPS: dict[str, tuple[Callable[[], Any], int]] = {
    "right kick": (lambda: synthetic.clip(synthetic.kick), 1600),
    "left kick": (lambda: synthetic.clip(synthetic.mirrored(synthetic.kick)), 1600),
    "mark elsewhere": (lambda: synthetic.clip(synthetic.kick), 300),
    "foot flies": (lambda: synthetic.clip(motion_cases.flying_turn, fps=60), 1200),
    "running": (lambda: synthetic.clip(motion_cases.running_in_place(2.0)), 900),
    "8 against 6": (lambda: synthetic.stepped(4, 3), 1000),
    "6 against 10": (lambda: synthetic.stepped(3, 5), 1000),
    "8 against 10": (lambda: synthetic.stepped(4, 5), 1000),
    "6, mark 501 ms after": (lambda: synthetic.stepped(3, 2), 1376),
}
"""A clip and its mark."""

# (leg, start of the swing or why there is none) without a foot, with the right and with the left
# one: what the phases.py of each version answered, run from Git (1: 42e3915^, 2: 0141b9e).
OLD_ENGINE_ANSWERS = {
    ("right kick", "version 1"): (
        ("right", 1433),
        ("right", 1433),
        (None, "other_leg_moves_faster"),
    ),
    ("right kick", "version 2"): (
        ("right", 1400),
        ("right", 1400),
        (None, "other_leg_moves_faster"),
    ),
    ("left kick", "version 1"): (("left", 1433), (None, "other_leg_moves_faster"), ("left", 1433)),
    ("left kick", "version 2"): (("left", 1400), (None, "other_leg_moves_faster"), ("left", 1400)),
    ("mark elsewhere", "version 1"): (
        ("right", "contact_mark_conflicts_with_motion"),
        ("right", "contact_mark_conflicts_with_motion"),
        (None, "other_leg_moves_faster"),
    ),
    ("mark elsewhere", "version 2"): (
        ("right", "contact_mark_conflicts_with_motion"),
        ("right", "contact_mark_conflicts_with_motion"),
        (None, "other_leg_moves_faster"),
    ),
    ("foot flies", "version 1"): (
        ("right", "no_backswing_observed"),
        ("right", "no_backswing_observed"),
        (None, "other_leg_moves_faster"),
    ),
    ("foot flies", "version 2"): (
        ("right", 1100),
        ("right", 1100),
        (None, "other_leg_moves_faster"),
    ),
    ("running", "version 1"): (
        (None, "kicking_side_ambiguous"),
        ("right", "multiple_actions"),
        ("left", "multiple_actions"),
    ),
    ("running", "version 2"): (
        (None, "kicking_side_ambiguous"),
        ("right", "multiple_actions"),
        ("left", "multiple_actions"),
    ),
    ("8 against 6", "version 1"): (
        (None, "kicking_side_ambiguous"),
        ("right", "contact_mark_conflicts_with_motion"),
        ("left", "contact_mark_conflicts_with_motion"),
    ),
    ("8 against 6", "version 2"): (
        (None, "kicking_side_ambiguous"),
        ("right", "contact_mark_conflicts_with_motion"),
        ("left", "contact_mark_conflicts_with_motion"),
    ),
    ("6 against 10", "version 1"): (
        ("left", "contact_mark_conflicts_with_motion"),
        (None, "other_leg_moves_faster"),
        ("left", "contact_mark_conflicts_with_motion"),
    ),
    ("6 against 10", "version 2"): (
        ("left", "contact_mark_conflicts_with_motion"),
        (None, "other_leg_moves_faster"),
        ("left", "contact_mark_conflicts_with_motion"),
    ),
    ("8 against 10", "version 1"): (
        (None, "kicking_side_ambiguous"),
        ("right", "unclear_kick_motion"),
        ("left", "contact_mark_conflicts_with_motion"),
    ),
    ("8 against 10", "version 2"): (
        (None, "kicking_side_ambiguous"),
        ("right", "unclear_kick_motion"),
        ("left", "contact_mark_conflicts_with_motion"),
    ),
    ("6, mark 501 ms after", "version 1"): (
        (None, "unclear_kick_motion"),
        ("right", "unclear_kick_motion"),
        ("left", "unclear_kick_motion"),
    ),
    ("6, mark 501 ms after", "version 2"): (
        (None, "unclear_kick_motion"),
        ("right", "unclear_kick_motion"),
        ("left", "unclear_kick_motion"),
    ),
}


@pytest.mark.parametrize(("name", "version"), OLD_ENGINE_ANSWERS)
def test_the_old_versions_answer_as_their_engines_did(name: str, version: str) -> None:
    build, mark = OLD_ENGINE_CLIPS[name]
    answers = []
    for foot in (None, "right", "left"):
        with judge.as_version(version):
            motion = judge.analyze.analyze_clip(build(), dominant_foot=foot, contact_pts_ms=mark)
        side = None if motion.kicking_side.reason else motion.kicking_side.side
        swing = next(p for p in motion.phases if p.phase_id == "swing")
        answers.append((side, swing.start_pts_ms or swing.reason))
    assert tuple(answers) == OLD_ENGINE_ANSWERS[name, version]


def test_the_engine_is_put_back_after_an_old_version() -> None:
    own = judge.analyze.kicking_side, judge.analyze.segment, judge.phases._marked_strike
    with pytest.raises(RuntimeError), judge.as_version("version 1"):
        raise RuntimeError
    assert own == (judge.analyze.kicking_side, judge.analyze.segment, judge.phases._marked_strike)


def test_the_moment_elsewhere_is_the_fastest_one_half_a_second_before_the_strike() -> None:
    """The made-up knee starts to bend at 1.0 s, faster and faster until 1.2 s, so up to half a
    second before the strike the last sample is the fastest."""
    body = judge.body_of(made_up()[0], 250.0)
    strike = judge.moments(body).strike_s
    assert 1.5 < strike < 1.7
    found = judge.fast_before(body, strike)
    assert found is not None
    assert 0.5 <= strike - found <= 0.504 + 1e-9
    assert judge.fast_before(body, 0.5) is None  # one sample is no movement


def mirrored_body(body: judge.Body) -> judge.Body:
    """The same movement in a mirror: left is right, and y goes the other way."""
    swap = {"left": "right", "right": "left"}
    across = np.array([1.0, -1.0, 1.0])
    joints = {
        f"{swap[side]}_{joint}": path * across
        for (side, joint), path in ((name.split("_"), p) for name, p in body.joints.items())
    }
    return judge.Body(
        body.rate, joints, body.pelvis_up * across, body.pelvis_front * across, body.leg
    )


@pytest.mark.parametrize("version", ["version 1", "version 2", "candidate"])
@pytest.mark.parametrize("view", ["side", "diagonal", "front"])
def test_a_left_footed_kick_gives_the_mirrored_answers(view: str, version: str) -> None:
    right = judge.body_of(made_up()[0], 250.0)
    left = mirrored_body(right)
    of_right, of_left = judge.moments(right), judge.moments(left)
    assert (of_right.side, of_left.side) == ("right", "left")
    assert of_left.strike_s == pytest.approx(of_right.strike_s)
    setting = judge.Setting(60, 1, 0.0)  # without noise, which is not mirrored
    films = [
        judge.film(body, judge.Camera.for_kick(body, truth, view), setting, 0)
        for body, truth in ((right, of_right), (left, of_left))
    ]
    swap = {"left": "right", "right": "left", None: None}
    sides = set()
    for foot in (None, "right", "left"):
        for moved in (-2, 0, 2):
            with judge.as_version(version):
                one = judge.ask(films[0], of_right.strike_s, foot, moved)
                two = judge.ask(films[1], of_left.strike_s, swap[foot], moved)
            sides.add(one.side)
            assert judge.replace(two, side=swap[two.side]) == one
    assert "right" in sides


def test_the_rows_answer_what_the_register_asks_of_every_version() -> None:
    people = [{16: person()[16], 1: person()[1]}] * 5
    rows = judge.measure_levels(people, SMALL)
    assert set(rows) == {"version 1", "version 2", "candidate"}

    def row(version: str, **case: Any) -> dict[str, Any]:
        (found,) = [r for r in rows[version] if all(r.get(k) == v for k, v in case.items())]
        return found

    clear = {"set": "kicks", "view": "side", "fps": 60, "mark": 0}
    everybody = {"people": 5, "without_a_value": 0, "mean": 1.0, "median": 1.0}
    nobody = everybody | {"mean": 0.0, "median": 0.0}
    for version in rows:
        assert row(version, **clear, foot="same")["swing"] == everybody
        assert row(version, **clear, foot="same")["clips"] == 10  # 5 people, 2 first pictures
        assert row(version, **clear, foot="same")["why_no_swing"] == {}
        calm = row(version, set="other_movements", movement="run_faster", foot="same")
        assert (calm["called_a_kick"], calm["with_a_swing"]) == (nobody, nobody)
        assert sum(calm["why_no_swing"].values()) == pytest.approx(1)
        assert row(version, set="kicks_pooled", foot="same")["clips"] == 50  # and 5 marks
        elsewhere = row(version, set="mark_elsewhere", foot="same")
        assert (elsewhere["clips"], elsewhere["called_a_kick"]["people"]) == (10, 5)
    # W36: whoever names the other foot gets no swing of an old version, and one of the candidate.
    assert row("version 2", **clear, foot="other")["swing"] == nobody
    assert row("candidate", **clear, foot="other")["swing"] == everybody
    assert row("candidate", **clear, foot="other")["side_wrong"] == nobody
    late = {v: row(v, **clear, foot="same")["error_ms"]["median"] for v in rows}
    assert late["version 2"] < 17 < late["version 1"]

    register = judge.json.loads(judge.REGISTER.read_text(encoding="utf-8"))
    report = judge.judge(
        register, rows | {"earlier_tests": {"passed": 1, "failed": 0, "changed_expectations": []}}
    )
    side_60 = [
        case
        for level in report["levels"].values()
        for case in level["cases"]
        if {"view": "side", "fps": 60}.items() <= case.get("case", {}).items()
        and case["case"].get("movement", "run_faster") == "run_faster"
    ]
    assert len(side_60) > 20
    assert "missing" not in {case["verdict"] for case in side_60}


def test_compact_json_is_the_same_json() -> None:
    value = {"a": [{"b": None, "c": "x" * 400}, {"b": 1.5, "c": "y" * 400}], "d": {}, "e": "\n"}
    assert judge.json.loads(judge.compact(value)) == value
    assert len(judge.compact(value).splitlines()) == 8
