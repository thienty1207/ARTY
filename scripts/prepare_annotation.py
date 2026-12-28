"""Label a clip by hand on this machine: prepares it, then opens a local page. Internal tool.

    uv run --no-project python scripts/prepare_annotation.py lic-single-kick --annotator annotator-a

The clip is a fixture id of tests/fixtures/football/dataset.json, or a video file. Add --resume to
go on with a draft. Decoding runs in the worker image without a network; the page is served on
127.0.0.1 only, to whoever has the printed address. Standard library only on the host.

A clip that is neither registered nor drawn by tests/fixtures/video/generate_fixtures.py is taken
for a private recording of a person. It lies in a folder of the owner's named arty-private, outside
the repository, and so does all that is made from it (arty-private/labels by default). Only a person
at the console can open one, never an AI agent. Work on the other clips is kept in .annotations/
(git-ignored).
"""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests" / "fixtures" / "football" / "dataset.json"
VIDEOS = ROOT / "tests" / "fixtures" / "pose" / "generated"
DRAWN = ROOT / "tests" / "fixtures" / "video" / "generated"
LABELS = ROOT / ".annotations"
sys.path.insert(0, str(ROOT / "backend"))

from app.tools.annotation.labels import (  # noqa: E402
    FIXTURE_ID,
    NOT_LABELLED,
    LabelError,
    new_draft,
)
from app.tools.annotation.server import AnnotationServer  # noqa: E402
from app.tools.annotation.session import Session, check_clip, encoded, take_clip  # noqa: E402
from app.tools.private_data import (  # noqa: E402
    PrivateDataError,
    agent_session,
    keep_recordings_private,
    private_root,
    refuse_agent,
    require_private,
)

