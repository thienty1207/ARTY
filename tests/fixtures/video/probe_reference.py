"""PyAV reference probe of the generated fixtures (worker/dev side, not the Flutter app).

Writes ``reference_metadata.json``: what an independent decoder library reports for every fixture.
The app's native probe is compared with it in the S002 report. Run in the worker image, after
``generate_fixtures.py``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import av


def probe(path: Path) -> dict[str, object]:
    size = path.stat().st_size
    info: dict[str, object] = {"size_bytes": size}
    if size == 0:
        info["error"] = "empty file"
        return info
    try:
        with av.open(str(path)) as media:
            info["demuxer"] = media.format.name
            info["major_brand"] = (media.metadata.get("major_brand") or "").strip() or None
            info["container_duration_ms"] = (
                round(media.duration / 1000) if media.duration is not None else None
            )
            info["video_streams"] = len(media.streams.video)
            info["audio_streams"] = len(media.streams.audio)
            if media.streams.video:
                stream = media.streams.video[0]
                codec = stream.codec_context
                info["codec"] = codec.name
                info["profile"] = codec.profile
                info["pix_fmt"] = codec.pix_fmt
                info["stored_width"], info["stored_height"] = codec.width, codec.height
                rate = stream.average_rate
                info["average_fps"] = round(float(rate), 3) if rate else None
                decoded = [f for f in media.decode(video=0) if f.pts is not None]
                info["display_rotation_deg"] = decoded[0].rotation if decoded else None
                times = [
                    round(float(f.pts * f.time_base) * 1000)
                    for f in decoded
                ]
                info["decoded_frames"] = len(times)
                info["first_pts_ms"], info["last_pts_ms"] = times[0], times[-1]
                gaps = sorted({b - a for a, b in zip(times, times[1:])})
                info["pts_gap_kinds_ms"] = gaps[:6]
    except av.error.FFmpegError as error:
        info["error"] = type(error).__name__
    return info




if __name__ == "__main__":
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "generated")
    result = {p.name: probe(p) for p in sorted(folder.iterdir()) if p.suffix in {".mp4", ".mov"}}
    (folder.parent / "reference_metadata.json").write_text(
        json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
    )
    for name, info in result.items():
        print(name, {k: info.get(k) for k in ("codec", "pix_fmt", "container_duration_ms", "stored_width", "stored_height", "display_rotation_deg", "error")})
