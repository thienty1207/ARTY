"""The experimental reliability rules (arty.reliability v0), on synthetic skeletons only."""

from collections.abc import Callable
from typing import Any

import pytest

pytest.importorskip("numpy")

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.analyze import analyze_clip
from app.modules.motion.domain import ClipMotion
from app.modules.motion.phases import PhaseConfig
from app.modules.motion.reliability import (
    RULES_VERSION,
    ReliabilityRules,
    Verdict,
    assess,
    gate,
)
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import RawLandmark

from tests.support.pose_synthetic import (
    Body,
    clip,
    kick,
    landmarks,
    sequence,
    standing,
    upside_down,
)

# Nobody marked a contact in most of these clips; the tests are about gaps inside the phases.
GUESS = PhaseConfig(guess_without_mark=True)
PREPARATION = range(32, 44)  # the clean kick at 30 fps: preparation 1067-1433 ms


def _hidden(names: str, frames: set[int]) -> Callable[[int], tuple[str, ...]]:
    return lambda i: (names,) if i in frames else ()


def _analyse(pose: PoseSequence, mark: int | None = None) -> ClipMotion:
    return analyze_clip(pose, dominant_foot="right", contact_pts_ms=mark, config=GUESS)


def _verdicts(pose: PoseSequence, **rules: Any) -> dict[tuple[str, str | None, str], Verdict]:
    motion = _analyse(pose)
    found = assess(pose, motion, ReliabilityRules(**rules), GUESS)
    return {(v.metric_id, v.phase_id, v.statistic): v for v in found}


def _jumped(frames: dict[int, float]) -> PoseSequence:
    """The kick with the right wrist thrown far away on some frames."""
    times = [round(i * 1000 / 30) for i in range(78)]

    def body(i: int, t: int) -> Body:
        points = kick(t / 1000)
        if i in frames:
            x, y = points["right_wrist"]
            points["right_wrist"] = (x + frames[i], y - frames[i])
        return points

    bodies: list[list[list[RawLandmark]]] = [
        [landmarks(body(i, t), 1280, 720)] for i, t in enumerate(times)
    ]
    return sequence(bodies, times)


def test_a_clean_kick_keeps_most_values_and_leaves_them_unchanged() -> None:
    pose = clip(kick)
    motion = _analyse(pose)
    gated = gate(motion, assess(pose, motion, config=GUESS))
    before = [o for o in motion.observations if o.value is not None]
    kept = [o for o in gated.observations if o.value is not None]
    assert len(kept) >= 0.8 * len(before)  # the rules must not answer "unknown" for everything
    assert all(o in motion.observations for o in kept)


def _two_of_four_swing_frames() -> PoseSequence:
    """At 15 fps the swing has four frames; the right elbow is hidden in two of them."""
    clean = clip(kick, fps=15)
    swing = next(p for p in _analyse(clean).phases if p.phase_id == "swing")
    assert swing.start_pts_ms is not None and swing.end_pts_ms is not None
    inside = [
        f.index
        for f in clean.frames
        if f.pts_ms is not None and swing.start_pts_ms <= f.pts_ms <= swing.end_pts_ms
    ]
    assert len(inside) == 4
    return clip(kick, fps=15, hidden=_hidden("right_elbow", set(inside[2:])))


def test_two_usable_frames_are_too_few_but_were_enough_for_the_engine() -> None:
    pose = _two_of_four_swing_frames()
    strict = _verdicts(pose, probe_offset_torso=0.0)
    elbow = strict["right_elbow_angle", "swing", "median"]
    assert elbow.usable_frames == 2
    assert elbow.reasons == ("too_few_frames",)
    lenient = _verdicts(pose, min_usable_frames=1, probe_offset_torso=0.0)
    assert lenient["right_elbow_angle", "swing", "median"].reliable


def test_one_frame_jumps_make_a_phase_value_unstable() -> None:
    pose = _jumped({35: 200.0, 39: 200.0})
    verdict = _verdicts(pose, probe_offset_torso=0.0)["right_elbow_angle", "preparation", "median"]
    assert verdict.spikes == 2
    assert "unstable_landmarks" in verdict.reasons


@pytest.mark.parametrize(
    ("fps", "speed"), [(24.0, 1.0), (25.0, 1.0), (30.0, 1.0), (60.0, 1.0), (30.0, 1.3)]
)
def test_fast_but_smooth_motion_is_not_called_jittery(fps: float, speed: float) -> None:
    pose = clip(lambda t: kick(t * speed), fps=fps)
    verdicts = _verdicts(pose, probe_offset_torso=0.0)
    assert verdicts
    assert not any("unstable_landmarks" in v.reasons for v in verdicts.values())


