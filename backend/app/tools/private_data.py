"""Where a real person's data may lie, and who may open it.

A recording of a person and all that is made from it (pictures, labels, results) lies in a folder
named ``arty-private`` that the owner keeps outside this repository. What an AI agent reads goes to
the provider of its model, so ARTY's tools open nothing there in a session that an agent started.

This stops the tools of this repository, not a program that is told to open the file itself.
Standard library only: the scripts of a host without the project's packages import it.
"""

import json
import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

PRIVATE = "arty-private"
# A name that only begins like one counts too: "arty-private - Copy" and "arty-private.zip" hold the
# same data. Labels lay in ".annotations" until Prompt 16; the last two are working copies in the
# temporary folder.
PROTECTED = (PRIVATE, ".annotations", "arty-annotate-", "arty-predict-")

# Only what an agent sets for the commands it starts. Settings such as CLAUDE_CODE_USE_* or
# CODEX_HOME may be the owner's own and say nothing. Documented by their makers: CLAUDECODE and
# CLAUDE_CODE_CHILD_SESSION (code.claude.com/docs/en/env-vars), GEMINI_CLI (docs/tools/shell.md of
# gemini-cli). CLAUDE_CODE_SESSION_ID and AI_AGENT were seen in Claude Code 2.1.358. Not verified:
# the names of Codex and Cursor.
AGENT_VARIABLES = (
    *("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID", "AI_AGENT"),
    *("CODEX_THREAD_ID", "CODEX_CI", "GEMINI_CLI", "CURSOR_AGENT"),
)
AGENT_PREFIXES = ("CODEX_SANDBOX",)

# The words of a dataset item, from the least to the most strict. The last of each is private.
REDISTRIBUTION = ("allowed", "numbers_only", "not_allowed")
SOURCES = ("synthetic_generator", "composed_footage", "licensed_download", "owner_recording")


class PrivateDataError(ValueError):
    """One sentence for the person at the console. It never holds the path."""


def _name(part: str) -> str:
    """As Windows compares it: no letter case, no trailing dots and spaces, no ``:stream``."""
    return part.split(":")[0].rstrip(". ").casefold()


def _seen(path: Path) -> tuple[Path, Path]:
    """As written, and where it leads."""
    return path.absolute(), path.resolve()


def is_protected(path: Path) -> bool:
    return any(_name(part).startswith(PROTECTED) for seen in _seen(path) for part in seen.parts)


def private_root(path: Path) -> Path | None:
    """The nearest ``arty-private`` that really holds ``path``. None in a checkout, where one
    ``git add`` would publish it."""
    written, real = _seen(path)
    around = {written, *written.parents, real, *real.parents}
    if any((folder / ".git").exists() for folder in around):
        return None
    return next((f for f in (real, *real.parents) if _name(f.name) == PRIVATE), None)


def require_private(path: Path, what: str) -> None:
    if private_root(path) is None:
        raise PrivateDataError(
            f"{what} is about a private recording: it must lie in a folder named {PRIVATE} "
            "outside the repository"
        )


def keep_private(inputs: Iterable[Path], outputs: Iterable[Path]) -> None:
    """What is made from a file of the owner's folder stays in it, also when he runs the tool."""
    parts = (part for path in inputs for seen in _seen(path) for part in seen.parts)
    if any(_name(part).startswith(PRIVATE) for part in parts):
        for path in outputs:
            require_private(path, "the output")


def _word(recording: object, part: str, key: str, known: tuple[str, ...]) -> str | None:
    """What the recording says there, if that is a word we know."""
    held = recording
    for name in (part, key):
        held = cast(dict[str, object], held).get(name) if isinstance(held, dict) else None
    return next((word for word in known if word == held), None)


def strictest_terms(recordings: Iterable[object]) -> dict[str, Any]:
    """The strictest licence and source among them, under the keys of a dataset item. A licence
    that is not known allows nothing. A source that is not known stays null and allows nothing."""
    listed = list(recordings)
    sources = [_word(one, "source", "type", SOURCES) for one in listed]
    named = [word for word in sources if word is not None]
    if len(named) < len(listed):
        licence, source = REDISTRIBUTION[-1], None
    else:
        says = (_word(one, "license", "redistribution", REDISTRIBUTION) for one in listed)
        licence = max((word or REDISTRIBUTION[-1] for word in says), key=REDISTRIBUTION.index)
        source = max(named, key=SOURCES.index)
    return {"license": {"redistribution": licence}, "source": {"type": source}}


def is_private_recording(recording: object) -> bool:
    """The one rule for all tools: private when the licence does not say that the recording, or
    numbers about it, may be passed on, or when the source is not known, or when it is the owner's
    own recording, whatever its licence says."""
    said = strictest_terms([recording])
    licence, source = said["license"]["redistribution"], said["source"]["type"]
    return licence == REDISTRIBUTION[-1] or source == SOURCES[-1]


def _recordings(document: object) -> Sequence[object]:
    """What a dataset, an export of the labelling page or an item on its own speaks about."""
    if isinstance(document, list):
        listed = cast(list[object], document)
        return list(filter(lambda part: isinstance(part, dict), listed))
    if not isinstance(document, dict):
        return []
    said = cast(dict[str, object], document)
    if "items" in said:
        items = said["items"]
        return cast(list[object], items) if isinstance(items, list) else [items]
    own = [said] if said.keys() & {"fixture_id", "license", "source"} else []
    return own if said.get("dataset_item") is None else [*own, said["dataset_item"]]


def _is_about_a_private_recording(path: Path) -> bool:
    try:
        # As text: Python refuses to read a number of very many digits, and other readers do not.
        document = json.loads(path.read_bytes(), parse_int=str)
    except OSError, ValueError, RecursionError:
        return False
    return any(is_private_recording(one) for one in _recordings(document))


def keep_recordings_private(documents: Iterable[Path], out: Path | None, what: str) -> None:
    """The same for a dataset or an export that says itself that it is about a private recording,
    wherever it lies: no agent uses it, and what is made of it goes into the owner's folder.

    Call it before anything checks what the documents say, because a refusal there names what is
    in them. A file that is no JSON is left to that check."""
    if any(_is_about_a_private_recording(path) for path in documents):
        refuse_agent(None)
        if out is not None:
            require_private(out, what)


def agent_session(env: Mapping[str, str] | None = None) -> str | None:
    """The variable that shows an AI agent started this process."""
    for name, value in (os.environ if env is None else env).items():
        known = name.upper()
        if value and (known in AGENT_VARIABLES or known.startswith(AGENT_PREFIXES)):
            return known
    return None


def refuse_agent(paths: Iterable[Path] | None, env: Mapping[str, str] | None = None) -> None:
    """Call it before anything is read. ``None`` says the data is private wherever it lies."""
    variable = agent_session(env)
    if variable and (paths is None or any(is_protected(path) for path in paths)):
        raise PrivateDataError(
            f"an AI agent's session (it has {variable}) may not use a real person's private data; "
            "the owner runs this command himself in a PowerShell window that no agent opened"
        )
