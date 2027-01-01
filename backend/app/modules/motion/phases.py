"""``kick_leg_speed`` v3: experimental kick phases from kinematic events of one leg.

This is a heuristic on 2D landmarks, not coach-validated. It does not detect the ball: contact
is only what the user marks, otherwise unknown, and the swing/follow-through boundary is then the
fastest ankle moment of the strike, named as such. Among the fast bursts that follow a knee bend,
the strike is the one that carries the foot highest (of nearly equal ones, the first): running
steps keep the foot low, and faster motion after the kick (a landing, a jumping landmark) belongs
to the follow-through. A second burst a second or more away that carries the foot about as high
is a second action. A strike comes after the deepest knee bend: a burst from which the knee bends
on until the next burst, clearly deeper than before and without opening first, is the foot going
back (from the front it looks about as fast as the strike) and is no candidate. When the deepest
bend itself lies inside the strike's burst, the top of the backswing was not seen. Phases are never
split into equal parts. When the evidence is missing,
ambiguous or covers too few frames, the phase is unknown with a reason. A contact mark at or
before the top of the backswing, or after the foot has slowed down, contradicts the motion: the mark
is kept, and the swing and follow-through are unknown, so the phases never overlap.

Which leg kicked is read from the movement around the contact mark (version 3, ADR-034): see
``_leg_at_mark``. The dominant foot is recorded and decides nothing; versions 0 to 2 measured the
foot the user had named, also when the other one kicked (W36). Where the movement does not show one
leg, there is no kicking leg and no phase. ``contact_check`` says whether the movement supports the
mark (W37): it looked like a kick there, not that a ball was seen to be struck.

Without a mark there is neither a leg nor a phase: ``contact_not_marked``. The clip alone does not
say which movement is the kick. With ``guess_without_mark`` the rules look for it all the same, in
the whole clip. That is an experiment for tests and measurements; its known limits are below.

When the ankle moves faster than in walking but not as fast as a kick seen from the side, the clip
alone does not say whether there is a kick: the reason is ``unclear_kick_motion``. A view from the
front, a low frame rate or a hidden ankle can all cause it. The user's contact mark says that there
is a kick, so near a mark an ankle faster than in walking is enough; every other rule stays as
strict. (Version 0 called both ``no_kick_motion``, with a mark or without.)

The mark also says which movement is the kick. Its strike is the forward swing between the last knee
bend before the mark and the mark; an earlier step is never taken instead, however fast or high.
When nothing near the mark is faster than walking, or the foot only goes back there, the mark
contradicts the motion as a whole and all four phases are unknown.

The top of the backswing is the frame where the knee is bent most. With a mark it is unknown when
that bend is too shallow or hidden, when it lies in the fast part of the strike, when the foot goes
back again before the mark (a step and a backswing), or when the foot travels while the knee angle
stays the same for longer than ``max_turn_ms`` (from the front). In real kicks the foot flies
through the turn: with markers on 11 people it had about 55 % of its top speed at the deepest bend.
Version 1 asked the last frame within ``knee_tolerance_deg`` of it, where the foot is faster still,
and refused most kicks seen from the side. A mark while the knee is still that bent remains a
contradiction.

Without a mark, a strike after which the knee bends again and the foot is as fast again may be a
run-up step before the kick: the clip does not say which one is the kick, the reason is
``unclear_kick_motion``, and a mark settles it. The guess still takes a run-up step for the kick
when the step is much faster than the strike, when the kick has a nearly straight knee, when the
strike is hidden or dropped (unless both legs ran about as fast: then there is no leg), and when the
foot is as fast as in the strike before the knee is bent most. It can also start the swing at a
deeper knee bend of the step before. A follow-through without a mark needs an observed backswing,
and a strike in which the other foot goes along (a jump with both heels up) is
``unclear_kick_motion``.

The top of the backswing must have been seen to be the top: when the knee angle is not known within
``max_top_gap_ms`` before it and after it, the leg may have gone further back out of sight, and the
top is unknown. The same holds for the start of the knee bend.

A follow-through in which the knee bends as in a backswing and the foot is as fast again runs into
another movement: it is ``unclear_kick_motion``. Whoever marks a run-up step by mistake would
otherwise get a follow-through that holds the kick.

Speeds are of the ankle relative to the hip of the same leg, in torso lengths per second from
real timestamps, so frame rate (also variable) does not change the meaning of the thresholds. A
slowed-down (slow motion) recording has stretched timestamps and therefore reads as too slow.
One-frame jumps of a knee or ankle are removed first; the PoseSequence keeps the raw values.
"""

from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from app.modules.motion.domain import (
    PHASE_METHOD,
    PHASE_METHOD_VERSION,
    ContactMark,
    Coverage,
    KickingSide,
    PhaseId,
    PhaseInterval,
    Side,
)
from app.modules.motion.geometry import angle_at, midpoint, np
from app.modules.pose.domain import PoseSequence
from app.modules.pose.landmarks import INDEX

METHOD = PHASE_METHOD
METHOD_VERSION = PHASE_METHOD_VERSION
PHASES: tuple[PhaseId, ...] = ("approach", "preparation", "swing", "follow_through")


