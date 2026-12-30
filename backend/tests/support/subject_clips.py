"""Test videos in which we know who is where, because we put them there (P14-22), and MediaPipe on
them. The rules are in tests/evidence/SPEC-003/subject/prompt15-criteria-video.json, which was
written before the first inference; ``tests.support.subject_eval --work`` runs all of it.

Licensed clips are shrunk and placed on a larger picture, alone or beside somebody from another
clip. The truth is the rectangle of every placed picture: true about the drawing, no human label,
and not a shot from far away. Videos, truth and poses stay in the work folder.

``main`` runs inside a container without a network (MediaPipe sends statistics otherwise).
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import tracemalloc
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

from app.modules.pose.domain import PoseFrame, PoseSequence
from app.modules.pose.landmarks import INDEX
from app.tools.subject_check import VERSION, check_clip

from tests.support import select_work

ROOT = Path(__file__).resolve().parents[3]
CRITERIA_FILE = "prompt15-criteria-video.json"
EVIDENCE = Path(os.environ.get("ARTY_EVIDENCE", ROOT / "tests/evidence/SPEC-003"))
CRITERIA = EVIDENCE / "subject" / CRITERIA_FILE
IMAGE = "arty-p3-dev:local"
GREY = 118
TRUNK = tuple(
    INDEX[f"{side}_{joint}"] for side in ("left", "right") for joint in ("shoulder", "hip")
)

type Size = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    def holds(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def common(self, other: Rect) -> Rect:
        x, y = max(self.x, other.x), max(self.y, other.y)
        right = min(self.x + self.width, other.x + other.width)
        bottom = min(self.y + self.height, other.y + other.height)
        return Rect(x, y, max(0, right - x), max(0, bottom - y))

    @property
    def area(self) -> int:
        return self.width * self.height


@dataclass(frozen=True, slots=True)
class Reference:
    """How large and where the body is in a source picture, by Lite (criteria: reference)."""

    size: Size
    height_px: float
    box: Rect


@dataclass(frozen=True, slots=True)
class Clip:
    name: str
    group: str
    performer: str
    canvas: Size | None = None
    background: str = "plain"
    share: float | str | None = None
    """Standing height / longer side of the canvas, or ``full``."""
    bystander: str | None = None
    ratio: float | None = None
    motion: str | None = None
    side: str | None = None
    full_model: bool = False
    added: bool = False
    """Added after the first inference (criteria: added_after_first_inference)."""


@dataclass(frozen=True, slots=True)
class Placed:
    who: str
    clip: str
    frame: int
    crop: Rect
    """What is taken of the source picture."""
    rect: Rect
    """Where it goes; it may reach beyond the canvas."""


def _named(criteria: dict[str, Any]) -> Iterator[Clip]:
    groups, canvases = criteria["groups"], criteria["drawing"]["canvas"]
    full = criteria["models"]["full"]
    for name in groups["unchanged"]["clips"]:
        yield Clip(f"unchanged-{name}", "unchanged", name, full_model=full["unchanged"])

    far = groups["distance"]
    limit = far["around_the_pixel_limit"]
    for source in far["sources"]:
        for canvas in far["canvases"]:
            for background in far["backgrounds"]:
                for share in far["shares"]:
                    yield Clip(
                        f"distance-{source}-{canvas}-{background}-{share}",
                        "distance",
                        source,
                        tuple(canvases[canvas]),
                        background,
                        share,
                        full_model=canvas in full["distance"]["canvases"]
                        and background in full["distance"]["backgrounds"],
                    )
        size: Size = tuple(canvases[limit["canvas"]])
        for height in limit["heights_px"]:
            yield Clip(
                f"distance-{source}-{limit['canvas']}-{height}px",
                "distance",
                source,
                size,
                limit["background"],
                height / max(size),
            )

    beside = groups["another_person"]
    crowd = beside["a_group"]
    later = criteria["added_after_first_inference"]["another_person"]
    pairs = [{**beside, "performer": a, "bystander": b} for a, b in beside["pairs"]]
    for rules, some, added in [
        *((pair, full["another_person"], False) for pair in pairs),
        (crowd, None, False),
        *((more, more["full"], True) for more in later),
    ]:
        performer, bystander = rules["performer"], rules["bystander"]
        motions = rules["motions"]
        for canvas in rules["canvases"]:
            for share in rules["performer_shares"]:
                for ratio in rules["size_ratios"]:
                    for motion in motions:
                        for side in rules["sides"]:
                            yield Clip(
                                f"beside-{performer}-{bystander}-{canvas}-{share}"
                                f"-x{ratio}-{motion}-{side}",
                                "another_person",
                                performer,
                                tuple(canvases[canvas]),
                                beside["background"],
                                share,
                                bystander,
                                ratio,
                                motion,
                                side,
                                full_model=some is not None
                                and canvas in some["canvases"]
                                and share in some["performer_shares"]
                                and side in some["sides"],
                                added=added,
                            )


def plan(criteria: dict[str, Any]) -> list[Clip]:
    return list(_named(criteria))


def ping_pong(index: int, frames: int) -> int:
    """0 1 2 .. n-1 n-2 .. 1 0 1 ..: a short clip as long as needed, without a jump."""
    turn = max(1, 2 * (frames - 1))
    at = index % turn
    return min(at, turn - at)


def _at(crop: Rect, scale: float, centre: float, bottom: float) -> Rect:
    width, height = round(crop.width * scale), round(crop.height * scale)
    return Rect(round(centre - width / 2), round(bottom - height), width, height)


def layout(
    clip: Clip, references: dict[str, Reference], times: Sequence[int], bystander_frames: int
) -> list[list[Placed]] | None:
    """The placed pictures of every frame, the lowest first. None: the size cannot be drawn."""
    if clip.canvas is None or clip.share is None:
        raise ValueError(f"{clip.name} is not drawn")
    width, height = clip.canvas
    reference = references[clip.performer]
    whole = Rect(0, 0, *reference.size)
    fits = min(1.0, width / whole.width, height / whole.height)
    body = 0.0 if isinstance(clip.share, str) else clip.share * max(clip.canvas)
    scale = fits if isinstance(clip.share, str) else body / reference.height_px
    if clip.bystander is None:
        if scale > fits:
            return None
        rect = _at(whole, scale, width / 2, height / 2)
        rect = Rect(rect.x, round(height / 2 - rect.height / 2), rect.width, rect.height)
        return [[Placed("performer", clip.performer, i, whole, rect)] for i in range(len(times))]

    if scale > 1.0 or clip.ratio is None:
        return None
    to_the_right = clip.side == "right"
    ground = 0.95 * height
    mine = _at(reference.box, scale, (0.32 if to_the_right else 0.68) * width, ground)
    other = references[clip.bystander]
    # A group is not cut: nobody says which of its people the reference box belongs to.
    crop = Rect(0, 0, *other.size) if clip.bystander == "real_two_people" else other.box
    their_height = body * clip.ratio
    frames: list[list[Placed]] = []
    for i, ms in enumerate(times):
        travelled = 1.5 * their_height * ms / 1000 if clip.motion == "passing" else 0.0
        centre = (0.72 if to_the_right else 0.28) * width + (-1 if to_the_right else 1) * travelled
        performer = Placed("performer", clip.performer, i, reference.box, mine)
        bystander = Placed(
            "other",
            clip.bystander,
            bystander_frames // 2
            if clip.motion in ("still", "stays")
            else ping_pong(i, bystander_frames),
            crop,
            _at(crop, their_height / other.height_px, centre, ground),
        )
        first_half = i < len(times) / 2
        frames.append(
            {
                "still": [bystander, performer],
                "passing": [performer, bystander],
                "takeover": [performer] if first_half else [bystander],
                "stays": [bystander, performer] if first_half else [bystander],
            }[clip.motion or ""]
        )
    return frames


def who_is_at(frame: Sequence[Placed], x: float, y: float) -> str:
    return next((p.who for p in reversed(frame) if p.rect.holds(x, y)), "neither")


def covered(frame: Sequence[Placed], who: str) -> float | None:
    """The share of that picture under the one above it; None when it is not placed."""
    for position, one in enumerate(frame):
        if one.who == who:
            above = [p.rect.common(one.rect).area for p in frame[position + 1 :]]
            return max(above, default=0) / one.rect.area
    return None


def trunk(frame: PoseFrame, size: Size) -> tuple[float, float] | None:
    """The middle of shoulders and hips in display pixels, usable or not."""
    if frame.landmarks is None:
        return None
    xs, ys = ([frame.landmarks[i][axis] for i in TRUNK] for axis in (0, 1))
    known = [(x, y) for x, y in zip(xs, ys, strict=True) if x is not None and y is not None]
    if len(known) < len(TRUNK):
        return None
    return (
        sum(x for x, _ in known) / len(known) * size[0],
        sum(y for _, y in known) / len(known) * size[1],
    )


def reference_of(pose: PoseSequence, margin: float) -> Reference | None:
    """Criteria: reference. None when Lite never saw one person there."""
    size = (pose.display_width, pose.display_height)
    height = check_clip(pose)["signals"]["body_height"]["value"]
    rows = [row for frame in pose.frames for row in frame.landmarks or []]
    xs = [row[0] * size[0] for row in rows if row[0] is not None]
    ys = [row[1] * size[1] for row in rows if row[1] is not None]
    if height is None or not xs or not ys:
        return None
    wide = margin * height
    left, top = math.floor(min(xs) - wide), math.floor(min(ys) - wide)
    right, bottom = math.ceil(max(xs) + wide), math.ceil(max(ys) + wide)
    box = Rect(left, top, right - left, bottom - top).common(Rect(0, 0, *size))
    return Reference(size, height, box)


# ---- drawing (PyAV, NumPy) -----------------------------------------------------------------------


def read(path: Path) -> tuple[list[Any], list[int]]:
    """Upright pictures and their times in whole ms, as the pipeline reads them."""
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource

    source = PyAVFrameSource(path)
    try:
        shown = list(source.frames())
    finally:
        source.close()
    times = [f.source_pts_ms for f in shown if f.source_pts_ms is not None]
    if len(times) != len(shown):
        raise ValueError(f"{path.name} has a frame without a time")
    return [f.image for f in shown], times


def blurred(image: Any, canvas: Size, cells: int = 8) -> Any:
    """The mean colours of 8 x 8 cells, stretched: nobody can be made out in it."""
    import numpy as np

    rows = np.array_split(image.astype(np.float64), cells, axis=0)
    small = np.array(
        [[c.mean(axis=(0, 1)) for c in np.array_split(r, cells, axis=1)] for r in rows]
    )

    def stretch(values: Any, length: int) -> Any:
        """Along the first axis; beyond the middle of the outer cells nothing changes."""
        at = np.clip((np.arange(length) + 0.5) * cells / length - 0.5, 0, cells - 1)
        low = np.minimum(at.astype(int), cells - 2)
        part = (at - low).reshape(-1, *([1] * (values.ndim - 1)))
        return values[low] * (1 - part) + values[low + 1] * part

    tall = stretch(small, canvas[1])
    return stretch(tall.swapaxes(0, 1), canvas[0]).swapaxes(0, 1).round().astype(np.uint8)


def _scaled(image: Any, crop: Rect, size: Size) -> Any:
    import av
    import numpy as np

    part = np.ascontiguousarray(image[crop.y : crop.y + crop.height, crop.x : crop.x + crop.width])
    if size == (crop.width, crop.height):
        return part
    frame = av.VideoFrame.from_ndarray(part, format="rgb24")
    return frame.reformat(width=size[0], height=size[1], interpolation="AREA").to_ndarray()


def draw(
    frames: Sequence[Sequence[Placed]],
    clip: Clip,
    files: dict[str, Path],
    out: Path,
    times: Sequence[int],
) -> None:
    import av
    import numpy as np

    if clip.canvas is None:
        raise ValueError(f"{clip.name} is not drawn")
    width, height = clip.canvas
    canvas = Rect(0, 0, width, height)
    ground: Any = np.full((height, width, 3), GREY, np.uint8)
    # Shrunk once and kept: a bystander's frames come back, in any order.
    needed = {(p.clip, p.frame, p.crop, p.rect.width, p.rect.height) for f in frames for p in f}
    pictures: dict[Any, Any] = {}
    for name in {key[0] for key in needed}:
        images, _ = read(files[name])
        if name == clip.performer and clip.background == "blurred":
            ground = blurred(images[0], clip.canvas)
        for key in [key for key in needed if key[0] == name]:
            pictures[key] = _scaled(images[key[1]], key[2], (key[3], key[4]))
    ms = Fraction(1, 1000)
    with av.open(str(out), "w", format="mp4") as output:
        stream: Any = output.add_stream("libx264", rate=30)
        context = stream.codec_context
        context.width, context.height = width, height
        context.pix_fmt, context.time_base = "yuv420p", ms
        context.options = {"preset": "veryfast", "crf": "18"}
        for at, placed in zip(times, frames, strict=True):
            image = ground.copy()
            for p in placed:
                seen = p.rect.common(canvas)
                if not seen.area:
                    continue
                part = pictures[(p.clip, p.frame, p.crop, p.rect.width, p.rect.height)]
                x, y = seen.x - p.rect.x, seen.y - p.rect.y
                image[seen.y : seen.y + seen.height, seen.x : seen.x + seen.width] = part[
                    y : y + seen.height, x : x + seen.width
                ]
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            frame.pts, frame.time_base = at, ms
            output.mux(stream.encode(frame))
        output.mux(stream.encode(None))


# ---- inference, inside the container -------------------------------------------------------------


def sha256_of_text(path: Path) -> str:
    """Of the text with Unix line ends, so that a checkout on Windows gives the same."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _write(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content)
    part = path.with_suffix(".part")
    part.write_text(text, encoding="utf-8", newline="\n")
    part.replace(path)


