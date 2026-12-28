"""Whether the engine followed the person who performs the action, against the marks of a label.

Definitions: tests/evidence/SPEC-003/subject/prompt16-performer-contract.md, sections 4 and 5. They
were written before this file. Only the moments that are labelled are judged, and nothing is filled
in between them. The limits below belong to this test; nobody approved them for the product.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import median
from typing import Any, Literal, Protocol, get_args

from app.modules.pose.domain import PoseFrame
from app.modules.pose.landmarks import INDEX

METHOD = "arty.performer_match"
VERSION = 1
METHOD_STATUS = "experimental_not_approved"

# Chosen on the drawn scenes of prompt16-match-criteria.json, whose answers were written first; the
# numbers they give are in prompt16-match.json. A drawn body is no evidence about a real one.
MIN_JOINTS = 6
"""Of 12: both legs from the hip down, or one whole side of the body. Shoulders and hips alone, 4,
fit many bodies; the least that a half covered performer showed was 8."""
MIN_INSIDE_CORRECT = 0.9
"""One of 12 joints or three of 33 landmarks may be out of the box. The performer had 1.00 in it;
with covered legs that the model guessed, 0.67 to 0.76."""
MAX_INSIDE_WRONG = 0.05
"""One of 33 landmarks may be in the box, none of 12 joints. Another person beside had 0.00. The
performer with only a foot in sight and the rest guessed had 0.08, and that is not somebody else."""
MIN_EXTENT = 0.45
"""Shoulder to ankle is 0.78 of the stature. Half way between a person 0.4 times as large in the
box (up to 0.40 of it) and the performer with covered legs (0.51).

