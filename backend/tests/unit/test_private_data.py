"""P16A-AI-1: a real person's data is not opened in an AI agent's session, whichever tool is asked.

Every path here is in ``tmp_path``. The environment is always given or set, never assumed: these
tests run inside an agent's session on the owner's machine and outside one in CI."""

import importlib
import itertools
import json
import os
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from app.tools import private_data
from app.tools.private_data import (
    PrivateDataError,
    agent_session,
    is_private_recording,
    is_protected,
    keep_private,
    keep_recordings_private,
    private_root,
    refuse_agent,
    require_private,
    strictest_terms,
)

AGENTS = [
    "CLAUDECODE",
    "AI_AGENT",
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_SESSION_ID",
    "CODEX_SANDBOX",
    "CODEX_SANDBOX_NETWORK_DISABLED",
    "CODEX_THREAD_ID",
    "CODEX_CI",
    "GEMINI_CLI",
    "CURSOR_AGENT",
]
PERSON = {
    **{"PATH": "x", "CODEX_HOME": "x", "CLAUDE_CONFIG_DIR": "x", "TERM_PROGRAM": "vscode"},
    "CLAUDE_CODE_USE_POWERSHELL_TOOL": "1",
}


def _link(link: Path, target: Path) -> None:
    """A link to a folder. Windows lets anyone make a junction, but not a symbolic link."""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        try:
            importlib.import_module("_winapi").CreateJunction(str(target), str(link))
        except ImportError, OSError:
            pytest.skip("this platform refuses to make a link")


@pytest.mark.parametrize(
    "name",
    [
        ".annotations",
        ".Annotations",
        "arty-private",
        "ARTY-Private",
        "arty-private.",
        "arty-private. .",
        "arty-private ",
        "arty-private::$INDEX_ALLOCATION",
        "arty-annotate-x1",
        "Arty-Predict-x1",
        "arty-private - Copy",
        "arty-private-backup",
        "arty-private.zip",
        ".annotations.bak",
    ],
)
def test_a_protected_folder_is_known_by_name(tmp_path: Path, name: str) -> None:
    assert is_protected(tmp_path / name)
    assert is_protected(tmp_path / name / "pilot-01" / "clip.mp4")
    assert is_protected(tmp_path / name / ".." / "elsewhere.mp4")  # as written


@pytest.mark.parametrize(
    "name", ["annotations", "my-arty-private", "arty-privacy", "arty", "arty-annotate", "..."]
)
def test_another_folder_is_not_protected(tmp_path: Path, name: str) -> None:
    assert not is_protected(tmp_path / name / "clip.mp4")


def test_a_relative_path_and_a_link_lead_to_the_same_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = tmp_path / "arty-private"
    private.mkdir()
    monkeypatch.chdir(private)
    assert is_protected(Path("clip.mp4"))
    monkeypatch.chdir(tmp_path)
    assert not is_protected(Path("clip.mp4"))
    _link(tmp_path / "plain", private)
    assert is_protected(tmp_path / "plain" / "clip.mp4")


def test_the_private_root_is_the_nearest_folder_of_that_name(tmp_path: Path) -> None:
    root = tmp_path / "ARTY-private"
    inner = root / "old" / "arty-private"
    inner.mkdir(parents=True)
    assert private_root(root) == private_root(root / "a" / "b.mp4") == root.resolve()
    assert private_root(inner / "b.mp4") == inner.resolve()
    assert private_root(tmp_path / "b.mp4") is None
    assert private_root(tmp_path / ".annotations" / "b.mp4") is None


def test_a_checkout_has_no_private_root(tmp_path: Path) -> None:
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    assert private_root(tmp_path / "repo" / "arty-private" / "b.mp4") is None
    outside = tmp_path / "arty-private"
    outside.mkdir()
    _link(tmp_path / "repo" / "link", outside)  # Git may follow it
    assert private_root(tmp_path / "repo" / "link" / "b.mp4") is None
    assert private_root(outside / "b.mp4") == outside.resolve()


def test_a_private_folder_that_is_a_link_to_another_folder_is_none(tmp_path: Path) -> None:
    (tmp_path / "open").mkdir()
    _link(tmp_path / "arty-private", tmp_path / "open")
    assert private_root(tmp_path / "arty-private" / "b.mp4") is None
    assert is_protected(tmp_path / "arty-private" / "b.mp4")