@dataclass(frozen=True, slots=True)
class PhaseConfig:
    """Experimental values chosen by hand for the spike; none of them is validated."""

    min_peak_speed: float = 10.0  # ankle speed; kicks seen from the side reach far more
    # The most an ankle is taken to reach in walking. With markers, 6 adults at 5 km/h stayed below
    # 5.5; at 8 km/h, where most people run, 2 of 13 went beyond 6 (tests.support.walking_speed).
    max_walking_speed: float = 6.0
    backswing_window_ms: int = 600
    max_backswing_knee_deg: float = 150.0
    preparation_window_ms: int = 1000
    min_flexion_change_deg: float = 15.0
    knee_tolerance_deg: float = 5.0  # a flat extreme counts until its last frame
    settle_ratio: float = 0.3
    settle_ms: int = 100
    approach_hip_speed: float = 1.0
    approach_ms: int = 300
    approach_gap_ms: int = 500
    strong_ratio: float = 0.7  # of the clip's fastest frame: a burst
    burst_gap_ms: int = 100  # a shorter pause does not end a burst
    carry_window_ms: int = 400  # how long after a burst its foot height is read
    same_place: float = 0.25  # torso lengths: a foot that moves less than this stays where it is
    carry_tolerance: float = 0.25  # torso lengths: foot heights this close count as equal
    second_action_gap_ms: int = 1000
    second_action_margin: float = 0.6  # torso lengths lower than the strike and still an action
    max_step_ms: int = 200
    min_leg_ratio: float = 0.3
    min_phase_coverage: float = 0.6
    max_multiple_ratio: float = 0.1
    side_ratio: float = 1.5
    spike_ratio: float = 0.35  # torso lengths a one-frame jump must exceed to be removed
    min_hip_separation: float = 0.15  # torso lengths between the hips to call an image side
    max_mark_offset_ms: int = 500  # a contact mark further from the fastest moment contradicts it
    # A clip that starts later than this before the strike cannot show whether the other leg just
    # took a step as fast. Set on the 5 adults to develop on: 300 refuses up to 10 % of their kicks.
    min_lead_ms: int = 200
    # Nearer to an edge of the clip than this, a step of the other leg may be cut off: then the leg
    # must be edge_side_ratio times as fast, not side_ratio. Set on the same 5 adults.
    edge_lead_ms: int = 300
    edge_tail_ms: int = 150
    edge_side_ratio: float = 2.0
    max_top_gap_ms: int = 100  # the knee is known this shortly before and after the top, or no top
    max_turn_ms: int = 100  # a foot that travels with a bent knee for longer: no time of the turn
    guess_without_mark: bool = False  # look for the kick in a clip without a contact mark


_SAME_DEG = 0.05
"""Equal knee angles. Landmarks have five decimals, which moves the angle of a small leg by up to
about 0.04 degrees: of two frames that are as bent, rounding alone must not choose one."""


@dataclass(slots=True)
class Kinematics:
    times: list[int | None]
    torso: float | None
    hip_mid: Any
    ankle_speed: dict[Side, Any]
    hip_speed: dict[Side, Any]
    points: Any
    """Display pixels with one-frame leg jumps removed, used only to find phases."""


def _despike(points: Any, torso: float, ratio: float) -> Any:
    """Replace a leg joint that jumps away for one frame and straight back (legs swapped as they
    cross) by the median of the three frames. Steady movement, including a turn, is unchanged."""
    result = points.copy()
    legs = [INDEX[f"{side}_{joint}"] for side in ("left", "right") for joint in ("knee", "ankle")]
    for joint in legs:
        for i in range(1, len(points) - 1):
            window = points[i - 1 : i + 2, joint]
            if np.isfinite(window).all():
                middle = np.median(window, axis=0)
                if np.linalg.norm(points[i, joint] - middle) > ratio * torso:
                    result[i, joint] = middle
    return result


def _speed(values: Any, times: list[int | None], torso: float, max_step_ms: int) -> Any:
    """|step| / dt in torso lengths per second between consecutive timed frames, median of 3."""
    raw = np.full(len(times), np.nan)
    previous: tuple[int, int] | None = None  # (frame, time)
    for i, t in enumerate(times):
        if t is None:
            continue
        if previous is not None:
            j, before = previous
            if 0 < t - before <= max_step_ms:
                raw[i] = np.linalg.norm(values[i] - values[j]) / (t - before) * 1000 / torso
        previous = (i, t)
    smooth = raw.copy()
    for i in range(len(raw)):
        if np.isfinite(raw[i]):
            window = raw[max(0, i - 1) : i + 2]
            smooth[i] = np.nanmedian(window)
    return smooth