It is a share of the longer side of the box, not of the performer's stature, so how small another
person in the box still passes depends on the posture of both. Standing with the arms down he
passes from 0.45 / 0.78 = 0.58 of that side on; with raised arms his landmarks span 1.08 of his
stature, and he passes from 0.42 on. A crouched performer has a shorter box: in drawn trials half
of the others with raised arms passed there from 0.28 of the performer's size on. Then only
``overlapped`` tells them apart."""
MIN_WELL_INSIDE = 0.2
"""Two landmarks of six. Half way between a neighbour within the uncertainty of the box (0.00) and
the performer in a tight box with 14 px of uncertainty (0.38)."""
LIMITS = {
    "min_joints": MIN_JOINTS,
    "min_inside_correct": MIN_INSIDE_CORRECT,
    "max_inside_wrong": MAX_INSIDE_WRONG,
    "min_extent": MIN_EXTENT,
    "min_well_inside": MIN_WELL_INSIDE,
}

Match = Literal["correct", "wrong", "undecided"]
Outcome = Literal[
    "correct",
    "wrong",
    "undecided",
    "lost",
    "several",
    "wrong_while_absent",
    "rightly_empty",
    "without_frame",
    "unknown",
]
OUTCOMES: tuple[Outcome, ...] = get_args(Outcome)

Size = tuple[int, int]
Point = tuple[float, float]

ROUNDING = 6e-6
"""Landmarks are written with 5 decimals and the generator's boxes with 6: a joint on the edge of
its own box may be written this share of the picture outside it."""
# The joints an angle is made of. The other 21 landmarks (face, fingers, feet) sit in small groups:
# eleven of them say no more about the body than one.
JOINTS = frozenset(
    INDEX[f"{side}_{joint}"]
    for side in ("left", "right")
    for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
)


class Box(Protocol):
    """Shares of the upright picture."""

    @property
    def left(self) -> float: ...
    @property
    def top(self) -> float: ...
    @property
    def right(self) -> float: ...
    @property
    def bottom(self) -> float: ...


class Mark(Protocol):
    """Where the performer is on one frame, as the label says it."""

    @property
    def time_ms(self) -> int: ...
    @property
    def state(self) -> str: ...
    @property
    def box(self) -> Box | None: ...
    @property
    def uncertainty_px(self) -> float | None: ...
    @property
    def overlapped(self) -> bool | None: ...


@dataclass(frozen=True)
class Measures:
    """One pose against one box. Null when no landmark can be used."""

    joints: int
    """How many of ``JOINTS`` can be used."""
    inside: float | None
    """The share of the usable landmarks in the box with every edge moved out by its uncertainty."""
    well_inside: float | None
    """The same with every edge moved in: in the box wherever its true edges are."""
    extent: float | None
    """The landmarks along the longer side of the box, as a share of that side."""
    iou: float | None
    """Of the rectangle around the landmarks and the box."""
    centre_distance: float | None
    """Between the centres of the two, in heights of the box."""


def evidence(frame: PoseFrame) -> dict[int, Point]:
    """The landmarks that may be measured and are in the picture. One outside it was not seen."""
    found: dict[int, Point] = {}
    for index in frame.usable_landmarks():
        x, y = (frame.landmarks or [])[index][:2]
        if x is not None and y is not None and 0 <= x <= 1 and 0 <= y <= 1:
            found[index] = (x, y)
    return found


def _share_in(points: Iterable[Point], box: Box, out_px: float, size: Size) -> float:
    x, y = (out_px / side + ROUNDING for side in size)
    listed = list(points)
    within = sum(
        box.left - x <= a <= box.right + x and box.top - y <= b <= box.bottom + y for a, b in listed
    )
    return within / len(listed)


def measure(frame: PoseFrame, box: Box, uncertainty_px: float, size: Size) -> Measures:
    """``size`` is the width and height of the upright picture in pixels."""
    found = evidence(frame)
    joints = len(JOINTS & found.keys())
    if not found:
        return Measures(joints, None, None, None, None, None)
    points = list(found.values())
    width, height = size
    xs, ys = [x * width for x, _ in points], [y * height for _, y in points]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    box_left, box_right = box.left * width, box.right * width
    box_top, box_bottom = box.top * height, box.bottom * height
    wide, high = box_right - box_left, box_bottom - box_top
    common = max(0.0, min(right, box_right) - max(left, box_left)) * max(
        0.0, min(bottom, box_bottom) - max(top, box_top)
    )
    both = wide * high + (right - left) * (bottom - top) - common
    apart = ((left + right - box_left - box_right) / 2, (top + bottom - box_top - box_bottom) / 2)
    return Measures(
        joints=joints,
        inside=_share_in(points, box, uncertainty_px, size),
        well_inside=_share_in(points, box, -uncertainty_px, size),
        extent=(bottom - top) / high if high >= wide else (right - left) / wide,
        iou=common / both,
        centre_distance=(apart[0] ** 2 + apart[1] ** 2) ** 0.5 / high,
    )


def match(found: Measures, *, overlapped: bool) -> Match:
    """Whether the pose lies on the marked person. Only ``wrong`` and ``correct`` claim something;
    everything between them is ``undecided``. Overlapping a lot does not prove that two bodies are
    one, so with somebody else in the box the answer is never ``correct``."""
    if found.joints < MIN_JOINTS or None in (found.inside, found.well_inside, found.extent):
        return "undecided"
    assert found.inside is not None  # noqa: S101 - said above, for the type checker
    if found.inside <= MAX_INSIDE_WRONG:
        return "wrong"
    fits = (found.extent or 0) >= MIN_EXTENT and (found.well_inside or 0) >= MIN_WELL_INSIDE
    if found.inside >= MIN_INSIDE_CORRECT and fits and not overlapped:
        return "correct"
    return "undecided"


def outcome(mark: Mark, frame: PoseFrame | None, size: Size) -> Outcome:
    """The table of section 4. ``frame`` is the one at the time of the mark, None if there is
    none."""
    if mark.state == "unknown":
        return "unknown"
    if frame is None:
        return "without_frame"
    if frame.status == "multiple_people":
        return "several"
    if mark.box is None or mark.uncertainty_px is None:
        return "wrong_while_absent" if frame.status == "pose" else "rightly_empty"
    if frame.status != "pose":
        return "lost"
    return match(
        measure(frame, mark.box, mark.uncertainty_px, size), overlapped=mark.overlapped is not False
    )


# The counts


@dataclass(frozen=True)
class Judged:
    """One mark after it met the prediction."""

    time_ms: int
    state: str
    outcome: Outcome
    has_angle: bool
    """The engine gave at least one angle for this frame."""

    def met(self) -> bool:
        return self.outcome not in ("unknown", "without_frame")

    def is_judged(self) -> bool:
        return self.outcome in ("correct", "wrong")

    def is_wrong(self) -> bool:
        return self.outcome in ("wrong", "wrong_while_absent")

    def is_loss(self) -> bool:
        return self.state in ("hidden", "outside") or self.outcome in ("lost", "several")


@dataclass(frozen=True)
class Clip:
    source: str
    """The independent source it was cut from."""
    measured: bool
    """The engine reported at least one measured observation."""
    marks: tuple[Judged, ...]
    """In order of time."""

    def met(self) -> bool:
        return any(mark.met() for mark in self.marks)


def _rate(numerator: int, denominator: int, reason: str) -> dict[str, Any]:
    """``reason`` says why there is no rate when nothing is below the line."""
    found: dict[str, Any] = {"numerator": numerator, "denominator": denominator}
    if not denominator:
        return found | {"rate": None, "reason": reason}
    return found | {"rate": round(numerator / denominator, 4)}


def _frames(marks: Sequence[Judged]) -> dict[str, Any]:
    met = [mark for mark in marks if mark.met()]
    seen = [mark.outcome for mark in met if mark.state == "visible"]
    absent = len(met) - len(seen)
    wrong = [mark.has_angle for mark in met if mark.is_wrong()]
    correct = [mark.has_angle for mark in met if mark.outcome == "correct"]
    judged = seen.count("correct") + seen.count("wrong")

    def of_seen(name: Outcome) -> dict[str, Any]:
        return _rate(seen.count(name), len(seen), "no_visible_frame")

    return {
        "correct_subject_tracking": _rate(len(correct), judged, "no_judged_frame"),
        "wrong_subject_tracking": _rate(seen.count("wrong"), judged, "no_judged_frame"),
        "wrong_while_absent": _rate(len(wrong) - seen.count("wrong"), absent, "no_absent_frame"),
        "wrong_subject_accepted": _rate(wrong.count(True), len(wrong), "no_wrong_frame"),
        "wrong_subject_withheld": _rate(wrong.count(False), len(wrong), "no_wrong_frame"),
        "correct_subject_rejected": _rate(correct.count(False), len(correct), "no_correct_frame"),
        "lost_tracking": of_seen("lost"),
        "abstention": of_seen("several"),
        "undecided": of_seen("undecided"),
        "subject_coverage": of_seen("correct"),
    }


def _reacquisition(clips: Sequence[Clip]) -> dict[str, Any]:
    events = regained = open_ended = 0
    delays: list[int] = []
    for clip in clips:
        last: Judged | None = None
        """The latest judged mark, and since then: whether there was a loss, and the latest mark
        that says the performer could not be seen."""
        lost, absent = False, None
        for mark in clip.marks:
            if not mark.is_judged():
                lost = lost or mark.is_loss()
                absent = mark.time_ms if mark.state in ("hidden", "outside") else absent
                continue
            if last and last.outcome == "correct" and lost:
                events += 1
                if mark.outcome == "correct":
                    regained += 1
                    delays.append(mark.time_ms - (last.time_ms if absent is None else absent))
            last, lost, absent = mark, False, None
        open_ended += bool(last and last.outcome == "correct" and lost)
    delay = {"count": len(delays), "median": median(delays), "max": max(delays)} if delays else None
    return _rate(regained, events, "no_loss_with_a_later_judgement") | {
        "losses_without_a_later_judgement": open_ended,
        "delay_ms_upper_bound": delay,
    }


def _clips(clips: Sequence[Clip]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The metrics of the clips and of the sources."""
    answers = [
        (clip, wrong)
        for clip in clips
        if (wrong := [m.is_wrong() for m in clip.marks if m.is_judged() or m.is_wrong()])
    ]
    right = [clip.measured for clip, wrong in answers if not any(wrong)]
    bad = [clip.measured for clip, wrong in answers if any(wrong)]
    pairs = [
        (a.outcome, b.outcome)
        for clip in clips
        for a, b in pairwise(mark for mark in clip.marks if mark.is_judged())
    ]
    switches: dict[str, Any] = {"count": sum(a != b for a, b in pairs), "lower_bound": True}
    if not pairs:
        switches |= {"count": None, "reason": "no_judged_pair"}

    def of_all(count: int) -> dict[str, Any]:
        return _rate(count, len(answers), "no_judged_clip")

    by_clip = {
        "clips_all_correct": of_all(len(right)),
        "clips_any_wrong": of_all(len(bad)),
        "clips_all_wrong": of_all(sum(all(wrong) for _, wrong in answers)),
        "wrong_clips_accepted": _rate(bad.count(True), len(bad), "no_wrong_clip"),
        "correct_clips_rejected": _rate(right.count(False), len(right), "no_correct_clip"),
        "subject_switches": switches,
        "tracking_consistency": _rate(
            pairs.count(("correct", "correct")), len(pairs), "no_judged_pair"
        ),
        "reacquisition": _reacquisition(clips),
    }
    sources = {clip.source for clip, _ in answers}
    wrong_sources = {clip.source for clip, wrong in answers if any(wrong)}
    share = _rate(len(wrong_sources), len(sources), "no_judged_source")
    return by_clip, {"sources_any_wrong": share}


