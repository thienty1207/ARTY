"""P16A-AI-1: a real person's data is not opened in an AI agent's session, whichever tool is asked.

Every path here is in ``tmp_path``. The environment is always given or set, never assumed: these
tests run inside an agent's session on the owner's machine and outside one in CI."""

import importlib
import os
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from app.tools import private_data
from app.tools.private_data import (
    PrivateDataError,
    agent_session,
    is_protected,
    keep_private,
    private_root,
    refuse_agent,
    require_private,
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


@pytest.mark.parametrize(
    ("tool", "argv"),
    [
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


def test_the_module_needs_the_standard_library_only() -> None:
    source = Path(private_data.__file__).read_text(encoding="utf-8")
    lines = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
    assert {line.split()[1].split(".")[0] for line in lines} <= {"os", "collections", "pathlib"}
