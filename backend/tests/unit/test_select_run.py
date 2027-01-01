"""What the runner of the selection experiment hands to the tracker (prompt17-criteria.json:
variants D and R, and ``choosing_again``). Version 3 of the tracker is not written yet, so a fake
stands in for it, and fakes stand in for the video, the model and the extraction.
"""

import json
import sys
import types
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app.modules.pose import extract, model_files
from app.modules.pose.adapters import mediapipe_pose
from app.modules.pose.domain import DecoderInfo, ModelRef
from app.modules.pose.ports import DecodedFrame, RawLandmark
from app.tools import subject_select
from app.tools.subject_select import Selection

from tests.support import select_run

ONE = {"time_ms": 0, "point": [0.5, 0.5]}
TWO = [ONE, {"time_ms": 1200, "box": [0.1, 0.2, 0.3, 0.4]}]


class Subject:
    def __init__(self) -> None:
        self.stage_ms: dict[str, float] = {}
        self.trace: list[Any] = []

    def close(self) -> None: ...


class Pose:
    def model_dump(self, **_: object) -> dict[str, Any]:
        return {}


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, dict[str, bool]]]:
    """Every ``open_subject`` call of a run: what it was given."""
    calls: list[tuple[Any, dict[str, bool]]] = []

    def open_subject(selection: Any, _spec: Any, _path: Any, **how: bool) -> Subject:
        calls.append((selection, how))
        return Subject()

    class Source:
        def __init__(self, _: Path) -> None: ...

        def close(self) -> None: ...

    def module(name: str, **holds: object) -> None:
        made = types.ModuleType(name)
        made.__dict__.update(holds)
        monkeypatch.setitem(sys.modules, name, made)

    times = types.SimpleNamespace(decode_ms=0.0, inference_ms=0.0, conversion_ms=0.0)
    module("app.modules.pose.adapters.pyav_source", PyAVFrameSource=Source)
    module("app.tools.pose_spike", network_reachable=lambda: False, memory_kb=lambda _: 0)
    monkeypatch.setattr(subject_select, "open_subject", open_subject)
    monkeypatch.setattr(mediapipe_pose, "MediaPipePoseEstimator", lambda *_: Subject())
    monkeypatch.setattr(extract, "extract_pose", lambda **_: (Pose(), times))
    return calls


def run_one(chosen: Any, variant: str) -> None:
    select_run.run_clip(Path("clip.mp4"), chosen, variant, None, Path("model"))


def times_of(given: Any) -> Any:
    return [one.time_ms for one in given] if isinstance(given, list) else given.time_ms


@pytest.mark.parametrize("variant", ["C", "D", "D0", "R"])
def test_one_choice_is_one_object(opened: list[Any], variant: str) -> None:
    run_one(ONE, variant)
    [(given, _)] = opened
    assert isinstance(given, Selection) and given.time_ms == 0 and given.point is not None


def test_r_gets_every_choice_of_a_clip_in_time_order(opened: list[Any]) -> None:
    run_one(TWO, "R")
    [(given, _)] = opened
    assert isinstance(given, list) and all(isinstance(one, Selection) for one in given)
    assert times_of(given) == [0, 1200]
    assert given[0].point is not None and given[1].box is not None


@pytest.mark.parametrize("variant", ["C", "D", "D0"])
def test_the_variants_of_one_choice_get_the_first_of_a_list(
    opened: list[Any], variant: str
) -> None:
    run_one(TWO, variant)
    [(given, _)] = opened
    assert isinstance(given, Selection) and given.time_ms == 0


def test_r_is_opened_like_d(opened: list[Any]) -> None:
    run_one(ONE, "D")
    run_one(ONE, "R")
    assert opened[0][1] == opened[1][1] == {"fixed": False, "torso": True}


@pytest.mark.parametrize("chosen", [[], TWO[::-1]], ids=["no choice", "out of order"])
def test_a_list_that_says_nothing_or_goes_back_in_time_is_not_run(
    opened: list[Any], chosen: list[Any]
) -> None:
    with pytest.raises(ValueError, match="choice"):
        run_one(chosen, "R")
    assert opened == []


