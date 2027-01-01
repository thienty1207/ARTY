"""A run with fewer looks (S4) through the runner, the judge and the table: a skipped picture is in
no result, no share counts it, and the numbers never pass for those of the full rate. The video and
the follower are fakes, and the truth is made up."""

import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app.modules.pose.domain import DecoderInfo, ModelRef, PoseFrame
from app.modules.pose.extract import frame_coverage
from app.modules.pose.ports import DecodedFrame, RawLandmark
from app.tools import subject_select

from tests.support import sampling, select_run, select_summary, select_work
from tests.support import select_judge17 as j
from tests.unit.test_select_judge17 import TIMES, made_pose, made_work, result, selections, write
from tests.unit.test_select_summary import SPEC, content, entry, record

CHOSEN = {"time_ms": 0, "point": [0.5, 0.5]}


class Follower:
    model = ModelRef(
        model_id="fake", variant="lite", version="1", runtime="fake", sha256="0" * 64,
        runtime_version="1",
    )  # fmt: skip
    num_poses = 2

    def __init__(self) -> None:
        self.stage_ms: dict[str, float] = {}
        self.trace: list[Any] = []
        self.asked: list[int] = []

    def detect(self, _: Any, now: int) -> Any:
        self.asked.append(now)
        state = "unsure" if now == 133 else "following"
        self.trace.append(subject_select.Step(now, state, None, None))
        return [[RawLandmark(0.5, 0.2 + i / 100, 0.0, 0.9, 0.9) for i in range(33)]]

    def close(self) -> None: ...


class Video:
    decoder = DecoderInfo(
        name="fake", version="1", codec="h264", rotation_degrees=0, coded_width=100,
        coded_height=200,
    )  # fmt: skip
    display_size = (100, 200)

    def __init__(self, _: Path) -> None: ...

    def frames(self) -> Any:
        return (DecodedFrame(7 + at, None) for at in (0, 33, 67, 100, 133, 167, 200, 233, 267))

    def close(self) -> None: ...


@pytest.fixture
def follower(monkeypatch: pytest.MonkeyPatch) -> Follower:
    made = types.ModuleType("app.modules.pose.adapters.pyav_source")
    made.__dict__["PyAVFrameSource"] = Video
    monkeypatch.setitem(sys.modules, made.__name__, made)
    one = Follower()
    monkeypatch.setattr(subject_select, "open_subject", lambda *_, **__: one)
    return one


def test_a_skipped_picture_reaches_no_model_and_no_result(follower: Follower) -> None:
    """Unsure on 133, so 167 is looked at; from there 233, and 267 is the last picture."""
    made = select_run.run_clip(Path("clip.mp4"), CHOSEN, "R", None, Path("model"), fewer_looks=True)
    seen = [0, 67, 133, 167, 233, 267]
    assert follower.asked == seen
    assert [one["pts_ms"] for one in made["pose"]["frames"]] == seen
    assert [one["source_pts_ms"] for one in made["pose"]["frames"]] == [7 + t for t in seen]
    assert made["pose"]["coverage"]["frames_decoded"] == len(made["trace"]) == 6
    assert made["looks"] == {"decoded": 9, "looked_at": [0, 2, 4, 5, 7, 8]}


def test_a_choice_is_always_looked_at(follower: Follower) -> None:
    later = CHOSEN | {"time_ms": 33}
    select_run.run_clip(
        Path("clip.mp4"), [CHOSEN, later], "R", None, Path("model"), fewer_looks=True
    )
    assert follower.asked[:3] == [0, 33, 100]


def test_without_the_option_nothing_is_new(follower: Follower) -> None:
    made = select_run.run_clip(Path("clip.mp4"), CHOSEN, "R", None, Path("model"))
    assert len(follower.asked) == 9
    assert set(made) == {"pose", "trace", "timings_ms", "error"}


@pytest.mark.parametrize("variant", ["A", "C"])
def test_a_variant_that_does_not_say_whether_he_is_followed_is_refused(variant: str) -> None:
    with pytest.raises(ValueError, match="D, D0, R"):
        select_run.run_clip(Path("x.mp4"), CHOSEN, variant, None, Path("m"), fewer_looks=True)
    with pytest.raises(SystemExit):
        select_run.main(["--inside", "--variants", f"R,{variant}", "--fewer-looks"])


