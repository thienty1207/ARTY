"""Label a clip by hand on this machine: prepares it, then opens a local page. Internal tool.

    uv run --no-project python scripts/prepare_annotation.py lic-punt --annotator annotator-a

The clip is a fixture id of tests/fixtures/football/dataset.json, or a video file. Decoding runs in
the worker image without a network; the page is served on 127.0.0.1 only, to whoever has the printed
address. Work is kept in .annotations/ (git-ignored). Standard library only on the host.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests" / "fixtures" / "football" / "dataset.json"
VIDEOS = ROOT / "tests" / "fixtures" / "pose" / "generated"
sys.path.insert(0, str(ROOT / "backend"))

from app.tools.annotation.labels import FIXTURE_ID, NOT_LABELLED, LabelError  # noqa: E402
from app.tools.annotation.server import AnnotationServer  # noqa: E402
from app.tools.annotation.session import Session, check_clip, encoded  # noqa: E402

OWN_LICENCE = {"name": "owner", "url": None, "redistribution": "not_allowed"}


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


def find(options: argparse.Namespace) -> tuple[Path, str, dict[str, Any] | None]:
    """(video, fixture id, dataset item or None for a clip of the owner's)."""
    items = registered()
    if options.clip in items:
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
        return video, name, items[name]
    if not options.i_have_rights:
        raise SystemExit(
            "This clip is not registered. Add --i-have-rights only when its people are adults who "
            "agreed to this use, with --fixture-id and --sport."
        )
    if not (options.fixture_id and FIXTURE_ID.fullmatch(options.fixture_id) and options.sport):
        raise SystemExit("An unregistered clip needs --fixture-id (a-z, 0-9, -) and --sport.")
    if options.fixture_id in items:
        raise SystemExit("That fixture id belongs to another clip.")
    return video, options.fixture_id, None


def owner_item(facts: dict[str, Any], options: argparse.Namespace) -> dict[str, Any]:
    """A dataset item for a clip the owner holds the rights to; what is not known says so."""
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
            "type": "owner_recording",
            "description": "Recording the owner states to have the rights to",
            "url": None,
            "author": None,
        },
        "license": OWN_LICENCE,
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
        "limits": f"{NOT_LABELLED} Private recording, not for redistribution.",
    }


def decode(video: Path, fixture_id: str, image: str, out: Path) -> None:
    """Pictures and facts of the clip, made in the container. Docker may not see drive D:, so the
    clip and the code go through a temporary folder."""
    with tempfile.TemporaryDirectory(prefix="arty-annotate-") as name:
        work = Path(name)
        shutil.copyfile(video, work / "clip.mp4")
        ignored = shutil.ignore_patterns("__pycache__")
        shutil.copytree(ROOT / "backend" / "app", work / "code" / "app", ignore=ignored)
        (work / "out").mkdir()
        user = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
        command = [
            *("docker", "run", "--rm", "--pull", "never", "--network", "none"),
            *("--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
            *("--memory", "2g", "--cpus", "2", "--pids-limit", "256", *user),
            *("-v", f"{work / 'clip.mp4'}:/in/clip.mp4:ro", "-v", f"{work / 'code'}:/code:ro"),
            *("-v", f"{work / 'out'}:/out", "-w", "/code", "-e", "PYTHONDONTWRITEBYTECODE=1"),
            *("--entrypoint", "python", image, "-m", "app.tools.annotation.prepare"),
            *("/in/clip.mp4", "/out/clip", "--fixture-id", fixture_id),
        ]
        ran = subprocess.run(command, capture_output=True, text=True, timeout=600, check=False)
        if ran.returncode:
            raise SystemExit(f"The clip was not prepared: {ran.stderr.strip()[-400:]}")
        partial = out.with_name("clip.partial")
        shutil.rmtree(partial, ignore_errors=True)
        partial.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(work / "out" / "clip", partial)
        print(ran.stdout.strip())


def prepared(options: argparse.Namespace) -> Path:
    """The clip folder, made on the first run and only checked on the next ones."""
    video, fixture_id, item = find(options)
    clip = options.work_dir / fixture_id / "clip"
    if clip.is_dir():
        facts = json.loads((clip / "facts.json").read_bytes())
        if facts["video_sha256"] != sha256(video):
            raise SystemExit(f"{fixture_id} was prepared from another file. Use another id.")
        if item is not None:  # its description may have been corrected since
            check_clip(facts, item)
            (clip / "item.json").write_bytes(encoded(item))
        return clip
    decode(video, fixture_id, options.image, clip)
    partial = clip.with_name("clip.partial")
    facts = json.loads((partial / "facts.json").read_bytes())
    item = item or owner_item(facts, options)
    check_clip(facts, item)
    (partial / "item.json").write_bytes(encoded(item))
    partial.rename(clip)
    return clip


def main() -> int:
    parser = argparse.ArgumentParser(description="Label one clip by hand on a local page")
    parser.add_argument("clip", help="a video fixture id, or a video file")
    parser.add_argument("--annotator", required=True, help="a role such as annotator-a, not a name")
    parser.add_argument("--image", default="arty-p3-dev:local", help="has av, cv2 and numpy")
    parser.add_argument("--work-dir", type=Path, default=ROOT / ".annotations")
    parser.add_argument("--port", type=int, default=0, help="0 takes a free one")
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--i-have-rights", action="store_true")
    parser.add_argument("--fixture-id")
    parser.add_argument("--sport", choices=("football", "australian_rules", "none"))
    parser.add_argument("--skill", choices=("shooting_basic", "punt_kick", "none"), default="none")
    options = parser.parse_args()
    try:
        clip = prepared(options)
        session = Session(clip, options.annotator)
    except LabelError as error:
        raise SystemExit(f"Refused: {error.code}") from error
    if options.prepare_only:
        return 0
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
