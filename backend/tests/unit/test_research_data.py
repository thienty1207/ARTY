"""Which research recordings a tool may open, where they may lie, and what is said of a group."""

import importlib
import json
import math
from pathlib import Path

import pytest

from tests.support import research_data
from tests.support.research_data import ResearchDataError, allow, over_people


@pytest.fixture
def register(tmp_path: Path) -> Path:
    file = tmp_path / "sources.json"
    listed = [
        {"id": "good", "use": "allowed", "status": "consent and licence found"},
        {"id": "bad", "use": "excluded", "status": "no consent found"},
        {"id": "unsaid", "status": "allowed for research"},
    ]
    file.write_text(json.dumps({"sources": listed}), encoding="utf-8")
    return file


@pytest.mark.parametrize("name", ["bad", "unsaid", "unknown"])
def test_only_a_dataset_that_is_registered_as_allowed_is_opened(
    register: Path, tmp_path: Path, name: str
) -> None:
    with pytest.raises(ResearchDataError, match=name):
        allow(name, [tmp_path], register)
    assert allow("good", [tmp_path, None], register)["id"] == "good"


@pytest.mark.parametrize("deep", ["", "a/b"])
def test_data_about_people_does_not_lie_in_a_checkout(
    register: Path, tmp_path: Path, deep: str
) -> None:
    checkout = tmp_path / "checkout"
    (checkout / ".git").mkdir(parents=True)
    with pytest.raises(ResearchDataError, match="outside every Git checkout"):
        allow("good", [tmp_path / "data", checkout / deep], register)


def test_the_real_register_says_of_every_dataset_whether_it_may_be_used() -> None:
    listed = json.loads(research_data.REGISTER.read_text(encoding="utf-8"))["sources"]
    assert {one["id"]: one["use"] for one in listed}["comfi"] == "excluded"
    assert {one["use"] for one in listed} <= {"allowed", "excluded"}
    for one in listed:
        if one["use"] == "allowed":  # evidence of the licence and of the people's consent
            assert one["license"] and one["page"] and "consent" in one["people"]


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("accuracy_run", ["--data", ".", "--work", ".", "--models", "."]),
        ("accuracy_judge", ["--data", ".", "--work", ".", "--out", "out.json"]),
        ("accuracy_follow", ["taps", "--data", ".", "--out", "taps.json"]),
    ],
)
def test_the_tools_of_the_excluded_dataset_do_not_run(
    tool: str, arguments: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if tool != "accuracy_run":
        pytest.importorskip("numpy")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ResearchDataError, match="comfi may not be used"):
        importlib.import_module(f"tests.support.{tool}").main(arguments)
    assert not list(tmp_path.iterdir())


def test_a_group_of_fewer_than_five_says_only_how_many_they_are() -> None:
    assert over_people([1.0, 2.0, 3.0, 4.0]) == {
        "people": 4,
        "without_a_value": 0,
        "mean": None,
        "median": None,
    }
    assert over_people([1.0, None, 2.0, 3.0, math.nan, 4.0, 10.0]) == {
        "people": 5,
        "without_a_value": 2,
        "mean": 4.0,
        "median": 3.0,
    }
    assert over_people([])["people"] == 0
