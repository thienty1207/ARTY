"""W18: whose clip is it, and whose contact mark.

The session rules and their codes are in tests/evidence/SPEC-003/contracts/README.md
("Phiên hai clip"). PoseMotionResult is tested on the committed two-clip example; analyze_session
reads its session from the manifest, so wrong or equal ids there stay ``manifest_invalid``.
"""

import json
import math
import os
from pathlib import Path
from typing import Any

import pytest
from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.domain import Coverage
from app.modules.pose.ports import AnalysisCancelled, InputError

from tests.support.motion_document import summaries

# The repository contracts live outside backend/; the test stack mounts them and sets the variable.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
EXAMPLE = (CONTRACT_DIR / "pose_motion.v1.example.json").read_text(encoding="utf-8")
PERSONAL = "c1f1f4a0-0000-4000-8000-000000000001"
REFERENCE = "c1f1f4a0-0000-4000-8000-000000000002"


def _example(text: str = EXAMPLE) -> dict[str, Any]:
    return json.loads(text)


def _with_personal_id(clip_id: str) -> dict[str, Any]:
    """The example with the personal clip renamed everywhere it is named."""
    return _example(EXAMPLE.replace(PERSONAL, clip_id))


def _summaries(clip: dict[str, Any], phase: str | None, statistic: str, *bounds: int) -> None:
    """Adds what a complete motion states for one more scope."""
    motion = clip["motion"]
    series = {s["metric_id"]: s["values"] for s in motion["series"]}
    scope = (phase, statistic, *bounds)
    motion["observations"] += summaries(clip["pose"], series, [scope])


def _with_mark(index: int, pts_ms: int) -> dict[str, Any]:
    """The mark and the values of the frame at it: 0 and 80 ms are frames of the example."""
    data = _example()
    clip = data["clips"][index]
    clip["motion"]["contact"] = {"status": "user_marked", "pts_ms": pts_ms}
    nearest = min(max(pts_ms, 0), clip["pose"]["duration_ms"])
    _summaries(clip, None, "at_mark", nearest, nearest)
    return data


def _with_roles(*roles: str) -> dict[str, Any]:
    data = _example()
    for clip, role in zip(data["clips"], roles, strict=True):
        clip["pose"]["role"] = role
    return data


def _refusal(data: dict[str, Any]) -> str:
    with pytest.raises((ValueError, InputError)) as caught:
        PoseMotionResult.model_validate(data)
    errors = getattr(caught.value, "errors", None)
    # pydantic echoes the input; only the reader's own words may name the code
    return " | ".join(e["msg"] for e in errors()) if errors else str(caught.value)


def test_the_committed_example_is_a_session() -> None:
    result = PoseMotionResult.model_validate(_example())
    assert [c.pose.clip_id for c in result.clips] == [PERSONAL, REFERENCE]


def test_two_clips_with_one_id_are_refused() -> None:
    data = _example(EXAMPLE.replace(REFERENCE, PERSONAL))
    assert "clip_id_duplicate" in _refusal(data)


@pytest.mark.parametrize(
    "clip_id", ["a clip", "clip_1", "../etc/passwd", "a" * 65, "clip-é", "clip-1\n"]
)
def test_an_id_outside_the_manifest_form_is_refused(clip_id: str) -> None:
    data = _example(EXAMPLE.replace(PERSONAL, json.dumps(clip_id)[1:-1]))
    assert data["clips"][0]["pose"]["clip_id"] == clip_id
    assert "clip_id_invalid" in _refusal(data)


@pytest.mark.parametrize("clip_id", ["a", "A" * 64, "clip-1"])
def test_the_edges_of_the_id_form_are_accepted(clip_id: str) -> None:
    result = PoseMotionResult.model_validate(_with_personal_id(clip_id))
    assert result.clips[0].pose.clip_id == clip_id


def test_an_empty_id_is_refused() -> None:
    message = _refusal(_with_personal_id(""))
    assert "invalid_clip_id" in message or "clip_id_invalid" in message


