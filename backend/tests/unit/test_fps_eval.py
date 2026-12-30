"""The Prompt 14 frame-rate experiment: its truth, its scenarios and its probes."""

import math
from itertools import pairwise

import pytest

np = pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip  # noqa: E402
from app.modules.motion.domain import Side  # noqa: E402
from app.modules.motion.reliability import probe  # noqa: E402

from tests.support import fps_eval as fe  # noqa: E402
from tests.support.pose_synthetic import kick  # noqa: E402


def test_the_continuous_truth_matches_the_boundaries_worked_out_by_hand() -> None:
    # kick(t): the knee leaves 175 by 5 degrees at 1.099 s, is within 5 of its 70 minimum until
    # 1.443 s, and the ankle is fastest at 1.600 s.
    phases = fe.continuous_truth(kick, 2.6, "right").phases
    assert phases["preparation"] == (pytest.approx(1099, abs=2), pytest.approx(1443, abs=2))
    assert phases["swing"][1] == pytest.approx(1600, abs=2)


def test_the_engine_approaches_the_continuous_truth_as_the_frame_rate_grows() -> None:
    def error(fps: float) -> float:
        clip = fe._clip(kick, 1.0, "right", fps, "test")
        truth = fe.continuous_truth(clip.motion, clip.seconds, "right")
        values = fe._values(analyze_clip(fe.build(clip), dominant_foot="right", config=fe.CONFIG))
        assert len(values) == len(truth.values) == 35
        return max(abs(v - truth.values[k]) for k, v in values.items())

    assert error(240) < error(30)
    assert error(240) < 3


@pytest.mark.parametrize(
    ("motion", "speed", "foot"),
    [(kick, 1.0, "right"), (kick, 0.85, "right"), (kick, 1.5, "left"), (fe.kick_b, 1.2, "right")],
)
def test_every_boundary_agrees_with_the_engine_at_240_fps(
    motion: fe.Motion, speed: float, foot: Side
) -> None:
    # Two pieces of code, one definition: the approach is the last run of at least 300 ms.
    clip = fe._clip(motion, speed, foot, 240, "t")
    truth = fe.continuous_truth(clip.motion, clip.seconds, foot)
    found = analyze_clip(fe.build(clip), dominant_foot=foot, config=fe.CONFIG).phases
    for phase in found:
        for measured, true in zip(
            (phase.start_pts_ms, phase.end_pts_ms), truth.phases[phase.phase_id], strict=True
        ):
            assert measured == pytest.approx(true, abs=9), phase.phase_id


def test_correlated_noise_is_the_same_signal_at_every_frame_rate() -> None:
    clips = [
        fe._clip(kick, 1.0, "right", fps, "t", noise="correlated", noise_px=5.0, seed=4)
        for fps in (30, 60)
    ]
    for t in (0, 100, 1000):
        a, b = (fe._offset(c, i, t, 5, 0) for c, i in zip(clips, (3, 6), strict=True))
        assert a == b
    assert all(abs(fe._offset(clips[0], 0, t, 5, 1)) <= 5 for t in range(0, 1000, 7))


@pytest.mark.parametrize(
    "sampling", ["light VFR", "strong VFR", "10% frames dropped", "PTS jitter"]
)
def test_uneven_sampling_keeps_time_increasing(sampling: str) -> None:
    for fps in (30, 60):
        taken, written = fe._frame_times(fe._clip(kick, 1.0, "right", fps, "t", sampling=sampling))
        for times in (taken, written):
            assert times[0] == 0
            assert all(a < b for a, b in pairwise(times))


def test_correlated_nudges_are_bounded_and_do_not_depend_on_the_frame_rate() -> None:
    fast = [round(i * 1000 / 60) for i in range(61)]
    slow = fast[::2]
    a = fe.correlated(np.zeros((61, 33, 2)), list(fast), 3.0, 1, 100)
    b = fe.correlated(np.zeros((31, 33, 2)), list(slow), 3.0, 1, 100)
    assert np.array_equal(a[::2], b)
    assert np.abs(a).max() <= 3.0
    # From one sign to the next in 100 ms: never faster than 2 x 3 / 100 px a millisecond.
    assert np.abs(np.diff(a, axis=0)).max() <= 6 / 100 * 17 + 1e-9


