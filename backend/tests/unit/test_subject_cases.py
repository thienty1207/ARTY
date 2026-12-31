"""The recorded decisions about the chosen person that the Dart version has to repeat (ADR-033)."""

import json
import os
from pathlib import Path
from typing import Any, get_args

import pytest
from app.tools.subject_select import (
    LOST,
    MET,
    NOBODY,
    SEVERAL,
    Selection,
    State,
    TorsoPatch,
)

from tests.support import subject_cases

CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
CASES = CONTRACT_DIR / "subject_cases.v1.json.gz"


@pytest.fixture(scope="module")
def cases() -> list[dict[str, Any]]:
    document = subject_cases.read(CASES)
    assert document["schema"] == subject_cases.SCHEMA
    return document["cases"]


def test_every_scene_is_there(cases: list[dict[str, Any]]) -> None:
    assert [case["name"] for case in cases] == [scene.name for scene in subject_cases.scenes()]
    assert CASES.stat().st_size < 1_500_000


def test_every_state_and_reason_is_reached(cases: list[dict[str, Any]]) -> None:
    steps = {
        (frame["step"][0], frame["step"][1])
        for case in cases
        for frame in case["frames"]
        if "step" in frame
    }
    assert {state for state, _ in steps} == {*get_args(State.__value__)} - {"provisional"}
    assert {reason for _, reason in steps} == {
        None,
        "before_selection",
        "no_frame_at_that_time",
        "another_body",
        "torso_differs",
        *(NOBODY, SEVERAL, LOST, MET),
    }


def test_the_calls_can_be_asked_over_the_bridge(cases: list[dict[str, Any]]) -> None:
    """Regions inside the picture, and as many positions as frontend/pigeons/pose_session.dart
    takes in one call."""
    torso = TorsoPatch.ROWS * TorsoPatch.COLUMNS
    sizes = {torso, torso * len(TorsoPatch.SHIFTS) ** 2}
    asked: set[int] = set()
    for case in cases:
        width, height = case["size"]
        for choice in case["choices"]:
            Selection.model_validate(choice)
        for call in (call for frame in case["frames"] for call in frame.get("calls", ())):
            if "look" in call:
                x, y, wide, tall = call["look"]
                assert 0 <= x < x + wide <= width
                assert 0 <= y < y + tall <= height
                assert all(len(pose) == 33 * 5 for pose in call["poses"])
                continue
            assert all(0 <= x < width for columns, _ in call["at"] for x in columns)
            assert all(0 <= y < height for _, rows in call["at"] for y in rows)
            assert all(ord(one) - 48 < len(case["palette"]) for one in call["rgb"])
            count = sum(len(columns) * len(rows) for columns, rows in call["at"])
            assert count == len(call["rgb"])
            asked.add(count)
    assert asked == sizes
    assert max(sizes) <= 3200


def test_the_recorded_cases_are_what_the_code_decides(cases: list[dict[str, Any]]) -> None:
    pytest.importorskip("numpy", reason="only the recorded cases can be read without NumPy")
    by_name = {case["name"]: case for case in cases}
    for scene in subject_cases.scenes():
        now = json.loads(json.dumps(subject_cases.record(scene), allow_nan=False))
        assert now == by_name[scene.name], (
            f"{scene.name} differs: run python -m tests.support.subject_cases and look at why"
        )