@pytest.mark.parametrize(
    "roles",
    [
        ("reference", "personal"),
        ("personal", "personal"),
        ("reference", "reference"),
        ("single", "single"),
        ("personal", "single"),
    ],
    ids="-".join,
)
def test_two_clips_must_be_personal_then_reference(roles: tuple[str, str]) -> None:
    assert "role_mismatch" in _refusal(_with_roles(*roles))


@pytest.mark.parametrize("count", [0, 3])
def test_a_document_with_no_clip_or_three_is_refused(count: int) -> None:
    data = _example()
    third = json.loads(json.dumps(data["clips"][1]).replace(REFERENCE, "third"))
    data["clips"] = [*data["clips"], third][:count]
    assert "role_mismatch" in _refusal(data)


def test_a_single_clip_result_stays_readable() -> None:
    """``app.tools.pose_spike --single`` writes this: one clip, role "single"."""
    data = _example()
    data["session_id"] = None
    data["clips"] = data["clips"][:1]
    data["clips"][0]["pose"]["role"] = "single"
    assert len(PoseMotionResult.model_validate(data).clips) == 1


@pytest.mark.parametrize("index", [0, 1], ids=["personal", "reference"])
@pytest.mark.parametrize("beyond", [-1, 1], ids=["before", "after"])
def test_a_mark_outside_its_own_clip_is_refused(index: int, beyond: int) -> None:
    duration = _example()["clips"][index]["pose"]["duration_ms"]
    pts_ms = -1 if beyond < 0 else duration + 1
    assert "contact_mark_outside_clip" in _refusal(_with_mark(index, pts_ms))


@pytest.mark.parametrize("index", [0, 1], ids=["personal", "reference"])
def test_a_mark_on_the_first_or_last_instant_is_accepted(index: int) -> None:
    duration = _example()["clips"][index]["pose"]["duration_ms"]
    for pts_ms in (0, duration):
        result = PoseMotionResult.model_validate(_with_mark(index, pts_ms))
        assert result.clips[index].motion.contact.pts_ms == pts_ms
        assert result.clips[1 - index].motion.contact.pts_ms is None


# --- P14-01: the motion in a document belongs to the pose beside it


def _swap_motions(data: dict[str, Any]) -> None:
    first, second = data["clips"]
    first["motion"], second["motion"] = second["motion"], first["motion"]


def _name_another_clip(data: dict[str, Any]) -> None:
    data["clips"][0]["motion"]["clip_id"] = REFERENCE


def _name_another_clip_in_one_observation(data: dict[str, Any]) -> None:
    data["clips"][0]["motion"]["observations"][-1]["clip_id"] = REFERENCE


def _name_another_clip_in_one_phase(data: dict[str, Any]) -> None:
    data["clips"][0]["motion"]["phases"][0]["clip_id"] = REFERENCE


def _lose_a_value(data: dict[str, Any]) -> None:
    data["clips"][0]["motion"]["series"][-1]["values"].pop()


def _add_a_value(data: dict[str, Any]) -> None:
    data["clips"][0]["motion"]["series"][0]["values"].append(170.003)


@pytest.mark.parametrize("single", [False, True], ids=["session", "single"])
@pytest.mark.parametrize(
    "change",
    [
        _swap_motions,
        _name_another_clip,
        _name_another_clip_in_one_observation,
        _name_another_clip_in_one_phase,
        _lose_a_value,
        _add_a_value,
    ],
    ids=lambda change: change.__name__.strip("_"),
)
def test_a_motion_of_another_clip_is_refused(change: Any, single: bool) -> None:
    data = _example()
    change(data)
    if single:  # not a session, but its motion must still be its own
        data["clips"] = data["clips"][:1]
    message = _refusal(data)
    assert "motion_clip_mismatch" in message
    assert "170.003" not in message


# --- P14-02: a motion says only what the engine can write


def _motion(data: dict[str, Any]) -> dict[str, Any]:
    """The personal motion with one observed phase and its summaries, which the example lacks."""
    motion = data["clips"][0]["motion"]
    motion["phases"][2].update(
        status="observed", start_pts_ms=0, end_pts_ms=80, start_event="top", end_event="peak",
        validity="experimental_not_coach_validated", reason=None,
        coverage={"numerator": 2, "denominator": 3, "ratio": 0.6667},
    )  # fmt: skip
    _summaries(data["clips"][0], "swing", "median", 0, 80)
    return motion


