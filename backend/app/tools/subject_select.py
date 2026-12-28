"""Follow the one person that the user chose, or say nothing (ADR-031, option 3). An experiment:

    python -m app.tools.subject_select VIDEO SELECTION.json --variant lite --models DIR \\
        [--out REPORT.json] [--fixed-region] [--without-torso-test]

SELECTION.json is an ``arty.subject_selection``: the time of a frame and one point or one box in it.
Nothing in the app uses this, and its limits are not approved. The design was written first:
tests/evidence/SPEC-003/subject/prompt16c-selection.md.

``SelectedSubject`` stands around a pose model behind the engine's ``PoseEstimator``: it gives the
model a region of the picture, and gives the engine one pose of the chosen person, or none. Reading
the video, its timestamps, angles and phases stay the engine's. It knows the selection, this frame
and the frames before it, nothing else; a frame that it is not sure about has no pose, and an
earlier pose never fills in.

What it can never say: that the chosen person is the right one. A wrong choice is followed too.

MediaPipe reports usage to Google, so the tool refuses to run while the machine has a default
network route; use ``docker run --network none``.
"""

import argparse
import hashlib
import importlib
import importlib.metadata as metadata
import json
import math
import sys
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, NamedTuple, Protocol, Self

from pydantic import Field, model_validator

from app.modules.pose.adapters.mediapipe_pose import NUM_POSES, MediaPipePoseEstimator
from app.modules.pose.domain import Contract, Int, ModelRef, PoseSequence
from app.modules.pose.extract import DEFAULT_THRESHOLDS, extract_pose, unusable_reason
from app.modules.pose.model_files import ModelError, ModelSpec, check_model_file, resolve_model
from app.modules.pose.ports import InputError, PoseEstimator, RawLandmark
from app.tools.dataset import clear_report
from app.tools.performer import MIN_EXTENT, MIN_INSIDE_CORRECT
from app.tools.private_data import keep_private, keep_recordings_private, refuse_agent
from app.tools.subject_check import (
    BODY,
    LIMITS,
    NOT_CHECKED,
    Readable,
    _move,  # pyright: ignore[reportPrivateUsage]  # one way to measure a body, not two
    _readable,  # pyright: ignore[reportPrivateUsage]
)

SHARED_LIMITS = ("jump_floor", "max_speed", "size_floor", "max_size_rate", "max_gap_ms")
SCHEMA = "arty.subject_select_report"
VERSION = 1
STATUS = "experimental_not_approved"

START_SCALES = (0.25, 0.5, 1.0)
"""Sides of the squares looked at around a point, as shares of the longer side of the picture; the
last one is the whole picture."""
BOX_MARGIN = 0.5
"""Added on every side of a box, as a share of its longer side: the model wants to see the person
with something around him."""
MAX_MARGIN = 1.0
"""Body lengths in sight around the person at most: always for the region that stays. A moving one
that grew on while he is unseen would show a small body too small for the model."""
CONTEXT = 0.25
"""Body lengths beyond how far he can have got, so that somebody at that limit is seen whole."""
MIN_TORSO_MATCH = 0.6
"""The least normalised correlation of the torso with that of the last confirmed frame. On the 16
development clips every body scored below 0.56 or above 0.61. In the clip with nobody else the
chosen one, back from behind something, scored 0.34 to 0.53: he then stays unconfirmed. The two
people wear different shirts there; in the same shirt they would look alike to this test."""


# ---- what the user says --------------------------------------------------------------------------

type Share = Annotated[float, Field(ge=0, le=1)]


class PointChoice(Contract):
    x: Share
    y: Share


class BoxChoice(Contract):
    left: Share
    top: Share
    right: Share
    bottom: Share

    @model_validator(mode="after")
    def _has_an_inside(self) -> Self:
        if self.left >= self.right or self.top >= self.bottom:
            raise ValueError("the box has no inside")
        return self


class Selection(Contract):
    """``arty.subject_selection``: shares of the upright picture at the time of one real frame,
    counted from the first frame of the clip."""

    schema_name: Literal["arty.subject_selection"] = Field("arty.subject_selection", alias="schema")
    version: Literal[1] = 1
    time_ms: Annotated[Int, Field(ge=0)]
    point: PointChoice | None = None
    box: BoxChoice | None = None

    @model_validator(mode="after")
    def _one_of_two(self) -> Self:
        if (self.point is None) == (self.box is None):
            raise ValueError("a selection is either a point or a box")
        return self