def test_a_long_blind_stretch_inside_a_phase_is_reported() -> None:
    pose = clip(kick, hidden=_hidden("right_elbow", set(PREPARATION[2:7])))
    verdict = _verdicts(pose, probe_offset_torso=0.0)["right_elbow_angle", "preparation", "median"]
    assert verdict.longest_gap_ms is not None and verdict.longest_gap_ms > 150
    assert "insufficient_temporal_coverage" in verdict.reasons


def test_a_second_person_in_the_swing_is_refused_there_not_for_the_whole_clip() -> None:
    pose = clip(kick, people=lambda i: 2 if i == 44 else 1)
    verdicts = _verdicts(pose, probe_offset_torso=0.0)
    assert "multiple_people" in verdicts["right_knee_angle", "swing", "median"].reasons
    assert verdicts["right_knee_angle", None, "median"].reliable


def test_a_value_at_the_contact_mark_needs_no_frame_count() -> None:
    pose = clip(kick)
    motion = _analyse(pose, mark=1600)
    marked = [v for v in assess(pose, motion, config=GUESS) if v.statistic == "at_mark"]
    assert marked
    assert not any("too_few_frames" in v.reasons for v in marked)


def test_too_many_frames_without_a_time_mark_every_value() -> None:
    times = [None if i % 5 == 4 else round(i * 1000 / 30) for i in range(78)]
    bodies = [[landmarks(kick(i / 30), 1280, 720)] for i in range(78)]
    verdicts = _verdicts(sequence(bodies, times), probe_offset_torso=0.0)
    assert verdicts
    assert all("invalid_timestamps" in v.reasons for v in verdicts.values())


def test_gating_keeps_the_coverage_and_method_and_stays_a_v1_result() -> None:
    pose = _two_of_four_swing_frames()
    motion = _analyse(pose)
    gated = gate(motion, assess(pose, motion, config=GUESS))
    changed = [
        (a, b) for a, b in zip(motion.observations, gated.observations, strict=True) if a != b
    ]
    assert changed
    for before, after in changed:
        assert after.value is None and after.validity == "unknown"
        assert after.uncertainty_reason
        assert after.coverage == before.coverage
        assert (after.method, after.method_version) == (before.method, before.method_version)
    result = PoseMotionResult(session_id=None, clips=[ClipAnalysis(pose=pose, motion=gated)])
    assert PoseMotionResult.model_validate_json(result.model_dump_json()) == result


def test_the_probe_is_reproducible_and_a_person_standing_keeps_every_value() -> None:
    pose = clip(standing)
    motion = _analyse(pose)
    first, second = assess(pose, motion, config=GUESS), assess(pose, motion, config=GUESS)
    assert first == second
    assert first and all(v.reliable for v in first)
    assert ReliabilityRules().version == RULES_VERSION


def test_the_evaluation_never_adds_values_and_keeps_some() -> None:
    from tests.support.reliability_eval import evaluate_synthetic

    summary = evaluate_synthetic()["summary"]
    assert summary["baseline"]["dropped"] == 0
    for name, entry in summary.items():
        assert entry["kept"] > 0, name
        assert entry["kept"] + entry["dropped"] == summary["baseline"]["kept"], name


def test_a_lean_that_crosses_180_degrees_is_steady() -> None:
    """P14-18: -179 and 179 degrees are 2 apart, for the jitter, the spikes and the probe."""
    # An odd number of frames: the engine's median is then a frame's own lean. Of an even number
    # it can be the mean of -179 and 179, a separate defect of the metric.
    pose = clip(lambda t: upside_down(round(t * 30)), seconds=2.5)
    motion = _analyse(pose)
    lean = next(s for s in motion.series if s.metric_id == "trunk_lean_image_plane")
    assert lean.values[:3] == pytest.approx([179.0, 179.0, -179.0], abs=0.01)
    verdict = next(
        v for v in assess(pose, motion, config=GUESS) if v.metric_id == "trunk_lean_image_plane"
    )
    assert verdict.spikes == 0
    assert verdict.variability_degrees == pytest.approx(1.0, abs=0.01)
    # Both ends of the trunk move at most 0.02 torso lengths each way, under 2.4 degrees, on a
    # lean 1 degree to either side of straight down.
    assert verdict.probe_shift_degrees is not None and verdict.probe_shift_degrees < 2.4 + 2.0
    assert verdict.reliable
