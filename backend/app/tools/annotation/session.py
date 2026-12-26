"""One person's work on one prepared clip, kept on disk after every step.

    <work folder>/<fixture id>/clip/{facts.json, item.json, frames/000000.jpg}
    <work folder>/<fixture id>/<annotator>/{draft.json, exports/}

``item.json`` is the dataset item without its annotation, so nobody else's answer reaches the page.
An export is never overwritten: a changed label is the next version. Standard library only.
"""

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from app.tools.annotation.geometry import LANDMARKS, METRIC_POINTS
from app.tools.annotation.labels import (
    ACTIONS,
    PHASES,
    Json,
    LabelError,
    angles,
    apply,
    dataset_file,
    export,
    frame_interval,
    new_draft,
    problems,
    read_draft,
)

CLIP_SCHEMA = "arty.annotation_clip"
UNDO_STEPS = 200


def encoded(value: Any) -> bytes:
    return (json.dumps(value, indent=1, allow_nan=False) + "\n").encode()


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_bytes())
    except (ValueError, RecursionError) as error:
        raise LabelError(f"unreadable:{path.name}") from error


def write_whole(path: Path, content: bytes) -> None:
    """Either the old file or the new one, never half of it."""
    partial = path.with_name(path.name + ".part")
    with partial.open("wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    for attempt in range(6):
        try:
            os.replace(partial, path)
            return
        except PermissionError:  # Windows: something reads the old file right now
            if attempt == 5:
                raise
            time.sleep(0.05)


def check_clip(clip: Any, item: Any) -> None:
    """The prepared frames are of the file the dataset item describes."""
    try:
        known = clip["schema_name"] == CLIP_SCHEMA and clip["schema_version"] == 1
        same = (
            clip["fixture_id"] == item["fixture_id"]
            and clip["video_sha256"] == item["sha256"]
            and (clip["width"], clip["height"]) == (item["width"], item["height"])
            and clip["rotation_degrees"] == item["rotation_degrees"]
            and clip["duration_ms"] == item["duration_ms"]
        )
        listed = [f["index"] for f in clip["frames"]] == list(range(len(clip["frames"])))
    except (KeyError, TypeError) as error:
        raise LabelError("clip_invalid") from error
    if not (known and listed and clip["frames"]):
        raise LabelError("clip_invalid")
    if not same:
        raise LabelError("clip_of_another_item")
    if "annotation" in item:
        raise LabelError("item_shows_an_answer")


class Session:
    """Every change is on disk before it counts; one step of undo is one change."""

    def __init__(self, clip_folder: Path, annotator: str) -> None:
        self.clip: Json = read_json(clip_folder / "facts.json")
        self.item: Json = read_json(clip_folder / "item.json")
        check_clip(self.clip, self.item)
        self.draft = new_draft(self.clip, annotator)
        self._frames = clip_folder / "frames"
        self._folder = clip_folder.parent / annotator
        self._path = self._folder / "draft.json"
        self._earlier: list[Json] = []
        self._lock = threading.Lock()
        self._folder.mkdir(exist_ok=True)
        self._on_disk = self._path.read_bytes() if self._path.exists() else None
        if self._on_disk is not None:
            self.draft = read_draft(read_json(self._path), self.clip, annotator)

    def _save(self, draft: Json) -> None:
        now = self._path.read_bytes() if self._path.exists() else None
        if now != self._on_disk:  # the same person's draft, open a second time
            raise LabelError("draft_changed_elsewhere")
        content = encoded(draft)
        write_whole(self._path, content)
        self.draft, self._on_disk = draft, content

    def edit(self, edit: Json) -> None:
        with self._lock:
            before = self.draft
            after = apply(before, self.clip, edit)
            if after == before:
                return
            self._save(after)
            self._earlier = [*self._earlier[-(UNDO_STEPS - 1) :], before]

    def undo(self) -> None:
        with self._lock:
            if not self._earlier:
                raise LabelError("nothing_to_undo")
            self._save(self._earlier[-1])
            self._earlier.pop()

    def state(self) -> Json:
        with self._lock:
            return {
                "clip": self.clip,
                "item": self.item,
                "draft": self.draft,
                "angles": angles(self.draft, self.clip),
                "problems": problems(self.draft, self.clip),
                "can_undo": len(self._earlier),
                "mark_error_ms": [
                    None if f["pts_ms"] is None else frame_interval(self.clip, f["index"])
                    for f in self.clip["frames"]
                ],
                "vocabulary": {
                    "phases": PHASES,
                    "actions": ACTIONS,
                    "landmarks": LANDMARKS,
                    "metrics": list(METRIC_POINTS),
                },
            }

    def frame(self, index: int) -> bytes | None:
        """The picture of one frame; the number is looked up, never used as a path."""
        if not 0 <= index < len(self.clip["frames"]):
            return None
        return (self._frames / f"{index:06d}.jpg").read_bytes()

    def export(self) -> Json:
        """Writes the finished label. The same labels again are the same version."""
        with self._lock:
            folder = self._folder / "exports"
            stem = f"{self.clip['fixture_id']}.{self.draft['annotator']}"
            version = 1
            while (folder / f"{stem}.v{version}.annotation.json").exists():
                version += 1
            finished = export(self.draft, self.clip, self.item, version)
            new = True
            if version > 1:
                last = read_json(folder / f"{stem}.v{version - 1}.annotation.json")
                again = export(self.draft, self.clip, self.item, version - 1)
                if last == json.loads(encoded(again)):
                    version, finished, new = version - 1, again, False
            record, manifest = (f"{stem}.v{version}.{k}.json" for k in ("annotation", "dataset"))
            folder.mkdir(exist_ok=True)
            has_item = finished["dataset_item"] is not None
            if has_item and (new or not (folder / manifest).exists()):
                write_whole(folder / manifest, encoded(dataset_file(finished["dataset_item"])))
            if new:  # last: its presence is what makes the version exist
                write_whole(folder / record, encoded(finished))
            files = {"annotation": record, "dataset": manifest if has_item else None}
            return {"version": version, "new": new, "files": files}
