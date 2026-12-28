"""Turns a clip into upright pictures and facts for the annotation page. Runs in the worker image.

    python -m app.tools.annotation.prepare /in/clip.mp4 /out --fixture-id lic-some-clip

Frames come from the same ``PyAVFrameSource`` as the pose pipeline, so a labelled frame is the frame
the pipeline measures: same order, same timestamps, already turned upright, no size change. The
facts hold no path and no file name.
"""

import argparse
import hashlib
import importlib
import json
import sys
from itertools import pairwise
from pathlib import Path
from typing import Any

from app.modules.pose.adapters.pyav_source import PyAVFrameSource
from app.modules.pose.ports import InputError
from app.tools.annotation.labels import FIXTURE_ID
from app.tools.annotation.session import (
    CLIP_SCHEMA,
    MAX_FRAMES,
    MAX_PICTURE_BYTES,
    MAX_PICTURES_BYTES,
)
from app.tools.private_data import PrivateDataError, keep_private, refuse_agent

JPEG_QUALITY = 92


def prepare(video: Path, out: Path, fixture_id: str) -> dict[str, Any]:
    """Writes ``out/frames/NNNNNN.jpg`` and ``out/facts.json``; returns the facts."""
    if not FIXTURE_ID.fullmatch(fixture_id):
        raise InputError("fixture_id")
    cv2: Any = importlib.import_module("cv2")
    source = PyAVFrameSource(video)
    try:
        width, height = source.display_size
        folder = out / "frames"
        folder.mkdir(parents=True)
        frames: list[dict[str, int | None]] = []
        origin: int | None = None
        last = -1
        written = 0
        for index, frame in enumerate(source.frames()):
            if index == MAX_FRAMES:
                raise InputError("too_many_frames", f"over {MAX_FRAMES}")
            raw = frame.source_pts_ms
            if origin is None:
                origin = raw
            # As extract.py has it: time from the first timed frame; a step back is no time.
            time = None if raw is None or origin is None else raw - origin
            if time is not None and time <= last:
                time = None
            last = last if time is None else time
            path = folder / f"{index:06d}.jpg"
            picture = cv2.cvtColor(frame.image, cv2.COLOR_RGB2BGR)
            if not cv2.imwrite(str(path), picture, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]):
                raise InputError("write_failed")
            size = path.stat().st_size
            written += size
            if size > MAX_PICTURE_BYTES or written > MAX_PICTURES_BYTES:
                raise InputError("pictures_too_large")
            frames.append({"index": index, "source_pts_ms": raw, "pts_ms": time})
        times = [f["pts_ms"] for f in frames if f["pts_ms"] is not None]
        if not times:
            raise InputError("no_timestamps")
        gaps = [b - a for a, b in pairwise(times)]
        decoder = source.decoder
        facts: dict[str, Any] = {
            "schema_name": CLIP_SCHEMA,
            "schema_version": 1,
            "fixture_id": fixture_id,
            "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            "width": width,
            "height": height,
            "rotation_degrees": decoder.rotation_degrees,
            "coded_width": decoder.coded_width,
            "coded_height": decoder.coded_height,
            # Rounding to whole ms alone makes neighbouring gaps differ by 1.
            "variable_frame_rate": bool(gaps) and max(gaps) - min(gaps) > 1,
            "time_origin": "first_frame",
            "start_source_pts_ms": origin,
            "duration_ms": times[-1],
            "decoder": {"name": decoder.name, "version": decoder.version, "codec": decoder.codec},
            "frames": frames,
        }
    finally:
        source.close()
    (out / "facts.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")
    return facts


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare one clip for the annotation page")
    parser.add_argument("video", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--fixture-id", required=True)
    options = parser.parse_args(arguments)
    try:
        refuse_agent([options.video, options.out])
        keep_private([options.video], [options.out])
        facts = prepare(options.video, options.out, options.fixture_id)
    except InputError as error:
        print(error.code, file=sys.stderr)
        return 2
    except PrivateDataError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    print(f"{len(facts['frames'])} frames, {facts['duration_ms']} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
