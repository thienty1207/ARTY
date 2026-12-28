"""A prepared clip for the annotation tool's tests: facts and items, no video.

The labels made with it in tests are test data on a drawn clip, never answers about a person.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.tools.annotation.session import encoded

SHA = "ab" * 32
TIMES = tuple(range(0, 1000, 40))  # 25 frames, 25 fps
JPEG = b"\xff\xd8\xff\xe0 a picture \xff\xd9"

Json = dict[str, Any]


def clip(times: Sequence[int | None] = TIMES, **changes: Any) -> Json:
    known = [t for t in times if t is not None]
    return {
        "schema_name": "arty.annotation_clip",
        "schema_version": 1,
        "fixture_id": "syn-clip",
        "video_sha256": SHA,
        "width": 200,
        "height": 100,
        "rotation_degrees": 0,
        "coded_width": 200,
        "coded_height": 100,
        "variable_frame_rate": False,
        "time_origin": "first_frame",
        "start_source_pts_ms": 500,
        "duration_ms": known[-1],
        "decoder": {"name": "pyav", "version": "1", "codec": "h264"},
        "frames": [
            {"index": i, "source_pts_ms": None if t is None else t + 500, "pts_ms": t}
            for i, t in enumerate(times)
        ],
    } | changes


def item(facts: Json, **changes: Any) -> Json:
    return {
        "fixture_id": facts["fixture_id"],
        "media": "video",
        "sha256": facts["video_sha256"],
        "shot_group": "syn-clip",
        "split": "unassigned",
        "source": {
            "type": "synthetic_generator",
            "description": "drawn by a test",
            "url": None,
            "author": "ARTY",
        },
        "license": {"name": "ARTY project", "url": None, "redistribution": "allowed"},
        "width": facts["width"],
        "height": facts["height"],
        "coordinate_space": "display_normalized",
        "time_origin": "first_frame",
        "fps": 25.0,
        "timing": "constant",
        "rotation_degrees": facts["rotation_degrees"],
        "duration_ms": facts["duration_ms"],
        "sport": "football",
        "skill": "shooting_basic",
        "dominant_foot": "unknown",
        "camera_view": "unknown",
        "conditions": [],
        "limits": "No human annotation yet; model outputs on it are never ground truth. Drawn.",
    } | changes


LICENSED: Json = {
    "source": {
        "type": "licensed_download",
        "description": "made up by a test",
        "url": "https://example.org/clip",
        "author": "nobody",
    },
    "license": {
        "name": "made up",
        "url": "https://example.org/licence",
        "redistribution": "allowed",
    },
}


def prepared(folder: Path, facts: Json | None = None) -> Path:
    """The ``clip`` folder that ``prepare`` would have written for a registered, licensed clip: a
    drawn one would not count as video that people labelled."""
    facts = facts or clip()
    target = folder / facts["fixture_id"] / "clip"
    (target / "frames").mkdir(parents=True)
    (target / "facts.json").write_bytes(encoded(facts))
    (target / "item.json").write_bytes(encoded(item(facts, **LICENSED)))
    for frame in facts["frames"]:
        picture = target / "frames" / f"{frame['index']:06d}.jpg"
        picture.write_bytes(JPEG + str(frame["index"]).encode())
    return target


def boundary(phase: str, end: str, frame: int, **more: Any) -> Json:
    return {"type": "set_boundary", "phase": phase, "boundary": end, "frame": frame} | more


def point(frame: int, landmark: str, x: float, y: float, error: float = 1.0) -> Json:
    place = {"type": "place_point", "frame": frame, "landmark": landmark}
    return place | {"x": x, "y": y, "uncertainty_px": error}


ONE_KICK: tuple[Json, ...] = (
    {"type": "set_action", "value": "one_kick"},
    boundary("approach", "start", 0),
    boundary("approach", "end", 10),
    boundary("preparation", "start", 10),
    boundary("preparation", "end", 14),
    boundary("swing", "start", 14),
    boundary("swing", "end", 18, uncertainty_ms=80),
    boundary("follow_through", "start", 18),
    {"type": "set_contact", "state": "marked", "frame": 17},
    {"type": "set_kicking_side", "value": "right"},
)

# Written by the tool at commit 13206f5, before version 2, and stored as they were written: the work
# of two people on ``clip()``. The second one could not tell the action, so has no dataset item.
VERSION_1 = Path(__file__).parent / "annotation_v1"


def performer_box(frame: int, error: float = 2, **edges: float) -> Json:
    box = {"left": 0.2, "top": 0.1, "right": 0.5, "bottom": 0.9} | edges
    return {"type": "set_performer_box", "frame": frame, "uncertainty_px": error} | box


def answers(frame: int, **said: bool) -> tuple[Json, ...]:
    """All three questions of one frame; what is not named is answered with no."""
    asked = {"occluded": False, "truncated": False, "overlapped": False} | said
    return tuple(
        {"type": "answer_performer", "frame": frame, "question": question, "value": value}
        for question, value in asked.items()
    )


PERFORMER: tuple[Json, ...] = (
    performer_box(12, 1.5, left=0, right=0.25),
    *answers(12, truncated=True, overlapped=True),
    performer_box(3),
    *answers(3, occluded=True),
    {"type": "set_performer", "frame": 7, "state": "hidden"},
    {"type": "set_performer", "frame": 20, "state": "unknown"},
)