@pytest.mark.parametrize("variable", AGENTS)
def test_an_agent_session_is_known_by_each_variable(tmp_path: Path, variable: str) -> None:
    env = PERSON | {variable: "1"}
    assert agent_session(env) == variable
    clip = tmp_path / "arty-private" / "someone.mp4"
    with pytest.raises(PrivateDataError) as refused:
        refuse_agent([tmp_path / "open.mp4", clip], env)
    said = str(refused.value)
    assert "the owner" in said and "PowerShell window that no agent opened" in said
    assert variable in said
    assert "someone" not in said and tmp_path.name not in said and "arty-private" not in said
    refuse_agent([tmp_path / "open.mp4"], env)
    with pytest.raises(PrivateDataError):  # private wherever it lies
        refuse_agent(None, env)


@pytest.mark.parametrize("env", [{}, PERSON, {"CLAUDECODE": ""}])
def test_a_person_s_session_is_not_an_agent_s(tmp_path: Path, env: dict[str, str]) -> None:
    assert agent_session(env) is None
    refuse_agent([tmp_path / "arty-private" / "clip.mp4"], env)
    refuse_agent(None, env)


def test_the_environment_of_the_process_is_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    assert agent_session() is None
    monkeypatch.setenv("CLAUDECODE", "1")
    assert agent_session() == "CLAUDECODE"


def test_what_is_made_from_a_private_clip_stays_in_the_private_folder(tmp_path: Path) -> None:
    require_private(tmp_path / "arty-private" / "new" / "report.json", "--out")
    for name in (".annotations", "elsewhere"):
        with pytest.raises(PrivateDataError, match=r"^--out .*arty-private") as refused:
            require_private(tmp_path / name / "report.json", "--out")
        assert tmp_path.name not in str(refused.value)


def test_what_a_tool_makes_from_the_private_folder_does_not_leave_it(tmp_path: Path) -> None:
    clip, copy = tmp_path / "arty-private" / "a.mp4", tmp_path / "arty-private - Copy" / "a.mp4"
    inside, outside = tmp_path / "arty-private" / "b.mp4", tmp_path / "b.mp4"
    keep_private([clip], [inside])
    keep_private([clip], [])
    keep_private([outside], [outside, inside])
    keep_private([tmp_path / ".annotations" / "licensed.json"], [outside])
    for given in ([clip], [outside, clip], [copy]):
        with pytest.raises(PrivateDataError, match=r"^the output .*arty-private"):
            keep_private(given, [inside, outside])


def _recording(licence: Any, source: Any) -> dict[str, Any]:
    said = {"license": {"redistribution": licence}, "source": {"type": source}}
    return {"fixture_id": "someone"} | said


DRAWN, OWNER = "synthetic_generator", "owner_recording"
LICENCES = ("allowed", "numbers_only", "not_allowed", None, "Allowed", "", 1, ["allowed"])
SOURCES = (DRAWN, "composed_footage", "licensed_download", OWNER, None, "Owner_Recording", 1)
OPEN = [
    ["allowed", DRAWN],
    ["allowed", "composed_footage"],
    ["allowed", "licensed_download"],
    ["numbers_only", DRAWN],
    ["numbers_only", "composed_footage"],
    ["numbers_only", "licensed_download"],
]


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("licence", LICENCES, ids=str)
def test_a_recording_is_private_unless_licence_and_source_both_say_otherwise(
    licence: Any, source: Any
) -> None:
    assert is_private_recording(_recording(licence, source)) is ([licence, source] not in OPEN)


@pytest.mark.parametrize("missing", ["license", "source"])
def test_a_recording_that_does_not_say_what_it_is_is_private(missing: str) -> None:
    whole = _recording("allowed", DRAWN)
    assert not is_private_recording(whole)
    assert is_private_recording({k: v for k, v in whole.items() if k != missing})
    for wrong in (None, {}, [], "allowed"):
        assert is_private_recording(whole | {missing: wrong})
    for nothing in (None, "x", 1, []):
        assert is_private_recording(nothing)


