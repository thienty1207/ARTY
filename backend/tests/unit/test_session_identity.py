"""W18: whose clip is it, and whose contact mark.

The session rules and their codes are in tests/evidence/SPEC-003/contracts/README.md
("Phiên hai clip"). PoseMotionResult is tested on the committed two-clip example; analyze_session
reads its session from the manifest, so wrong or equal ids there stay ``manifest_invalid``.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest
from app.modules.analysis.result import PoseMotionResult
from app.modules.pose.ports import AnalysisCancelled, InputError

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


def _with_mark(index: int, pts_ms: int) -> dict[str, Any]:
    data = _example()
    data["clips"][index]["motion"]["contact"] = {"status": "user_marked", "pts_ms": pts_ms}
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
