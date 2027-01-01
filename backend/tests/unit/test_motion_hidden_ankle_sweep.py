"""W40 as a grid: the shot right after a swinging step of the other leg, cut off shortly after the
strike, with the kicking ankle out of sight for every run of up to 12 of its last pictures. ARTY may
refuse; it may never name the leg that only stepped. A rule that takes an unseen ankle for a still
one names it in more than thirty of these clips per case. Steps faster than this are W45.
"""

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip

from tests.support import pose_synthetic as s
from tests.support.motion_cases import kick_after_a_step_of_the_other_leg as step

FPS = 30
STRIKE_MS = 1600  # the foot of the shot, the right one, is fastest about here


@pytest.mark.parametrize("end_ms", [1650, 1800])
@pytest.mark.parametrize("gap_ms", [200, 400])
def test_losing_the_kicking_ankle_at_the_end_never_names_the_stepping_leg(
    gap_ms: int, end_ms: int
) -> None:
    body = step(gap_ms, swing_deg=65)
    times = [round(i * 1000 / FPS) for i in range(end_ms * FPS // 1000 + 1)]
    mark = min(times, key=lambda t: abs(t - STRIKE_MS))
    for first in range(len(times) - 14, len(times)):
        for length in range(1, 13):
            lost = range(first, first + length)
            got = analyze_clip(
                s.clip(
                    body,
                    pts_ms=times,
                    hidden=lambda i, lost=lost: ("right_ankle",) if i in lost else (),
                ),
                dominant_foot=None,
                contact_pts_ms=mark,
            )
            side = got.kicking_side.side
            assert side != "left", (first, length, got.contact)
            assert side is not None or got.kicking_side.reason, (first, length)


@pytest.mark.parametrize(
    "gone",
    [
        (),
        pytest.param(
            (400, 440),
            marks=pytest.mark.xfail(
                strict=True,
                reason="W45, open: less than 100 ms out of sight counts as seen, and a kick beside "
                "a step as fast as itself fits into it. Refusing every ankle lost for a picture "
                "or two would refuse ordinary kicks too",
            ),
        ),
    ],
)
def test_a_step_as_fast_as_the_kick_is_never_the_kick(gone: tuple[int, ...]) -> None:
    """The left leg kicks within 0.1 s of a right step of 90 degrees, 25 pictures a second."""
    body, times = s.mirrored(step(100, swing_deg=90)), list(range(0, 441, 40))
    got = analyze_clip(
        s.clip(
            lambda t: body(t + 1.1083191340463983),
            pts_ms=times,
            hidden=lambda i: ("left_ankle",) if times[i] in gone else (),
        ),
        dominant_foot=None,
        contact_pts_ms=360,
    )
    assert got.kicking_side.side is None, got.kicking_side.side