def _set(path: str, value: Any) -> Any:
    """A change of one field: ``observations.0.value``."""

    def change(motion: dict[str, Any]) -> None:
        *parents, leaf = path.split(".")
        node: Any = motion
        for key in parents:
            node = node[int(key)] if key.isdigit() else node[key]
        node[leaf] = value

    return change


def _coverage(place: str, numerator: Any, denominator: Any, ratio: Any) -> Any:
    return _set(
        f"{place}.coverage",
        {"numerator": numerator, "denominator": denominator, "ratio": ratio},
    )


def _all(*changes: Any) -> Any:
    def change(motion: dict[str, Any]) -> None:
        for one in changes:
            one(motion)

    return change


_UNKNOWN = _all(
    _set("observations.0.validity", "unknown"),
    _set("observations.0.uncertainty_reason", "insufficient_coverage"),
)


def _repeat(motion: dict[str, Any]) -> None:
    motion["observations"].append(dict(motion["observations"][0]))


def _repeat_with_another_value(motion: dict[str, Any]) -> None:
    motion["observations"].append({**motion["observations"][0], "value": 12.0})


def _repeat_a_series(motion: dict[str, Any]) -> None:
    motion["series"].append(dict(motion["series"][0]))


def _reverse_the_phases(motion: dict[str, Any]) -> None:
    motion["phases"].reverse()


def _drop_a_phase(motion: dict[str, Any]) -> None:
    del motion["phases"][0]


def _repeat_a_phase(motion: dict[str, Any]) -> None:
    motion["phases"][1] = dict(motion["phases"][0])


def _mark_a_clip_without_a_mark(motion: dict[str, Any]) -> None:
    one = {**motion["observations"][0], "statistic": "at_mark", "end_pts_ms": 0}
    one["coverage"] = {"numerator": 1, "denominator": 1, "ratio": 1.0}
    motion["observations"].append(one)


