"""The experimental landmark stabilisers keep what they must (Prompt 13), on synthetic skeletons."""

from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.geometry import np, pixel_points
from app.modules.motion.stabilize import Stabilizer, stabilize
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import RawLandmark

from tests.support.pose_synthetic import Body, clip, kick, landmarks, sequence, standing

ALL = [
    Stabilizer("median"),
    Stabilizer("hampel", window=5),
    Stabilizer("ema"),
    Stabilizer("one_euro"),
]
ANKLE = INDEX["right_ankle"]


def _moved(frames: dict[int, float], motion: Any = standing) -> PoseSequence:
    """A still person whose right ankle is shifted sideways by ``frames[i]`` pixels on frame i."""
    times = [round(i * 1000 / 30) for i in range(20)]
    bodies: list[list[list[RawLandmark]]] = []
    for i, t in enumerate(times):
        body: Body = motion(t / 1000)
        x, y = body["right_ankle"]
        body["right_ankle"] = (x + frames.get(i, 0.0), y)
        bodies.append([landmarks(body, 1280, 720)])
    return sequence(bodies, times)


def _ankle_x(pose: PoseSequence) -> list[float]:
    return pixel_points(pose)[:, ANKLE, 0].tolist()


@pytest.mark.parametrize("stabilizer", ALL, ids=lambda s: s.method)
def test_only_the_positions_of_usable_landmarks_change(stabilizer: Stabilizer) -> None:
    pose = clip(kick, hidden=lambda i: ("right_ankle",) if i % 7 == 0 else ())
    result = stabilize(pose, stabilizer)
    for before, after in zip(pose.frames, result.frames, strict=True):
        assert (after.index, after.pts_ms, after.status, after.unusable) == (
            before.index,
            before.pts_ms,
            before.status,
            before.unusable,
        )
        assert before.landmarks is not None and after.landmarks is not None
        unusable = {i for indexes in (before.unusable or {}).values() for i in indexes}
        for joint, (a, b) in enumerate(zip(before.landmarks, after.landmarks, strict=True)):
            assert a[2:] == b[2:]
            if joint in unusable:
                assert a == b
    assert result.coverage == pose.coverage


@pytest.mark.parametrize("stabilizer", ALL, ids=lambda s: s.method)
def test_a_still_point_stays_where_it_is(stabilizer: Stabilizer) -> None:
    pose = clip(standing, seconds=1.0)
    moved = np.abs(pixel_points(stabilize(pose, stabilizer)) - pixel_points(pose))
    assert float(np.nanmax(moved)) < 1e-6


@pytest.mark.parametrize("method", ["median", "hampel"])
def test_a_one_frame_jump_is_removed(method: Any) -> None:
    pose = _moved({10: 300.0})
    result = stabilize(pose, Stabilizer(method, window=5))
    assert _ankle_x(result)[10] == pytest.approx(_ankle_x(pose)[9])


def test_hampel_keeps_a_real_move_that_stays() -> None:
    pose = _moved({i: 300.0 for i in range(10, 20)})
    result = stabilize(pose, Stabilizer("hampel", window=5))
    assert _ankle_x(result) == pytest.approx(_ankle_x(pose))


@pytest.mark.parametrize("method", ["ema", "one_euro"])
def test_causal_methods_do_not_look_ahead(method: Any) -> None:
    early = stabilize(_moved({}), Stabilizer(method))
    late = stabilize(_moved({15: 300.0}), Stabilizer(method))
    assert _ankle_x(early)[:15] == pytest.approx(_ankle_x(late)[:15])


@pytest.mark.parametrize("stabilizer", ALL, ids=lambda s: s.method)
def test_nothing_is_filtered_across_a_crowded_frame(stabilizer: Stabilizer) -> None:
    times = [round(i * 1000 / 30) for i in range(20)]
    bodies: list[list[list[RawLandmark]]] = []
    for i, _ in enumerate(times):
        body = standing(0)
        if i >= 11:  # the model now follows the other person, somewhere else
            x, y = body["right_ankle"]
            body["right_ankle"] = (x + 300, y)
        person = landmarks(body, 1280, 720)
        bodies.append([person, person] if i == 10 else [person])
    pose = sequence(bodies, times)
    result = stabilize(pose, stabilizer)
    assert _ankle_x(result)[11] == pytest.approx(_ankle_x(pose)[11])


@pytest.mark.parametrize("stabilizer", ALL, ids=lambda s: s.method)
def test_nothing_is_filtered_across_a_long_gap(stabilizer: Stabilizer) -> None:
    times = [round(i * 1000 / 30) for i in range(10)] + [1_000 + i * 33 for i in range(10)]
    bodies: list[list[list[RawLandmark]]] = []
    for i, _ in enumerate(times):
        body = standing(0)
        if i >= 10:
            x, y = body["right_ankle"]
            body["right_ankle"] = (x + 300, y)
        bodies.append([landmarks(body, 1280, 720)])
    pose = sequence(bodies, times)
    result = stabilize(pose, stabilizer)
    assert _ankle_x(result)[10] == pytest.approx(_ankle_x(pose)[10])
