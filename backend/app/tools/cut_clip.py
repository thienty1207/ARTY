"""Cut (and optionally repeat) part of a video into an H.264 MP4 with the same frame times.

    python -m app.tools.cut_clip INPUT OUTPUT --start 11.78 --end 12.38 [--repeat-to 30]
        [--drop-every 3] [--rotate-metadata 90] [--hevc-8bit | --hevc-10bit]

For preparing licensed test fixtures. Frames keep their real spacing (milliseconds); a repeated
segment starts one frame interval after the previous copy and stops with the last frame that ends
within ``--repeat-to``, so the video is never longer than asked. ``--drop-every`` removes frames but
keeps the times of the rest (variable frame rate). ``--rotate-metadata`` stores the picture turned
and marks it to be turned back, as phones do. ``--hevc-8bit`` writes HEVC Main and ``--hevc-10bit``
HEVC Main 10, as some phones record. A source with non-square pixels is refused, as the pipeline
refuses it: the clip would lose that declaration and show everyone squeezed. Needs the ``worker``
extra.
"""

import argparse
import hashlib
import importlib
import itertools
import json
import statistics
import sys
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any

from app.tools.private_data import PrivateDataError, keep_private, refuse_agent


def refuse_non_square_pixels(stream: Any) -> None:
    """Call after every decoded frame: only then is the stream's own declaration known, and it may
    change part way. The container or the stream may declare it; 0/1 or None means unstated."""
    for sar in (stream.sample_aspect_ratio, stream.codec_context.sample_aspect_ratio):
        if sar and sar.numerator != sar.denominator:
            shape = f"{sar.numerator}:{sar.denominator}"
            raise SystemExit(f"the source has non-square pixels ({shape}); it cannot be cut")


def read_segment(av: Any, path: Path, start: float, end: float) -> list[tuple[int, Any]]:
    """(milliseconds from the segment start, rgb frame) for start <= time < end."""
    frames: list[tuple[int, Any]] = []
    with av.open(str(path), options={"protocol_whitelist": "file"}) as container:
        stream = container.streams.video[0]
        if start > 1:
            container.seek(int((start - 1) / stream.time_base), stream=stream)
        for frame in container.decode(stream):
            refuse_non_square_pixels(stream)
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


def timeline(times: Sequence[int], repeat_to_ms: int | None) -> list[tuple[int, int, int]]:
    """(presentation ms, source index, shown for ms) of every output frame.

    A repetition includes a frame only when it ends by ``repeat_to_ms``.
    """
    steps = [b - a for a, b in itertools.pairwise(times)]
    step = round(statistics.median(steps)) if steps else 40
    lengths = [*steps, step]
    if repeat_to_ms is None:
        return [(at, i, lengths[i]) for i, at in enumerate(times)]
    period = times[-1] + step
    result: list[tuple[int, int, int]] = []
    copy = 0
    while True:
        for i, at in enumerate(times):
            moment = copy * period + at
            if moment + lengths[i] > repeat_to_ms:
                return result
            result.append((moment, i, lengths[i]))
        copy += 1


def write(
    av: Any,
    path: Path,
    frames: list[tuple[int, Any]],
    plan: list[tuple[int, int, int]],
    rotate: int = 0,
    ten_bit: bool = False,
    exact_end: bool = False,
    hevc: bool = False,
) -> None:
    """``exact_end`` writes each frame's duration (without reordering), so the track ends with the
    last frame; other clips are encoded as before."""
    np: Any = importlib.import_module("numpy")
    if rotate:  # stored turned counter-clockwise; the player turns it back clockwise
        frames = [(at, np.ascontiguousarray(np.rot90(image, rotate // 90))) for at, image in frames]
    height, width = frames[0][1].shape[:2]
    with av.open(str(path), "w", format="mp4") as output:
        stream = output.add_stream("libx265" if ten_bit or hevc else "libx264", rate=30)
        context = stream.codec_context
        context.width, context.height = width - width % 2, height - height % 2
        context.pix_fmt = "yuv420p10le" if ten_bit else "yuv420p"
        context.time_base = Fraction(1, 1000)
        context.options = {"preset": "veryfast", "crf": "18"}
        if exact_end:
            context.options |= {"bf": "0"}
        if ten_bit or hevc:
            profile = "main10" if ten_bit else "main"
            context.options |= {"x265-params": f"log-level=none:profile={profile}"}
        if rotate:
            stream.set_display_rotation(-rotate)
        lengths = {moment: length for moment, _index, length in plan}

        def mux(packets: list[Any]) -> None:
            for packet in packets:
                if exact_end:
                    moment = round(packet.pts * packet.time_base * 1000)
                    packet.duration = round(lengths[moment] / (packet.time_base * 1000))
                output.mux(packet)

        for moment, index, _length in plan:
            image = frames[index][1][: context.height, : context.width]
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame = frame.reformat(format=context.pix_fmt)
            frame.pts, frame.time_base = moment, Fraction(1, 1000)
            mux(stream.encode(frame))
        mux(stream.encode())


def measure(av: Any, path: Path) -> dict[str, Any]:
    """What a decoder reads back from a written clip: the numbers a benchmark relies on."""
    with av.open(str(path), options={"protocol_whitelist": "file"}) as container:
        stream = container.streams.video[0]
        base = stream.time_base
        times: list[float] = []
        ends: list[float] = []
        turned = 0
        for frame in container.decode(stream):
            at = float(frame.pts * base * 1000)
            times.append(at)
            ends.append(at + float((frame.duration or 0) * base * 1000))
            turned = (-(frame.rotation or 0)) % 360
        length = None if stream.duration is None else float(stream.duration * base * 1000)
        codec = stream.codec_context
        facts: dict[str, Any] = {
            "frames": len(times),
            "track_ms": None if length is None else round(length, 3),
            "end_ms": round(max(ends) - times[0], 3),
            "first_pts_ms": round(times[0], 3),
            "last_pts_ms": round(times[-1], 3),
            "mean_fps": None
            if len(times) < 2
            else round((len(times) - 1) * 1000 / (times[-1] - times[0]), 3),
            "coded_width": codec.width,
            "coded_height": codec.height,
            "rotation_degrees": turned,
            "codec": codec.name,
        }
    data = path.read_bytes()
    return facts | {"size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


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
    depth = parser.add_mutually_exclusive_group()
    depth.add_argument("--hevc-8bit", action="store_true")
    depth.add_argument("--hevc-10bit", action="store_true")
    args = parser.parse_args(argv)
    try:
        refuse_agent([args.input, args.output])
        keep_private([args.input], [args.output])
    except PrivateDataError as error:
        raise SystemExit(f"refused: {error}") from None
    av: Any = importlib.import_module("av")
    frames = read_segment(av, args.input, args.start, args.end)
    if args.drop_every:
        frames = [f for i, f in enumerate(frames) if i % args.drop_every != args.drop_every - 1]
    repeat_to_ms = None if args.repeat_to is None else round(args.repeat_to * 1000)
    plan = timeline([at for at, _ in frames], repeat_to_ms)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write(
        av,
        args.output,
        frames,
        plan,
        args.rotate_metadata,
        args.hevc_10bit,
        exact_end=repeat_to_ms is not None,
        hevc=args.hevc_8bit,
    )
    # The last line is the machine-readable record that scripts/prepare_pose_fixtures.py keeps.
    print(json.dumps({"file": args.output.name, **measure(av, args.output)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