def _infer(clip: Clip, variant: str, video: Path, models: Path, work: Path) -> PoseSequence:
    from app.modules.pose.adapters.mediapipe_pose import MediaPipePoseEstimator
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource
    from app.modules.pose.extract import extract_pose
    from app.modules.pose.model_files import resolve_model

    done = work / "poses" / variant / f"{clip.name}.json"
    if done.is_file():
        return PoseSequence.model_validate_json(done.read_bytes())
    spec, model = resolve_model(variant, models)
    source = PyAVFrameSource(video)
    estimator = MediaPipePoseEstimator(spec, model)
    try:
        pose, spent = extract_pose(
            clip_id="single",
            role="single",
            source_kind="python_reference",
            source=source,
            estimator=estimator,
        )
    finally:
        estimator.close()
        source.close()
    taken: list[float] = []
    for _ in range(3):
        start = time.perf_counter()
        check_clip(pose)
        taken.append((time.perf_counter() - start) * 1000)
    tracemalloc.start()
    check_clip(pose)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    _write(
        work / "timings" / variant / f"{clip.name}.json",
        {
            "frames": len(pose.frames),
            "decode_ms": spent.decode_ms,
            "inference_ms": spent.inference_ms,
            "check_ms_best_of_3": min(taken),
            "check_peak_bytes": peak,
            "check_version": VERSION,
        },
    )
    _write(done, pose.model_dump_json())
    return pose