def kinematics(sequence: PoseSequence, points: Any, config: PhaseConfig) -> Kinematics:
    times = [frame.pts_ms for frame in sequence.frames]
    sides: tuple[Side, Side] = ("left", "right")
    hip = {side: points[:, INDEX[f"{side}_hip"]] for side in sides}
    hip_mid = midpoint(hip["left"], hip["right"])
    lengths = np.concatenate(
        [
            np.linalg.norm(points[:, INDEX[f"{side}_shoulder"]] - hip[side], axis=-1)
            for side in sides
        ]
    )
    finite = lengths[np.isfinite(lengths)]
    torso = float(np.median(finite)) if finite.size and np.median(finite) > 1 else None
    if torso is None:
        empty: dict[Side, Any] = {side: np.full(len(times), np.nan) for side in sides}
        return Kinematics(times, None, hip_mid, empty, empty, points)
    steady = _despike(points, torso, config.spike_ratio)
    ankle_speed: dict[Side, Any] = {}
    hip_speed: dict[Side, Any] = {}
    for side in sides:
        ankle = steady[:, INDEX[f"{side}_ankle"]]
        ankle_speed[side] = _speed(ankle - hip[side], times, torso, config.max_step_ms)
        along = np.stack([hip[side][:, 0], hip[side][:, 0] * 0], axis=-1)  # NaN stays NaN
        hip_speed[side] = _speed(along, times, torso, config.max_step_ms)
    return Kinematics(times, torso, hip_mid, ankle_speed, hip_speed, steady)


def input_problem(sequence: PoseSequence, config: PhaseConfig) -> str | None:
    """Why the clip cannot be read as one person, in order of priority (W11)."""
    coverage = sequence.coverage
    if not coverage.frames_analyzed:
        return "no_usable_timestamp"
    if not coverage.frames_with_one_pose and not coverage.frames_multiple_people:
        return "no_person"
    if coverage.frames_multiple_people > config.max_multiple_ratio * coverage.frames_decoded:
        return "multiple_people"
    if not coverage.frames_with_one_pose:
        return "insufficient_coverage"
    return None


def _peak(values: Any) -> float:
    finite = values[np.isfinite(values)]
    return float(finite.max()) if finite.size else 0.0


def _clip_peak(moves: Kinematics) -> float:
    return max(_peak(speed) for speed in moves.ankle_speed.values())


def _other(side: Side) -> Side:
    return "right" if side == "left" else "left"


def _no_kick(moves: Kinematics, config: PhaseConfig) -> str:
    unclear = _clip_peak(moves) >= config.max_walking_speed
    return "unclear_kick_motion" if unclear else "no_kick_motion"


def _least_top_speed(
    moves: Kinematics, side: Side, since: int, until: int, config: PhaseConfig
) -> float | None:
    """How fast this ankle at least was from ``since`` to ``until``, as far as the clip goes, or
    None when a strike may have happened there out of sight (W40).

    While the ankle is lost it has no speed, and neither has the picture in which it comes back.
    What it travelled meanwhile says how fast it must have been on average, when it comes back
    within ``max_step_ms``. When it comes back later or never, a foot can have struck and returned:
    then less than ``burst_gap_ms`` of the time asked about may be out of sight. Between two
    pictures with none in between it is ``max_step_ms``. An ankle in no picture is not known (W41).
    """
    times = moves.times
    path = moves.points[:, INDEX[f"{side}_ankle"]] - moves.points[:, INDEX[f"{side}_hip"]]
    timed = [(i, t) for i, t in enumerate(times) if t is not None]
    seen = [(k, i, t) for k, (i, t) in enumerate(timed) if np.isfinite(path[i]).all()]
    if moves.torso is None or not seen:
        return None
    before = seen[0][2] - max(since, timed[0][1])
    after = min(until, timed[-1][1]) - seen[-1][2]
    if max(before, after) >= config.burst_gap_ms:
        return None
    top = _peak(moves.ankle_speed[side][_window(times, since, until)])
    for (k, i, left), (m, j, back) in pairwise(seen):
        if back <= since or left >= until:
            continue
        lost, long = m > k + 1, back - left > config.max_step_ms
        unseen = min(back, until) - max(left, since)
        if long and (unseen > config.max_step_ms or (lost and unseen >= config.burst_gap_ms)):
            return None
        if lost or long:
            way = float(np.linalg.norm(path[j] - path[i])) / moves.torso
            top = max(top, way / min(back - left, config.max_step_ms) * 1000)
    return top