def test_two_recordings_are_as_private_as_the_stricter_one() -> None:
    assert strictest_terms([_recording("numbers_only", DRAWN), _recording("allowed", OWNER)]) == {
        "license": {"redistribution": "numbers_only"},
        "source": {"type": "owner_recording"},
    }
    # A source that is not known gets no name, and the licence says the rest.
    assert strictest_terms([_recording("allowed", DRAWN), _recording("allowed", "x")]) == {
        "license": {"redistribution": "not_allowed"},
        "source": {"type": None},
    }
    every = [_recording(*said) for said in itertools.product(LICENCES, SOURCES)]
    for one, two in itertools.product(every, repeat=2):
        both = strictest_terms([one, two])
        assert both == strictest_terms([two, one])
        private = is_private_recording(one) or is_private_recording(two)
        assert is_private_recording(both) is private


@pytest.mark.parametrize(
    "document",
    [
        {"items": [_recording("allowed", OWNER)]},
        {"items": [_recording("allowed", DRAWN), _recording("allowed", OWNER)]},
        {"items": [{"fixture_id": "someone"}]},
        {"items": ["someone"]},
        {"items": _recording("allowed", OWNER)},
        {"items": [_recording("allowed", OWNER)], "huge": 0},
        [_recording("allowed", OWNER)],
        _recording("allowed", OWNER),
        {"fixture_id": "someone"},
        _recording("allowed", DRAWN) | {"dataset_item": _recording("allowed", OWNER)},
    ],
    ids=lambda document: json.dumps(document)[:40],
)
def test_a_document_says_itself_that_it_is_private(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, document: Any
) -> None:
    """A dataset, an export or an item by mistake, whatever else is wrong with it."""
    monkeypatch.setenv("CLAUDECODE", "1")
    path, none = tmp_path / "a.json", tmp_path / "none"
    # More digits than Python reads as a number.
    text = json.dumps(document).replace('"huge": 0', '"huge": ' + "9" * 5000)
    path.write_text(text, encoding="utf-8")
    for order in ([path, none], [none, path]):
        with pytest.raises(PrivateDataError, match="no agent opened") as refused:
            keep_recordings_private(order, None, "--out")
        assert "someone" not in str(refused.value)
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    keep_recordings_private([path], None, "--out")
    keep_recordings_private([path], tmp_path / "arty-private" / "b.json", "--out")
    with pytest.raises(PrivateDataError, match=r"^--out .*arty-private"):
        keep_recordings_private([path], tmp_path / "b.json", "--out")


def test_an_open_document_and_one_that_cannot_be_read_are_left_to_their_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    path, out = tmp_path / "a.json", tmp_path / "out.json"
    drawn = _recording("allowed", DRAWN)
    for document in (drawn, {"items": [drawn]}, {"items": []}, {}, [], "x", 1, {"entries": [1]}):
        path.write_text(json.dumps(document), encoding="utf-8")
        keep_recordings_private([path], out, "--out")
    for unreadable in (b"\xff[", b"", b"[" * 100_000):
        path.write_bytes(unreadable)
        keep_recordings_private([path, tmp_path, tmp_path / "none"], out, "--out")


LIMITS = ("--max-mark-ms", "1", "--max-angle-degrees", "1")