# ---- regions -------------------------------------------------------------------------------------

type Size = tuple[int, int]
type Edges = tuple[float, float, float, float]
"""Left, top, right, bottom in pixels of the picture."""

UNSEEN = RawLandmark(*[math.nan] * 5)


class Region(NamedTuple):
    """Whole pixels of the picture; never beyond it."""

    x: int
    y: int
    width: int
    height: int

    @classmethod
    def around(cls, edges: Edges, margin: float, size: Size) -> Region:
        left, top = (max(0, math.floor(v - margin)) for v in edges[:2])
        right, bottom = (
            min(full, math.ceil(v + margin)) for v, full in zip(edges[2:], size, strict=True)
        )
        return cls(left, top, max(1, right - left), max(1, bottom - top))

    def cut(self, image: Any) -> Any:
        return image[self.y : self.y + self.height, self.x : self.x + self.width].copy()

    def to_picture(self, point: RawLandmark, size: Size) -> RawLandmark:
        """The landmark in shares of the picture. What the model guessed in a part of the picture
        that it was not shown is ``UNSEEN``; beyond the picture the engine's own rule decides."""
        margin = DEFAULT_THRESHOLDS.edge_margin
        in_picture, was_cut = True, False
        mapped: list[float] = []
        for value, start, length, full in zip(
            (point.x, point.y), self[:2], self[2:], size, strict=True
        ):
            place = (start + value * length) / full
            mapped.append(place)
            in_picture = in_picture and -margin <= place <= 1 + margin
            was_cut = was_cut or (value < 0 and start > 0) or (value > 1 and start + length < full)
        if in_picture and was_cut:
            return UNSEEN
        z = point.z * self.width / size[0]
        return RawLandmark(mapped[0], mapped[1], z, point.visibility, point.presence)


# ---- one body ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Body:
    pose: list[RawLandmark]
    measured: Readable
    edges: Edges
    """Around the landmarks that may be measured."""
    usable: int


def _body(pose: list[RawLandmark], pts_ms: int, size: Size) -> Body | None:
    """None when the shoulders and hips, or every part of the body, cannot be measured."""
    points = {
        index: (landmark.x * size[0], landmark.y * size[1])
        for index, landmark in enumerate(pose)
        if unusable_reason(landmark, DEFAULT_THRESHOLDS) is None
    }
    measured = _readable(pts_ms, {name: points[i] for name, i in BODY if i in points})
    if measured is None:
        return None
    xs, ys = zip(*points.values(), strict=True)
    return Body(pose, measured, (min(xs), min(ys), max(xs), max(ys)), len(points))


def _reach(ms: int) -> tuple[float, float]:
    """How far a body gets (body lengths) and how much its size changes (ln of the ratio)."""
    seconds = ms / 1000
    return (
        LIMITS.jump_floor + LIMITS.max_speed * seconds,
        LIMITS.size_floor + LIMITS.max_size_rate * seconds,
    )


def _may_be_the_same(before: Readable, now: Readable) -> bool:
    move = _move(before, now)
    reach, size_reach = _reach(move.ms)
    return move.distance <= reach and (move.log_size is None or abs(move.log_size) <= size_reach)


def _is_chosen(body: Body, selection: Selection, size: Size) -> bool:
    if selection.point:
        x, y = selection.point.x * size[0], selection.point.y * size[1]
        left, top, right, bottom = body.edges
        return left <= x <= right and top <= y <= bottom
    assert selection.box is not None  # noqa: S101 - Selection holds one of the two
    left, top, right, bottom = _box_edges(selection.box, size)
    inside = sum(
        left <= p.x * size[0] <= right and top <= p.y * size[1] <= bottom
        for p in body.pose
        if unusable_reason(p, DEFAULT_THRESHOLDS) is None
    )
    unseen = sum(math.isnan(p.x) for p in body.pose)
    long, low, high = max((right - left, 0, 2), (bottom - top, 1, 3))
    extent = (body.edges[high] - body.edges[low]) / long
    return inside >= MIN_INSIDE_CORRECT * (body.usable + unseen) and extent >= MIN_EXTENT


def _box_edges(box: BoxChoice, size: Size) -> Edges:
    width, height = size
    return box.left * width, box.top * height, box.right * width, box.bottom * height


