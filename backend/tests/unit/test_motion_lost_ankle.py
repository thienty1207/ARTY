"""W40, W41: an ankle that is lost from sight when it could have struck is no evidence for the other
leg, and a few lost pictures of the standing leg do not cost the kick. Synthetic poses only.

The expected answers come from the movements themselves: who made the body knows which leg struck,
when, and how far the foot went."""

from collections.abc import Sequence
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import KickingSide
from app.modules.pose.domain import PoseSequence

from tests.support import pose_synthetic as synthetic
from tests.support.motion_cases import kick_after_a_step_of_the_other_leg

STRIKE_MS = 1600  # the right foot of ``synthetic.kick`` is fastest there


def at_rate(fps: float, until_ms: int) -> list[int]:
    times = (round(i * 1000 / fps) for i in range(1000))
    return [t for t in times if t <= until_ms]


def without(motion: Any, times: Sequence[int], joint: str, lost: Sequence[int]) -> PoseSequence:
    return synthetic.clip(
        motion, pts_ms=list(times), hidden=lambda i: (joint,) if times[i] in lost else ()
    )


def leg(sequence: PoseSequence, mark: int = STRIKE_MS) -> KickingSide:
    return analyze_clip(sequence, dominant_foot=None, contact_pts_ms=mark).kicking_side


@pytest.mark.parametrize("fps", [24, 30, 60])
def test_one_lost_picture_of_the_standing_ankle_never_costs_the_kick(fps: int) -> None:
    times = at_rate(fps, 2000)
    for lost in times:
        if abs(lost - STRIKE_MS) <= 540:
            assert leg(without(synthetic.kick, times, "left_ankle", [lost])).side == "right", lost


@pytest.mark.parametrize(
    ("lost", "side", "reason"),
    [
        (4, "right", None),  # last seen 80 ms before the clip ends
        (5, None, "leg_not_seen_near_mark"),  # 100 ms: time enough for a burst
    ],
)
def test_an_ankle_that_does_not_come_back_hides_a_strike_after_100_ms(
    lost: int, side: str | None, reason: str | None
) -> None:
    times = at_rate(50, 2000)
    found = leg(without(synthetic.kick, times, "left_ankle", times[-lost:]))
    assert (found.side, found.reason) == (side, reason)


def test_an_ankle_lost_since_the_start_of_the_clip_hides_a_strike_too() -> None:
    times = at_rate(50, 2000)
    late = [t for t in times if t >= 1300]
    clip = synthetic.clip(
        lambda t: synthetic.kick(t + 1.3),
        pts_ms=[t - 1300 for t in late],
        hidden=lambda i: ("left_ankle",) if i < 5 else (),
    )
    found = leg(clip, mark=STRIKE_MS - 1300)
    assert (found.side, found.reason) == (None, "leg_not_seen_near_mark")


def test_an_ankle_that_comes_back_elsewhere_was_fast_meanwhile() -> None:
    """The left leg takes its step 400 ms before the right one strikes, at about 12.7 torso lengths
    a second. The right ankle is lost for the three pictures of its strike; meanwhile it went from
    (-0.8, 0.8) to (0.7, 1.2) torso lengths from the hip: 1.5 in 133 ms, 11.5 a second. What is
    seen of it, its backswing, is slower than 8, and 12.7 is more than 1.5 times that."""
    step = kick_after_a_step_of_the_other_leg(400, swing_deg=70)
    clip = without(step, at_rate(30, 2300), "right_ankle", [1567, 1600, 1633])
    found = leg(clip, mark=1200)
    assert (found.side, found.reason) == (None, "kicking_side_ambiguous")


def test_a_swing_that_nobody_saw_is_not_called_no_kick() -> None:
    """The leg stands, swings forward by 70 degrees in 150 ms and stays there. The ankle is lost for
    those pictures only, so no speed is known; the foot is more than 1.5 torso lengths further."""

    def swing(t: float) -> synthetic.Body:
        return synthetic.side_view(200, (70 * synthetic.smooth(t, 1.0, 1.15), 176.0), (0.0, 176.0))

    times = at_rate(30, 2000)
    lost = [t for t in times if 1000 < t < 1150]
    found = leg(without(swing, times, "right_ankle", lost), mark=1100)
    assert (found.side, found.reason) == (None, "leg_not_seen_near_mark")


def test_a_strike_between_two_pictures_does_not_name_the_step_leg() -> None:
    """No picture between 1533 and 1900 ms, and the step at about 1200 ms is compared until 1700 ms.
    The right foot was behind the body and is 1.4 torso lengths in front of it afterwards."""
    step = kick_after_a_step_of_the_other_leg(400, swing_deg=70)
    times = [t for t in at_rate(30, 2300) if not 1533 < t < 1900]
    assert leg(synthetic.clip(step, pts_ms=times), mark=1200).side != "left"


def test_an_ankle_lost_for_longer_may_have_struck_and_come_back() -> None:
    """The left ankle is lost from 1950 to 2250 ms; the strike is compared until about 2100 ms."""
    times = at_rate(50, 2400)
    lost = [t for t in times if 1950 < t < 2250]
    found = leg(without(synthetic.kick, times, "left_ankle", lost))
    assert (found.side, found.reason) == (None, "leg_not_seen_near_mark")
