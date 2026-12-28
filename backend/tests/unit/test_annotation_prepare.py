"""P14-ANNOTATE: from a video to pictures and facts, and the script a person starts.

P16A-AI-1: which clips it takes for a person's, where those may lie, and who may start it. Every
folder here is in ``tmp_path``; the real ``.annotations`` is never looked at."""

import argparse
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from app.modules.pose.ports import InputError
from app.tools.annotation.labels import LabelError, apply, dataset_file, export, new_draft
from app.tools.annotation.session import Session, encoded
from app.tools.dataset import Dataset
from app.tools.private_data import agent_session

from tests.support.annotation import ONE_KICK, clip, item, prepared

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "prepare_annotation.py"


def _facts(video: Path, out: Path) -> dict[str, Any]:
    from app.tools.annotation.prepare import prepare

    facts = prepare(video, out, "syn-clip")
    assert json.loads((out / "facts.json").read_bytes()) == facts
    return facts


def _need_video() -> None:
    for module in ("numpy", "av", "cv2"):
        pytest.importorskip(module)


def test_a_variable_rate_clip_keeps_its_own_timestamps(tmp_path: Path) -> None:
    _need_video()
    from tests.support.media import video

    # The first frame is at 500 ms in the file; the gaps are 40, 60, 133 and 167 ms.
    path = video(tmp_path / "v.mp4", 500, ticks=[0, 40, 100, 233, 400], offset_ms=500)
    facts = _facts(path, tmp_path / "out")
    assert [f["pts_ms"] for f in facts["frames"]] == [0, 40, 100, 233, 400]
    assert [f["source_pts_ms"] for f in facts["frames"]] == [500, 540, 600, 733, 900]
    assert (facts["start_source_pts_ms"], facts["duration_ms"]) == (500, 400)
    assert facts["variable_frame_rate"] is True and facts["time_origin"] == "first_frame"
    assert facts["video_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert sorted(p.name for p in (tmp_path / "out" / "frames").iterdir()) == [
        f"{i:06d}.jpg" for i in range(5)
    ]
    assert "v.mp4" not in json.dumps(facts) and tmp_path.name not in json.dumps(facts)


def test_rounded_timestamps_are_not_a_variable_rate(tmp_path: Path) -> None:
    _need_video()
    from tests.support.media import video

    path = video(tmp_path / "v.mp4", 133, ticks=[0, 33, 67, 100])  # 30 fps in whole ms
    assert _facts(path, tmp_path / "out")["variable_frame_rate"] is False


def test_a_rotated_clip_is_labelled_upright(tmp_path: Path) -> None:
    _need_video()
    import cv2  # type: ignore[import-not-found, unused-ignore]

    from tests.support.media import video

    # FFmpeg counts counter-clockwise: 90 there is 270 clockwise.
    path = video(tmp_path / "v.mp4", 200, size=(96, 64), rotation=90)
    facts = _facts(path, tmp_path / "out")
    assert (facts["width"], facts["height"], facts["rotation_degrees"]) == (64, 96, 270)
    assert (facts["coded_width"], facts["coded_height"]) == (96, 64)
    picture = cv2.imread(str(tmp_path / "out" / "frames" / "000000.jpg"))
    assert picture.shape[:2] == (96, 64)


