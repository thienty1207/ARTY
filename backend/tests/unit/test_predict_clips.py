"""``scripts/predict_clips.py`` without Docker: a function plays the container."""

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from app.tools.dataset import PredictionSet
from app.tools.private_data import agent_session

from tests.support.annotation import clip, item

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "predict_clips.py"
CONTENT = {"own-1": b"first clip", "own-2": b"second clip"}
OWNER = {"type": "owner_recording", "description": "made up", "url": None, "author": None}
LABEL = {"status": "human", "annotator": "annotator-a", "secret": "what the person said"}


@pytest.fixture
def tmp_path(tmp_path: Path) -> Path:
    """The clips here are nobody's fixtures, so they and their answers lie in a private folder."""
    private = tmp_path / "arty-private"
    private.mkdir()
    return private


def _confirmed() -> None:
    """A person typed the word."""


@pytest.fixture
def script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The script as a person starts it, who confirms the consent."""
    if not SCRIPT.exists():
        pytest.skip("scripts/ is not part of this image; the host and CI run this test")
    spec = importlib.util.spec_from_file_location("predict_clips_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    monkeypatch.setattr(module.container, "confirm_consent", _confirmed)
    module.MODELS = tmp_path / "models"  # the real ones are not in Git
    module.MODELS.mkdir()
    for variant in ("lite", "full"):
        (module.MODELS / f"pose_landmarker_{variant}.task").write_bytes(b"a model")
    return module


class Docker:
    """Stands in for the docker command and writes what the engine would write."""

    def __init__(self, wrote: Callable[[Path, str], None] | None = None, code: int = 0) -> None:
        self.wrote, self.code = wrote or _engine, code
        self.calls: list[list[str]] = []
        self.seen: list[str] = []
        self.found: list[list[str]] = []

    def __call__(self, command: list[str], **_options: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        if command[1] == "run":
            mounts = dict(
                reversed(part.removesuffix(":ro").rsplit(":", 1))
                for part, flag in zip(command[1:], command, strict=False)
                if flag == "-v"
            )
            work = Path(mounts["/code"]).parent
            self.seen += [
                p.read_text("utf-8", "replace") for p in work.rglob("*.json") if p.is_file()
            ]
            out = Path(mounts["/out"])
            self.found.append(sorted(p.name for p in out.iterdir()))
            self.wrote(out, command[-1].split("=", 1)[1])
        return subprocess.CompletedProcess(command, self.code, "", "it broke")


def _engine(out: Path, fixture_id: str, /, **changes: Any) -> None:
    answer = json.dumps({"of": fixture_id}).encode()
    (out / f"{fixture_id}.json").write_bytes(answer)
    entry = {
        "fixture_id": fixture_id,
        "input_sha256": hashlib.sha256(CONTENT[fixture_id]).hexdigest(),
        "result_file": f"{fixture_id}.json",
        "result_sha256": hashlib.sha256(answer).hexdigest(),
        "clip_id": "single",
    } | changes
    listed = {"schema_name": "arty.prediction_set", "schema_version": 1, "entries": [entry]}
    (out / "predictions.json").write_text(json.dumps(listed), encoding="utf-8")


def _run(
    script: ModuleType, folder: Path, docker: Docker, *more: str, clips: dict[str, bytes] = CONTENT
) -> int:
    items: list[dict[str, Any]] = []
    argv: list[str] = []
    for name, content in clips.items():
        video = folder / f"{name}.mp4"
        video.write_bytes(content)
        facts = clip(video_sha256=hashlib.sha256(content).hexdigest(), fixture_id=name)
        items.append(item(facts, annotation=LABEL, source=OWNER))
        argv += ["--clip", f"{name}={video}"]
    items.append({"fixture_id": "drawn", "media": "pose_document", "sha256": "cd" * 32})
    manifest = folder / "pilot.json"
    manifest.write_text(json.dumps({"items": items}), encoding="utf-8")
    script.container.subprocess = argparse.Namespace(
        run=docker, TimeoutExpired=subprocess.TimeoutExpired
    )
    out = str(folder / "predictions")
    answer: int = script.main([str(manifest), *argv, "--out", out, "--i-have-rights", *more])
    return answer


def _value(command: list[str], name: str) -> str:
    return command[command.index(name) + 1]


def test_every_video_of_the_dataset_gets_one_answer(script: ModuleType, tmp_path: Path) -> None:
    docker = Docker()
    assert _run(script, tmp_path, docker) == 0
    out = tmp_path / "predictions"
    assert sorted(p.name for p in out.iterdir()) == ["own-1.json", "own-2.json", "predictions.json"]
    listed = PredictionSet.model_validate_json((out / "predictions.json").read_bytes())
    assert [e.fixture_id for e in listed.entries] == ["own-1", "own-2"]


def test_one_clip_cannot_touch_the_answer_of_another(script: ModuleType, tmp_path: Path) -> None:
    docker = Docker()
    _run(script, tmp_path, docker)
    assert docker.found == [[], []]


@pytest.mark.parametrize(
    "change",
    [
        {"fixture_id": "own-2"},
        {"input_sha256": "ab" * 32},
        {"result_sha256": "ab" * 32},
        {"result_file": "own-2.json"},
    ],
)
def test_a_list_that_speaks_of_something_else_is_refused(
    script: ModuleType, tmp_path: Path, change: dict[str, str]
) -> None:
    docker = Docker(lambda out, name: _engine(out, name, **change))
    with pytest.raises(SystemExit, match="own-1"):
        _run(script, tmp_path, docker)
    assert not (tmp_path / "predictions").exists()


@pytest.mark.parametrize("content", ["[" * 30_000, "{", "", "\ud800"])
def test_a_list_that_cannot_be_read_is_refused(
    script: ModuleType, tmp_path: Path, content: str
) -> None:
    def wrote(out: Path, fixture_id: str) -> None:
        _engine(out, fixture_id)
        (out / "predictions.json").write_bytes(content.encode("utf-8", "surrogatepass"))

    with pytest.raises(SystemExit, match="own-1"):
        _run(script, tmp_path, Docker(wrote))
    assert not (tmp_path / "predictions").exists()


@pytest.mark.parametrize("checksum", [[1], None, 5, "AB", "../x"])
def test_a_checksum_that_is_none_is_refused(
    script: ModuleType, tmp_path: Path, checksum: Any
) -> None:
    manifest = tmp_path / "m.json"
    items = [{"fixture_id": "own-1", "media": "video", "sha256": checksum}]
    manifest.write_text(json.dumps({"items": items}), encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        script.main([str(manifest), "--out", str(tmp_path / "p"), "--i-have-rights"])
    assert isinstance(stopped.value.code, str)


def test_a_folder_that_cannot_be_made_stops_before_the_engine(
    script: ModuleType, tmp_path: Path
) -> None:
    (tmp_path / "a-file").write_text("x")
    docker = Docker()
    with pytest.raises(SystemExit) as stopped:
        _run(script, tmp_path, docker, "--out", str(tmp_path / "a-file" / "p"))
    assert isinstance(stopped.value.code, str)
    assert not docker.calls


def test_the_engine_never_sees_a_label(script: ModuleType, tmp_path: Path) -> None:
    docker = Docker()
    _run(script, tmp_path, docker)
    given = " ".join([*docker.seen, *(part for call in docker.calls for part in call)])
    assert "own-1" in given
    assert "annotator" not in given and "what the person said" not in given
    assert not {"--contact", "--dominant-foot"} & {part for c in docker.calls for part in c}


def test_the_container_has_no_network_and_is_removed(script: ModuleType, tmp_path: Path) -> None:
    docker = Docker()
    _run(script, tmp_path, docker, "--variant", "full")
    runs = [c for c in docker.calls if c[1] == "run"]
    assert len(runs) == 2
    for run in runs:
        assert _value(run, "--network") == "none" and _value(run, "--cap-drop") == "ALL"
        assert "--read-only" in run and _value(run, "--variant") == "full"
        # MediaPipe imports matplotlib, which stops when it finds no folder to write to.
        assert _value(run, "--tmpfs").startswith("/tmp:") and "MPLCONFIGDIR=/tmp" in run  # noqa: S108
        assert ["docker", "rm", "-f", _value(run, "--name")] in docker.calls
        mounts = [run[i + 1] for i, part in enumerate(run) if part == "-v"]
        assert [m.rsplit(":", 1)[1] for m in mounts if not m.endswith(":ro")] == ["/out"]


@pytest.mark.parametrize("problem", ["another_file", "missing", "unknown", "twice", "exists"])
def test_a_wrong_request_stops_before_the_engine(
    script: ModuleType, tmp_path: Path, problem: str
) -> None:
    docker = Docker()
    other = tmp_path / "other.mp4"
    other.write_bytes(b"not that clip")
    if problem == "exists":
        (tmp_path / "predictions").mkdir()
        (tmp_path / "predictions" / "kept.txt").write_text("kept")
    clips = {"another_file": {"own-1": b"first clip"}}.get(problem, CONTENT)
    more = {
        "another_file": (),
        "unknown": ("--clip", f"own-9={other}"),
        "twice": ("--clip", f"own-1={other}"),
    }.get(problem, ())
    with pytest.raises(SystemExit) as stopped:
        if problem in ("another_file", "missing"):
            manifest = tmp_path / "one.json"
            facts = clip(video_sha256="ef" * 32, fixture_id="own-1")
            manifest.write_text(json.dumps({"items": [item(facts)]}), encoding="utf-8")
            given = ["--clip", f"own-1={other}"] if problem == "another_file" else []
            out = str(tmp_path / "predictions")
            script.main([str(manifest), *given, "--out", out, "--i-have-rights"])
        else:
            _run(script, tmp_path, docker, *more, clips=clips)
    assert isinstance(stopped.value.code, str)
    assert not docker.calls
    if problem == "exists":
        assert (tmp_path / "predictions" / "kept.txt").read_text() == "kept"
    else:
        assert not (tmp_path / "predictions").exists()


def test_a_failed_clip_leaves_no_half_folder(script: ModuleType, tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="own-1"):
        _run(script, tmp_path, Docker(code=2))
    assert not (tmp_path / "predictions").exists()


def test_only_the_expected_files_are_taken(script: ModuleType, tmp_path: Path) -> None:
    def wrote(out: Path, fixture_id: str) -> None:
        _engine(out, fixture_id)
        (out / "beside.exe").write_bytes(b"x")

    _run(script, tmp_path, Docker(wrote))
    assert not (tmp_path / "predictions" / "beside.exe").exists()


def test_an_answer_that_is_missing_or_not_a_file_is_refused(
    script: ModuleType, tmp_path: Path
) -> None:
    def wrote(out: Path, fixture_id: str) -> None:
        (out / f"{fixture_id}.json").mkdir()

    with pytest.raises(SystemExit, match="own-1"):
        _run(script, tmp_path, Docker(wrote))
    assert not (tmp_path / "predictions").exists()


def test_answers_about_people_are_not_kept_where_git_would_see_them(
    script: ModuleType, tmp_path: Path
) -> None:
    root = SCRIPT.parents[1]
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps({"items": []}), encoding="utf-8")
    with pytest.raises(SystemExit, match=r"\.annotations"):
        script.main([str(manifest), "--out", str(root / "tests" / "x"), "--i-have-rights"])


def test_rights_are_stated_by_a_person(script: ModuleType, tmp_path: Path) -> None:
    manifest = tmp_path / "m.json"
    facts = clip(fixture_id="own-1")
    manifest.write_text(json.dumps({"items": [item(facts)]}), encoding="utf-8")
    with pytest.raises(SystemExit, match="rights"):
        script.main([str(manifest), "--out", str(tmp_path / "p")])


def test_an_agent_gets_no_answer_about_a_person(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    for folder in (tmp_path, tmp_path.parent):  # a protected folder, and a clip that is anywhere
        docker = Docker()
        with pytest.raises(SystemExit, match="no agent opened"):
            _run(script, folder, docker)
        assert not docker.calls and not (folder / "predictions").exists()


def test_a_dataset_of_the_owner_is_private_before_its_clips_are_looked_for(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What is refused next would name the clip."""
    manifest, facts = tmp_path.parent / "m.json", clip(fixture_id="own-1")
    argv = [str(manifest), "--out", str(tmp_path.parent / "p"), "--i-have-rights"]
    for licence in ("allowed", "numbers_only", "not_allowed"):
        own = item(facts, source=OWNER, license={"redistribution": licence})
        manifest.write_text(json.dumps({"items": [own]}), encoding="utf-8")
        with pytest.raises(SystemExit, match=r"--out .*arty-private"):
            script.main(argv)
        with monkeypatch.context() as agent:
            agent.setenv("CLAUDECODE", "1")
            with pytest.raises(SystemExit, match="no agent opened") as refused:
                script.main(argv)
        assert "own-1" not in str(refused.value)
    manifest.write_text(json.dumps({"items": [item(facts)]}), encoding="utf-8")
    monkeypatch.setenv("CLAUDECODE", "1")
    with pytest.raises(SystemExit, match="own-1: say where its video is"):
        script.main(argv)  # a drawn clip, as before


def test_answers_about_a_person_stay_in_the_private_folder(
    script: ModuleType, tmp_path: Path
) -> None:
    docker, outside = Docker(), tmp_path.parent
    with pytest.raises(SystemExit, match=r"--out .*arty-private"):
        _run(script, tmp_path, docker, "--out", str(outside / "predictions"))
    with pytest.raises(SystemExit, match=r"The dataset .*arty-private"):
        _run(script, outside, docker, "--out", str(tmp_path / "predictions"))
    assert not docker.calls


def test_a_person_confirms_the_consent_before_the_engine_runs(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse() -> None:
        raise SystemExit("nobody confirmed")

    monkeypatch.setattr(script.container, "confirm_consent", refuse)
    docker = Docker()
    with pytest.raises(SystemExit, match="nobody confirmed"):
        _run(script, tmp_path, docker)
    assert not docker.calls and not (tmp_path / "predictions").exists()