@pytest.fixture
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[Any], Path]:
    def make(chosen: Any) -> Path:
        monkeypatch.setattr(
            model_files,
            "resolve_model",
            lambda *_: (SimpleNamespace(variant="lite", sha256="0" * 64), tmp_path),
        )
        (tmp_path / "selections.json").write_text(json.dumps({"aa11": chosen}), encoding="utf-8")
        (tmp_path / "results").mkdir()
        return tmp_path

    return make


def test_a_run_of_r_has_its_own_folder_and_warms_up_with_one_choice(
    opened: list[Any], folders: Callable[[Any], Path]
) -> None:
    work = folders(TWO)
    assert select_run.run(work, work, work / "results", ["R"], "lite") == 0
    assert [times_of(given) for given, _ in opened] == [0, [0, 1200]]
    assert [p.relative_to(work / "results").as_posix() for p in work.rglob("aa11.json")] == [
        "lite/R/aa11.json"
    ]


def test_only_d_and_r_are_opened_as_version_7(opened: list[Any]) -> None:
    for variant in ("C", "D0"):
        select_run.run_clip(Path("clip.mp4"), ONE, variant, None, Path("model"), alone=True)
    assert all("alone" not in how for _, how in opened)
    subject = select_run._open("R", None, None, Path("model"), True)  # pyright: ignore[reportPrivateUsage]
    assert isinstance(subject, Subject)
    assert opened[-1][1] == {"fixed": False, "torso": True, "alone": True}


def test_a_result_of_version_7_holds_what_is_known_after_the_last_picture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Four pictures: followed, let go of a doubt later (released), taken back, taken back."""
    body = [RawLandmark(0.5, 0.2 + i / 100, 0.0, 0.9, 0.9) for i in range(33)]

    class Doubts:
        model = ModelRef(
            model_id="fake",
            variant="lite",
            version="1",
            runtime="fake",
            sha256="0" * 64,
            runtime_version="1",
        )
        num_poses = 2

        def __init__(self) -> None:
            self.stage_ms: dict[str, float] = {}
            self.trace: list[Any] = []

        def detect(self, _: Any, now: int) -> Any:
            return [body] if now == 0 else []

        def finish(self) -> subject_select.Settled:
            return subject_select.Settled(released={33: body}, taken_back=(67, 100))

        def close(self) -> None: ...

    class Video:
        decoder = DecoderInfo(
            name="fake",
            version="1",
            codec="h264",
            rotation_degrees=0,
            coded_width=100,
            coded_height=200,
        )
        display_size = (100, 200)

        def __init__(self, _: Path) -> None: ...

        def frames(self) -> Any:
            return (DecodedFrame(at, None) for at in (7, 40, 74, 107))

        def close(self) -> None: ...

    made = types.ModuleType("app.modules.pose.adapters.pyav_source")
    made.__dict__["PyAVFrameSource"] = Video
    monkeypatch.setitem(sys.modules, made.__name__, made)
    monkeypatch.setattr(subject_select, "open_subject", lambda *_, **__: Doubts())
    result = select_run.run_clip(Path("clip.mp4"), ONE, "D", None, Path("model"), alone=True)
    frames = result["pose"]["frames"]
    assert [one["status"] for one in frames] == ["pose", "pose", "no_pose", "no_pose"]
    assert [one["source_pts_ms"] for one in frames] == [7, 40, 74, 107]
    assert result["pose"]["coverage"]["frames_with_one_pose"] == 2
    assert result["alone"] is True


def test_r_is_a_variant_that_can_be_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[list[str]] = []
    monkeypatch.setattr(select_run, "run", lambda *given: asked.append(list(given[3])) or 0)
    assert select_run.main(["--inside", "--variants", "D,R"]) == 0
    assert asked == [["D", "R"]]


def test_every_result_of_a_run_names_its_maker_and_another_maker_cannot_resume_it(
    opened: list[Any], folders: Callable[[Any], Path]
) -> None:
    work = folders(TWO)
    assert select_run.run(work, work, work / "results", ["R"], "lite") == 0
    out = work / "results" / "lite" / "R" / "aa11.json"
    first = json.loads(out.read_text(encoding="utf-8"))["made_by"]
    assert (first["method"]["version"], first["model"]) == (
        3,
        {"variant": "lite", "sha256": "0" * 64},
    )
    assert select_run.run(work, work, work / "results", ["R"], "lite") == 0  # the same maker
    with pytest.raises(SystemExit, match="new --results folder"):
        select_run.run(work, work, work / "results", ["R"], "lite", alone=True)