def test_what_the_pipeline_refuses_is_refused_here(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _need_video()
    from app.tools.annotation import prepare as module

    from tests.support.media import video

    broken = tmp_path / "private name.mp4"
    broken.write_bytes(b"not a video")
    arguments = [str(broken), str(tmp_path / "out"), "--fixture-id", "x"]
    assert module.main(arguments) == 2
    assert capsys.readouterr().err.strip() == "not_a_video"
    with pytest.raises(InputError, match="fixture_id"):
        module.prepare(broken, tmp_path / "out", "../x")
    monkeypatch.setattr(module, "MAX_FRAMES", 3)
    with pytest.raises(InputError, match="too_many_frames"):
        module.prepare(video(tmp_path / "v.mp4", 400), tmp_path / "long", "x")


# The script, without Docker


def _confirmed() -> None:
    """A person typed the word."""


@pytest.fixture
def script(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The script as a person starts it, who confirms the consent."""
    if not SCRIPT.exists():
        pytest.skip("scripts/ is not part of this image; the host and CI run this test")
    spec = importlib.util.spec_from_file_location("prepare_annotation_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    module.LABELS = tmp_path / "repo" / ".annotations"
    module.confirm_consent = _confirmed
    return module


def _private(folder: Path) -> Path:
    private = folder / "arty-private"
    private.mkdir(exist_ok=True)
    return private


def _options(folder: Path | None, target: str, **changes: Any) -> argparse.Namespace:
    given = {
        "clip": target,
        "work_dir": folder,
        "image": "none",
        "i_have_rights": False,
        "fixture_id": None,
        "sport": None,
        "skill": "none",
        "annotator": "annotator-a",
        "resume": False,
    }
    return argparse.Namespace(**(given | changes))


def test_earlier_answers_are_taken_out_of_the_item(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert script.registered() and not any("annotation" in i for i in script.registered().values())
    draft = new_draft(clip(), "annotator-a")
    for edit in ONE_KICK:
        draft = apply(draft, clip(), edit)
    labelled = export(draft, clip(), item(clip()), 1)["dataset_item"]
    manifest = tmp_path / "dataset.json"
    manifest.write_bytes(encoded(dataset_file(labelled)))
    monkeypatch.setattr(script, "MANIFEST", manifest)
    assert "annotator-a" not in json.dumps(script.registered()["syn-clip"])


def test_a_clip_nobody_has_the_rights_to_is_refused(script: ModuleType, tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"some clip")
    for changes, said in (
        ({}, "--i-have-rights"),
        ({"i_have_rights": True}, "--fixture-id"),
        ({"i_have_rights": True, "fixture_id": "A b", "sport": "football"}, "--fixture-id"),
        ({"i_have_rights": True, "fixture_id": "lic-punt", "sport": "football"}, "another clip"),
    ):
        with pytest.raises(SystemExit, match=re.escape(said)):
            script.find(_options(tmp_path, str(video), **changes))
    with pytest.raises(SystemExit, match="Neither"):
        script.find(_options(tmp_path, "no-such-clip"))


def test_an_owners_clip_exports_to_a_valid_dataset(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = _private(tmp_path) / "clip.mp4"
    video.write_bytes(b"some clip")
    digest = hashlib.sha256(b"some clip").hexdigest()

    def decode(_video: Path, fixture_id: str, _image: str, out: Path) -> None:
        made = prepared(tmp_path / "made", clip(video_sha256=digest, fixture_id=fixture_id))
        (made / "item.json").unlink()
        out.parent.mkdir(parents=True)
        made.rename(out.with_name("clip.partial"))

    monkeypatch.setattr(script, "decode", decode)
    named = {"i_have_rights": True, "fixture_id": "own-1", "sport": "football"}
    folder = script.prepared(_options(tmp_path / "arty-private" / "work", str(video), **named))
    work = Session(folder, "annotator-a")
    for edit in ONE_KICK:
        work.edit(edit)
    name = work.export()["files"]["dataset"]
    content = (folder.parent / "annotator-a" / "exports" / name).read_bytes()
    (made,) = Dataset.model_validate_json(content).items
    assert (made.license.redistribution, made.fps) == ("not_allowed", 25.0)
    assert (made.source.author, made.shot_group) == (None, "own-1")
    assert "clip.mp4" not in content.decode() and tmp_path.name not in content.decode()

    # A second run keeps the work; another file under the same id is refused.
    monkeypatch.setattr(script, "decode", None)
    again = script.prepared(_options(tmp_path / "arty-private" / "work", str(video), **named))
    assert Session(again, "annotator-a").draft == work.draft
    video.write_bytes(b"another clip")
    with pytest.raises(SystemExit, match="another file"):
        script.prepared(_options(tmp_path / "arty-private" / "work", str(video), **named))


# What the container wrote is checked before it is kept. ``docker`` is played by a function here.

OWN = {"i_have_rights": True, "fixture_id": "own-1", "sport": "football"}
CONTENT = b"some clip"


class Docker:
    """Stands in for the docker command: ``wrote`` fills the folder mounted at /out."""

    def __init__(self, wrote: Callable[[Path], None], *, too_slow: bool = False) -> None:
        self.wrote, self.too_slow = wrote, too_slow
        self.calls: list[list[str]] = []

    def __call__(self, command: list[str], **_options: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        if command[1] == "run":
            (mount,) = (part for part in command if part.endswith(":/out"))
            self.wrote(Path(mount.removesuffix(":/out")))
            if self.too_slow:
                raise subprocess.TimeoutExpired(command, 600)
        return subprocess.CompletedProcess(command, 0, "", "")


def _made(out: Path, **changes: Any) -> Path:
    """The folder an honest container leaves, but for ``changes`` in its facts."""
    honest = {"video_sha256": hashlib.sha256(CONTENT).hexdigest(), "fixture_id": "own-1"}
    made = prepared(out.parent / "made", clip(**(honest | changes)) | {"fixture_id": "own-1"})
    facts = json.loads((made / "facts.json").read_bytes()) | changes
    (made / "facts.json").write_bytes(encoded(facts))
    (made / "item.json").unlink()
    return made.rename(out / "clip")


def _honest(out: Path) -> None:
    _made(out)


def _prepare(script: ModuleType, folder: Path, docker: Docker) -> Path:
    video = _private(folder) / "clip.mp4"
    video.write_bytes(CONTENT)
    script.subprocess = argparse.Namespace(run=docker, TimeoutExpired=subprocess.TimeoutExpired)
    return script.prepared(_options(video.parent / "work", str(video), **OWN))


def test_only_the_facts_and_the_pictures_are_kept(script: ModuleType, tmp_path: Path) -> None:
    def wrote(out: Path) -> None:
        made = _made(out)
        (made / "item.json").write_text("{}")
        (made / "frames" / "run.exe").write_bytes(b"x")
        (made / "frames" / "000025.jpg").write_bytes(b"one more than the facts list")
        (out / "beside.txt").write_text("x")

    kept = _prepare(script, tmp_path, Docker(wrote))
    assert sorted(p.name for p in kept.iterdir()) == ["facts.json", "frames", "item.json"]
    assert sorted(p.name for p in (kept / "frames").iterdir()) == [
        f"{i:06d}.jpg" for i in range(25)
    ]
    assert json.loads((kept / "item.json").read_bytes())["fixture_id"] == "own-1"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"fixture_id": "own-2"}, "clip_of_another_item"),
        ({"fixture_id": "../x"}, "clip_invalid"),
        ({"video_sha256": "cd" * 32}, "clip_of_another_item"),
        ({"video_sha256": None}, "clip_invalid"),
    ],
)
def test_pictures_of_something_else_are_refused(
    script: ModuleType, tmp_path: Path, change: dict[str, Any], code: str
) -> None:
    def wrote(out: Path) -> None:
        _made(out, **change)

    with pytest.raises(LabelError, match=code):
        _prepare(script, tmp_path, Docker(wrote))
    assert not (tmp_path / "arty-private" / "work" / "own-1" / "clip").exists()


def _link(link: Path, target: Path) -> None:
    """A symbolic link; Windows lets anyone make a junction, but not a link to a file."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        if not target.is_dir():
            pytest.skip("this account may not make links to files")
        importlib.import_module("_winapi").CreateJunction(str(target), str(link))


@pytest.mark.parametrize("name", ["facts.json", "frames", "frames/000003.jpg", "."])
def test_a_link_is_never_followed(script: ModuleType, tmp_path: Path, name: str) -> None:
    def wrote(out: Path) -> None:
        place = _made(out) / name
        elsewhere = tmp_path / "elsewhere"
        place.rename(elsewhere)  # the very content that would be accepted, reached by a link
        _link(place, elsewhere)

    with pytest.raises(LabelError, match="clip_not_plain_files"):
        _prepare(script, tmp_path, Docker(wrote))
    assert not (tmp_path / "arty-private" / "work" / "own-1" / "clip").exists()


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"frames": []}, "clip_invalid"),
        ({"frames": [{"index": "../0", "source_pts_ms": 0, "pts_ms": 0}]}, "clip_invalid"),
        ({"frames": [{"index": 0, "source_pts_ms": 0, "pts_ms": "0"}]}, "clip_invalid"),
        ({"duration_ms": "1"}, "clip_invalid"),
        ({"width": None}, "clip_invalid"),
        ({"width": -5}, "clip_invalid"),
        ({"height": 0}, "clip_invalid"),
        ({"rotation_degrees": 45}, "clip_invalid"),
        ({"duration_ms": -1}, "clip_invalid"),
        ({"duration_ms": 10**400}, "clip_invalid"),
        ({"variable_frame_rate": None}, "clip_invalid"),
        ({"schema_version": 2}, "clip_invalid"),
        (
            {"frames": [{"index": i, "source_pts_ms": i, "pts_ms": i} for i in range(26)]},
            "clip_incomplete",
        ),
    ],
)
def test_facts_that_do_not_hold_together_are_refused(
    script: ModuleType, tmp_path: Path, change: dict[str, Any], code: str
) -> None:
    def wrote(out: Path) -> None:
        facts = _made(out) / "facts.json"
        facts.write_bytes(encoded(json.loads(facts.read_bytes()) | change))

    with pytest.raises(LabelError, match=code):
        _prepare(script, tmp_path, Docker(wrote))