def _leg_at_mark(
    moves: Kinematics, mark_ms: int, config: PhaseConfig
) -> tuple[Side, None] | tuple[None, str]:
    """The leg that the movement around the mark shows to have kicked, or why none does.

    The faster leg is the one with the fastest ankle within ``max_mark_offset_ms`` of the mark. The
    other one is compared as far before and after that moment: a movement about as fast shortly
    before or after is the beat of a run, not a run-up to a kick or a leg that stands. A leg that
    was out of sight when it could have struck is no evidence for the other one (see
    ``_least_top_speed``), and neither is a clip that shows less than ``min_lead_ms`` before the
    strike. Near an edge of the clip, where a step may be cut off, the leg must be
    ``edge_side_ratio`` times as fast.
    """
    times, reach = moves.times, config.max_mark_offset_ms
    near = mark_ms - reach, mark_ms + reach
    moments: list[tuple[float, int, Side]] = [
        (float(speed[i]), i, side)
        for side, speed in moves.ankle_speed.items()
        for i in _window(times, *near)
        if np.isfinite(speed[i])
    ]
    fastest, at, side = max(moments, key=lambda moment: moment[:2], default=(0.0, 0, None))
    if side is None or fastest < config.max_walking_speed:
        known = [_least_top_speed(moves, leg, *near, config) for leg in moves.ankle_speed]
        if any(speed is None or speed >= config.max_walking_speed for speed in known):
            return None, "leg_not_seen_near_mark"
        if _clip_peak(moves) >= config.min_peak_speed:
            return None, "contact_mark_conflicts_with_motion"  # the kick is somewhere else
        return None, _no_kick(moves, config)
    strike_ms = times[at]
    assert strike_ms is not None  # noqa: S101
    clip = [t for t in times if t is not None]
    lead_ms, tail_ms = strike_ms - clip[0], clip[-1] - strike_ms
    around = strike_ms - reach, strike_ms + reach
    other = _other(side)
    near_mark, theirs = (
        _least_top_speed(moves, other, *window, config) for window in (near, around)
    )
    if lead_ms < config.min_lead_ms or near_mark is None or theirs is None:
        return None, "leg_not_seen_near_mark"
    at_edge = lead_ms < config.edge_lead_ms or tail_ms < config.edge_tail_ms
    ratio = config.edge_side_ratio if at_edge else config.side_ratio
    if fastest < ratio * theirs:
        return None, "kicking_side_ambiguous"
    return side, None


def _leg_of_clip(moves: Kinematics, config: PhaseConfig) -> tuple[Side, None] | tuple[None, str]:
    """The guess without a mark: the leg whose ankle is clearly the fastest of the whole clip."""
    left, right = _peak(moves.ankle_speed["left"]), _peak(moves.ankle_speed["right"])
    if max(left, right) < config.min_peak_speed:
        return None, _no_kick(moves, config)
    if max(left, right) < config.side_ratio * min(left, right):
        return None, "kicking_side_ambiguous"
    return ("left" if left > right else "right"), None


def kicking_side(
    moves: Kinematics,
    points: Any,
    dominant_foot: Side | None,
    config: PhaseConfig,
    refused: str | None = None,
    contact_pts_ms: int | None = None,
) -> KickingSide:
    """The leg that kicked, from the movement alone. ``dominant_foot`` is recorded and decides
    nothing: whoever is left-footed may have kicked with the right (W36, ADR-034)."""
    side: Side | None = None
    reason: str | None = refused
    if reason is None and contact_pts_ms is None and not config.guess_without_mark:
        reason = "contact_not_marked"
    elif reason is None and moves.torso is None:
        reason = "landmarks_unusable"
    elif reason is None and contact_pts_ms is None:
        side, reason = _leg_of_clip(moves, config)
    elif reason is None and contact_pts_ms is not None:
        side, reason = _leg_at_mark(moves, contact_pts_ms, config)
    return KickingSide(
        dominant_foot=dominant_foot,
        side=side,
        source=None if side is None else "motion_inference",
        image_side=None if side is None else _image_side(points, side, moves.torso, config),
        reason=reason,
    )


def _image_side(points: Any, side: Side, torso: float | None, config: PhaseConfig) -> Side | None:
    """Where the leg appears in the picture: its hip left or right of the other hip.

    Null in a side view, where the hips overlap. Facing the camera, the anatomical right leg is
    on the left of the picture; mirrored recordings cannot be told apart.
    """
    if torso is None:
        return None
    offset = points[:, INDEX[f"{side}_hip"], 0] - points[:, INDEX[f"{_other(side)}_hip"], 0]
    offset = offset[np.isfinite(offset)]
    if not offset.size or abs(np.median(offset)) < config.min_hip_separation * torso:
        return None
    return "right" if np.median(offset) > 0 else "left"


def _unknown(clip_id: str, phase: PhaseId, reason: str) -> PhaseInterval:
    return PhaseInterval(
        phase_id=phase,
        clip_id=clip_id,
        status="unknown",
        start_pts_ms=None,
        end_pts_ms=None,
        start_event=None,
        end_event=None,
        method=METHOD,
        method_version=METHOD_VERSION,
        validity="unknown",
        coverage=None,
        reason=reason,
    )


def _all_unknown(clip_id: str, reason: str) -> list[PhaseInterval]:
    return [_unknown(clip_id, phase, reason) for phase in PHASES]


def _window(times: list[int | None], low: int, high: int) -> list[int]:
    return [i for i, t in enumerate(times) if t is not None and low <= t <= high]


def _extreme(frames: list[int], values: Any, tolerance: float, *, highest: bool) -> int | None:
    """The last frame within ``tolerance`` of the maximum (or minimum): where it is left."""
    finite = [i for i in frames if np.isfinite(values[i])]
    if not finite:
        return None
    sign = 1 if highest else -1
    best = max(sign * values[i] for i in finite)
    return max(i for i in finite if sign * values[i] >= best - tolerance)


def _bursts(times: list[int | None], speed: Any, limit: float, gap_ms: int) -> list[list[int]]:
    """Runs of frames at least ``limit`` fast, in time order."""
    bursts: list[list[int]] = []
    previous: int | None = None
    for i, t in enumerate(times):
        if t is None or not np.isfinite(speed[i]) or speed[i] < limit:
            continue
        if previous is None or t - previous > gap_ms:
            bursts.append([])
        bursts[-1].append(i)
        previous = t
    return bursts