def _start_regions(selection: Selection, size: Size) -> list[Region]:
    if selection.box:
        edges = _box_edges(selection.box, size)
        long = max(edges[2] - edges[0], edges[3] - edges[1])
        return [Region.around(edges, BOX_MARGIN * long, size)]
    assert selection.point is not None  # noqa: S101 - Selection holds one of the two
    x, y = selection.point.x * size[0], selection.point.y * size[1]
    return [
        Region(0, 0, *size)
        if scale == 1
        else Region.around((x, y, x, y), scale * max(size) / 2, size)
        for scale in START_SCALES
    ]


# ---- the torso -----------------------------------------------------------------------------------


class TorsoTest(Protocol):
    def remember(self, image: Any, body: Readable) -> None: ...

    def same(self, image: Any, body: Readable) -> bool: ...


class TorsoPatch:
    """Normalised correlation of the colours between shoulders and hips. The patch may lie a little
    beside the place of the last one, because the model's hips and shoulders are not exact."""

    ROWS, COLUMNS = 16, 8
    WIDTH = 0.12  # body lengths
    HEIGHT = 0.288  # body lengths, shoulder to hip
    SHIFTS = (-0.06, -0.03, 0.0, 0.03, 0.06)  # body lengths

    def __init__(self) -> None:
        self._numpy: Any = importlib.import_module("numpy")
        self._worn: Any = None

    def _patch(self, image: Any, body: Readable, right: float, down: float) -> Any:
        np, (x, y), tall = self._numpy, body.position, body.height
        rows = y + (np.linspace(-0.5, 0.5, self.ROWS) * self.HEIGHT + down) * tall
        columns = x + (np.linspace(-0.5, 0.5, self.COLUMNS) * self.WIDTH + right) * tall
        rows = rows.astype(int).clip(0, image.shape[0] - 1)
        columns = columns.astype(int).clip(0, image.shape[1] - 1)
        patch = image[rows[:, None], columns].astype(float)
        patch -= patch.mean()
        length = np.linalg.norm(patch)
        return patch / length if length else patch

    def remember(self, image: Any, body: Readable) -> None:
        self._worn = self._patch(image, body, 0, 0)

    def same(self, image: Any, body: Readable) -> bool:
        best = max(
            float((self._worn * self._patch(image, body, right, down)).sum())
            for right in self.SHIFTS
            for down in self.SHIFTS
        )
        return best >= MIN_TORSO_MATCH


# ---- following -----------------------------------------------------------------------------------

type State = Literal["before_selection", "not_started", "following", "unsure", "lost"]
NOBODY, SEVERAL = "nobody_there", "more_than_one_there"
LOST = f"not_seen_for_{LIMITS.max_gap_ms}_ms"


class Step(NamedTuple):
    pts_ms: int
    state: State
    reason: str | None
    region: Region | None