def test_a_kept_clip_of_another_id_is_refused(script: ModuleType, tmp_path: Path) -> None:
    kept = _prepare(script, tmp_path, Docker(_honest))
    facts = json.loads((kept / "facts.json").read_bytes())
    (kept / "facts.json").write_bytes(encoded(facts | {"fixture_id": "own-2"}))
    with pytest.raises(LabelError, match="clip_of_another_item"):
        _prepare(script, tmp_path, Docker(lambda _out: None))


def _value(command: list[str], flag: str) -> str:
    return command[command.index(flag) + 1]


@pytest.mark.parametrize("too_slow", [False, True])
def test_the_container_never_outlives_the_run(
    script: ModuleType, tmp_path: Path, too_slow: bool
) -> None:
    docker = Docker(_honest, too_slow=too_slow)
    if too_slow:
        with pytest.raises(SystemExit, match="too long"):
            _prepare(script, tmp_path, docker)
        assert not (tmp_path / "arty-private" / "work" / "own-1" / "clip").exists()
    else:
        _prepare(script, tmp_path, docker)
    run, *after = docker.calls
    assert after == [["docker", "rm", "-f", _value(run, "--name")]]
    (tmp_path / "again").mkdir()
    _prepare(script, tmp_path / "again", second := Docker(_honest))
    assert _value(second.calls[0], "--name") != _value(run, "--name")