CONTRADICTIONS: dict[str, tuple[Any, str]] = {
    "measured without a value": (_set("observations.0.value", None), "observation_inconsistent"),
    "measured with a reason": (
        _set("observations.0.uncertainty_reason", "no_frames"), "observation_inconsistent"),
    "measured from no frame": (
        _coverage("observations.0", 0, 3, 0.0), "observation_inconsistent"),
    "measured without a visibility": (
        _set("observations.0.min_visibility", None), "observation_inconsistent"),
    "unknown with a number": (_UNKNOWN, "observation_inconsistent"),
    "unknown without a reason": (
        _all(_UNKNOWN, _set("observations.0.value", None),
             _set("observations.0.uncertainty_reason", None)), "observation_inconsistent"),
    "unknown with an empty reason": (
        _all(_UNKNOWN, _set("observations.0.value", None),
             _set("observations.0.uncertainty_reason", "")), "observation_inconsistent"),
    "angle below its range": (_set("observations.0.value", -0.001), "value_out_of_range"),
    "angle above its range": (_set("observations.0.value", 180.001), "value_out_of_range"),
    "lean above its range": (_set("observations.6.value", 180.001), "value_out_of_range"),
    "series below its range": (_set("series.0.values", [None, -1.0, 9.0]), "value_out_of_range"),
    "impossible visibility": (_set("observations.0.min_visibility", 1.01), "invalid_confidence"),
    "contact unknown with a time": (_set("contact.pts_ms", 40), "contact_inconsistent"),
    "contact marked without a time": (
        _set("contact.status", "user_marked"), "contact_inconsistent"),
    "ratio of other counts": (_coverage("observations.0", 2, 3, 0.9), "coverage_mismatch"),
    "ratio without frames": (_coverage("observations.0", 0, 0, 0.0), "coverage_mismatch"),
    "no ratio over frames": (_coverage("observations.0", 2, 3, None), "coverage_mismatch"),
    "more usable than there are": (_coverage("observations.0", 4, 3, 1.3333), "coverage_mismatch"),
    "a negative count": (_coverage("observations.0", -1, 3, -0.3333), "coverage_mismatch"),
    "phase coverage of other counts": (_coverage("phases.2", 1, 3, 1.0), "coverage_mismatch"),
    "unknown metric": (_set("observations.0.metric_id", "ball_speed"), "unknown_metric"),
    "unknown series": (_set("series.0.metric_id", "ball_speed"), "unknown_metric"),
    "method of another metric": (
        _set("observations.0.method", "trunk_lean_image_plane"), "unknown_metric"),
    "repeated observation": (_repeat, "observation_duplicate"),
    "repeated with another value": (_repeat_with_another_value, "observation_duplicate"),
    "repeated series": (_repeat_a_series, "series_duplicate"),
    "phases out of order": (_reverse_the_phases, "phases_incomplete"),
    "a phase left out": (_drop_a_phase, "phases_incomplete"),
    "a phase twice": (_repeat_a_phase, "phases_incomplete"),
    "observed without events": (_set("phases.2.end_event", None), "phase_inconsistent"),
    "observed with an empty event": (_set("phases.2.start_event", ""), "phase_inconsistent"),
    "observed with a blank event": (_set("phases.2.end_event", " "), "phase_inconsistent"),
    "observed with a reason": (_set("phases.2.reason", "too_short"), "phase_inconsistent"),
    "observed without coverage": (_set("phases.2.coverage", None), "phase_inconsistent"),
    "observed but called unknown": (_set("phases.2.validity", "unknown"), "phase_inconsistent"),
    "phase unknown without a reason": (_set("phases.0.reason", None), "phase_inconsistent"),
    "phase unknown with an event": (_set("phases.0.start_event", "top"), "phase_inconsistent"),
    "phase unknown with a time": (_set("phases.0.end_pts_ms", 40), "phase_inconsistent"),
    "phase before the clip": (_set("phases.2.start_pts_ms", -1), "phases_overlap"),
    "observation of an unknown phase": (
        _set("observations.7.phase_id", "approach"), "observation_scope"),
    "observation with bounds of its own": (
        _set("observations.7.end_pts_ms", 40), "observation_scope"),
    "clip summary that starts late": (
        _set("observations.0.start_pts_ms", 40), "observation_scope"),
    "value at a mark nobody made": (_mark_a_clip_without_a_mark, "observation_scope"),
    "another side than the answer": (_set("kicking_side.side", "left"), "side_inconsistent"),
    "a side from nowhere": (_set("kicking_side.source", None), "side_inconsistent"),
    "an answer called inference": (
        _set("kicking_side.source", "motion_inference"), "side_inconsistent"),
    "no side and no reason": (
        _set("kicking_side", {"dominant_foot": None, "side": None, "source": None,
                              "image_side": None, "reason": None}), "side_inconsistent"),
    "an image side without a side": (
        _set("kicking_side", {"dominant_foot": None, "side": None, "source": None,
                              "image_side": "left", "reason": "no_kick_motion"}),
        "side_inconsistent"),
    "a visibility nobody saw": (_set("observations.0.min_visibility", 0.0), "value_mismatch"),
    "phases by another method": (_set("phases.0.method", "ball_speed"), "unknown_metric"),
    "a negative version of the phases": (
        _set("phases.2.method_version", -1), "unknown_metric"),
    "a negative version of a series": (_set("series.0.method_version", -1), "unknown_metric"),
    "more frames than show the leg": (_coverage("phases.2", 3, 3, 1.0), "coverage_mismatch"),
    "fewer frames than show the leg": (_coverage("phases.2", 1, 3, 0.3333), "coverage_mismatch"),
    "count as text": (_set("observations.0.coverage.numerator", "2"), "valid integer"),
    "count as a float": (_set("observations.0.coverage.denominator", 3.0), "valid integer"),
    "count as a truth value": (_set("observations.0.start_pts_ms", False), "valid integer"),
    "version as a float": (_set("series.0.method_version", 1.0), "valid integer"),
    "time as text": (_set("phases.2.end_pts_ms", "80"), "valid integer"),
    "mark as a float": (
        _set("contact", {"status": "user_marked", "pts_ms": 40.0}), "valid integer"),
    "value as text": (_set("observations.0.value", "177.998"), "valid number"),
}  # fmt: skip