@pytest.mark.parametrize(
    ("tool", "argv"),
    [
        ("dataset", ["check", "{in}", "--out", "{out}"]),
        ("dataset", ["combine", "none", "{in}", "--out", "{out}"]),
        ("dataset", ["evaluate", "{in}", "--predictions", "none", "--out", "{out}"]),
        ("dataset", ["evaluate", "none", "--predictions", "{in}", "--out", "{out}"]),
        ("annotation.compare", ["{in}", "none", *LIMITS, "--out", "{out}"]),
        ("annotation.compare", ["none", "{in}", *LIMITS, "--out", "{out}"]),
        ("cut_clip", ["{in}", "{out}", "--end", "1"]),
        ("frame_parity", ["--dumps", "{in}", "--clips", "none", "--out", "{out}"]),
        ("frame_parity", ["--dumps", "none", "--clips", "{in}", "--out", "{out}"]),
        ("subject_check", ["{in}", "--out", "{out}"]),
        ("pose_parity", ["--reference", "{in}", "--other", "none", "--out", "{out}"]),
        ("pose_parity", ["--reference", "none", "--other", "{in}", "--out", "{out}"]),
        ("pose_spike", ["--single", "{in}", "--variant", "lite", "--out", "{out}"]),
        ("pose_spike", ["--manifest", "none", "--clip", "a={in}", "--variant", "lite"]),
        ("pose_spike", ["--manifest", "{in}", "--clip", "a=none", "--variant", "lite"]),
        ("annotation.prepare", ["{in}", "{out}", "--fixture-id", "x"]),
    ],
)
def test_the_owner_s_own_run_keeps_the_result_in_the_private_folder(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    argv: list[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if agent_session({name: "1"}):
            monkeypatch.delenv(name)
    private = tmp_path / "arty-private" / "someone.mp4"
    private.parent.mkdir()
    private.write_bytes(b"x")
    given = [p.replace("{in}", str(private)).replace("{out}", "made.json") for p in argv]
    if tool == "pose_spike" and "--out" not in given:
        given += ["--out", "made.json"]
    module = _with_numpy(f"app.tools.{tool}") if "pose" in tool else None
    module = module or importlib.import_module(f"app.tools.{tool}")
    try:
        said = "" if module.main(given) else "no refusal"
    except SystemExit as stopped:
        said = str(stopped)
    said += capsys.readouterr().err
    assert "the output is about a private recording" in said and "someone" not in said
    assert not (tmp_path / "made.json").exists()


# Every tool that is given a path on the host


def _with_numpy(name: str) -> ModuleType:
    pytest.importorskip("numpy")
    return importlib.import_module(name)


def _dataset(place: str) -> int:
    return importlib.import_module("app.tools.dataset").main(["check", place])


def _dataset_out(place: str) -> int:
    argv = ["evaluate", "none", "--predictions", "none", "--out", place]
    return importlib.import_module("app.tools.dataset").main(argv)


def _dataset_predictions(place: str) -> int:
    argv = ["evaluate", "none", "--predictions", place]
    return importlib.import_module("app.tools.dataset").main(argv)


def _compare(place: str) -> int:
    argv = ["none", place, "--max-mark-ms", "1", "--max-angle-degrees", "1", "--out", "none"]
    return importlib.import_module("app.tools.annotation.compare").main(argv)


def _compare_out(place: str) -> int:
    argv = ["none", "none", "--max-mark-ms", "1", "--max-angle-degrees", "1", "--out", place]
    return importlib.import_module("app.tools.annotation.compare").main(argv)


def _prepare(place: str) -> int:
    argv = [place, "none", "--fixture-id", "x"]
    return importlib.import_module("app.tools.annotation.prepare").main(argv)


def _prepare_out(place: str) -> int:
    argv = ["none", place, "--fixture-id", "x"]
    return importlib.import_module("app.tools.annotation.prepare").main(argv)


def _subject(place: str) -> int:
    return importlib.import_module("app.tools.subject_check").main([place])


def _subject_out(place: str) -> int:
    return importlib.import_module("app.tools.subject_check").main(["none", "--out", place])


def _parity(place: str) -> int:
    argv = ["--reference", "none", "--other", place]
    return _with_numpy("app.tools.pose_parity").main(argv)


def _parity_out(place: str) -> int:
    argv = ["--reference", "none", "--other", "none", "--out", place]
    return _with_numpy("app.tools.pose_parity").main(argv)


def _spike(place: str) -> int:
    argv = ["--single", place, "--variant", "lite", "--out", "none", "--i-have-rights"]
    return _with_numpy("app.tools.pose_spike").main(argv)


def _spike_clip(place: str) -> int:
    argv = ["--manifest", "none", "--clip", f"a={place}", "--variant", "lite", "--out", "none"]
    return _with_numpy("app.tools.pose_spike").main(argv)


def _spike_overlay(place: str) -> int:
    argv = ["--single", "none", "--variant", "lite", "--out", "none", "--overlay", place]
    return _with_numpy("app.tools.pose_spike").main(argv)


@pytest.mark.parametrize(
    "tool",
    [
        _dataset,
        _dataset_out,
        _dataset_predictions,
        _compare,
        _compare_out,
        _prepare,
        _prepare_out,
        _subject,
        _subject_out,
        _parity,
        _parity_out,
        _spike,
        _spike_clip,
        _spike_overlay,
    ],
)
def test_every_tool_refuses_an_agent_before_it_reads(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tool: Callable[[str], int],
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDECODE", "1")
    private = tmp_path / "arty-private" / "someone.json"
    private.parent.mkdir()
    private.write_text("{}", encoding="utf-8")
    assert tool(str(private)) == 2
    seen = capsys.readouterr()
    assert "no agent opened" in seen.err and not seen.out
    assert "someone" not in seen.err and tmp_path.name not in seen.err
    assert private.read_text(encoding="utf-8") == "{}"
    assert [p.name for p in tmp_path.rglob("*")].count("none") == 0


@pytest.mark.parametrize(
    ("tool", "argv"),
    [
        ("cut_clip", ["{private}", "none.mp4", "--end", "1"]),
        ("cut_clip", ["none.mp4", "{private}", "--end", "1"]),
        ("frame_parity", ["--dumps", "{private}", "--clips", "none"]),
        ("frame_parity", ["--dumps", "none", "--clips", "{private}"]),
        ("frame_parity", ["--dumps", "none", "--clips", "none", "--out", "{private}"]),
    ],
)
def test_the_tools_that_stop_with_a_sentence_do_so_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tool: str, argv: list[str]
) -> None:
    """Their other refusals are a ``SystemExit`` with a sentence: exit code 1."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLAUDECODE", "1")
    given = [part.replace("{private}", str(tmp_path / "arty-private" / "x.mp4")) for part in argv]
    with pytest.raises(SystemExit, match="no agent opened"):
        importlib.import_module(f"app.tools.{tool}").main(given)


@pytest.mark.parametrize(
    ("tool", "argv"),
    [
        ("select_clips", ["--set", "new", "--work", "{private}"]),
        ("select_run", ["--work", "{private}"]),
        ("select_run", ["--work", "{open}", "--results", "{private}"]),
        ("select_run", ["--work", "{open}", "--results", "../elsewhere"]),
        ("select_run", ["--work", "{open}"]),
        ("select_perf", ["--work", "{open}", "--out", "x.json"]),
        ("select_judge", ["--work", "{private}"]),
        ("select_judge", ["--work", "{open}", "--work", "{private}"]),
        ("select_judge", ["--work", "{open}", "--out", "{private}"]),
        ("select_perf", ["--work", "{private}", "--out", "{open}"]),
        ("select_perf", ["--work", "{open}", "--out", "{private}"]),
    ],
)
@pytest.mark.parametrize("env", [{}, {"CLAUDECODE": "1"}])
def test_the_selection_experiment_takes_no_private_folder_from_anybody(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    env: dict[str, str],
    tool: str,
    argv: list[str],
) -> None:
    """It works on clips that the repository draws; its container cannot tell whose clip it has."""
    for variable in AGENTS:
        monkeypatch.delenv(variable, raising=False)
    for variable, value in env.items():
        monkeypatch.setenv(variable, value)
    folders = {"{private}": tmp_path / "arty-private" / "work", "{open}": tmp_path / "open"}
    given = [str(folders.get(part, part)) for part in argv]
    with pytest.raises(SystemExit) as stopped:
        _with_numpy(f"tests.support.{tool}").main(given)
    assert stopped.value.code == 2
    assert "error: " in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("tool", "before"),
    [
        ("dataset", ["check"]),
        ("subject_check", []),
        ("pose_parity", ["--reference", "{missing}", "--other"]),
    ],
)
def test_a_file_that_cannot_be_read_does_not_tell_its_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tool: str,
    before: list[str],
) -> None:
    for variable in AGENTS:
        monkeypatch.delenv(variable, raising=False)
    missing = tmp_path / "somebody" / "his-clip.json"
    given = [part.replace("{missing}", str(missing)) for part in before]
    module = f"app.tools.{tool}"
    used = _with_numpy(module) if tool == "pose_parity" else importlib.import_module(module)
    assert used.main([*given, str(missing)]) == 2
    said = capsys.readouterr().err
    assert "FileNotFoundError" in said
    assert "somebody" not in said and "his-clip" not in said and tmp_path.name not in said


def test_the_module_needs_the_standard_library_only() -> None:
    source = Path(private_data.__file__).read_text(encoding="utf-8")
    lines = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
    allowed = {"os", "collections", "pathlib", "json", "typing"}
    assert {line.split()[1].split(".")[0] for line in lines} <= allowed