def test_the_container_can_change_nothing_but_its_output(
    script: ModuleType, tmp_path: Path
) -> None:
    docker = Docker(_honest)
    _prepare(script, tmp_path, docker)
    run = docker.calls[0]
    assert "--read-only" in run and _value(run, "--network") == "none"
    assert _value(run, "--cap-drop") == "ALL"
    user, group = _value(run, "--user").split(":")
    assert int(user) > 0 and int(group) >= 0
    writable = [run[i + 1] for i, part in enumerate(run) if part == "-v"]
    assert [v.rsplit(":", 1)[1] for v in writable if not v.endswith(":ro")] == ["/out"]


@pytest.mark.parametrize(
    ("limit", "value"),
    # Each drawn picture is 18 or 19 bytes: 10 of 18 and 15 of 19 make 465.
    [("MAX_FRAMES", 24), ("MAX_PICTURE_BYTES", 18), ("MAX_PICTURES_BYTES", 464)],
)
def test_too_much_from_the_container_is_refused(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: str, value: int
) -> None:
    monkeypatch.setattr(f"app.tools.annotation.session.{limit}", value)
    with pytest.raises(LabelError, match="clip_too_large"):
        _prepare(script, tmp_path, Docker(_honest))
    monkeypatch.setattr(f"app.tools.annotation.session.{limit}", value + 1)
    assert _prepare(script, tmp_path, Docker(_honest)).is_dir()


@pytest.mark.parametrize("limit", ["MAX_PICTURE_BYTES", "MAX_PICTURES_BYTES"])
def test_pictures_over_the_limit_stop_the_preparation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: str
) -> None:
    _need_video()
    from app.tools.annotation import prepare as module

    from tests.support.media import video

    path = video(tmp_path / "v.mp4", 200)
    facts = _facts(path, tmp_path / "all")
    sizes = [p.stat().st_size for p in sorted((tmp_path / "all" / "frames").iterdir())]
    assert len(sizes) == len(facts["frames"]) > 1
    exact = max(sizes) if limit == "MAX_PICTURE_BYTES" else sum(sizes)
    monkeypatch.setattr(module, limit, exact)
    module.prepare(path, tmp_path / "fits", "x")
    monkeypatch.setattr(module, limit, exact - 1)
    with pytest.raises(InputError, match="pictures_too_large"):
        module.prepare(path, tmp_path / "over", "x")