def _backswing(
    times: list[int | None], knee_angles: Any, peak: int, config: PhaseConfig
) -> int | None:
    """The deepest knee bend shortly before ``peak``, when it is bent enough."""
    peak_ms = times[peak]
    assert peak_ms is not None  # noqa: S101
    before = _window(times, peak_ms - config.backswing_window_ms, peak_ms)
    top = _extreme(
        [i for i in before if i < peak],  # noise can bend the knee again on the peak frame
        knee_angles,
        config.knee_tolerance_deg,
        highest=False,
    )
    if top is None or knee_angles[top] > config.max_backswing_knee_deg:
        return None
    return top


def _seen_to_turn(times: list[int | None], knee_angles: Any, top: int, config: PhaseConfig) -> bool:
    """Whether the knee angle is known shortly before and shortly after ``top``. At the edge of a
    gap, or of the clip, the knee may have been bent more where it was not seen."""
    top_ms = times[top]
    assert top_ms is not None  # noqa: S101
    for frames in (range(top - 1, -1, -1), range(top + 1, len(times))):
        known = (t for i in frames if (t := times[i]) is not None and np.isfinite(knee_angles[i]))
        nearest = next(known, None)
        if nearest is None or abs(nearest - top_ms) > config.max_top_gap_ms:
            return False
    return True


def _lowness(times: list[int | None], drop: Any, peak: int, window_ms: int) -> float:
    """How far below its hip the foot stays at its highest from ``peak`` on (torso lengths)."""
    peak_ms = times[peak]
    assert peak_ms is not None  # noqa: S101
    values = drop[_window(times, peak_ms, peak_ms + window_ms)]
    values = values[np.isfinite(values)]
    return float(values.min()) if values.size else float("inf")


def _still_bending(
    times: list[int | None], knee_angles: Any, peak: int, following: int, config: PhaseConfig
) -> bool:
    """Whether the burst at ``peak`` is the foot going back: before the ``following`` peak the knee
    bends clearly deeper than up to here, and it does not open first."""
    peak_ms = times[peak]
    assert peak_ms is not None  # noqa: S101
    before = knee_angles[_window(times, peak_ms - config.backswing_window_ms, peak_ms)]
    before = before[np.isfinite(before)]
    if not before.size:
        return False
    deepest = float("inf")
    for i in _window(times, peak_ms, peak_ms + config.backswing_window_ms):
        if i >= following:
            break
        if not np.isfinite(knee_angles[i]):
            continue
        if knee_angles[i] > deepest + config.knee_tolerance_deg:
            return False
        deepest = min(deepest, float(knee_angles[i]))
        if deepest < before.min() - config.knee_tolerance_deg:
            return True
    return False


def _strike(
    times: list[int | None], speed: Any, knee_angles: Any, drop: Any, config: PhaseConfig
) -> tuple[int, int | None, bool]:
    """The fastest frame of the strike's burst, its backswing, and whether there is a second action.

    ``drop`` is the ankle below its hip in torso lengths.
    """
    bursts = _bursts(times, speed, config.strong_ratio * _peak(speed), config.burst_gap_ms)
    starts = {max(burst, key=lambda i: speed[i]): burst[0] for burst in bursts}  # first of equals
    found = list(starts)
    peaks = [
        i
        for n, i in enumerate(found)
        if n + 1 == len(found) or not _still_bending(times, knee_angles, i, found[n + 1], config)
    ]
    low = {i: _lowness(times, drop, i, config.carry_window_ms) for i in peaks}
    swings = {i: _backswing(times, knee_angles, i, config) for i in peaks}
    kicks = [i for i in peaks if swings[i] is not None]
    peak = peaks[0]
    if kicks:
        limit = min(low[i] for i in kicks) + config.carry_tolerance
        peak = next(i for i in kicks if low[i] <= limit)
    peak_ms = times[peak]
    assert peak_ms is not None  # noqa: S101
    second = any(
        abs(times[i] - peak_ms) >= config.second_action_gap_ms  # type: ignore[operator]
        and low[i] <= low[peak] + config.second_action_margin
        for i in peaks
    )
    top = swings[peak]
    # The foot turns round at the top; it is not already as fast as in the strike.
    if top is not None and (
        top >= starts[peak] or not _seen_to_turn(times, knee_angles, top, config)
    ):
        top = None
    return peak, top, second