CONTAINER_SECONDS = 600
WORK_COPY = "arty-annotate-"
LEFT_BEHIND_SECONDS = 24 * 60 * 60
CONSENT_WORD = "signed"
OWN_LICENCE = {"name": "owner", "url": None, "redistribution": "not_allowed"}
ARTY_LICENCE = {"name": "ARTY project", "url": None, "redistribution": "allowed"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def registered() -> dict[str, dict[str, Any]]:
    """Fixture id -> video item without its annotation: earlier answers are never passed on."""
    items = json.loads(MANIFEST.read_bytes())["items"]
    return {
        item["fixture_id"]: {k: v for k, v in item.items() if k != "annotation"}
        for item in items
        if item["media"] == "video"
    }


def person_only(paths: Iterable[Path] | None) -> None:
    """Stops the script when an AI agent asks for protected paths, or, with None, for data that is
    private wherever it lies."""
    try:
        refuse_agent(paths)
    except PrivateDataError as error:
        raise SystemExit(f"Refused: {error}.") from None


def keep_private(path: Path, what: str) -> None:
    """Stops the script unless ``path`` is in the owner's private folder."""
    try:
        require_private(path, what)
    except PrivateDataError as error:
        raise SystemExit(f"Refused: {error}.") from None


def keep_dataset_private(manifest: Path, out: Path) -> None:
    """Stops the script when the dataset says that one of its recordings is private, and an agent
    asks or ``--out`` is not in the owner's private folder."""
    try:
        keep_recordings_private([manifest], out, "--out")
    except PrivateDataError as error:
        raise SystemExit(f"Refused: {error}.") from None


def confirm_consent() -> None:
    """Asks the person at the console for one word. A flag in a copied command is no answer, and
    Windows calls NUL a terminal, so the end of the input is a refusal too."""
    said = ""
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            print("Has every person in these clips signed the consent form for this use?")
            said = input(f"Type {CONSENT_WORD} to go on: ")
    except EOFError, OSError, RuntimeError, ValueError, KeyboardInterrupt:
        said = ""
    if said.strip().casefold() != CONSENT_WORD:
        raise SystemExit("Refused: nobody confirmed the signed consent at the console.")


def is_drawn(video: Path) -> bool:
    """Whether generate_fixtures.py wrote this file: a test pattern without a person."""
    real = video.resolve()
    if real.parent != DRAWN:
        return False
    try:
        listed = json.loads((DRAWN / "fixtures.json").read_bytes())
        return listed[real.name]["bytes"] == real.stat().st_size
    except OSError, ValueError, KeyError, TypeError:
        return False


def is_private(video: Path) -> bool:
    """A recording of a person, for all that this repository knows."""
    registered_here = sha256(video) in {item["sha256"] for item in registered().values()}
    return not registered_here and not is_drawn(video)


def find(options: argparse.Namespace) -> tuple[Path, str, dict[str, Any] | None]:
    """(video, fixture id, dataset item or None for a clip that is not registered)."""
    items = registered()

    def known_as(name: str) -> None:
        if options.fixture_id not in (None, name):
            raise SystemExit(f"This is the registered clip {name}: leave --fixture-id out.")

    if options.clip in items:
        known_as(options.clip)
        item = items[options.clip]
        for path in sorted(VIDEOS.glob("*.mp4")):
            if sha256(path) == item["sha256"]:
                return path, options.clip, item
        raise SystemExit("The video is not here. Run scripts/prepare_pose_fixtures.py first.")
    video = Path(options.clip)
    if not video.is_file():
        raise SystemExit(f"Neither a video fixture nor a file. Fixtures: {', '.join(items)}")
    known = {item["sha256"]: name for name, item in items.items()}
    if name := known.get(sha256(video)):
        known_as(name)
        return video, name, items[name]
    if video.resolve().is_relative_to(VIDEOS):
        raise SystemExit(
            "This file of tests/fixtures/pose/generated is not in the dataset, so its licence is "
            "not known here. Use a registered clip."
        )
    drawn = is_drawn(video)
    if not drawn and video.resolve().is_relative_to(DRAWN):
        raise SystemExit(
            "generate_fixtures.py did not write this file. A recording is not kept here."
        )
    if not drawn:
        person_only(None)
    if not (drawn or options.i_have_rights):
        raise SystemExit(
            "This clip is not registered. Add --i-have-rights only when its people are adults who "
            "agreed to this use, with --fixture-id and --sport."
        )
    if not (options.fixture_id and FIXTURE_ID.fullmatch(options.fixture_id) and options.sport):
        raise SystemExit("An unregistered clip needs --fixture-id (a-z, 0-9, -) and --sport.")
    if options.fixture_id in items:
        raise SystemExit("That fixture id belongs to another clip.")
    return video, options.fixture_id, None


def new_item(facts: dict[str, Any], options: argparse.Namespace, drawn: bool) -> dict[str, Any]:
    """A dataset item for a clip that is not registered: one the owner holds the rights to, or one
    that this repository draws. What is not known says so."""
    seconds = facts["duration_ms"] / 1000
    varies = facts["variable_frame_rate"]
    fps = (len(facts["frames"]) - 1) / seconds if seconds and not varies else None
    return {
        "fixture_id": facts["fixture_id"],
        "media": "video",
        "sha256": facts["video_sha256"],
        "shot_group": facts["fixture_id"],
        "split": "unassigned",
        "source": {
            "type": "synthetic_generator" if drawn else "owner_recording",
            "description": "Drawn by tests/fixtures/video/generate_fixtures.py"
            if drawn
            else "Recording the owner states to have the rights to",
            "url": None,
            "author": None,
        },
        "license": ARTY_LICENCE if drawn else OWN_LICENCE,
        "width": facts["width"],
        "height": facts["height"],
        "coordinate_space": "display_normalized",
        "time_origin": "first_frame",
        "fps": fps and round(fps, 3),
        "timing": "variable" if varies else "constant",
        "rotation_degrees": facts["rotation_degrees"],
        "duration_ms": facts["duration_ms"],
        "sport": options.sport,
        "skill": options.skill,
        "dominant_foot": "unknown",
        "camera_view": "unknown",
        "conditions": [],
        "limits": f"{NOT_LABELLED} "
        + (
            "Test pattern without a person."
            if drawn
            else "Private recording, not for redistribution."
        ),
    }


def container_user() -> str:
    """Never root: this person, or an account without rights where that is root or not known."""
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return f"{uid}:{os.getgid()}" if uid else "65534:65534"


def run_offline(image: str, mounts: list[str], arguments: list[str], failed: str) -> None:
    """``python -m ...`` on the code at /code, in a container that has no network, no rights and
    no life after this call. ``mounts`` are ``host:container[:ro]``. Stops the script on failure."""
    name = f"arty-local-{secrets.token_hex(8)}"
    command = [
        *("docker", "run", "--rm", "--name", name, "--pull", "never", "--network", "none"),
        *("--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only"),
        *("--memory", "2g", "--cpus", "2", "--pids-limit", "256", "--user", container_user()),
        *("--tmpfs", "/tmp:size=64m", "-e", "MPLCONFIGDIR=/tmp"),  # noqa: S108 - in the container
        *(part for mount in mounts for part in ("-v", mount)),
        *("-w", "/code", "-e", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "python", image),
        *arguments,
    ]
    try:
        ran = subprocess.run(
            command, capture_output=True, text=True, timeout=CONTAINER_SECONDS, check=False
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"{failed}: it took too long.") from None
    finally:  # stopping the docker command alone leaves its container running
        stop = ["docker", "rm", "-f", name]
        subprocess.run(stop, capture_output=True, timeout=60, check=False)
    if ran.returncode:
        said = "".join(c if c.isprintable() else " " for c in ran.stderr.strip()[-400:])
        raise SystemExit(f"{failed}: {said}")


def hand_over(work: Path, video: Path, out: Path) -> list[str]:
    """Docker may not see drive D:, so the clip and the code go through ``work``. The mounts; the
    container may write to ``out`` only, which is made here."""
    shutil.copyfile(video, work / "clip.mp4")
    ignored = shutil.ignore_patterns("__pycache__")
    if not (work / "code").exists():
        shutil.copytree(ROOT / "backend" / "app", work / "code" / "app", ignore=ignored)
    out.mkdir()
    out.chmod(0o777)  # the container's account may be another; the parent is private
    return [
        f"{work / 'clip.mp4'}:/in/clip.mp4:ro",
        f"{work / 'code'}:/code:ro",
        f"{out}:/out",
    ]


def decode(video: Path, fixture_id: str, image: str, out: Path) -> None:
    """Pictures and facts of the clip, made in the container. The clip is not trusted, so neither
    is what the container leaves behind: ``take_clip`` checks it."""
    with tempfile.TemporaryDirectory(prefix=WORK_COPY) as folder:
        work = Path(folder)
        mounts = hand_over(work, video, work / "out")
        prepare = ["-m", "app.tools.annotation.prepare", "/in/clip.mp4", "/out/clip"]
        run_offline(
            image, mounts, [*prepare, "--fixture-id", fixture_id], "The clip was not prepared"
        )
        partial = out.with_name("clip.partial")
        shutil.rmtree(partial, ignore_errors=True)
        facts = take_clip(work / "out" / "clip", partial, fixture_id, sha256(work / "clip.mp4"))
        print(f"{len(facts['frames'])} frames, {facts['duration_ms']} ms")


def remove_leftovers(prefix: str) -> None:
    """A run that was killed leaves a copy of the video in the temporary folder. Those of the last
    day may belong to a run that is still going. Links are neither followed nor removed, and an
    agent's session touches none of them."""
    if agent_session():
        return
    try:
        for left in Path(tempfile.gettempdir()).glob(f"{prefix}*"):
            if left.is_symlink() or left.is_junction() or not left.is_dir():
                continue
            if time.time() - left.stat().st_mtime > LEFT_BEHIND_SECONDS:
                shutil.rmtree(left, ignore_errors=True)
    except OSError:
        return  # tidying up is no reason to stop the work


def work_folder(path: Path) -> Path:
    """For clips that may be passed on: labels stay out of Git, inside the repository only the
    ignored folder may hold them."""
    folder = path.resolve()
    if folder.is_relative_to(ROOT) and not folder.is_relative_to(LABELS):
        raise SystemExit("This folder must be in .annotations or outside the repository.")
    return folder


def private_folder(video: Path, fixture_id: str, given: Path | None) -> Path:
    """Where the work on a private clip is kept, once a person has confirmed the consent."""
    if (LABELS / fixture_id).exists():
        raise SystemExit(
            f"Refused: an earlier folder of this clip is in .annotations; move {fixture_id} from "
            "there to arty-private\\labels yourself, then start again."
        )
    keep_private(video, "The clip")
    folder = (given or (private_root(video) or video) / "labels").resolve()
    keep_private(folder, "--work-dir")
    confirm_consent()
    return folder


def prepared(options: argparse.Namespace) -> Path:
    """The clip folder, made on the first run and only checked on the next ones."""
    given: Path | None = options.work_dir
    person_only([Path(options.clip), *([given] if given else [])])
    video, fixture_id, item = find(options)
    drawn = is_drawn(video)
    if item is None and not drawn:
        folder = private_folder(video, fixture_id, given)
    elif given is None and agent_session():
        raise SystemExit(
            "Refused: .annotations may hold a real person's labels, so an AI agent's session "
            "passes --work-dir with a temporary folder."
        )
    else:
        folder = work_folder(given or LABELS)
    clip = folder / fixture_id / "clip"
    if clip.is_dir():
        facts = json.loads((clip / "facts.json").read_bytes())
        if facts["video_sha256"] != sha256(video):
            raise SystemExit(f"{fixture_id} was prepared from another file. Use another id.")
        if facts["fixture_id"] != fixture_id:
            raise LabelError("clip_of_another_item")
        if item is not None:  # its description may have been corrected since
            check_clip(facts, item)
            (clip / "item.json").write_bytes(encoded(item))
        return clip
    decode(video, fixture_id, options.image, clip)
    partial = clip.with_name("clip.partial")
    facts = json.loads((partial / "facts.json").read_bytes())
    item = item or new_item(facts, options, drawn)
    check_clip(facts, item)
    (partial / "item.json").write_bytes(encoded(item))
    partial.rename(clip)
    return clip


def opened(clip: Path, options: argparse.Namespace) -> Session:
    """The person's own draft. Going on with one is said aloud: a second person who keeps the
    first one's name in the command would see their labels and change them."""
    session = Session(clip, options.annotator)
    if not options.resume and session.draft != new_draft(session.clip, options.annotator):
        raise SystemExit(
            f"{options.annotator} already has a draft of this clip. If it is yours, add --resume. "
            "If not, use your own --annotator."
        )
    return session


def main() -> int:
    parser = argparse.ArgumentParser(description="Label one clip by hand on a local page")
    parser.add_argument("clip", help="a video fixture id, or a video file")
    parser.add_argument("--annotator", required=True, help="a role such as annotator-a, not a name")
    parser.add_argument("--resume", action="store_true", help="go on with this person's draft")
    parser.add_argument("--image", default="arty-p3-dev:local", help="has av, cv2 and numpy")
    parser.add_argument(
        "--work-dir", type=Path, help=".annotations; for a private clip, arty-private/labels"
    )
    parser.add_argument("--port", type=int, default=0, help="0 takes a free one")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--i-have-rights", action="store_true")
    parser.add_argument("--fixture-id", help="a neutral id, never a person's name")
    parser.add_argument("--sport", choices=("football", "australian_rules", "none"))
    parser.add_argument("--skill", choices=("shooting_basic", "punt_kick", "none"), default="none")
    options = parser.parse_args()
    remove_leftovers(WORK_COPY)
    try:
        clip = prepared(options)
        if options.prepare_only:
            return 0
        session = opened(clip, options)
    except LabelError as error:
        raise SystemExit(f"Refused: {error.code}") from error
    with AnnotationServer(session, options.port) as server:
        print("Open this address on this machine. It works until Ctrl+C:", flush=True)
        print(server.url, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Closed. The draft is saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