def report(clips: Sequence[Clip]) -> dict[str, Any]:
    """The block ``subject``: section 5 for the clips whose label says where the performer is."""
    marks = [mark for clip in clips for mark in clip.marks]
    outcomes = [mark.outcome for mark in marks]
    evaluated = any(clip.met() for clip in clips)
    block: dict[str, Any] = {
        "status": "EVALUATED" if evaluated else "NOT EVALUATED",
        "reason": None if evaluated else "no_label_met_a_frame" if marks else "no_performer_label",
        "method": METHOD,
        "version": VERSION,
        "method_status": METHOD_STATUS,
        "labels": len(marks),
        "labelled_clips": len(clips),
        "outcomes": {name: outcomes.count(name) for name in OUTCOMES},
    }
    if not evaluated:
        return block
    by_clip, by_source = _clips(clips)
    return block | {"frames": _frames(marks), "clips": by_clip, "sources": by_source}


def _defined(
    metric: str,
    unit: str,
    numerator: str,
    denominator: str,
    *,
    limit: str,
    applies: str = "the denominator is not 0",
    left_out: str = "unknown and without_frame",
) -> dict[str, Any]:
    return {
        "metric": metric,
        "unit": unit,
        "numerator": numerator,
        "denominator": denominator,
        "applies": applies,
        "left_out": left_out,
        "limit": limit,
    }


