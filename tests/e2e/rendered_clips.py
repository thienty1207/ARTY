"""Makes the rendered clips of the trial's emulator tests, which are not in Git.

They come from Synthlete (Zenodo 25752537, CC BY 4.0, Delaplace, Theben, Theben): characters made
by a computer, no real person. Checksums: tests/evidence/SPEC-003/accuracy/sources.json. Every
picture is written anew, so nothing else of the downloaded files is kept. A download is untrusted:
unpack running.zip and run this in a container without a network that has PyAV, for example

    docker run --rm --network none -v <unpacked>:/in:ro -v <empty folder>:/out \
        -v <this folder>:/tool:ro --entrypoint python \
        <worker image> -I /tool/rendered_clips.py /in /out
"""

import sys
from collections.abc import Iterable
from fractions import Fraction
from pathlib import Path

import av

SOURCES = {
    "rendered_run_a": "running_clothes_01_tight/video.mp4",
    "rendered_run_b": "running_clothes_02_tight/video.mp4",
    "rendered_run_far": "running_more_05/video.mp4",
}
LONG_SECONDS = (5, 10, 30, 60)


def write(path: Path, frames: Iterable[av.VideoFrame], rate: Fraction, crf: int) -> int:
    """Evenly timed frames from 0 on; a frame without this time base ends at time 0."""
    count = 0
    with av.open(str(path), "w") as sink:
        stream = sink.add_stream("libx264", rate=rate, options={"crf": str(crf), "g": "30"})
        stream.width, stream.height, stream.pix_fmt = 1280, 720, "yuv420p"
        for frame in frames:
            picture = frame.reformat(width=1280, height=720, format="yuv420p")
            picture.time_base, picture.pts, picture.pict_type = 1 / rate, count, 0
            for packet in stream.encode(picture):
                sink.mux(packet)
            count += 1
        for packet in stream.encode():
            sink.mux(packet)
    return count


def read(path: Path) -> tuple[list[av.VideoFrame], Fraction]:
    with av.open(str(path)) as source:
        video = source.streams.video[0]
        return list(source.decode(video)), Fraction(video.average_rate)


def main() -> None:
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    for name, inside in SOURCES.items():
        [source] = [p for p in folder.rglob("*.mp4") if p.as_posix().endswith(f"/{inside}")]
        frames, rate = read(source)
        print(name, write(out / f"{name}.mp4", frames, rate, 20), "frames")
    # Forwards and backwards in turn: long clips without a cut.
    frames, rate = read(out / "rendered_run_a.mp4")
    order = [*range(len(frames)), *range(len(frames) - 2, 0, -1)]
    for seconds in LONG_SECONDS:
        turns = (frames[order[n % len(order)]] for n in range(int(seconds * rate)))
        name = f"rendered_long_{seconds:02d}s"
        print(name, write(out / f"{name}.mp4", turns, rate, 23), "frames")


if __name__ == "__main__":
    main()