class SelectedSubject:
    """A ``PoseEstimator`` that answers for the chosen person only.

    ``model`` looks at regions that move, so it must keep nothing from one picture to the next.
    With ``fixed``, a second model looks at one region that stays, and it alone decides whom it
    sees there, as the engine does with a whole picture."""

    def __init__(
        self,
        selection: Selection,
        model: PoseEstimator,
        *,
        fixed: PoseEstimator | None = None,
        torso: TorsoTest | None = None,
    ) -> None:
        self._selection = selection
        self._start_model = model
        self._fixed = fixed
        self._torso = torso
        self._last: Body | None = None
        self._fixed_region: Region | None = None
        self._ended: tuple[State, str] | None = None
        self.trace: list[Step] = []
        self.stage_ms = {"crop": 0.0, "inference": 0.0, "torso": 0.0}

    @property
    def model(self) -> ModelRef:
        return self._start_model.model

    @property
    def num_poses(self) -> int:
        return self._start_model.num_poses

    def close(self) -> None:
        try:
            self._start_model.close()
        finally:
            if self._fixed:
                self._fixed.close()

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        size = (int(image.shape[1]), int(image.shape[0]))
        if self._last is None and self._ended is None:
            if timestamp_ms < self._selection.time_ms:
                return self._say(timestamp_ms, "before_selection", "before_selection")
            if timestamp_ms == self._selection.time_ms:
                return self._start(image, timestamp_ms, size)
            self._ended = ("not_started", "no_frame_at_that_time")
        if self._ended:
            return self._say(timestamp_ms, *self._ended)
        if self._fixed and self._fixed_region:
            region = self._fixed_region
            poses = self._look(self._fixed, image, region, timestamp_ms, size)
            if len(poses) == 1:
                return self._say(timestamp_ms, "following", None, region, poses)
            return self._say(timestamp_ms, "unsure", SEVERAL if poses else NOBODY, region, poses)
        return self._follow(image, timestamp_ms, size)

    def _start(self, image: Any, ts: int, size: Size) -> list[list[RawLandmark]]:
        found: list[Body] = []
        several = False
        for region in _start_regions(self._selection, size):
            poses = self._look(self._start_model, image, region, ts, size)
            bodies = [body for pose in poses if (body := _body(pose, ts, size))]
            chosen = [body for body in bodies if _is_chosen(body, self._selection, size)]
            several = several or len(chosen) > 1
            found += chosen
        if not found:
            self._ended = ("not_started", NOBODY)
            return self._say(ts, *self._ended)
        best = max(found, key=lambda body: body.usable)  # the first of equals: the closest look
        if several or not all(_may_be_the_same(best.measured, b.measured) for b in found):
            self._ended = ("not_started", SEVERAL)
            return self._say(ts, *self._ended)
        if self._fixed:
            margin = MAX_MARGIN * best.measured.height
            self._fixed_region = Region.around(best.edges, margin, size)
        return self._confirm(image, best, None)

    def _follow(self, image: Any, ts: int, size: Size) -> list[list[RawLandmark]]:
        assert self._last is not None  # noqa: S101 - detect() calls this after a start only
        last = self._last.measured
        if ts - last.pts_ms > LIMITS.max_gap_ms:
            self._ended = ("lost", LOST)
            return self._say(ts, *self._ended)
        margin = min(MAX_MARGIN, _reach(ts - last.pts_ms)[0] + CONTEXT)
        region = Region.around(self._last.edges, margin * last.height, size)
        poses = self._look(self._start_model, image, region, ts, size)
        bodies = [body for pose in poses if (body := _body(pose, ts, size))]
        fits = [body for body in bodies if _may_be_the_same(last, body.measured)]
        if not fits:
            reason = "another_body" if bodies else "not_measurable" if poses else NOBODY
            return self._say(ts, "unsure", reason, region)
        if self._torso:
            with self._timed("torso"):
                fits = [body for body in fits if self._torso.same(image, body.measured)]
        if len(fits) != 1:
            return self._say(ts, "unsure", SEVERAL if fits else "torso_differs", region)
        return self._confirm(image, fits[0], region)

    def _confirm(self, image: Any, body: Body, region: Region | None) -> list[list[RawLandmark]]:
        self._last = body
        if self._torso and not self._fixed:
            with self._timed("torso"):
                self._torso.remember(image, body.measured)
        return self._say(body.measured.pts_ms, "following", None, region, [body.pose])

    def _look(
        self, model: PoseEstimator, image: Any, region: Region, ts: int, size: Size
    ) -> list[list[RawLandmark]]:
        with self._timed("crop"):
            part = region.cut(image)
        with self._timed("inference"):
            poses = model.detect(part, ts)
        return [[region.to_picture(point, size) for point in pose] for pose in poses]

    def _say(
        self,
        ts: int,
        state: State,
        reason: str | None,
        region: Region | None = None,
        poses: Sequence[list[RawLandmark]] = (),
    ) -> list[list[RawLandmark]]:
        self.trace.append(Step(ts, state, reason, region))
        return list(poses)

    @contextmanager
    def _timed(self, stage: str) -> Generator[None]:
        started = time.perf_counter()
        yield
        self.stage_ms[stage] += (time.perf_counter() - started) * 1000


# ---- MediaPipe, one picture at a time ------------------------------------------------------------