_FRAME = "labelled frame"
_NOT_JUDGED = "every frame that is not correct or wrong"
_NOT_JUDGED_CLIP = "a clip without a correct, wrong or wrong_while_absent frame"
_FEW = "only the labelled moments; nothing is known between them"
_ENGINE = "depends on what the engine measures at all, not only on whom it followed"
_VISIBLE = "visible marks that met a frame"
_WRONG = "wrong + wrong_while_absent"

DEFINITIONS: list[dict[str, Any]] = [
    {
        "method": METHOD,
        "version": VERSION,
        "status": METHOD_STATUS,
        "limits": LIMITS,
        "about": "whether one pose lies on the marked person. Joints are the 12 of shoulders, "
        "elbows, wrists, hips, knees and ankles; inside is the share of usable landmarks in the "
        "box widened by its uncertainty, well_inside in the box narrowed by it, extent what the "
        "landmarks span of the longer side of the box. The limits were chosen on drawn bodies.",
    },
    _defined(
        "correct_subject_tracking",
        _FRAME,
        "correct",
        "correct + wrong",
        left_out=_NOT_JUDGED,
        limit="read it with undecided and subject_coverage: what is hard to judge is left out. "
        "Somebody else in the box whom nobody marked as overlapped counts as correct when his "
        f"landmarks span {MIN_EXTENT} of the longer side of the box; how small he may be depends "
        "on his posture and the performer's, so it may be too high",
    ),
    _defined(
        "wrong_subject_tracking",
        _FRAME,
        "wrong",
        "correct + wrong",
        left_out=_NOT_JUDGED,
        limit="somebody else in the box is mostly undecided, so it may be too low; a covered body "
        "that the model guessed wholly out of the box counts as wrong, so it may be too high",
    ),
    _defined(
        "wrong_while_absent",
        _FRAME,
        "wrong_while_absent: one pose although the performer cannot be seen",
        "hidden and outside marks that met a frame",
        limit="does not tell another person from a pose where nobody is",
    ),
    _defined(
        "wrong_subject_accepted",
        _FRAME,
        "wrong or wrong_while_absent, and the engine gives at least one angle",
        _WRONG,
        limit=_ENGINE,
    ),
    _defined(
        "wrong_subject_withheld",
        _FRAME,
        "wrong or wrong_while_absent, and the engine gives no angle",
        _WRONG,
        limit="no angle may have another cause than the person; " + _ENGINE,
    ),
    _defined(
        "correct_subject_rejected",
        _FRAME,
        "correct, and the engine gives no angle",
        "correct",
        limit=_ENGINE,
    ),
    _defined("lost_tracking", _FRAME, "lost: no pose", _VISIBLE, limit=_FEW),
    _defined(
        "abstention",
        _FRAME,
        "several: the engine saw more than one person and gave no pose",
        _VISIBLE,
        left_out="unknown and without_frame; several on a hidden or outside mark",
        limit=_FEW,
    ),
    _defined(
        "undecided",
        _FRAME,
        "undecided",
        _VISIBLE,
        limit="a limit of this test, not of the engine; neither right nor wrong",
    ),
    _defined(
        "subject_coverage",
        _FRAME,
        "correct",
        _VISIBLE,
        limit="undecided frames lower it, though the engine may have been right there",
    ),
    _defined(
        "clips_all_correct",
        "clip",
        "clips whose judged frames are all correct",
        "clips with a correct, wrong or wrong_while_absent frame",
        left_out=_NOT_JUDGED_CLIP,
        limit="one judged frame is enough for a clip; its other frames may be lost or undecided",
    ),
    _defined(
        "clips_any_wrong",
        "clip",
        "clips with a wrong or wrong_while_absent frame",
        "clips with a correct, wrong or wrong_while_absent frame",
        left_out=_NOT_JUDGED_CLIP,
        limit="more marks in a clip find more; compare only clips labelled alike",
    ),
    _defined(
        "clips_all_wrong",
        "clip",
        "clips whose judged frames are all wrong or wrong_while_absent",
        "clips with a correct, wrong or wrong_while_absent frame",
        left_out=_NOT_JUDGED_CLIP,
        limit="one judged frame is enough for a clip",
    ),
    _defined(
        "wrong_clips_accepted",
        "clip",
        "clips with a wrong frame in which the engine reports a measured observation",
        "clips with a wrong or wrong_while_absent frame",
        left_out=_NOT_JUDGED_CLIP,
        limit="the observation may come from other frames than the wrong ones",
    ),
    _defined(
        "correct_clips_rejected",
        "clip",
        "clips that are all correct without a measured observation",
        "clips whose judged frames are all correct",
        left_out=_NOT_JUDGED_CLIP,
        limit=_ENGINE,
    ),
    _defined(
        "subject_switches",
        "change",
        "changes between correct and wrong from one judged frame of a clip to the next",
        "none: a count",
        applies="a clip has two judged frames",
        left_out=_NOT_JUDGED,
        limit="a lower bound: between two marks the person may change more than once",
    ),
    _defined(
        "tracking_consistency",
        "pair of judged frames",
        "pairs that are both correct",
        "pairs of a judged frame and the next one of the same clip",
        left_out=_NOT_JUDGED,
        limit="the pairs are not equally far apart in time",
    ),
    _defined(
        "reacquisition",
        "loss",
        "losses after which the first judged frame is correct",
        "losses after a correct frame (hidden, outside, lost or several) with a judged frame later",
        left_out="losses without a later judged frame, which are counted beside it; undecided "
        "frames in between",
        limit="the delay in ms is an upper bound: from the last mark on which the performer could "
        "not be seen, or else from the last correct mark, to the mark that is correct again",
    ),
    _defined(
        "sources_any_wrong",
        "independent source",
        "sources with a clip that has a wrong or wrong_while_absent frame",
        "sources with a clip that was judged",
        left_out=_NOT_JUDGED_CLIP,
        limit="cuts of one shot are one source; sources may still share a person or a place",
    ),
]