def test_the_option_reaches_the_container_and_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[list[str]] = []
    monkeypatch.setattr(select_run, "prepare_code", lambda _: None)
    monkeypatch.setattr(
        select_run.subprocess, "run",
        lambda command, **_: ran.append(command) or SimpleNamespace(returncode=0),
    )  # fmt: skip
    select_run.run_container(tmp_path, "R", "lite", "s1", "2g")
    select_run.run_container(tmp_path, "R", "lite", "s1", "2g", fewer_looks=True)
    assert ran[1] == [*ran[0], "--fewer-looks"]
    asked: list[Any] = []
    monkeypatch.setattr(select_run, "run", lambda *given: asked.append(given[5:]) or 0)
    select_run.main(["--inside", "--variants", "R"])
    select_run.main(["--inside", "--variants", "R", "--fewer-looks"])
    assert asked == [(False,), (False, True)]


def test_the_maker_says_that_the_rate_was_lowered() -> None:
    full, fewer = (select_run.made_by("R", False, SPEC, lowered) for lowered in (False, True))
    assert set(full["method"]) == {"name", "version", "code_sha256"}
    assert fewer["method"] == full["method"] | {"rate": sampling.stamp()}


# ---- judge and table ----


def fewer_result(work: Path, folder: str, opaque: str, states: str, looked_at: list[int]) -> None:
    """Of six pictures only ``looked_at`` are in the result."""
    result(work, folder, "R", opaque, "ffffff")
    path = work / folder / "lite" / "R" / f"{opaque}.json"
    made = json.loads(path.read_text(encoding="utf-8"))
    frames = [made["pose"]["frames"][i] | {"index": n} for n, i in enumerate(looked_at)]
    words = {"f": "following", "l": "lost"}
    made["trace"] = [
        made["trace"][i] | {"state": words[s]} for i, s in zip(looked_at, states, strict=True)
    ]
    pose = made_pose().model_copy(update={"frames": [PoseFrame(**one) for one in frames]})
    pose = pose.model_copy(update={"coverage": frame_coverage(pose.frames)})
    made["pose"] = pose.model_dump(mode="json")
    made["looks"] = {"decoded": len(TIMES), "looked_at": looked_at}
    made["made_by"]["method"]["rate"] = sampling.stamp()
    write(path, made)


def test_the_judge_counts_only_the_pictures_looked_at(tmp_path: Path) -> None:
    pytest.importorskip("numpy")
    work, (one,) = made_work(tmp_path, 1)
    fewer_result(work, "s1", one, "ffff", [0, 2, 4, 5])
    _, records, _ = j.judge_works([work], ["final17"], "s1", variants=["R"])
    [found] = records
    assert found["failed"] is None and found["role"] == "cccc"
    assert found["times_ms"] == [TIMES[i] for i in (0, 2, 4, 5)]
    assert (found["frames"], found["decoded"], found["looked_at"]) == (4, 6, 4)


def test_a_result_that_does_not_say_what_it_skipped_is_refused(tmp_path: Path) -> None:
    pytest.importorskip("numpy")
    work, (one,) = made_work(tmp_path, 1)
    fewer_result(work, "s1", one, "ffff", [0, 2, 4, 5])
    path = work / "s1" / "lite" / "R" / f"{one}.json"
    made = json.loads(path.read_text(encoding="utf-8"))
    del made["looks"]
    write(path, made)
    with pytest.raises(select_work.WorkError, match="4 steps for 6 frames"):
        j.judge_works([work], ["final17"], "s1", variants=["R"])


def test_the_user_chooses_again_after_the_picture_on_which_it_stopped(tmp_path: Path) -> None:
    """Stopped on the third look, which is picture 4, and not on picture 2."""
    for name in ("full", "fewer"):
        (tmp_path / name).mkdir()
    full, (one,) = made_work(tmp_path / "full", 1)
    result(full, "s1", "R", one, "ffffll")
    fewer, _ = made_work(tmp_path / "fewer", 1)
    fewer_result(fewer, "s1", one, "ffll", [0, 2, 4, 5])
    assert j.again(full, "s1", 2)["got"] == j.again(fewer, "s1", 2)["got"] == 1
    assert selections(fewer) == selections(full)


def test_the_table_says_fewer_looks_everywhere_or_refuses() -> None:
    one = entry("a", "one_person")
    made = content([one], [record(one, decoded=20, looked_at=10)])
    with pytest.raises(select_work.WorkError, match="of every picture"):
        select_summary.summarize([made], 7, fewer_looks=True)
    made["made_by"]["method"] |= {"rate": sampling.stamp()}
    with pytest.raises(select_work.WorkError, match="say --fewer-looks"):
        select_summary.summarize([made], 7)
    table = select_summary.summarize([made], 7, fewer_looks=True)
    row = table["runs"]["v7 D fewer looks"]["one person"]
    assert (row["decoded"], row["looked_at"], row["visible_frames"]) == (20, 10, 10)
    assert row["ms_per_frame_median"] == 5.0  # 100 ms for 20 decoded pictures
    told = select_summary.told(table)
    assert "FEWER LOOKS" in told and "fewer looks one person" in told