PLACES = [".", "tests", "docs/new", ".annotations/../tests", ".ANNOT"]


@pytest.mark.parametrize("place", PLACES)
def test_labels_are_not_kept_where_git_would_see_them(
    script: ModuleType, tmp_path: Path, place: str
) -> None:
    video = _private(tmp_path) / "clip.mp4"
    video.write_bytes(CONTENT)
    inside = script.ROOT / place
    with pytest.raises(SystemExit, match=r"--work-dir .*arty-private"):
        script.prepared(_options(inside, str(video), **OWN))
    assert not (inside / "own-1").exists()
    with pytest.raises(SystemExit, match=re.escape(".annotations")):  # clips that may be passed on
        script.work_folder(inside)


def test_labels_of_registered_clips_may_be_in_the_ignored_folder_or_outside(
    script: ModuleType, tmp_path: Path
) -> None:
    ignored = script.LABELS = script.ROOT / ".annotations"
    for folder in (ignored, ignored / "round-2", tmp_path):
        assert script.work_folder(folder) == folder.resolve()


# A clip of a person


@pytest.mark.parametrize("place", ["", "repo/arty-private", "arty-private-2", "repo/.annotations"])
def test_a_private_clip_lies_in_the_private_folder(
    script: ModuleType, tmp_path: Path, place: str
) -> None:
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    video = tmp_path / place / "clip.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(CONTENT)
    with pytest.raises(SystemExit, match=r"The clip .*arty-private.*outside the repository"):
        script.prepared(_options(None, str(video), **OWN))


@pytest.mark.parametrize("place", ["elsewhere", "repo/.annotations"])
def test_labels_of_a_private_clip_stay_in_the_private_folder(
    script: ModuleType, tmp_path: Path, place: str
) -> None:
    video = _private(tmp_path) / "clip.mp4"
    video.write_bytes(CONTENT)
    with pytest.raises(SystemExit, match=r"--work-dir .*arty-private"):
        script.prepared(_options(tmp_path / place, str(video), **OWN))
    assert not (tmp_path / place).exists()


def test_the_labels_of_a_private_clip_are_beside_it_by_default(
    script: ModuleType, tmp_path: Path
) -> None:
    folder = _private(tmp_path) / "videos"
    folder.mkdir()
    (folder / "clip.mp4").write_bytes(CONTENT)
    docker = Docker(_honest)
    script.subprocess = argparse.Namespace(run=docker, TimeoutExpired=subprocess.TimeoutExpired)
    kept = script.prepared(_options(None, str(folder / "clip.mp4"), **OWN))
    assert kept == (tmp_path / "arty-private" / "labels" / "own-1" / "clip").resolve()


def test_an_old_private_folder_is_moved_by_its_owner(script: ModuleType, tmp_path: Path) -> None:
    old = script.LABELS / "own-1"
    old.mkdir(parents=True)
    (old / "draft.json").write_text("{}")
    with pytest.raises(SystemExit) as refused:
        _prepare(script, tmp_path, Docker(_honest))
    assert "move own-1" in str(refused.value) and "arty-private\\labels" in str(refused.value)
    assert [p.name for p in old.iterdir()] == ["draft.json"]
    assert [p.name for p in _private(tmp_path).iterdir()] == ["clip.mp4"]


