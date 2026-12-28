"""The selection experiment runs on clips that it drew itself, and deletes only its own folders."""

import json
import sys
from pathlib import Path

import pytest

from tests.support import select_run, select_work


@pytest.fixture
def work(tmp_path: Path) -> Path:
    made = tmp_path / "work"
    select_work.start(made)
    for folder in ("open/videos", "closed", "models", "run"):
        (made / folder).mkdir(parents=True)
    (made / "open/selections.json").write_text('{"aa11": {}}', encoding="utf-8")
    clip = made / "open/videos/aa11.mp4"
    clip.write_bytes(b"drawn")
    listed = {"aa11": select_work.sha256_of(clip)}
    (made / "closed" / select_work.DRAWN).write_text(json.dumps(listed), encoding="utf-8")
    return made


FOLDERS = ("run", "open", "models", "results")


def link(at: Path, to: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(to), str(at))
    else:
        at.symlink_to(to, target_is_directory=True)


def test_a_folder_with_drawn_clips_only_is_taken(work: Path) -> None:
    select_work.check(work, FOLDERS)


@pytest.mark.parametrize(
    "name", ["videos/bb22.mp4", "videos/aa11.mov", "clip.mp4", "videos/deep/aa11.mp4"]
)
def test_a_clip_that_was_not_drawn_is_refused(work: Path, name: str) -> None:
    other = work / "open" / name
    other.parent.mkdir(exist_ok=True)
    other.write_bytes(b"somebody filmed this")
    with pytest.raises(select_work.WorkError, match="did not draw"):
        select_work.check(work, FOLDERS)


def test_a_drawn_clip_that_was_exchanged_is_refused(work: Path) -> None:
    (work / "open/videos/aa11.mp4").write_bytes(b"somebody filmed this")
    with pytest.raises(select_work.WorkError, match="did not draw"):
        select_work.check(work, FOLDERS)


def test_a_clip_that_is_asked_for_but_not_there_is_refused(work: Path) -> None:
    (work / "open/videos/aa11.mp4").unlink()
    with pytest.raises(select_work.WorkError, match="not there"):
        select_work.check(work, FOLDERS)


def test_a_folder_that_the_tool_did_not_make_is_refused(tmp_path: Path) -> None:
    (tmp_path / "open").mkdir()
    with pytest.raises(select_work.WorkError):
        select_work.check(tmp_path, FOLDERS)


@pytest.mark.parametrize("folder", ["open", "open/videos", "results", "models"])
def test_a_link_to_another_place_is_refused(work: Path, tmp_path: Path, folder: str) -> None:
    away = tmp_path / "away"
    if (work / folder).exists():
        (work / folder).rename(away)
    else:
        away.mkdir()
    link(work / folder, away)
    with pytest.raises(select_work.WorkError):
        select_work.check(work, FOLDERS)


@pytest.mark.parametrize(
    "name",
    [
        "",
        ".",
        "..",
        "../x",
        "a/b",
        "a\\b",
        "C:x",
        "open",
        "Closed",
        "run",
        "models",
        "-x",
        "open.",
        "x.",
    ],
)
def test_results_go_to_a_new_folder_of_work_only(work: Path, name: str) -> None:
    with pytest.raises(select_work.WorkError):
        select_work.result_folder(name)
    with pytest.raises(SystemExit) as stopped:
        select_run.main(["--work", str(work), f"--results={name}"])
    assert stopped.value.code == 2


@pytest.mark.parametrize("name", ["results", "results-v1", "r0.15"])
def test_ordinary_names_of_results_are_taken(name: str) -> None:
    assert select_work.result_folder(name) == name


def test_a_mistyped_work_folder_loses_nothing(tmp_path: Path) -> None:
    kept = tmp_path / "run" / "thesis.txt"
    kept.parent.mkdir()
    kept.write_text("mine", encoding="utf-8")
    with pytest.raises(select_work.WorkError, match="did not make"):
        select_work.start(tmp_path)
    with pytest.raises(select_work.WorkError):
        select_work.clear(tmp_path, "run")
    assert kept.read_text(encoding="utf-8") == "mine"


def test_only_a_named_folder_of_a_marked_one_is_cleared(work: Path, tmp_path: Path) -> None:
    (work / "run" / "old.py").write_text("", encoding="utf-8")
    assert not select_work.clear(work, "run").exists()
    for name in ("results", "..", ""):
        with pytest.raises(select_work.WorkError):
            select_work.clear(work, name)
    away = tmp_path / "away"
    away.mkdir()
    (away / "mine.txt").write_text("mine", encoding="utf-8")
    link(work / "run", away)
    with pytest.raises(select_work.WorkError, match="link"):
        select_work.clear(work, "run")
    assert (away / "mine.txt").is_file()


def test_the_list_of_drawn_clips_must_be_there(work: Path) -> None:
    (work / "closed" / select_work.DRAWN).unlink()
    with pytest.raises(SystemExit) as stopped:
        select_run.main(["--work", str(work)])
    assert stopped.value.code == 2
