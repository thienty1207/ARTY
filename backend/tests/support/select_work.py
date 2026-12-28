"""What the selection experiment may touch: a folder that it made, and the clips that it drew there.

``select_clips`` marks its WORK folder and writes down the sha256 of every clip it draws. The tools
that run a model on those clips refuse anything else, so a recording of a real person under an
ordinary folder name is not run by mistake. It is no lock: whoever writes the list by hand passes.
"""

import hashlib
import json
import re
import shutil
from collections.abc import Iterable
from pathlib import Path

from app.tools.private_data import is_protected

MARK = ".arty-select-work"
DRAWN = "drawn.json"  # in WORK/closed: opaque name of the clip -> sha256 of its file
NOT_WORK = "WORK was not made by select_clips, or a file of it cannot be read"
OWN = frozenset({"in", "clips", "models", "open", "closed", "run", "perf"})


class WorkError(ValueError):
    pass


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def result_folder(name: str) -> str:
    # Windows drops a dot at the end, so "open." would be open.
    if not re.fullmatch(r"[a-z0-9]([a-z0-9_.-]*[a-z0-9_-])?", name, re.I) or name.lower() in OWN:
        raise WorkError("--results is the name of a new folder in WORK")
    return name


def start(work: Path) -> None:
    """Takes a folder that is new or empty, or that an earlier start took."""
    if is_protected(work):
        raise WorkError("this is for clips that the repository draws, not for a protected folder")
    if work.is_dir() and not (work / MARK).is_file() and any(work.iterdir()):
        raise WorkError("WORK holds files that this tool did not make: give a new folder")
    work.mkdir(parents=True, exist_ok=True)
    (work / MARK).touch()


def check(work: Path, folders: Iterable[str]) -> None:
    """Before a container sees them: ``folders`` really lie in WORK, and every clip was drawn."""
    if is_protected(work):
        raise WorkError("this is for clips that the repository draws, not for a protected folder")
    if not (work / MARK).is_file():
        raise WorkError(NOT_WORK)
    drawn = json.loads((work / "closed" / DRAWN).read_text(encoding="utf-8"))
    chosen = json.loads((work / "open" / "selections.json").read_text(encoding="utf-8"))
    clips = [path for path in (work / "open").rglob("*") if path.is_file()]
    for path in (*(work / folder for folder in folders), work / "open" / "videos", *clips):
        if is_protected(path) or not path.resolve().is_relative_to(work.resolve()):
            raise WorkError("a folder or clip of WORK is a link to another place")
    for path in clips:
        if path == work / "open" / "selections.json":
            continue
        name = path.name.removesuffix(".mp4")
        if path.parent != work / "open" / "videos" or drawn.get(name) != sha256_of(path):
            raise WorkError("open/ holds a file that select_clips did not draw")
    if not chosen.keys() <= {path.stem for path in clips if path.suffix == ".mp4"}:
        raise WorkError("a clip of selections.json is not there")


def clear(work: Path, folder: str) -> Path:
    """An own folder without what an earlier run left in it."""
    if folder not in OWN or not (work / MARK).is_file():
        raise WorkError("only a folder of a marked WORK is cleared")
    path = work / folder
    if path.is_symlink() or path.is_junction():
        raise WorkError("a folder of WORK is a link to another place")
    if path.exists():
        shutil.rmtree(path)
    return path