def test_the_changed_example_is_readable_before_it_is_contradicted() -> None:
    data = _example()
    _motion(data)
    assert len(PoseMotionResult.model_validate(data).clips[0].motion.observations) == 14


@pytest.mark.parametrize(("change", "code"), CONTRADICTIONS.values(), ids=CONTRADICTIONS)
def test_a_motion_the_engine_cannot_write_is_refused(change: Any, code: str) -> None:
    data = _example()
    change(_motion(data))
    message = _refusal(data)
    assert code in message
    assert "ball_speed" not in message and "177.998" not in message


def test_a_value_without_its_landmark_is_refused() -> None:
    """W25, by a reader without NumPy: the right knee of the first frame is not to be measured."""
    data = _example()
    frame = data["clips"][0]["pose"]["frames"][0]
    frame["landmarks"][26][4] = 0.0
    frame["unusable"]["low_presence"] = [26]
    assert "value_mismatch: right_" in _refusal(data)


def test_a_value_of_other_coordinates_is_refused() -> None:
    data = _example()
    data["clips"][0]["pose"]["frames"][0]["landmarks"][27][0] += 0.001  # the left ankle
    assert "value_mismatch: left_knee_angle" in _refusal(data)


@pytest.mark.parametrize("value", [-180.0, -12.5, 180.0])
def test_a_trunk_may_lean_either_way(value: float) -> None:
    """The shoulders are 150 pixels from the hips, in that direction; no other joint is seen."""
    data = _example()
    clip = data["clips"][0]
    angle = math.radians(max(value, -179.9999))  # which is written as -180.0
    for frame in clip["pose"]["frames"][:2]:
        rows = frame["landmarks"]
        for shoulder, hip in ((11, 23), (12, 24)):
            rows[shoulder][0] = rows[hip][0] + 150 * math.sin(angle) / 1280
            rows[shoulder][1] = rows[hip][1] - 150 * math.cos(angle) / 720
        for joint in (13, 14, 25, 26):  # elbows and knees
            rows[joint][4] = 0.0
        frame["unusable"]["low_presence"] = [13, 14, 25, 26]
    motion = clip["motion"]
    for series in motion["series"]:
        series["values"] = [None] * 3
    motion["series"][6]["values"] = [value, value, None]
    motion["observations"].clear()
    _summaries(clip, None, "median", 0, 80)
    result = PoseMotionResult.model_validate(data)
    assert result.clips[0].motion.observations[6].value == value


@pytest.mark.parametrize("ratio", [0.0312, 0.0313])
def test_a_ratio_rounded_either_way_is_the_same_ratio(ratio: float) -> None:
    """1/32: Android rounds half up, Python half to even."""
    read = Coverage(numerator=1, denominator=32, ratio=ratio)
    assert (read.numerator, read.denominator, read.ratio) == (1, 32, ratio)


def test_an_unknown_value_keeps_its_evidence() -> None:
    """A refused clip has usable frames and still no value (W11)."""
    data = _example()
    _all(_UNKNOWN, _set("observations.0.value", None))(_motion(data))
    observation = PoseMotionResult.model_validate(data).clips[0].motion.observations[0]
    assert (observation.value, observation.coverage.numerator) == (None, 2)


def test_the_reader_knows_exactly_the_metrics_of_the_engine() -> None:
    pytest.importorskip("numpy")
    from app.modules.motion import domain, metrics

    expected = {m.metric_id: (metrics.ANGLE_METHOD, 0.0, 180.0) for m in metrics.ANGLES}
    expected[metrics.TRUNK_LEAN] = (metrics.LEAN_METHOD, -180.0, 180.0)
    assert expected == domain.METRICS


# --- analyze_session: the manifest names the session, the fake decoder and model supply the clips