def _log(work: Path, **what: Any) -> None:
    with (work / "log.jsonl").open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps({"utc": datetime.now(UTC).isoformat(timespec="seconds"), **what}))
        log.write("\n")


def main(argv: Sequence[str] | None = None) -> int:
    from app.tools.pose_spike import memory_kb, network_reachable

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("--criteria", "--clips", "--models", "--work"):
        parser.add_argument(name, type=Path, required=True)
    args = parser.parse_args(argv)
    work: Path = args.work
    if network_reachable():
        print("refused: the network is open (docker run --network none)", file=sys.stderr)
        return 2
    criteria = json.loads(args.criteria.read_text(encoding="utf-8"))
    clips = plan(criteria)
    # Before a model is loaded: which criteria these results belong to.
    _log(
        work,
        event="start",
        criteria_sha256=sha256_of_text(args.criteria),
        poses_so_far=len(list((work / "poses").rglob("*.json"))),
    )
    files = {name: args.clips / source["file"] for name, source in criteria["sources"].items()}
    references: dict[str, Reference] = {}
    for clip in clips:
        if clip.group == "unchanged":
            for variant in ("lite", "full"):
                pose = _infer(clip, variant, files[clip.performer], args.models, work)
                found = reference_of(pose, criteria["reference"]["box_margin"])
                if variant == "lite" and found is not None:
                    references[clip.performer] = found
    _write(work / "references.json", {name: asdict(r) for name, r in references.items()})
    counts = {name: read(path)[1] for name, path in files.items()}

    left_out: list[str] = []
    for number, clip in enumerate(clips, 1):
        if clip.group == "unchanged":
            continue
        needed = {clip.performer} | ({clip.bystander} if clip.bystander else set[str]())
        times = counts[clip.performer]
        frames = None
        if needed <= set(references):
            frames = layout(clip, references, times, len(counts.get(clip.bystander or "", [])))
        if frames is None:
            left_out.append(clip.name)
            continue
        variants = ["lite", "full"] if clip.full_model else ["lite"]
        if all((work / "poses" / v / f"{clip.name}.json").is_file() for v in variants):
            continue
        video = work / "drawn.mp4"
        draw(frames, clip, files, video, times)
        truth = [
            {
                "pts_ms": ms,
                "people": [{**asdict(p), "covered": covered(frame, p.who)} for p in frame],
            }
            for ms, frame in zip(times, frames, strict=True)
        ]
        _write(work / "truth" / f"{clip.name}.json", truth)
        for variant in variants:
            _infer(clip, variant, video, args.models, work)
        video.unlink()
        print(f"{number}/{len(clips)} {clip.name}", flush=True)
    _write(work / "left_out.json", left_out)
    _log(work, event="end", peak_rss_kb=memory_kb("VmHWM"))
    return 0