def _last_turn(
    times: list[int | None],
    values: Any,
    until_ms: int,
    config: PhaseConfig,
    *,
    highest: bool,
    since_ms: int = 0,
    tolerance: float | None = None,
) -> int | None:
    """Going back in time from ``until_ms``: where the knee was last bent most (or least).

    The search ends where the knee comes back by ``min_flexion_change_deg``: what lies before is
    another movement. It also ends where the leg is out of sight for longer than ``max_step_ms``; an
    extreme right after such a gap was not seen to be one, and is unknown. The answer is the last
    frame within ``tolerance`` (``knee_tolerance_deg``) of the extreme.
    """
    sign = 1 if highest else -1
    seen: list[int] = []
    best, later = -float("inf"), until_ms
    for i in reversed(_window(times, since_ms, until_ms)):
        t = times[i]
        assert t is not None  # noqa: S101
        if not np.isfinite(values[i]):
            continue
        if later - t > config.max_step_ms:
            if not seen or sign * values[seen[-1]] >= best:
                return None
            break
        if sign * values[i] < best - config.min_flexion_change_deg:
            break
        seen.append(i)
        best, later = max(best, sign * values[i]), t
    if tolerance is None:
        tolerance = config.knee_tolerance_deg
    return _extreme(seen, values, tolerance, highest=highest)


def _bent_most(times: list[int | None], knee_angles: Any, last: int, config: PhaseConfig) -> int:
    """The frame of the deepest bend that ``last``, the last frame near it, belongs to."""
    last_ms = times[last]
    assert last_ms is not None  # noqa: S101
    deepest = _last_turn(times, knee_angles, last_ms, config, highest=False, tolerance=_SAME_DEG)
    return last if deepest is None else deepest


def _moves_while_bent(
    times: list[int | None], knee_angles: Any, foot: Any, top: int, config: PhaseConfig
) -> bool:
    """Whether the foot travels while the knee angle stays as it is at ``top`` for longer than
    ``max_turn_ms``. From the front the angle can stay the same into the strike; then it does not
    say when the foot turned round. A shorter stay says it well enough, however fast the foot is."""
    top_ms = times[top]
    assert top_ms is not None  # noqa: S101
    deepest = float("inf")
    for i in range(top, -1, -1):
        t = times[i]
        if t is None or not np.isfinite(knee_angles[i]):
            continue
        deepest = min(deepest, float(knee_angles[i]))
        if knee_angles[i] > deepest + config.knee_tolerance_deg:
            return False
        if top_ms - t > config.max_turn_ms and (
            np.linalg.norm(foot[i] - foot[top]) > config.same_place
        ):
            return True
    return False


def _goes_back(
    times: list[int | None], foot: Any, top: int, peak: int, mark_ms: int, config: PhaseConfig
) -> bool:
    """Whether the foot goes back between ``top`` and the mark, against its way at ``peak``. In one
    strike it only goes forward; a step and the backswing after it go back."""
    before = max(i for i in range(peak) if times[i] is not None and np.isfinite(foot[i, 0]))
    way = foot[peak] - foot[before]
    length = float(np.linalg.norm(way))
    furthest = -float("inf")
    for i in _window(times, times[top] or 0, mark_ms):
        if not np.isfinite(foot[i, 0]):
            continue
        along = float(foot[i, 0] * way[0] + foot[i, 1] * way[1])
        furthest = max(furthest, along)
        if furthest - along > config.same_place * length:
            return True
    return False


def _marked_strike(
    times: list[int | None],
    speed: Any,
    knee_angles: Any,
    foot: Any,
    mark_ms: int,
    config: PhaseConfig,
) -> tuple[int, int | None] | None:
    """The fastest frame of the strike that the mark points at, and the last frame in which the knee
    is still about as bent as at the top of its backswing.

    The leg swings forward from its last knee bend to the ball, so what moves before that bend is an
    earlier step, however fast. ``None`` when nothing near the mark is faster than walking, or when
    the foot only goes back there.
    ``foot`` is the ankle from its hip in torso lengths.
    """
    top = _last_turn(times, knee_angles, mark_ms, config, highest=False)
    since = mark_ms - config.max_mark_offset_ms
    if top is not None:
        since = max(since, times[top] or 0)
    near = _window(times, since, mark_ms + config.burst_gap_ms)
    near = [i for i in near if np.isfinite(speed[i])]
    if not near:
        return None
    fastest = max(near, key=lambda i: speed[i])
    if speed[fastest] < config.max_walking_speed:
        return None
    bursts = _bursts(times, speed, config.strong_ratio * speed[fastest], config.burst_gap_ms)
    burst = next(burst for burst in bursts if fastest in burst)
    peak = max(burst, key=lambda i: speed[i])
    peak_ms = times[peak]
    assert peak_ms is not None  # noqa: S101
    if abs(mark_ms - peak_ms) > config.max_mark_offset_ms:
        return None
    if top is not None and (
        knee_angles[top] > config.max_backswing_knee_deg
        or _bent_most(times, knee_angles, top, config) >= burst[0]
        or peak_ms - (times[top] or 0) > config.backswing_window_ms
        or _moves_while_bent(times, knee_angles, foot, top, config)
        or _goes_back(times, foot, top, peak, mark_ms, config)
    ):
        top = None
    if top is None and _still_bending(times, knee_angles, peak, len(times), config):
        return None  # the foot is going back at the mark: the strike comes later
    if top is not None and not all(
        _seen_to_turn(times, knee_angles, i, config)
        for i in (top, _bent_most(times, knee_angles, top, config))
    ):
        top = None
    return peak, top