@pytest.fixture
def gates() -> Any:
    """The manifest, fake facts and recorder of the S002 gate tests (they need numpy)."""
    pytest.importorskip("numpy")
    from tests.unit import test_analysis_session

    return test_analysis_session


def _run(gates: Any, recorder: Any, **options: Any) -> Any:
    from app.modules.analysis.manifest_input import parse_manifest
    from app.modules.analysis.session import analyze_session

    manifest = options.pop("manifest", None) or gates._manifest()
    result, _ = analyze_session(
        parse_manifest(json.dumps(manifest)), gates.FILES, recorder.adapters(), **options
    )
    return result


def _marks(result: Any) -> list[tuple[str, str, int | None]]:
    return [
        (c.pose.clip_id, c.motion.contact.status, c.motion.contact.pts_ms) for c in result.clips
    ]


@pytest.mark.parametrize(
    ("contacts", "personal", "reference"),
    [
        ({}, None, None),
        ({PERSONAL: 40}, 40, None),
        ({REFERENCE: 40}, None, 40),
        ({PERSONAL: 0, REFERENCE: 80}, 0, 80),
    ],
    ids=["no-mark", "personal-only", "reference-only", "two-marks"],
)
def test_a_mark_reaches_only_the_clip_it_names(
    gates: Any, contacts: dict[str, int], personal: int | None, reference: int | None
) -> None:
    result = _run(gates, gates._Recorder(), contacts=contacts)
    expected = [
        (clip_id, "unknown" if mark is None else "user_marked", mark)
        for clip_id, mark in ((PERSONAL, personal), (REFERENCE, reference))
    ]
    assert _marks(result) == expected


@pytest.mark.parametrize("pts_ms", [-1, 10**9], ids=["before", "after"])
@pytest.mark.parametrize("clip_id", [PERSONAL, REFERENCE], ids=["personal", "reference"])
def test_a_mark_outside_its_clip_is_refused_before_any_model_is_loaded(
    gates: Any, clip_id: str, pts_ms: int
) -> None:
    recorder = gates._Recorder()
    with pytest.raises(InputError) as caught:
        _run(gates, recorder, contacts={clip_id: pts_ms})
    assert caught.value.code == "contact_mark_outside_clip"
    assert recorder.estimators == [], "a clip was analysed before the session was checked"
    assert all(source.closed for _, source in recorder.sources)


def test_a_mark_for_a_clip_that_is_not_in_the_session_is_refused(gates: Any) -> None:
    recorder = gates._Recorder()
    with pytest.raises(InputError) as caught:
        _run(gates, recorder, contacts={PERSONAL: 40, "another-clip": 40})
    assert caught.value.code == "contact_unknown_clip"
    assert recorder.sources == []


def test_two_clips_with_one_id_never_reach_a_decoder(gates: Any) -> None:
    recorder = gates._Recorder()
    manifest = gates._set("reference_video.clip_id", PERSONAL)
    with pytest.raises(InputError) as caught:
        _run(gates, recorder, manifest=manifest, contacts={PERSONAL: 40})
    assert caught.value.code == "manifest_invalid"
    assert recorder.sources == []


@pytest.mark.parametrize("first", ["cancelled", "refused"])
def test_a_new_session_inherits_nothing_from_one_that_failed(gates: Any, first: str) -> None:
    recorder = gates._Recorder()
    if first == "cancelled":
        with pytest.raises(AnalysisCancelled):
            _run(
                gates,
                recorder,
                contacts={PERSONAL: 40, REFERENCE: 40},
                should_cancel=lambda: len(recorder.estimators) == 2,
            )
    else:
        with pytest.raises(InputError):
            _run(gates, recorder, contacts={PERSONAL: 40, REFERENCE: -1})
    result = _run(gates, gates._Recorder())
    assert _marks(result) == [(PERSONAL, "unknown", None), (REFERENCE, "unknown", None)]
    assert result.clips[0].motion.kicking_side.dominant_foot == "right"
    assert result.clips[1].motion.kicking_side.dominant_foot is None
