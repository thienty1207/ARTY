"""Properties of the motion engine over many seeded synthetic clips (S003-T01, S003-T02).

The same properties are checked in Dart by frontend/test/motion/motion_properties_test.dart.
They say what must hold between two runs, never what one run must give. Fixed seeds: a failure
names its seed and repeats. Synthetic geometry only; nothing here is about model accuracy.
"""

import json
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.manifest_input import parse_manifest
from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.analysis.session import Adapters, analyze_session
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion
from app.modules.motion.geometry import pixel_points
from app.modules.motion.metrics import ANGLES, TRUNK_LANDMARKS, TRUNK_LEAN
from app.modules.pose.adapters.fake import FakeEstimator, FakeFrameSource
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX
from app.modules.pose.ports import AnalysisCancelled, InputError

from tests.support import pose_synthetic as synthetic
from tests.support.pose_synthetic import Body, landmarks, sequence
from tests.unit import test_analysis_session as gates

SEEDS = range(20)
# S003-T01. Both runs keep five decimals of a normalised point: up to 0.02 px in a 4000 px frame,
# under 0.1 degree on the shortest arm used here (about 30 px).
SAME_DEGREES = 0.1
NAMES = [
    f"{side}_{joint}"
    for side in ("left", "right")
    for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
]
Frames = list[tuple[Body, tuple[str, ...], int]]  # points, hidden names, people


def _frames(rng: random.Random, *, spread: float = 0.0) -> tuple[Frames, list[int]]:
    """A synthetic shot, walk or stand with a few hidden joints; ``spread`` parts the two sides,
    as for a person who faces the camera."""
    motion = rng.choice([synthetic.kick, synthetic.kick, synthetic.walking, synthetic.standing])
    fps = rng.choice([24.0, 30.0, 60.0])
    times = [round(i * 1000 / fps) for i in range(int(2.4 * fps))]
    frames: Frames = []
    for t in times:
        body = {
            name: (x + (-spread if name.startswith("right") else spread), y)
            for name, (x, y) in motion(t / 1000).items()
        }
        hidden = tuple(name for name in NAMES if rng.random() < 0.02)
        frames.append((body, hidden, 1))
    return frames, times


def _random_body(rng: random.Random) -> Body:
    """Joints anywhere in the picture, none closer than 40 px: rounding cannot turn an arm."""
    body: Body = {}
    while len(body) < len(NAMES):
        x, y = rng.uniform(60, 1200), rng.uniform(60, 660)
        if all((x - a) ** 2 + (y - b) ** 2 >= 1600 for a, b in body.values()):
            body[NAMES[len(body)]] = (x, y)
    return body


def _random_frames(rng: random.Random, count: int = 8) -> tuple[Frames, list[int]]:
    frames: Frames = [(_random_body(rng), (), 1) for _ in range(count)]
    return frames, [i * 40 for i in range(count)]


def _sequence(
    frames: Frames,
    times: Sequence[int],
    width: int = 1280,
    height: int = 720,
    clip_id: str = "clip-property",
) -> PoseSequence:
    bodies = [
        [landmarks(body, width, height, hidden=hidden)] * people for body, hidden, people in frames
    ]
    return sequence(bodies, times, width=width, height=height, clip_id=clip_id)


def _moved(rng: random.Random, frames: Frames) -> tuple[Frames, int, int]:
    """The same pixels shifted and uniformly scaled, in a frame of another size and shape."""
    scale = rng.uniform(0.6, 1.8)
    width, height = rng.randint(2400, 4000), rng.randint(1400, 3000)
    points = [point for body, _, _ in frames for point in body.values()]
    low = [min(p[axis] for p in points) * scale for axis in (0, 1)]
    high = [max(p[axis] for p in points) * scale for axis in (0, 1)]
    dx = rng.uniform(-low[0], width - high[0])
    dy = rng.uniform(-low[1], height - high[1])
    moved: Frames = [
        ({n: (x * scale + dx, y * scale + dy) for n, (x, y) in body.items()}, hidden, people)
        for body, hidden, people in frames
    ]
    return moved, width, height