def _strikes_again(
    times: list[int | None],
    speed: Any,
    knee_angles: Any,
    peak: int,
    config: PhaseConfig,
    until: int | None = None,
) -> bool:
    """Whether a later burst could be the strike as well: after ``peak`` (and before ``until``) the
    knee bends as deep as in a backswing and then the foot is fast again. A run-up step and the kick
    after it look like this, and so do a kick and a fast step after it."""
    for burst in _bursts(times, speed, config.strong_ratio * _peak(speed), config.burst_gap_ms):
        if burst[0] <= peak:
            continue
        fastest_ms = times[max(burst, key=lambda i: speed[i])]
        assert fastest_ms is not None  # noqa: S101
        bend = _last_turn(times, knee_angles, fastest_ms, config, highest=False)
        if (
            bend is not None
            and peak < bend < (burst[0] if until is None else min(burst[0], until))
            and knee_angles[bend] <= config.max_backswing_knee_deg
        ):
            return True
    return False


def _legs_together(moves: Kinematics, side: Side, peak: int, config: PhaseConfig) -> bool:
    """Whether the other foot goes along with the strike, as when both heels come up in a jump. In a
    kick the other leg stands, or goes the other way."""
    feet = {
        name: moves.points[:, INDEX[f"{name}_ankle"]] - moves.points[:, INDEX[f"{name}_hip"]]
        for name in moves.ankle_speed
    }
    mine, theirs = feet[side], feet[_other(side)]
    peak_ms = moves.times[peak]
    assert peak_ms is not None  # noqa: S101
    along = own = 0.0
    before: int | None = None
    for i in _window(moves.times, peak_ms - config.burst_gap_ms, peak_ms + config.burst_gap_ms):
        if not (np.isfinite(mine[i, 0]) and np.isfinite(theirs[i, 0])):
            continue
        if before is not None:
            (x, y), (u, v) = mine[i] - mine[before], theirs[i] - theirs[before]
            along += float(x * u + y * v)
            own += float(x * x + y * y)
        before = i
    return own > 0 and along * config.side_ratio >= own


def _settle(times: list[int | None], speed: Any, peak: int, config: PhaseConfig) -> tuple[int, str]:
    limit = config.settle_ratio * speed[peak]
    start: tuple[int, int] | None = None  # (frame, time) where the ankle first slowed down
    last = peak
    for i, t in enumerate(times):
        if t is None or i <= peak:
            continue
        last = i
        if np.isfinite(speed[i]) and speed[i] < limit:
            start = start or (i, t)
            if t - start[1] >= config.settle_ms:
                return start[0], "ankle_slowed"
        else:
            start = None
    return last, "clip_end"


def _approach_start(
    moves: Kinematics, side: Side, onset_ms: int, config: PhaseConfig
) -> int | None:
    """First frame of the last run of hip movement that ends shortly before the flexion onset."""
    run: list[int] = []
    best: int | None = None
    for i in _window(moves.times, 0, onset_ms):
        speed = moves.hip_speed[side][i]
        if np.isfinite(speed) and speed >= config.approach_hip_speed:
            run.append(i)
            continue
        if run:
            first, last = moves.times[run[0]], moves.times[run[-1]]
            assert first is not None and last is not None  # noqa: S101
            if last - first >= config.approach_ms and onset_ms - last <= config.approach_gap_ms:
                best = run[0]
            run = []
    if run:
        first, last = moves.times[run[0]], moves.times[run[-1]]
        assert first is not None and last is not None  # noqa: S101
        if last - first >= config.approach_ms:
            best = run[0]
    return best