def test_the_experiments_v0_nudges_are_the_rules_own_probe() -> None:
    pose = fe.build(fe._clip(kick, 1.0, "right", 60, "t"))
    motion = analyze_clip(pose, dominant_foot="right", config=fe.CONFIG)
    assert fe.independent()(pose, motion) == probe(pose, motion, fe.RULES, fe.CONFIG)


def test_a_quantile_that_falls_on_a_lost_value_is_unknown() -> None:
    pose = fe.build(fe._clip(kick, 1.0, "right", 30, "t"))
    motion = analyze_clip(pose, dominant_foot="right", config=fe.CONFIG)
    key, value = next(iter(fe._values(motion).items()))
    measured = [{key: value + 1.0}, {key: value + 2.0}, {key: None}, {key: None}]
    assert fe._worst(motion, measured, 0.5)[key] == pytest.approx(2.0)
    assert fe._worst(motion, measured, 0.75)[key] is None


def test_a_wrong_angle_and_a_value_without_truth_count_as_wrong() -> None:
    truth = fe.Truth({}, {"swing": (100, 200)}, 1.0)
    near, far, none = (("m", "swing", s) for s in ("a", "b", "c"))
    row = {
        "kept": {near, far, none},
        "errors": {near: 1.0, far: 20.0},
        "values": {near: 0.0, far: 0.0, none: 0.0},
        "observations": 5,
        "phases": {"swing": (110, 190)},
        "truth": truth,
        "ms": 0.0,
    }
    total = fe.tally([row])
    assert (total.right_kept, total.wrong_kept, total.without_truth_kept) == (1, 2, 1)
    assert total.boundary_ms == [10.0, 10.0]
    assert not math.isnan(total.summary()["error_degrees"]["mean"])


def test_two_models_are_compared_at_the_frames_both_measured() -> None:
    plain = fe.build(fe._clip(kick, 1.0, "right", 60, "t"))
    wrong = fe.build(fe._clip(kick, 1.0, "right", 60, "t", event="one outlier"))
    methods: dict[str, fe.Shifter | None] = {"v0": None}

    same = fe.compare_models(plain, plain, "right", methods)
    other = fe.compare_models(plain, wrong, "right", methods)

    assert {d["degrees"] for d in same["difference_at_the_frames_both_measured"]} == {0.0}
    # The outlier moves the ankle 120 px right and 120 px up in one frame of the swing.
    moved = [f for f in other["frames"] if f["distance_torso"]["ankle"]]
    assert len(moved) == 1
    assert moved[0]["distance_torso"]["ankle"] == pytest.approx(
        math.hypot(120, 120) / 150, abs=0.02
    )
    assert [d["degrees"] > 5 for d in other["difference_at_the_frames_both_measured"]].count(
        True
    ) == 1


def test_the_nudges_push_the_run_up_under_its_limit_only_where_the_sum_says_so() -> None:
    # The run-up moves at 2 torso lengths a second, the limit is 1, and a nudge that flips
    # between two frames is worth 0.04 x fps: 2.4 at 60 fps (2 - 2.4 = 0.4 < 1), 4.8 at 120.
    slow = {fps: fe._run_up(fe._clip(kick, 1.0, "right", fps, "t")) for fps in (60, 120)}
    assert slow[60]["true_hip_speed"] == pytest.approx(2.0, abs=0.02)
    assert slow[60]["frames_under_limit_percent"] > 3
    assert slow[60]["approach_lost_in_24_patterns"] > 0
    assert slow[120]["frames_under_limit_percent"] == 0
    assert slow[120]["approach_lost_in_24_patterns"] == 0
