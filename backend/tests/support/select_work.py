"""What the benchmark tools may read, replace and delete.

``select_clips`` marks its WORK folder and writes down the sha256 of every clip it draws. The tools
that run a model on those clips refuse anything else, so a recording of a real person under an
ordinary folder name is not run by mistake. A licensed source clip is copied only when it is the one
that dataset.json records, and no tool replaces a file that it did not make. It is no lock against
intent: whoever writes these lists by hand passes.
"""

import hashlib
import json
import re
import shutil
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from app.tools.private_data import is_protected

MARK = ".arty-select-work"
DRAWN = "drawn.json"  # in WORK/closed: opaque name of the clip -> sha256 of its file
NOT_WORK = "WORK was not made by select_clips, or a file of it cannot be read"
OWN = frozenset({"in", "clips", "models", "open", "closed", "run", "perf"})
RUNNING = ".arty-running"  # in WORK while a run uses its code and results
LINKED = "a folder or clip of WORK is a link to another place"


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
    for path in (*(work / folder for folder in folders), work / "open" / "videos"):
        if _leads_away(work, path):
            raise WorkError(LINKED)
    _only_drawn(work, work / "open")


def _leads_away(work: Path, path: Path) -> bool:
    return is_protected(path) or not path.resolve().is_relative_to(work.resolve())


def _table(path: Path) -> dict[str, Any]:
    found = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(found, dict):
        raise WorkError(NOT_WORK)
    return cast("dict[str, Any]", found)


def _only_drawn(work: Path, shown: Path) -> None:
    """``shown`` is WORK/open or a copy of it."""
    drawn = _table(work / "closed" / DRAWN)
    chosen = _table(shown / "selections.json")
    clips = [path for path in shown.rglob("*") if path.is_file()]
    for path in clips:
        if _leads_away(work, path):
            raise WorkError(LINKED)
        if path == shown / "selections.json":
            continue
        name = path.name.removesuffix(".mp4")
        if path.parent != shown / "videos" or drawn.get(name) != sha256_of(path):
            raise WorkError("open/ holds a file that select_clips did not draw")
    if not chosen.keys() <= {path.stem for path in clips if path.suffix == ".mp4"}:
        raise WorkError("a clip of selections.json is not there")


def snapshot(work: Path, to: Path) -> None:
    """A copy of open/ for the containers, checked after copying: what they read cannot be
    exchanged by drawing or copying into open/ while they run."""
    shutil.copytree(work / "open", to)
    try:
        _only_drawn(work, to)
    except BaseException:
        shutil.rmtree(to)
        raise


@contextmanager
def claim(work: Path) -> Generator[None]:
    """One run at a time: a second one would delete the code that the first one is running."""
    held = work / RUNNING
    try:
        held.touch(exist_ok=False)
    except FileExistsError:
        raise WorkError(
            f"another run is using WORK; if one was killed, delete WORK/{RUNNING}"
        ) from None
    try:
        yield
    finally:
        held.unlink(missing_ok=True)


def container_name(kind: str, work: Path) -> str:
    """One name for each WORK: the lock keeps two runs of one WORK apart, and two WORKs may run at
    the same time."""
    return f"arty-select-{kind}-{hashlib.sha256(str(work.resolve()).encode()).hexdigest()[:10]}"


def own_folder(work: Path, name: str) -> Path:
    """A folder of a marked WORK to copy into; not a link to somebody else's."""
    path = work / name
    if path.is_symlink() or path.is_junction() or is_protected(path):
        raise WorkError(LINKED)
    path.mkdir(exist_ok=True)
    return path


def copy_recorded(origin: Path, names: Iterable[str], dataset: Path, folder: Path) -> None:
    """The licensed source clips, each only when its sha256 is the one that dataset.json records
    for it: real_punt_vfr.mp4 is the item lic-punt-vfr. A file in ``folder`` that is something else
    is left as it is."""
    items = json.loads(dataset.read_text(encoding="utf-8"))["items"]
    recorded = {item["fixture_id"]: item.get("sha256") for item in items}
    for name in names:
        wanted = recorded.get("lic-" + Path(name).stem.removeprefix("real_").replace("_", "-"))
        source, there = origin / name, folder / name
        if not wanted or not source.is_file() or sha256_of(source) != wanted:
            raise WorkError(f"{name} is not the clip that dataset.json records")
        if there.is_symlink() or (there.exists() and sha256_of(there) != wanted):
            raise WorkError(f"WORK holds another file under the name {name}: give a new folder")
        shutil.copy2(source, there)


def copy_own(source: Path, folder: Path) -> None:
    """A file into an own folder; never through a link, which would write somewhere else."""
    there = folder / source.name
    if there.is_symlink():
        raise WorkError(LINKED)
    shutil.copy2(source, there)


def new_outputs(files: Iterable[Path], made: Iterable[Path] = ()) -> None:
    """Before the run: every file of ``files`` can be written as a new one. ``made`` are folders
    that the tool creates itself."""
    wanted, folders = list(files), [folder.resolve() for folder in made]
    for folder in folders:
        if is_protected(folder):
            raise WorkError("an output lies in a protected folder")
        if any(path.exists() and not path.is_dir() for path in (folder, *folder.parents)):
            raise WorkError("a folder for the output is a file")
    for path in wanted:
        if is_protected(path):
            raise WorkError("an output lies in a protected folder")
        if path.exists() or path.is_symlink():
            raise WorkError("an output file is there already and is not replaced: give a new one")
        if not path.parent.is_dir() and path.parent.resolve() not in folders:
            raise WorkError("the folder of an output file is not there")
    if len({path.resolve() for path in wanted}) != len(wanted):
        raise WorkError("two outputs are the same file")


def write_new(path: Path, text: str) -> None:
    """Fails instead of replacing a file that appeared during the run."""
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(text)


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