def segment(
    sequence: PoseSequence,
    side: KickingSide,
    moves: Kinematics,
    contact_pts_ms: int | None,
    config: PhaseConfig,
    refused: str | None = None,
) -> list[PhaseInterval]:
    clip = sequence.clip_id
    frames = sequence.frames
    if refused is not None:
        return _all_unknown(clip, refused)
    if moves.torso is None:
        return _all_unknown(clip, "landmarks_unusable")
    if side.side is None:
        return _all_unknown(clip, side.reason or "kicking_side_unknown")
    hip, knee, ankle = (
        moves.points[:, INDEX[f"{side.side}_{joint}"]] for joint in ("hip", "knee", "ankle")
    )
    leg = np.isfinite(hip[:, 0]) & np.isfinite(knee[:, 0]) & np.isfinite(ankle[:, 0])
    knee_angles = angle_at(hip, knee, ankle)
    if leg.sum() < config.min_leg_ratio * len(frames):
        return _all_unknown(clip, "insufficient_coverage")
    speed = moves.ankle_speed[side.side]
    times = moves.times
    foot = (ankle - hip) / moves.torso
    peak, top, second = _strike(times, speed, knee_angles, foot[:, 1], config)
    if second:
        return _all_unknown(clip, "multiple_actions")
    if contact_pts_ms is None and _strikes_again(times, speed, knee_angles, peak, config):
        return _all_unknown(clip, "unclear_kick_motion")
    marked = None
    if contact_pts_ms is not None:
        marked = _marked_strike(times, speed, knee_angles, foot, contact_pts_ms, config)
        if marked is not None:
            peak, top = marked
    if _legs_together(moves, side.side, peak, config):
        return _all_unknown(clip, "unclear_kick_motion")
    if contact_pts_ms is not None and marked is None:
        # No strike is near the mark: nothing says which movement is the kick.
        return _all_unknown(clip, "contact_mark_conflicts_with_motion")
    peak_ms = times[peak]
    assert peak_ms is not None  # noqa: S101

    onset = None
    if top is not None:
        top_ms = times[top]
        assert top_ms is not None  # noqa: S101
        onset = _last_turn(
            times,
            knee_angles,
            top_ms,
            config,
            highest=True,
            since_ms=top_ms - config.preparation_window_ms,
        )
        if onset is not None and (
            knee_angles[onset] - knee_angles[top] < config.min_flexion_change_deg
            or times[onset] == top_ms
            or not _seen_to_turn(times, knee_angles, onset, config)
        ):
            onset = None
    settle, settle_event = _settle(times, speed, peak, config)
    boundary_ms = contact_pts_ms if contact_pts_ms is not None else peak_ms
    boundary_event = "user_contact_mark" if contact_pts_ms is not None else "peak_ankle_speed"
    approach = None
    if onset is not None:
        onset_ms = times[onset]
        assert onset_ms is not None  # noqa: S101
        approach = _approach_start(moves, side.side, onset_ms, config)

    def at(i: int | None) -> int | None:
        return None if i is None else times[i]

    turn = None if top is None else _bent_most(times, knee_angles, top, config)
    spans: list[tuple[PhaseId, int | None, int | None, str, str, str]] = [
        (
            "approach",
            at(approach),
            at(onset),
            "hips_moving",
            "knee_flexion_onset",
            "no_approach_motion_observed",
        ),
        (
            "preparation",
            at(onset),
            at(turn),
            "knee_flexion_onset",
            "max_knee_flexion",
            "no_knee_flexion_observed",
        ),
        (
            "swing",
            at(turn),
            boundary_ms,
            "max_knee_flexion",
            boundary_event,
            "no_backswing_observed",
        ),
        (
            "follow_through",
            boundary_ms,
            at(settle),
            boundary_event,
            settle_event,
            "no_motion_after_peak",
        ),
    ]
    top_ms = at(top)
    settle_ms = at(settle)
    runs_on = _strikes_again(times, speed, knee_angles, peak, config, until=settle)
    # A ball cannot be struck while the leg still swings back or is still as bent (``top``), long
    # after that, nor after the foot has slowed.
    mark_conflicts = contact_pts_ms is not None and (
        (top_ms is not None and contact_pts_ms <= top_ms)
        or (top_ms is not None and contact_pts_ms - top_ms > config.backswing_window_ms)
        or (
            settle_event == "ankle_slowed" and settle_ms is not None and contact_pts_ms >= settle_ms
        )
    )
    result: list[PhaseInterval] = []
    for phase, start, end, start_event, end_event, missing in spans:
        by_mark = contact_pts_ms is not None and phase in ("swing", "follow_through")
        if phase == "follow_through" and contact_pts_ms is None and top is None:
            result.append(_unknown(clip, phase, "no_backswing_observed"))
            continue
        if by_mark and (mark_conflicts or (None not in (start, end) and start >= end)):  # type: ignore[operator]
            result.append(_unknown(clip, phase, "contact_mark_conflicts_with_motion"))
            continue
        if start is None or end is None or start >= end:
            result.append(_unknown(clip, phase, missing))
            continue
        if phase == "follow_through" and runs_on:
            result.append(_unknown(clip, phase, "unclear_kick_motion"))
            continue
        inside = _window(times, start, end)
        usable = sum(bool(leg[i]) for i in inside)
        ratio = round(usable / len(inside), 4) if inside else None
        covered = Coverage(numerator=usable, denominator=len(inside), ratio=ratio)
        if ratio is None or len(inside) < 2 or ratio < config.min_phase_coverage:
            result.append(_unknown(clip, phase, "insufficient_coverage"))
            continue
        result.append(
            PhaseInterval(
                phase_id=phase,
                clip_id=clip,
                status="observed",
                start_pts_ms=start,
                end_pts_ms=end,
                start_event=start_event,
                end_event=end_event,
                method=METHOD,
                method_version=METHOD_VERSION,
                validity="experimental_not_coach_validated",
                coverage=covered,
                reason=None,
            )
        )
    return result


def contact_check(
    side: KickingSide, phases: list[PhaseInterval], contact_pts_ms: int | None
) -> ContactMark:
    """The mark, and whether the movement around it looks like a kick: its swing or its
    follow-through was found. Otherwise the reason that says most."""
    if contact_pts_ms is None:
        return ContactMark(status="unknown", pts_ms=None)
    swing, after = (
        next(p for p in phases if p.phase_id == name) for name in ("swing", "follow_through")
    )
    if "observed" in (swing.status, after.status):
        return ContactMark(status="user_marked", pts_ms=contact_pts_ms, motion_check="supported")
    conflict = "contact_mark_conflicts_with_motion"
    against = conflict if conflict in (swing.reason, after.reason) else None
    return ContactMark(
        status="user_marked",
        pts_ms=contact_pts_ms,
        motion_check="not_supported",
        motion_reason=side.reason or against or after.reason or swing.reason,
    )
