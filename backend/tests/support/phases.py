"""The invariant every phase result must keep, whatever the clip or the contact mark."""

from app.modules.motion.domain import ClipMotion


def assert_phase_invariants(motion: ClipMotion, duration_ms: int) -> None:
    """Approach, preparation, swing, follow-through: observed ones are inside the clip, span at
    least two frames and never overlap; unknown ones have no boundary and say why."""
    assert [p.phase_id for p in motion.phases] == [
        "approach",
        "preparation",
        "swing",
        "follow_through",
    ]
    previous_end = 0
    for phase in motion.phases:
        if phase.status == "observed":
            assert phase.start_pts_ms is not None and phase.end_pts_ms is not None
            assert previous_end <= phase.start_pts_ms < phase.end_pts_ms <= duration_ms, phase
            assert phase.validity == "experimental_not_coach_validated"
            assert phase.coverage is not None and phase.coverage.denominator >= 2, phase
            previous_end = phase.end_pts_ms
        else:
            assert (phase.start_pts_ms, phase.end_pts_ms, phase.coverage) == (None, None, None)
            assert phase.reason
    observed = {p.phase_id for p in motion.phases if p.status == "observed"}
    summarised = {o.phase_id for o in motion.observations if o.phase_id is not None}
    assert summarised <= observed, "an unknown phase must have no measurement"
