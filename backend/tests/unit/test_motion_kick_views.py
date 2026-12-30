"""P17-01 and P17-12: kick phases for a kick filmed from any side, checked on invented players.

The expected answers come from how each movement is built, never from the engine:

* a clip with no kick has no preparation, swing or follow-through (only an ankle faster than 6
  torso lengths a second near a mark that the user set may give them);
* a kick with a mark has a swing from the top of its backswing (within 100 ms) to the mark, or an
  unknown swing with a reason.

The tests marked ``xfail(strict=True)`` are defects found by QA. When one is fixed, its mark fails
the run and must be removed. ``frontend/test/motion/motion_kick_views_test.dart`` builds the same
movements for the Dart engine.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import product

import pytest

pytest.importorskip("numpy")

from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion, Side
from app.modules.pose.domain import PoseSequence

from tests.support import pose_synthetic as synthetic
from tests.support.pose_synthetic import Body, side_view, smooth

Motion = Callable[[float], Body]
KICK_PHASES = ("preparation", "swing", "follow_through")


@dataclass(frozen=True)
class Kick:
    """A right-footed kick: run-up, backswing, strike. Angles in degrees, times in seconds."""

    run: str = "none"  # "walk": small steps; "run": running steps with the heel coming up
    run_s: float = 1.0
    back_s: float = 0.4
    pause_s: float = 0.0
    strike_s: float = 0.5
    back_thigh: float = 30.0  # thigh behind the hip at the top
    knee: float = 70.0  # knee interior angle at the top, 180 is straight
    front_thigh: float = 90.0  # thigh ahead of the hip at the end
    knee_open: float = 0.6  # part of the strike in which the knee opens again
    step_knee: float = 60.0  # knee interior angle of a running step
    step_after: bool = False

    @property
    def strike_start(self) -> float:
        return self.run_s + self.back_s + self.pause_s

    @property
    def top_ms(self) -> tuple[int, int]:
        """The leg is at the top of its backswing from here to here."""
        return round((self.run_s + self.back_s) * 1000), round(self.strike_start * 1000)

    @property
    def seconds(self) -> float:
        return self.strike_start + self.strike_s + 1.2

    def body(self, t: float) -> Body:
        start, run_s = self.strike_start, self.run_s
        travel = 0 if self.run == "none" else 300 * min(t, run_s) / run_s
        hip_x = 200 + travel + 100 * smooth(t, run_s, start + 0.2)
        stride, step_bend, left = 0.0, 0.0, (0.0, 176.0)
        if self.run == "walk" and t < run_s:
            stride = 8 * math.sin(2 * math.pi * 1.5 * t)
        if self.run == "run" and t < run_s:
            phase = 2 * math.pi * 1.4 * (t - run_s)
            fade = 1 - smooth(t, run_s - 0.15, run_s)
            bend = 175 - self.step_knee
            stride = 30 * math.sin(phase) * fade
            step_bend = bend * max(0.0, math.cos(phase)) ** 2 * fade
            left = (
                30 * math.sin(phase + math.pi) * fade,
                176 - bend * max(0.0, math.cos(phase + math.pi)) ** 2 * fade,
            )
        back = smooth(t, run_s, run_s + self.back_s)
        thigh = (
            stride
            - self.back_thigh * back
            + (self.back_thigh + self.front_thigh) * smooth(t, start, start + self.strike_s)
        )
        knee = (
            175
            - step_bend
            - (175 - self.knee) * smooth(t, run_s + 0.05 * self.back_s / 0.4, run_s + self.back_s)
            + (170 - self.knee) * smooth(t, start, start + self.knee_open * self.strike_s)
        )
        end = start + self.strike_s
        if self.step_after and t > end:
            home = smooth(t, end, end + 0.4)
            thigh *= 1 - home
            knee += (176 - knee) * home
            swung = math.sin(math.pi * smooth(t, end + 0.1, end + 0.6))
            left = (35 * swung, 176 - 80 * swung)
        return side_view(hip_x, (thigh, knee), left)

    @property
    def contact_ms(self) -> int:
        """When the ankle passes under the hip in the strike: the mark of the user."""
        for ms in range(round(self.strike_start * 1000), round(self.seconds * 1000)):
            body = self.body(ms / 1000)
            if body["right_ankle"][0] >= body["right_hip"][0]:
                return ms
        raise AssertionError("the ankle never passes the hip")


def _phases(motion: ClipMotion) -> dict[str, tuple[int | None, int | None, str | None]]:
    return {p.phase_id: (p.start_pts_ms, p.end_pts_ms, p.reason) for p in motion.phases}


def _observed(motion: ClipMotion) -> list[str]:
    return [
        p.phase_id for p in motion.phases if p.status == "observed" and p.phase_id in KICK_PHASES
    ]


def _marked(
    kick: Kick,
    *,
    view: float = 0,
    fps: float = 30,
    hidden_ms: tuple[int, int] | None = None,
    foot: Side = "right",
) -> ClipMotion:
    contact = kick.contact_ms
    motion: Motion = synthetic.turned(kick.body, view) if view else kick.body
    if foot == "left":
        motion = synthetic.mirrored(motion)

    def hidden(frame: int) -> tuple[str, ...]:
        if hidden_ms and hidden_ms[0] <= round(frame * 1000 / fps) - contact < hidden_ms[1]:
            return (f"{foot}_ankle",)
        return ()

    pose = synthetic.clip(motion, seconds=kick.seconds, fps=fps, hidden=hidden)
    return analyze_clip(pose, dominant_foot=foot, contact_pts_ms=contact)


def _swing_error(kick: Kick, motion: ClipMotion) -> str | None:
    """Why the swing breaks the requirement, or None."""
    start, end, reason = _phases(motion)["swing"]
    if start is None:
        return None if reason else "unknown without a reason"
    low, high = kick.top_ms
    if low - 100 <= start <= high + 100 and end == kick.contact_ms:
        return None
    return f"swing {start}..{end}, top {low}..{high}, mark {kick.contact_ms}"


# --- requirement 2: what holds ---------------------------------------------------------------


@pytest.mark.parametrize("view", [0, 30, 60, 75])
def test_a_marked_kick_has_the_right_swing_or_none(view: int) -> None:
    failures, observed, total = [], 0, 0
    for run, back_s, knee, fps in product(["none", "walk"], [0.25, 0.4], [70, 100, 135], [30, 60]):
        kick = Kick(run=run, back_s=back_s, knee=knee)
        motion = _marked(kick, view=view, fps=fps)
        total += 1
        observed += _phases(motion)["swing"][0] is not None
        if error := _swing_error(kick, motion):
            failures.append((run, back_s, knee, fps, error))
    assert not failures
    assert observed >= total // 3  # an engine that always says unknown would pass the line above


@pytest.mark.parametrize(
    "kick",
    [
        Kick(back_s=0.15, knee=100),  # short backswing
        Kick(pause_s=0.5),
        Kick(step_after=True),
        Kick(back_thigh=60, knee=45, front_thigh=110, strike_s=0.3),  # punt-like
        Kick(back_thigh=10, front_thigh=30),  # side-foot pass from standing
        Kick(run="run", step_knee=90),  # running approach, long follow-through
    ],
    ids=["short", "pause", "step_after", "punt", "pass", "running"],
)
@pytest.mark.parametrize("foot", ["right", "left"])
def test_other_shapes_of_kick(kick: Kick, foot: Side) -> None:
    for view, fps in product([0, 45], [24, 30, 120]):
        motion = _marked(kick, view=view, fps=fps, foot=foot)
        assert _swing_error(kick, motion) is None, (view, fps)


@pytest.mark.parametrize("hidden_ms", [(-50, 50), (-100, 100), (-200, 100), (0, 200)])
def test_a_hidden_ankle_around_the_strike(hidden_ms: tuple[int, int]) -> None:
    for view, back_s, knee, fps in product([0, 60, 90], [0.25, 0.4], [70, 100], [30, 60]):
        kick = Kick(run="walk", back_s=back_s, knee=knee)
        motion = _marked(kick, view=view, fps=fps, hidden_ms=hidden_ms)
        assert _swing_error(kick, motion) is None, (view, back_s, knee, fps)


# --- requirement 1: what holds ---------------------------------------------------------------


def _walk(t: float) -> Body:
    """The ankle stays below 5.5 torso lengths a second."""
    phase = 2 * math.pi * t
    right = (30 * math.sin(phase), 165 - 50 * max(0.0, math.cos(phase)))
    left = (-30 * math.sin(phase), 165 - 50 * max(0.0, -math.cos(phase)))
    return side_view(200 + 160 * t, right, left)


def _on_the_ground(body: Body, rise: float = 0.0) -> Body:
    drop = 610 - max(body["right_ankle"][1], body["left_ankle"][1]) - rise
    return {name: (x, y + drop) for name, (x, y) in body.items()}


def _squat(down_s: float) -> Motion:
    def body(t: float) -> Body:
        deep = smooth(t, 0.5, 0.5 + down_s) - smooth(t, 0.8 + down_s, 0.8 + 2 * down_s)
        knee = 178 - 108 * deep
        leg = ((180 - knee) / 2, knee)
        return _on_the_ground(side_view(400, leg, leg))

    return body


def _jump(t: float) -> Body:
    crouch = smooth(t, 0.5, 0.8) - smooth(t, 0.8, 1.0)
    land = smooth(t, 1.5, 1.65) - smooth(t, 1.7, 2.1)
    knee = 178 - 88 * max(crouch, land)
    leg = ((180 - knee) / 2, knee)
    flight = math.sin(math.pi * min(1.0, max(0.0, (t - 1.0) / 0.5)))
    return _on_the_ground(side_view(400, leg, leg), rise=80 * flight)


def _turn_round(t: float) -> Body:
    """Half a turn on the spot."""
    across = math.radians(180 * smooth(t, 0.5, 1.5))
    return {
        name: (400 + (x - 400) * math.cos(across) + (30 if name.startswith("left") else -30)
               * math.sin(across), y)
        for name, (x, y) in synthetic.standing(t).items()
    }  # fmt: skip


@pytest.mark.parametrize(
    "motion",
    [synthetic.standing, _walk, _squat(0.8), _squat(0.35), _jump, _turn_round],
    ids=["standing", "walking", "squat", "fast_squat", "jump", "turn_round"],
)
def test_a_clip_with_no_kick_has_no_kick_phases(motion: Motion) -> None:
    for view, fps, foot in product([0, 45, 90], [15, 30, 60], [None, "right"]):
        body = synthetic.turned(motion, view) if view else motion
        pose = synthetic.clip(body, seconds=2.4, fps=fps)
        for mark in (None, 0, 600, 900, 1200, 1800):
            result = analyze_clip(pose, dominant_foot=foot, contact_pts_ms=mark)
            assert _observed(result) == [], (view, fps, foot, mark)


# --- requirement 4: what holds ---------------------------------------------------------------


def _moved(motion: Motion, scale: float, dx: float, dy: float) -> Motion:
    def body(t: float) -> Body:
        return {
            name: (640 + (x - 640) * scale + dx, 400 + (y - 400) * scale + dy)
            for name, (x, y) in motion(t).items()
        }

    return body


@pytest.mark.parametrize("view", [0, 45, 90])
def test_place_size_and_side_do_not_change_the_phases(view: int) -> None:
    for run, back_s, fps in product(["walk", "run"], [0.25, 0.4], [30, 120]):
        kick = Kick(run=run, back_s=back_s)
        motion = synthetic.turned(kick.body, view) if view else kick.body
        same = {
            "moved": (_moved(motion, 1.0, 113, -57), "right"),
            "small": (_moved(motion, 0.37, 0, 0), "right"),
            "mirrored": (synthetic.mirrored(motion), "left"),
        }
        answers = {}
        for name, (body, foot) in {"base": (motion, "right"), **same}.items():
            pose = synthetic.clip(body, seconds=kick.seconds, fps=fps)
            result = analyze_clip(pose, dominant_foot=foot, contact_pts_ms=kick.contact_ms)
            answers[name] = _phases(result)
        for name in same:
            assert answers[name] == answers["base"], (run, back_s, fps, name)


# --- defects ----------------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="QA-1: a running step is taken for the kick"
)
@pytest.mark.parametrize(
    "kick",
    [
        # an ordinary knee bend and a low follow-through: the running step lifts the foot higher
        Kick(run="run", run_s=0.6, back_s=0.25, strike_s=0.3, back_thigh=10, front_thigh=20),
        Kick(run="run", back_s=0.25, back_thigh=30, knee=100, front_thigh=20),
        # the knee of the strike stays straighter than 150 degrees: only the step "has a bend"
        Kick(run="run", run_s=0.6, back_s=0.25, strike_s=0.3, knee=155, front_thigh=60),
    ],
    ids=["pass_after_run", "pass_after_run_1s", "straight_knee_after_run"],
)
def test_the_swing_does_not_start_at_a_running_step(kick: Kick) -> None:
    assert _swing_error(kick, _marked(kick)) is None


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="QA-2: the backswing is taken for the hidden strike"
)
def test_a_strike_hidden_at_15_fps_does_not_make_the_backswing_the_swing() -> None:
    kick = Kick(
        run="walk", run_s=0.6, back_s=0.15, strike_s=0.3, back_thigh=60, knee=155, front_thigh=60
    )
    motion = _marked(kick, view=30, fps=15, hidden_ms=(-50, 50), foot="left")
    assert _swing_error(kick, motion) is None


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="QA-3: from the front the swing starts 117 ms late"
)
def test_a_short_backswing_seen_from_the_front() -> None:
    kick = Kick(back_s=0.15, knee=40, back_thigh=60)
    assert _swing_error(kick, _marked(kick, view=90)) is None


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="QA-4: jitter alone gives a follow-through"
)
def test_jitter_on_a_standing_player_gives_no_kick_phases() -> None:
    # 120 frames a second, normal noise of 3 px (2% of the 150 px trunk), no mark.
    still = synthetic.clip(synthetic.standing, seconds=2.0, fps=120)
    for seed in range(20):
        result = analyze_clip(synthetic.noisy(still, seed, 3.0), dominant_foot="right")
        assert _observed(result) == [], seed


def _heels_to_seat(t: float) -> Body:
    """A two-footed jump in which both heels come up behind in 0.2 s."""
    body = _jump(t)
    tuck = smooth(t, 1.05, 1.25) - smooth(t, 1.25, 1.45)
    if not tuck:
        return body
    flight = math.sin(math.pi * min(1.0, max(0.0, (t - 1.0) / 0.5)))
    crouch = smooth(t, 0.5, 0.8) - smooth(t, 0.8, 1.0)
    knee = 178 - 88 * crouch
    leg = ((180 - knee) / 2, knee - 110 * tuck)
    straight = side_view(400, ((180 - knee) / 2, knee), ((180 - knee) / 2, knee))
    drop = 610 - straight["right_ankle"][1] - 80 * flight
    return {name: (x, y + drop) for name, (x, y) in side_view(400, leg, leg).items()}


@pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="QA-5: a jump with the heels up is read as a kick"
)
def test_a_jump_with_the_heels_up_is_not_a_kick() -> None:
    pose: PoseSequence = synthetic.clip(_heels_to_seat, seconds=2.4, fps=120)
    assert _observed(analyze_clip(pose, dominant_foot="right")) == []


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="QA-6: a marked kick after a fast step: 'no kick motion'",
)
def test_a_marked_kick_is_not_called_no_kick_motion() -> None:
    # At 15 fps the running step of the other leg reads 11.4, the kicking ankle 9.6 near the mark.
    kick = Kick(run="run", knee=135)
    motion = _marked(kick, fps=15)
    assert _phases(motion)["swing"][2] != "no_kick_motion"
