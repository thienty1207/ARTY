"""The selection experiment runs on clips that it drew itself, and deletes only its own folders."""

import hashlib
import itertools
import json
import subprocess
import sys
import types
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app.modules.pose import model_files
from app.modules.pose.model_files import ModelError

from tests.support import select_perf, select_run, select_work, subject_clips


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


# ---- what a run may read, keep and replace -------------------------------------------------------


class Docker:
    """Stands for ``subprocess.run``: no container starts. ``during`` runs while one would."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.commands: list[list[str]] = []
        self.clips: list[dict[str, bytes]] = []  # what each container found under /open/videos
        self.during: Callable[[], object] = lambda: None
        monkeypatch.setattr(subprocess, "run", self)

    def __call__(self, command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        self.during()
        mounts = {}
        for flag, value in itertools.pairwise(command):
            if flag == "-v":
                here, inside = value.removesuffix(":ro").rsplit(":/", 1)
                mounts[inside] = Path(here)
        if "open" in mounts:
            videos = (mounts["open"] / "videos").glob("*")
            self.clips.append({path.name: path.read_bytes() for path in videos})
        if "tests.support.select_perf" in command:
            variant, model = command[command.index("--inside") + 1 :][:2]
            made = json.dumps({"machine": {}})
            (mounts["results"] / f"{model}-{variant}.json").write_text(made, encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")


def run_of(work: Path) -> int:
    return select_run.main(["--work", str(work)])


def timing_of(work: Path, out: Path) -> int:
    return select_perf.main(["--work", str(work), "--out", str(out)])


@pytest.fixture
def prepared(work: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """As ``select_run`` leaves it, so that it can be timed."""
    (work / "run/tests/support").mkdir(parents=True)
    monkeypatch.setattr(select_perf, "labels_ms", lambda _: {})
    return work


def refused(call: Callable[[], object]) -> None:
    with pytest.raises(SystemExit) as stopped:
        call()
    assert stopped.value.code == 2


@pytest.mark.parametrize("file", ["closed/drawn.json", "open/selections.json"])
def test_a_list_in_place_of_a_table_is_refused_in_one_sentence(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str
) -> None:
    docker = Docker(monkeypatch)
    (prepared / file).write_text("[]", encoding="utf-8")
    refused(lambda: run_of(prepared))
    refused(lambda: timing_of(prepared, tmp_path / "perf.json"))
    assert docker.commands == []


@pytest.mark.parametrize("tool", ["run", "timing"])
def test_the_containers_read_a_copy_of_the_clips_that_was_checked(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: str
) -> None:
    docker = Docker(monkeypatch)
    clip = prepared / "open/videos/aa11.mp4"
    docker.during = lambda: clip.write_bytes(b"somebody filmed this")

    if tool == "run":
        assert run_of(prepared) == 0
    else:
        assert timing_of(prepared, tmp_path / "perf.json") == 0

    assert docker.clips == [{"aa11.mp4": b"drawn"}] * len(docker.commands)
    assert len(docker.commands) == (1 if tool == "run" else 16)


@pytest.mark.parametrize("second", ["run", "timing"])
def test_a_second_run_on_the_same_work_is_refused(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, second: str
) -> None:
    docker = Docker(monkeypatch)
    codes: list[object] = []

    def meanwhile() -> None:
        docker.during = lambda: None
        kept = prepared / "run/kept-by-the-first.txt"
        kept.write_text("", encoding="utf-8")
        try:
            if second == "run":
                run_of(prepared)
            else:
                timing_of(prepared, tmp_path / "second.json")
        except SystemExit as stopped:
            codes.append(stopped.code)
        assert kept.is_file()

    docker.during = meanwhile
    assert run_of(prepared) == 0
    assert (codes, len(docker.commands)) == ([2], 1)
    assert run_of(prepared) == 0  # the first one has let go


def test_a_run_that_breaks_lets_go_of_work(work: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    docker = Docker(monkeypatch)

    def broken() -> None:
        raise KeyboardInterrupt

    docker.during = broken
    with pytest.raises(KeyboardInterrupt):
        run_of(work)
    docker.during = lambda: None
    assert run_of(work) == 0


def test_timing_copies_the_code_of_now(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = prepared / "run/app/of_an_earlier_day.py"
    old.parent.mkdir()
    old.write_text("", encoding="utf-8")
    Docker(monkeypatch)

    assert timing_of(prepared, tmp_path / "perf.json") == 0

    assert not old.exists()
    for name in ("app/tools/private_data.py", "tests/support/select_perf.py"):
        assert (prepared / "run" / name).is_file()


def test_a_timing_that_fails_says_why(
    prepared: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    real = subprocess.run

    def fail(command: list[str], **kwargs: Any) -> Any:
        child = [sys.executable, "-c", "raise SystemExit('the container ran out of memory')"]
        return real(child, **kwargs)

    monkeypatch.setattr(subprocess, "run", fail)
    try:
        code: object = timing_of(prepared, tmp_path / "perf.json")
    except subprocess.CalledProcessError as error:
        code = error.returncode
    assert code != 0
    assert "the container ran out of memory" in capsys.readouterr().err
    assert not (tmp_path / "perf.json").exists()


@pytest.mark.parametrize("name", ["perf.json", "no-such-folder/perf.json"])
def test_timing_refuses_before_the_first_container_an_output_it_cannot_make(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    docker = Docker(monkeypatch)
    (tmp_path / "perf.json").write_text("measured last week", encoding="utf-8")
    refused(lambda: timing_of(prepared, tmp_path / name))
    assert docker.commands == []
    assert (tmp_path / "perf.json").read_text(encoding="utf-8") == "measured last week"


def test_timing_stops_before_the_first_container_when_the_host_lacks_a_library(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_numpy(_: int) -> dict[str, object]:
        raise ModuleNotFoundError("No module named 'numpy'")

    docker = Docker(monkeypatch)
    monkeypatch.setattr(select_perf, "labels_ms", no_numpy)
    with pytest.raises(ModuleNotFoundError):
        timing_of(prepared, tmp_path / "perf.json")
    assert docker.commands == []


def test_timing_does_not_replace_a_file_that_appeared_while_it_ran(
    prepared: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "perf.json"
    docker = Docker(monkeypatch)
    docker.during = lambda: out.write_text("another run's", encoding="utf-8")
    with pytest.raises(FileExistsError):
        timing_of(prepared, out)
    assert out.read_text(encoding="utf-8") == "another run's"


# ---- a failure of the machine is not a failure of a clip -----------------------------------------


@pytest.fixture
def in_container(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[str], Path]:
    """``select_run.run`` with a source and a model that fail with the code that is asked for."""

    class Source:
        def __init__(self, _: Path) -> None: ...

        def close(self) -> None: ...

    def module(name: str, **holds: object) -> None:
        # The real two need NumPy and PyAV, which the plain test environment does not have.
        made = types.ModuleType(name)
        made.__dict__.update(holds)
        monkeypatch.setitem(sys.modules, name, made)

    def go(code: str) -> Path:
        def broken(*_: object) -> None:
            raise ModelError(code, "it did not start")

        module("app.modules.pose.adapters.pyav_source", PyAVFrameSource=Source)
        module("app.tools.pose_spike", network_reachable=lambda: False, memory_kb=lambda _: 0)
        monkeypatch.setattr(
            model_files,
            "resolve_model",
            lambda *_: (SimpleNamespace(variant="lite", sha256="0" * 64), tmp_path),
        )
        monkeypatch.setattr(select_run, "_open", broken)
        chosen = {"aa11": {"time_ms": 0, "point": [0.5, 0.5]}}
        (tmp_path / "selections.json").write_text(json.dumps(chosen), encoding="utf-8")
        results = tmp_path / "results"
        results.mkdir()
        assert select_run.run(tmp_path, tmp_path, results, ["A"], "lite") == 0
        return results

    return go


@pytest.mark.parametrize("code", ["runtime_missing", "model_load_failed", "model_init_timeout"])
def test_a_model_that_does_not_start_stops_the_run_and_is_no_result(
    tmp_path: Path, in_container: Callable[[str], Path], code: str
) -> None:
    with pytest.raises(ModelError, match="did not start"):
        in_container(code)
    assert not list((tmp_path / "results").rglob("aa11.json"))


def test_a_clip_on_which_the_model_fails_is_a_result_with_the_error(
    in_container: Callable[[str], Path],
) -> None:
    results = in_container("inference_failed")
    kept = json.loads((results / "lite/A/aa11.json").read_text(encoding="utf-8"))
    assert kept["error"] == "inference_failed"


# ---- a small repository to copy from: used also by the tests of the two tools that draw ----------

SOURCE_CLIPS = ("single-kick", "two-people", "punt", "punt-vfr", "punt-rotated")


def clip_name(source: str) -> str:
    return f"real_{source.replace('-', '_')}.mp4"


def fake_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stands for the checkout: the clips are a few bytes, recorded as dataset.json records them."""
    root = tmp_path / "repository"
    files = {
        "backend/app/__init__.py": b"",
        "backend/tests/support/nothing.py": b"",
        "models/pose/pose_landmarker_lite.task": b"lite",
        "models/pose/pose_landmarker_full.task": b"full",
        **{f"tests/fixtures/pose/generated/{clip_name(s)}": s.encode() for s in SOURCE_CLIPS},
    }
    items = [
        {"fixture_id": f"lic-{s}", "sha256": hashlib.sha256(s.encode()).hexdigest()}
        for s in SOURCE_CLIPS
    ]
    files["tests/fixtures/football/dataset.json"] = json.dumps({"items": items}).encode()
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(content)
    monkeypatch.setattr(subject_clips, "ROOT", root)
    return root


def files_of(folder: Path) -> dict[str, bytes]:
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_two_works_have_two_container_names_and_one_work_always_the_same(tmp_path: Path) -> None:
    name = select_work.container_name
    assert name("run", tmp_path / "a") == name("run", tmp_path / "b" / ".." / "a")
    assert (
        len(
            {name("run", tmp_path / "a"), name("run", tmp_path / "b"), name("draw", tmp_path / "a")}
        )
        == 3
    )