class ImagePoseEstimator:
    """The app's model file and options in IMAGE mode: VIDEO mode remembers where in the picture a
    body was, which means nothing once the region has moved."""

    def __init__(self, spec: ModelSpec, path: Path) -> None:
        check_model_file(path, spec)
        try:
            self._mediapipe: Any = importlib.import_module("mediapipe")
            tasks: Any = importlib.import_module("mediapipe.tasks.python")
            vision: Any = importlib.import_module("mediapipe.tasks.python.vision")
        except ImportError as error:
            raise ModelError("runtime_missing", "install the worker extra") from error
        options = vision.PoseLandmarkerOptions(
            base_options=tasks.BaseOptions(model_asset_path=str(path)),
            running_mode=vision.RunningMode.IMAGE,
            num_poses=NUM_POSES,
            output_segmentation_masks=False,
        )
        try:
            self._landmarker: Any = vision.PoseLandmarker.create_from_options(options)
        except Exception as error:  # as in MediaPipePoseEstimator
            raise ModelError("model_load_failed", type(error).__name__) from error
        self.num_poses = NUM_POSES
        self.model = ModelRef(
            model_id=spec.model_id,
            variant=spec.variant,
            version=spec.version,
            sha256=spec.sha256,
            runtime="mediapipe-tasks-python",
            runtime_version=metadata.version("mediapipe"),
        )

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        mp = self._mediapipe
        try:
            frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)
            result = self._landmarker.detect(frame)
        except (RuntimeError, ValueError) as error:
            raise ModelError("inference_failed", type(error).__name__) from error
        return [[self._point(p) for p in pose] for pose in result.pose_landmarks]

    @staticmethod
    def _point(p: Any) -> RawLandmark:
        return RawLandmark(
            float(p.x), float(p.y), float(p.z), float(p.visibility or 0), float(p.presence or 0)
        )

    def close(self) -> None:
        self._landmarker.close()


def open_subject(
    selection: Selection, spec: ModelSpec, path: Path, *, fixed: bool, torso: bool
) -> SelectedSubject:
    model = ImagePoseEstimator(spec, path)
    try:
        return SelectedSubject(
            selection,
            model,
            fixed=MediaPipePoseEstimator(spec, path) if fixed else None,
            torso=TorsoPatch() if torso and not fixed else None,
        )
    except BaseException:
        model.close()
        raise


# ---- by hand -------------------------------------------------------------------------------------


def network_reachable() -> bool:
    check: Callable[[], bool] = importlib.import_module("app.tools.pose_spike").network_reachable
    return check()


def report(
    subject: SelectedSubject, pose: PoseSequence, timings_ms: dict[str, float]
) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "status": STATUS,
        "identity": "not_checked",
        "not_checked": {"identity": NOT_CHECKED["identity"]},
        "limits": {
            **{key: LIMITS.as_dict()[key] for key in SHARED_LIMITS},
            "start_scales": START_SCALES,
            "box_margin": BOX_MARGIN,
            "max_margin": MAX_MARGIN,
            "context": CONTEXT,
            "min_torso_match": MIN_TORSO_MATCH,
        },
        "trace": [step._asdict() for step in subject.trace],
        "timings_ms": {key: round(value, 2) for key, value in timings_ms.items()},
        "pose": pose.model_dump(mode="json"),
    }


def _run(args: argparse.Namespace) -> dict[str, Any]:
    from app.modules.pose.adapters.pyav_source import PyAVFrameSource

    if network_reachable():
        raise ValueError("network: MediaPipe reports usage; run this with --network none")
    content = args.selection.read_bytes()
    selection = Selection.model_validate_json(content)
    spec, path = resolve_model(args.variant, args.models)
    source = PyAVFrameSource(args.video)
    try:
        subject = open_subject(
            selection, spec, path, fixed=args.fixed_region, torso=not args.without_torso_test
        )
        try:
            pose, times = extract_pose(
                clip_id="single",
                role="single",
                source_kind="python_reference",
                source=source,
                estimator=subject,
            )
        finally:
            subject.close()
    finally:
        source.close()
    spent = {k: v for k, v in asdict(times).items() if isinstance(v, float)}
    made = report(subject, pose, {**spent, **subject.stage_ms})
    made["selection"] = selection.model_dump(mode="json", by_alias=True)
    made["fixed_region"] = args.fixed_region
    made["input_sha256"] = {
        "video": hashlib.sha256(args.video.read_bytes()).hexdigest(),
        "selection": hashlib.sha256(content).hexdigest(),
    }
    return made


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("video", type=Path)
    parser.add_argument("selection", type=Path)
    parser.add_argument("--variant", choices=["lite", "full"], required=True)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--fixed-region", action="store_true")
    parser.add_argument("--without-torso-test", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    given = [args.video, args.selection]
    made = [args.out] if args.out else []
    try:
        refuse_agent([*given, *made])
        keep_private(given, made)
        keep_recordings_private([args.selection], args.out, "report_path: --out")
        clear_report(args.out, given, {"identity", "not_checked", "trace", "pose"})
        text = json.dumps(_run(args), indent=1)
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    except (ValueError, OSError, InputError, ModelError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    if not args.out:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