@pytest.mark.parametrize("place", ["arty-private", "elsewhere"])
def test_an_agent_never_opens_a_clip_of_a_person(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    video = tmp_path / place / "someone.mp4"
    video.parent.mkdir()
    video.write_bytes(CONTENT)
    if place == "arty-private":  # refused before its content is looked at
        monkeypatch.setattr(script, "sha256", None)
    for changes in (OWN, OWN | {"resume": True}):
        with pytest.raises(SystemExit, match="no agent opened") as refused:
            script.prepared(_options(tmp_path / "work", str(video), **changes))
        assert "someone" not in str(refused.value) and tmp_path.name not in str(refused.value)
    assert not (tmp_path / "work").exists()


# The word that a person types


class Console(io.StringIO):
    """What is typed at a console; at the end of the input there is nothing more."""

    def isatty(self) -> bool:
        return True


@pytest.fixture
def asking(script: ModuleType, tmp_path: Path) -> ModuleType:
    """The script that asks for itself, with a container that must not be started."""
    spec = importlib.util.spec_from_file_location("prepare_annotation_asking", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.LABELS = tmp_path / "repo" / ".annotations"
    return module


@pytest.mark.parametrize(
    "stdin",
    [
        Console("yes\n"),
        Console("\n"),
        Console(""),  # NUL: a terminal for Windows, and at its end at once
        io.StringIO("signed\n"),  # not typed
        None,
    ],
)
def test_without_the_word_nothing_is_copied(
    asking: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stdin: Any
) -> None:
    monkeypatch.setattr(sys, "stdin", stdin)
    docker = Docker(_honest)
    with pytest.raises(SystemExit, match="consent"):
        _prepare(asking, tmp_path, docker)
    assert not docker.calls
    assert [p.name for p in _private(tmp_path).iterdir()] == ["clip.mp4"]


def test_a_closed_input_is_no_answer(asking: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    closed = Console("signed\n")
    closed.close()
    monkeypatch.setattr(sys, "stdin", closed)
    with pytest.raises(SystemExit, match="consent"):
        asking.confirm_consent()


def test_the_word_is_asked_for_every_time(
    asking: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", Console(" Signed \n"))
    kept = _prepare(asking, tmp_path, Docker(_honest))
    again = _options(kept.parents[1], str(_private(tmp_path) / "clip.mp4"), **OWN, resume=True)
    with pytest.raises(SystemExit, match="consent"):
        asking.prepared(again)
    monkeypatch.setattr(sys, "stdin", Console("signed\n"))
    assert asking.prepared(again) == kept


def test_the_null_device_does_not_confirm(script: ModuleType) -> None:
    code = "import runpy, sys; runpy.run_path(sys.argv[1])['confirm_consent']()"
    ran = subprocess.run(  # noqa: S603 - this very script
        [sys.executable, "-c", code, str(SCRIPT)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert ran.returncode == 1 and "nobody confirmed" in ran.stderr


# A clip that this repository makes


@pytest.fixture
def drawn(script: ModuleType, tmp_path: Path) -> Path:
    script.DRAWN = (tmp_path / "drawn").resolve()
    script.DRAWN.mkdir()
    video: Path = script.DRAWN / "block.mp4"
    video.write_bytes(CONTENT)
    (script.DRAWN / "fixtures.json").write_text(json.dumps({"block.mp4": {"bytes": len(CONTENT)}}))
    return video


DRAWN = {"fixture_id": "own-1", "sport": "none"}


def test_an_agent_may_label_a_drawn_clip(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drawn: Path
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setattr(script, "confirm_consent", None)  # there is nobody to ask about
    script.subprocess = argparse.Namespace(
        run=Docker(_honest), TimeoutExpired=subprocess.TimeoutExpired
    )
    kept = script.prepared(_options(tmp_path / "work", str(drawn), **DRAWN))
    made = json.loads((kept / "item.json").read_bytes())
    assert made["source"]["type"] == "synthetic_generator"
    assert made["license"] == {"name": "ARTY project", "url": None, "redistribution": "allowed"}
    assert "test pattern without a person" in made["limits"].lower()
    assert "private" not in json.dumps(made).lower()
    assert Session(kept, "annotator-a").draft["annotator"] == "annotator-a"


def test_a_drawn_clip_needs_a_name_and_a_sport(
    script: ModuleType, tmp_path: Path, drawn: Path
) -> None:
    for left_out in DRAWN:
        with pytest.raises(SystemExit, match="--fixture-id"):
            script.find(_options(tmp_path, str(drawn), **(DRAWN | {left_out: None})))


def test_a_file_that_was_put_among_the_drawn_ones_is_refused(
    script: ModuleType, tmp_path: Path, drawn: Path
) -> None:
    drawn.write_bytes(b"a recording under the name of a drawn clip")
    other = drawn.with_name("other.mp4")
    other.write_bytes(CONTENT + b".")
    for video in (drawn, other):
        assert script.is_private(video)
        with pytest.raises(SystemExit, match="did not write"):
            script.find(_options(tmp_path, str(video), **OWN))


def test_a_licensed_copy_without_an_entry_is_refused(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(script, "VIDEOS", tmp_path.resolve())
    video = tmp_path / "cut.mp4"
    video.write_bytes(CONTENT)
    with pytest.raises(SystemExit, match="not in the dataset"):
        script.find(_options(tmp_path, str(video), **OWN))


def test_an_agent_is_told_to_name_a_folder_for_a_registered_clip(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = tmp_path / "copy.mp4"
    video.write_bytes(CONTENT)
    known = {"own-1": item(clip(video_sha256=hashlib.sha256(CONTENT).hexdigest()))}
    monkeypatch.setattr(script, "registered", lambda: known)
    monkeypatch.setattr(script, "decode", None)
    monkeypatch.setenv("CLAUDECODE", "1")
    with pytest.raises(SystemExit, match=r"--work-dir with a temporary folder"):
        script.prepared(_options(None, str(video)))
    with pytest.raises(SystemExit, match="no agent opened"):
        script.prepared(_options(script.LABELS, str(video)))
    assert not script.is_private(video)


def test_what_a_killed_run_left_is_removed_after_a_day(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temporary, outside = tmp_path / "temporary", tmp_path / "outside"
    monkeypatch.setattr(script.tempfile, "tempdir", str(temporary))
    for folder in ("arty-annotate-old", "arty-annotate-new", "arty-other-old"):
        (temporary / folder).mkdir(parents=True)
        (temporary / folder / "clip.mp4").write_bytes(CONTENT)
    outside.mkdir()
    (outside / "keep.mp4").write_bytes(CONTENT)
    _link(temporary / "arty-annotate-old" / "link", outside)
    _link(temporary / "arty-annotate-link", outside)
    now = script.time.time()
    for path in (*temporary.iterdir(), outside):
        age = 23 if path.name.endswith("new") else 25
        os.utime(path, (now - age * 3600,) * 2)
    before = sorted(temporary.iterdir())
    with monkeypatch.context() as agent:  # an agent's session touches no copy of a recording
        agent.setenv("CLAUDECODE", "1")
        script.remove_leftovers("arty-annotate-")
    assert sorted(temporary.iterdir()) == before
    monkeypatch.setattr(sys, "argv", ["prepare", "no-such-clip", "--annotator", "annotator-a"])
    with pytest.raises(SystemExit, match="Neither"):  # it comes first, whatever follows
        script.main()
    assert sorted(p.name for p in temporary.iterdir()) == [
        "arty-annotate-link",
        "arty-annotate-new",
        "arty-other-old",
    ]
    assert (outside / "keep.mp4").read_bytes() == CONTENT
    monkeypatch.setattr(script.tempfile, "tempdir", str(tmp_path / "none"))
    script.remove_leftovers("arty-annotate-")


def test_another_person_s_draft_is_not_opened_by_mistake(
    script: ModuleType, tmp_path: Path
) -> None:
    """Annotator B who types annotator-a would see and change A's labels."""
    folder = _prepare(script, tmp_path, Docker(_honest))
    options = _options(tmp_path / "arty-private" / "work", "x")
    assert script.opened(folder, options).draft == Session(folder, "annotator-a").draft
    script.opened(folder, options)  # nothing was labelled yet
    Session(folder, "annotator-a").edit(ONE_KICK[0])
    with pytest.raises(SystemExit, match=r"annotator-a .*--resume"):
        script.opened(folder, options)
    options.resume = True
    assert script.opened(folder, options).draft["action"] == "one_kick"
    options.annotator, options.resume = "annotator-b", False
    assert script.opened(folder, options).draft["action"] != "one_kick"


def test_a_registered_clip_keeps_its_own_id_and_says_so(
    script: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video = tmp_path / "copy.mp4"
    video.write_bytes(CONTENT)
    known = {"lic-x": {"fixture_id": "lic-x", "sha256": hashlib.sha256(CONTENT).hexdigest()}}
    monkeypatch.setattr(script, "registered", lambda: known)
    monkeypatch.setattr(script, "VIDEOS", tmp_path)
    for target in (str(video), "lic-x"):
        with pytest.raises(SystemExit, match="lic-x"):
            script.find(_options(tmp_path, target, **OWN))
        assert script.find(_options(tmp_path, target))[1] == "lic-x"
        assert script.find(_options(tmp_path, target, fixture_id="lic-x"))[1] == "lic-x"
