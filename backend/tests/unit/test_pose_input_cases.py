"""W17: what a PoseSequence reader must refuse, and what stays measurable.

The cases are tests/contract/pose_input_cases.v1.json, shared with Dart; the rules they state are in
tests/evidence/SPEC-003/contracts/README.md ("Kiểm tra tính nhất quán"). The expectations are
written from those rules, never read back from an engine.
"""

import copy
import gzip
import json
import math
import os
from pathlib import Path
from typing import Any

import pytest
from app.modules.pose.domain import PoseSequence
from app.modules.pose.ports import InputError
from pydantic import ValidationError

# The repository contracts live outside backend/; the test stack mounts them and sets the variable.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
_FIXTURE = json.loads((CONTRACT_DIR / "pose_input_cases.v1.json").read_text(encoding="utf-8"))
_BASES = {
    case["name"]: case
    for case in json.loads(
        gzip.decompress((CONTRACT_DIR / _FIXTURE["base_file"]).read_bytes()).decode("utf-8")
    )["cases"]
}
CASES: list[dict[str, Any]] = _FIXTURE["cases"]
REFUSED = [case for case in CASES if "refused" in case]
ACCEPTED = [case for case in CASES if "accepted" in case]


def _named(case: dict[str, Any]) -> str:
    return case["name"]


def _step(node: Any, key: str, create: bool) -> list[Any]:
    """The nodes one path segment leads to."""
    if key == "*":
        return [frame for frame in node if frame["status"] == "pose"]
    if isinstance(node, list):
        return [node[int(key)]]
    if create and node.get(key) is None:
        node[key] = {}
    return [node[key]]


def _apply(document: dict[str, Any], edit: dict[str, Any]) -> None:
    removing = "remove" in edit
    *parents, leaf = (edit["remove"] if removing else edit["set"]).split(".")
    nodes: list[Any] = [document]
    for key in parents:
        nodes = [child for node in nodes for child in _step(node, key, create=not removing)]
    assert nodes, f"the edit reaches nothing: {edit}"
    for node in nodes:
        if removing:
            del node[leaf]
        elif isinstance(node, list):
            node[int(leaf)] = copy.deepcopy(edit["value"])
        else:
            node[leaf] = copy.deepcopy(edit["value"])


def _document(case: dict[str, Any]) -> dict[str, Any]:
    document = copy.deepcopy(_BASES[case["base"]]["pose"])
    for edit in case["edits"]:
        _apply(document, edit)
    return document


def _from_object(document: dict[str, Any]) -> PoseSequence:
    return PoseSequence.model_validate(document)


def _from_text(document: dict[str, Any]) -> PoseSequence:
    return PoseSequence.model_validate_json(json.dumps(document))


def _messages(error: Exception) -> str:
    """The reader's own words, without the input that pydantic echoes back."""
    if isinstance(error, ValidationError):
        return " | ".join(f"{e['loc']}: {e['msg']}" for e in error.errors())
    return str(error)


def test_the_shared_cases_are_sound() -> None:
    """Every base is read as it is, and every edited case really differs from its base."""
    assert REFUSED and ACCEPTED
    assert len({case["name"] for case in CASES}) == len(CASES)
    for case in CASES:
        base = _BASES[case["base"]]["pose"]
        _from_object(copy.deepcopy(base))
        if case["edits"]:
            assert json.dumps(_document(case)) != json.dumps(base), case["name"]


@pytest.mark.parametrize("case", REFUSED, ids=_named)
def test_refused(case: dict[str, Any]) -> None:
    document = _document(case)
    before = json.dumps(document)
    for read in (_from_object, _from_text):
        with pytest.raises((ValueError, InputError)) as caught:
            read(document)
        if case["refused"] is not None:
            assert case["refused"] in _messages(caught.value)
    assert json.dumps(document) == before


@pytest.mark.parametrize("case", ACCEPTED, ids=_named)
def test_accepted_is_read(case: dict[str, Any]) -> None:
    document = _document(case)
    before = json.dumps(document)
    assert _from_object(document) == _from_text(document)
    assert json.dumps(document) == before


@pytest.mark.parametrize("case", ACCEPTED, ids=_named)
def test_accepted_measures_only_what_has_evidence(case: dict[str, Any]) -> None:
    pytest.importorskip("numpy")  # the engine needs the worker libraries, as in the other suites
    from app.modules.motion.analyze import analyze_clip

    sequence = _from_object(_document(case))
    motion = analyze_clip(sequence, dominant_foot=_BASES[case["base"]].get("dominant_foot"))
    found = {
        o.metric_id: o
        for o in motion.observations
        if o.phase_id is None and o.statistic == "median"
    }
    actual = {
        metric: {
            "validity": found[metric].validity,
            "coverage": [found[metric].coverage.numerator, found[metric].coverage.denominator],
            "reason": found[metric].uncertainty_reason,
        }
        for metric in case["accepted"]
    }
    assert actual == case["accepted"]
    for metric in case["accepted"]:
        assert (found[metric].value is None) == (found[metric].validity == "unknown"), metric


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf], ids=["nan", "inf", "-inf"])
@pytest.mark.parametrize(
    "path",
    [
        "frames.0.landmarks.26.0",
        "frames.0.landmarks.26.2",
        "frames.0.landmarks.26.3",
        "frames.0.landmarks.26.4",
        "thresholds.min_visibility",
        "thresholds.min_presence",
        "thresholds.edge_margin",
        "coverage.pose_ratio",
    ],
)
def test_a_number_that_is_not_finite_is_refused(path: str, value: float) -> None:
    """JSON cannot carry these; a caller holding the object still can."""
    document = copy.deepcopy(_BASES["knee_90_degrees"]["pose"])
    _apply(document, {"set": path, "value": value})
    with pytest.raises((ValueError, InputError)):
        _from_object(document)
