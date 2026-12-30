"""P17-QA-6: marks on the wrong movement, and a shallow knee bend. The truth of every clip is how it
is built."""

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, PhaseInterval

from tests.support import pose_synthetic as synthetic
from tests.support.pose_synthetic import Body, side_view, smooth

PTS = [round(i * 1000 / 60) for i in range(150)]


def _shallow(t: float) -> Body:
    """One kick, knee bend 175 to 135 degrees; the bend starts at 1.0 s, the top is at 1.388 s."""
    thigh = -34 * smooth(t, 1.0, 1.388) + 110 * smooth(t, 1.388, 1.72)
    knee = 175 - 40 * smooth(t, 1.0, 1.388) + 35 * smooth(t, 1.388, 1.62)
    return side_view(400, (thigh, knee), (0.0, 175.0))


def _phase(motion: ClipMotion, name: str) -> PhaseInterval:
    return next(p for p in motion.phases if p.phase_id == name)


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="known limit: a bend of 40 degrees seen from 60 degrees starts within the tolerance",
)
def test_the_preparation_of_a_shallow_bend_seen_from_60_degrees_starts_with_the_bend() -> None:
    pose = synthetic.clip(synthetic.turned(_shallow, 60), pts_ms=PTS)
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=1588)
    start = _phase(motion, "preparation").start_pts_ms
    assert start is None or abs(start - 1000) <= 100, start


STEPS = (  # start_s, period, leg, thigh back, thigh forward, knee
    (0.300, 0.362, "right", 27.2, 42.2, 130),
    (0.662, 0.362, "left", 18.7, 41.3, 130),
    (1.024, 0.362, "right", 8.8, 14.2, 130),
    (1.385, 0.362, "left", 17.5, 14.3, 130),
)


def _four_steps(t: float) -> Body:
    """The kick: the bend starts at 1.747 s, the top is at 1.950 s."""
    legs: dict[str, list[float]] = {"right": [0.0, 175.0], "left": [0.0, 175.0]}
    for s, p, leg, back, fwd, knee in STEPS:
        u = (t - s) / p
        if 0 <= u <= 1:
            legs[leg][0] += -back * smooth(u, 0, 0.25) + (back + fwd) * smooth(u, 0.25, 0.7)
            legs[leg][0] -= fwd * smooth(u, 0.7, 1.0)
            legs[leg][1] -= (175 - knee) * (smooth(u, 0.0, 0.35) - smooth(u, 0.35, 0.75))
    legs["right"][0] += -32.9 * smooth(t, 1.747, 1.95) + 110.7 * smooth(t, 1.95, 2.226)
    legs["right"][0] -= 46.7 * smooth(t, 2.326, 2.826)
    legs["right"][1] += -40 * smooth(t, 1.747, 1.95) + 35 * smooth(t, 1.95, 2.143)
    x = 220 + 250 * min(t, 1.747) + 80 * smooth(t, 1.747, 2.05)
    return side_view(x, (legs["right"][0], legs["right"][1]), (legs["left"][0], legs["left"][1]))


@pytest.mark.parametrize("seed", [94210, 1, 2, 3])
def test_a_mark_on_a_run_up_step_gives_no_follow_through_that_holds_the_kick(seed: int) -> None:
    pts = [round(i * 1000 / 60) for i in range(int(2.826 * 60) + 1)]
    pose = synthetic.noisy(
        synthetic.clip(synthetic.turned(_four_steps, 60), pts_ms=pts), seed, 4.95
    )
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=1550)
    follow = _phase(motion, "follow_through")
    assert follow.end_pts_ms is None or follow.end_pts_ms <= 1950, (
        _phase(motion, "swing").start_pts_ms,
        follow.end_pts_ms,
    )


def test_the_follow_through_of_a_marked_run_up_step_ends_before_the_kick() -> None:
    motion = analyze_clip(
        synthetic.clip(synthetic.quick_step_then_kick, pts_ms=PTS[:125]),
        dominant_foot="right",
        contact_pts_ms=846,  # on the right leg's run-up step
    )
    follow = _phase(motion, "follow_through")
    assert follow.end_pts_ms is None or follow.end_pts_ms <= 1352, (  # 1352: the kick's contact
        {p.phase_id: (p.start_pts_ms, p.end_pts_ms, p.reason) for p in motion.phases}
    )


def test_the_mark_on_the_kick_after_a_quick_step_gives_the_kick() -> None:
    motion = analyze_clip(
        synthetic.clip(synthetic.quick_step_then_kick, pts_ms=PTS[:125]),
        dominant_foot="right",
        contact_pts_ms=1352,
    )
    swing, follow = _phase(motion, "swing"), _phase(motion, "follow_through")
    assert swing.start_pts_ms is not None and abs(swing.start_pts_ms - 1202) <= 50
    assert (swing.end_pts_ms, follow.start_pts_ms) == (1352, 1352)


@pytest.mark.parametrize(("hidden", "seen"), [(range(0), True), (range(29, 34), False)])
def test_a_bend_that_starts_out_of_sight_has_no_start(hidden: range, seen: bool) -> None:
    """30 frames a second: the knee starts to bend at about frame 31. Its first bent frame in sight
    is no start of the bend."""
    pose = synthetic.clip(synthetic.kick, hidden=lambda i: ("right_knee",) if i in hidden else ())
    motion = analyze_clip(pose, dominant_foot="right", contact_pts_ms=1600)
    assert (_phase(motion, "preparation").status == "observed") is seen
    assert _phase(motion, "swing").status == "observed"