def _series(motion: ClipMotion) -> dict[str, list[float | None]]:
    return {series.metric_id: series.values for series in motion.series}


def _close(one: Sequence[float | None], other: Sequence[float | None]) -> bool:
    return len(one) == len(other) and all(
        (a is None) == (b is None) and (a is None or abs(a - b) <= SAME_DEGREES)  # type: ignore[operator]
        for a, b in zip(one, other, strict=True)
    )


def _summaries(motion: ClipMotion) -> dict[tuple[str, str | None, str], Any]:
    return {(o.metric_id, o.phase_id, o.statistic): o for o in motion.observations}


@pytest.mark.parametrize("seed", SEEDS)
def test_shift_and_uniform_scale_change_no_angle_and_no_phase(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311 - a repeatable case, not a secret
    frames, times = _random_frames(rng) if seed % 4 == 0 else _frames(rng)
    moved, width, height = _moved(rng, frames)
    mark = rng.choice([None, times[len(times) // 2]])

    one = analyze_clip(_sequence(frames, times), dominant_foot="right", contact_pts_ms=mark)
    other = analyze_clip(
        _sequence(moved, times, width, height), dominant_foot="right", contact_pts_ms=mark
    )

    for metric_id, values in _series(one).items():
        assert _close(values, _series(other)[metric_id]), metric_id
    assert one.phases == other.phases
    assert one.kicking_side == other.kicking_side


@pytest.mark.parametrize("seed", SEEDS)
def test_display_pixels_and_normalised_points_go_there_and_back(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    width, height = rng.randint(100, 4000), rng.randint(100, 4000)
    # Some points are outside the picture: those must stay missing, not be pulled inside.
    pixels = {  # the sequence keeps five decimals of a normalised point
        name: (rng.uniform(-0.2, 1.2) * width, rng.uniform(-0.2, 1.2) * height) for name in NAMES
    }
    seq = sequence([[landmarks(pixels, width, height)]], [0], width=width, height=height)

    points = pixel_points(seq)

    for name, (x, y) in pixels.items():
        got = points[0, INDEX[name]]
        inside = -0.02 <= x / width <= 1.02 and -0.02 <= y / height <= 1.02
        if inside:
            assert got[0] == pytest.approx(x, abs=width * 6e-6), name
            assert got[1] == pytest.approx(y, abs=height * 6e-6), name
        else:
            assert not (got == got).any(), name  # both NaN


def _mirrored(frames: Frames, width: int = 1280) -> Frames:
    """The picture flipped left to right: the model then names each side by the other name."""

    def other(name: str) -> str:
        side, joint = name.split("_", 1)
        return f"{'right' if side == 'left' else 'left'}_{joint}"

    return [
        (
            {other(n): (width - x, y) for n, (x, y) in body.items()},
            tuple(other(n) for n in hidden),
            people,
        )
        for body, hidden, people in frames
    ]


def _swapped(name: str | None) -> str | None:
    if name is None:
        return None
    if name.startswith("left"):
        return "right" + name.removeprefix("left")
    return "left" + name.removeprefix("right") if name.startswith("right") else name


@pytest.mark.parametrize("seed", SEEDS)
def test_mirroring_swaps_left_and_right_and_nothing_else(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    spread = rng.choice([0.0, 40.0])
    frames, times = _random_frames(rng) if seed % 4 == 0 else _frames(rng, spread=spread)
    foot = rng.choice([None, "left", "right"])

    one = analyze_clip(_sequence(frames, times), dominant_foot=foot)
    other = analyze_clip(_sequence(_mirrored(frames), times), dominant_foot=_swapped(foot))  # type: ignore[arg-type]

    mirrored = _series(other)
    for metric_id, values in _series(one).items():
        if metric_id == TRUNK_LEAN:  # + leans to the right of the picture
            values = [None if v is None else -v for v in values]
        assert _close(values, mirrored[str(_swapped(metric_id))]), metric_id
    assert one.phases == other.phases
    side, flipped = one.kicking_side, other.kicking_side
    assert flipped.side == _swapped(side.side)
    assert flipped.image_side == _swapped(side.image_side)
    assert (flipped.source, flipped.reason) == (side.source, side.reason)


def _collapse(rng: random.Random, frames: Frames) -> tuple[Frames, list[set[str]]]:
    """Some points fall on others; per frame, the metrics that have no direction left."""
    result: Frames = []
    gone: list[set[str]] = []
    for body, hidden, people in frames:
        body = dict(body)
        for metric in ANGLES:
            if rng.random() < 0.25:
                a, vertex, c = metric.points
                body[rng.choice([a, c])] = body[vertex]
        if rng.random() < 0.25:
            for side in ("left", "right"):
                body[f"{side}_shoulder"] = body[f"{side}_hip"]
        none = {
            metric.metric_id
            for metric in ANGLES
            if body[metric.points[0]] == body[metric.points[1]]
            or body[metric.points[2]] == body[metric.points[1]]
        }
        left_s, right_s, left_h, right_h = (body[name] for name in TRUNK_LANDMARKS)
        if all(left_s[axis] + right_s[axis] == left_h[axis] + right_h[axis] for axis in (0, 1)):
            none.add(TRUNK_LEAN)
        result.append((body, hidden, people))
        gone.append(none)
    return result, gone


@pytest.mark.parametrize("seed", SEEDS)
def test_points_without_a_direction_give_null_never_a_number(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    frames, times = _random_frames(rng, count=rng.randint(1, 6))
    collapsed, gone = _collapse(rng, frames)

    motion = analyze_clip(
        _sequence(collapsed, times), dominant_foot="right", contact_pts_ms=times[0]
    )

    for metric_id, values in _series(motion).items():
        assert [v is None for v in values] == [metric_id in none for none in gone], metric_id
    for (metric_id, _, statistic), o in _summaries(motion).items():
        usable = [metric_id not in none for none in gone]
        if statistic == "at_mark":
            assert (o.value is None) == (not usable[0]), metric_id
        elif o.phase_id is None:
            assert (o.coverage.numerator, o.coverage.denominator) == (sum(usable), len(usable))
            assert (o.value is None) == (sum(usable) * 2 < len(usable)), metric_id
        assert (o.value is None) == (o.validity == "unknown")


def _less(rng: random.Random, frames: Frames) -> Frames:
    """The same clip with more joints hidden and some frames without a pose."""
    share = rng.choice([0.05, 0.3, 0.8, 1.0])
    return [
        (
            body,
            tuple(set(hidden) | {n for n in NAMES if rng.random() < share}),
            0 if rng.random() < share / 4 else people,
        )
        for body, hidden, people in frames
    ]


@pytest.mark.parametrize("seed", SEEDS)
def test_removing_evidence_never_raises_coverage(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    frames, times = _frames(rng)
    mark = times[len(times) // 2]
    one = _sequence(frames, times)
    for _ in range(3):
        frames = _less(rng, frames)
        other = _sequence(frames, times)
        before = analyze_clip(one, dominant_foot="right", contact_pts_ms=mark)
        after = analyze_clip(other, dominant_foot="right", contact_pts_ms=mark)

        assert (other.coverage.pose_ratio or 0) <= (one.coverage.pose_ratio or 0)
        for metric_id, values in _series(before).items():
            for index, value in enumerate(_series(after)[metric_id]):
                assert value is None or value == values[index], (metric_id, index)
        later = _summaries(after)
        for key, o in _summaries(before).items():
            if o.phase_id is not None:
                continue  # less evidence may move a phase: its frames are then other frames
            assert later[key].coverage.numerator <= o.coverage.numerator, key
            if o.statistic == "median":
                assert later[key].coverage.denominator == o.coverage.denominator, key
                assert later[key].coverage.ratio <= o.coverage.ratio, key  # type: ignore[operator]
        one = other


def _adapters(personal: Frames, reference: Frames, times: Sequence[int]) -> Adapters:
    queue = [personal, reference]

    def create() -> FakeEstimator:
        frames = queue.pop(0)
        return FakeEstimator(
            lambda i: [landmarks(frames[i][0], 1280, 720, hidden=frames[i][1])] * frames[i][2]
        )

    def open_source(_path: Path) -> FakeFrameSource:
        return FakeFrameSource(list(times), width=1280, height=720, facts=gates.FACTS)

    return Adapters(open_source=open_source, create_estimator=create, source_kind="fake")


@pytest.mark.parametrize("seed", range(8))
def test_the_reference_clip_never_changes_the_personal_result(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    manifest = parse_manifest(json.dumps(gates._manifest()))
    times = [0, 40, 80, 120, 160, 200, 240, 280]
    personal = _random_frames(rng)[0]
    references = [
        _random_frames(rng)[0],
        _less(rng, _random_frames(rng)[0]),
        [({}, (), 0)] * len(times),  # nobody
        [(body, hidden, 2) for body, hidden, _ in personal],  # a crowd
    ]

    results = []
    for reference in references:
        result, _ = analyze_session(
            manifest, gates.FILES, _adapters(personal, reference, times), contacts={}
        )
        results.append(result.clips[0])

    for other in results[1:]:
        assert other == results[0]


@pytest.mark.parametrize("seed", SEEDS)
def test_after_cancel_or_error_the_next_clip_gets_its_own_result(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    frames, times = _frames(rng)
    following = _sequence(*_frames(rng), clip_id="clip-following")
    broken = _sequence(frames, times)
    clean = analyze_clip(following, dominant_foot=None)

    at, asked = rng.randint(1, 5), []

    def cancel() -> bool:
        asked.append(1)
        return len(asked) == at

    with pytest.raises(AnalysisCancelled):
        analyze_clip(broken, dominant_foot="left", should_cancel=cancel)
    assert analyze_clip(following, dominant_foot=None) == clean

    with pytest.raises(InputError):
        analyze_clip(broken, dominant_foot="left", contact_pts_ms=broken.duration_ms + 1)
    assert analyze_clip(following, dominant_foot=None) == clean


def _document(rng: random.Random) -> tuple[dict[str, Any], PoseSequence]:
    frames, times = _frames(rng)
    seq = _sequence(frames, times)
    motion = analyze_clip(seq, dominant_foot="right", contact_pts_ms=times[len(times) // 2])
    result = PoseMotionResult(session_id=None, clips=[ClipAnalysis(pose=seq, motion=motion)])
    return result.model_dump(mode="json"), seq


def _unordered(items: list[Any]) -> list[str]:
    return sorted(json.dumps(item, sort_keys=True) for item in items)


@pytest.mark.parametrize("seed", range(10))
def test_the_order_of_observations_and_series_does_not_matter_to_the_reader(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    document, _ = _document(rng)
    motion = document["clips"][0]["motion"]
    before = {name: _unordered(motion[name]) for name in ("observations", "series")}
    rng.shuffle(motion["observations"])
    rng.shuffle(motion["series"])

    read = PoseMotionResult.model_validate(document).model_dump(mode="json")

    for name, items in before.items():
        assert _unordered(read["clips"][0]["motion"][name]) == items
    # A value the series does not support is found wherever it stands in the list.
    measured = [o for o in motion["observations"] if o["value"] is not None]
    one = rng.choice(measured)
    one["value"] += -1.0 if one["value"] > 90 else 1.0
    with pytest.raises(ValueError, match="value_mismatch"):
        PoseMotionResult.model_validate(document)


@pytest.mark.parametrize("seed", range(10))
def test_frames_in_any_other_order_are_refused(seed: int) -> None:
    rng = random.Random(seed)  # noqa: S311
    frames, times = _random_frames(rng, count=6)
    document = _sequence(frames, times).model_dump(mode="json")
    first, second = rng.sample(range(6), 2)
    rows = document["frames"]
    rows[first], rows[second] = rows[second], rows[first]
    with pytest.raises(ValueError, match="frame"):
        PoseSequence.model_validate(document)
