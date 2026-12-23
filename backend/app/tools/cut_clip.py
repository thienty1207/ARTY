"""Cut (and optionally repeat) part of a video into an H.264 MP4 with the same frame times.

    python -m app.tools.cut_clip INPUT OUTPUT --start 11.78 --end 12.38 [--repeat-to 30]
        [--drop-every 3] [--rotate-metadata 90] [--hevc-10bit]

For preparing licensed test fixtures. Frames keep their real spacing (milliseconds); a repeated
segment starts one frame interval after the previous copy. ``--drop-every`` removes frames but
keeps the times of the rest (variable frame rate). ``--rotate-metadata`` stores the picture turned
and marks it to be turned back, as phones do. ``--hevc-10bit`` writes HEVC Main 10, the depth
some phones record. Needs the ``worker`` extra.
"""

import argparse
import importlib
import itertools
import statistics
import sys
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any


def read_segment(av: Any, path: Path, start: float, end: float) -> list[tuple[int, Any]]:
    """(milliseconds from the segment start, rgb frame) for start <= time < end."""
    frames: list[tuple[int, Any]] = []
    with av.open(str(path), options={"protocol_whitelist": "file"}) as container:
        stream = container.streams.video[0]
        if start > 1:
            container.seek(int((start - 1) / stream.time_base), stream=stream)
        for frame in container.decode(stream):
            if frame.pts is None:
                continue
            moment = float(frame.pts * stream.time_base)
            if moment >= end:
                break
            if moment >= start:
                frames.append((round((moment - start) * 1000), frame.to_ndarray(format="rgb24")))
    if not frames:
        raise SystemExit("no frame in the requested range")
    first = frames[0][0]
    return [(at - first, image) for at, image in frames]


def timeline(times: Sequence[int], repeat_to_ms: int | None) -> list[tuple[int, int]]:
    """(presentation ms, source index) of every output frame."""
    steps = [b - a for a, b in itertools.pairwise(times)]
    period = times[-1] + (round(statistics.median(steps)) if steps else 40)
    if repeat_to_ms is None:
        return [(at, i) for i, at in enumerate(times)]
    result: list[tuple[int, int]] = []
    copy = 0
    while True:
        for i, at in enumerate(times):
            moment = copy * period + at
            if moment >= repeat_to_ms:
                return result
            result.append((moment, i))
        copy += 1


def write(
    av: Any,
    path: Path,
    frames: list[tuple[int, Any]],
    plan: list[tuple[int, int]],
    rotate: int = 0,
    ten_bit: bool = False,
) -> None:
    np: Any = importlib.import_module("numpy")
    if rotate:  # stored turned counter-clockwise; the player turns it back clockwise
        frames = [(at, np.ascontiguousarray(np.rot90(image, rotate // 90))) for at, image in frames]
    height, width = frames[0][1].shape[:2]
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("libx265" if ten_bit else "libx264", rate=30)
        context = stream.codec_context
        context.width, context.height = width - width % 2, height - height % 2
        context.pix_fmt = "yuv420p10le" if ten_bit else "yuv420p"
        context.time_base = Fraction(1, 1000)
        context.options = {"preset": "veryfast", "crf": "18"}
        if ten_bit:
            context.options |= {"x265-params": "log-level=none:profile=main10"}
        if rotate:
            stream.set_display_rotation(-rotate)
        for moment, index in plan:
            image = frames[index][1][: context.height, : context.width]
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame = frame.reformat(format=context.pix_fmt)
            frame.pts, frame.time_base = moment, Fraction(1, 1000)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument(
        "--repeat-to", type=float, help="repeat the segment up to this many seconds"
    )
    parser.add_argument("--drop-every", type=int, choices=range(2, 11), metavar="N")
    parser.add_argument("--rotate-metadata", type=int, choices=[90, 180, 270], default=0)
    parser.add_argument("--hevc-10bit", action="store_true")
    args = parser.parse_args(argv)
    av: Any = importlib.import_module("av")
    frames = read_segment(av, args.input, args.start, args.end)
    if args.drop_every:
        frames = [f for i, f in enumerate(frames) if i % args.drop_every != args.drop_every - 1]
    repeat_to_ms = None if args.repeat_to is None else round(args.repeat_to * 1000)
    plan = timeline([at for at, _ in frames], repeat_to_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write(av, args.output, frames, plan, args.rotate_metadata, args.hevc_10bit)
    print(f"{args.output.name}: {len(plan)} frames, last at {plan[-1][0]} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