# ---- on the host ---------------------------------------------------------------------------------


def run_container(work: Path, memory: str = "1500m") -> None:
    """Copy what the container needs into ``work`` (Docker cannot mount every drive) and run it.

    ``work`` is new, empty or made by one of these tools; ``select_work.WorkError`` otherwise."""
    select_work.start(work)
    code = select_work.clear(work, "in")
    clips, models, _ = (select_work.own_folder(work, name) for name in ("clips", "models", "out"))
    sources = json.loads(CRITERIA.read_text(encoding="utf-8"))["sources"]
    select_work.copy_recorded(
        ROOT / "tests/fixtures/pose/generated",
        [s["file"] for s in sources.values()],
        ROOT / "tests/fixtures/football/dataset.json",
        clips,
    )
    for name in ("pose_landmarker_lite.task", "pose_landmarker_full.task"):
        if not (models / name).is_file():
            select_work.copy_own(ROOT / "models/pose" / name, models)
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(ROOT / "backend/app", code / "app", ignore=ignore)
    shutil.copytree(ROOT / "backend/tests/support", code / "tests/support", ignore=ignore)
    shutil.copy2(CRITERIA, code / CRITERIA_FILE)
    mounts = [("in", "src", ":ro"), ("clips", "clips", ":ro"), ("models", "models", ":ro")]
    mounts.append(("out", "out", ""))
    command = [
        "docker", "run", "--rm", "--name", "arty-p15c2", "--pull", "never", "--network", "none",
        "--memory", memory, "--memory-swap", memory, "-e", "PYTHONDONTWRITEBYTECODE=1",
        *[a for here, there, mode in mounts for a in ("-v", f"{work / here}:/{there}{mode}")],
        "-w", "/src", "--entrypoint", "python", IMAGE, "-m", "tests.support.subject_clips",
        "--criteria", f"/src/{CRITERIA_FILE}", "--clips", "/clips", "--models", "/models",
        "--work", "/out",
    ]  # fmt: skip
    subprocess.run(command, check=True)  # noqa: S603 - fixed arguments, a folder of the caller


if __name__ == "__main__":
    sys.exit(main())
