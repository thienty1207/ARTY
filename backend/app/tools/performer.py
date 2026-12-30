"""Whether the engine followed the person who performs the action, against the marks of a label.

Definitions: tests/evidence/SPEC-003/subject/prompt16-performer-contract.md, sections 4 and 5. They
were written before this file. Which frame a mark belongs to is decided by the caller, after section
1 of prompt16c-evaluation.md; sections 2 and 3 of that page say what is reported beside a rate: how
much it leaves out, and how many independent sources it rests on. Only the moments that are labelled
are judged, and nothing is filled in between them. The limits below belong to this test; nobody
approved them for the product.
"""

from collections.abc import Callable, Iterable, Sequence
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

MIN_SOURCES = 20
"""Fewer independent sources than this describe themselves, not a population."""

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
    "ambiguous_frame",
    "without_prediction",
    "unknown",
]
Unpaired = Literal["without_frame", "ambiguous_frame", "without_prediction"]
"""Why a label met no frame: none at its time, one that may be another label's, or no result of the
engine for the whole clip."""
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


def outcome(
    mark: Mark, frame: PoseFrame | None, size: Size, *, unpaired: Unpaired = "without_frame"
) -> Outcome:
    """The table of section 4. ``frame`` is the one that was paired with the mark; if there is
    none, ``unpaired`` says why."""
    if mark.state == "unknown":
        return "unknown"
    if frame is None:
        return unpaired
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

    def says_something(self) -> bool:
        return self.state != "unknown"

    def met(self) -> bool:
        """It says something, and about a frame of the engine."""
        return self.says_something() and self.outcome not in get_args(Unpaired)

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

    def says_something(self) -> bool:
        return any(mark.says_something() for mark in self.marks)

    def met(self) -> bool:
        return any(mark.met() for mark in self.marks)


Part = tuple[str, int, int]
"""What one frame, clip or event adds to a rate: its independent source, how much above the line and
how much below it. All three numbers of a rate come from these, so they are about one set."""


def count_sources(sources: Iterable[str]) -> dict[str, Any]:
    count = len(set(sources))
    return {"sources": count, "few_sources": count < MIN_SOURCES}


def rate(parts: Iterable[Part], reason: str) -> dict[str, Any]:
    """``reason`` says why there is no rate when nothing is below the line."""
    listed = list(parts)
    above, below = sum(part[1] for part in listed), sum(part[2] for part in listed)
    found: dict[str, Any] = {"numerator": above, "denominator": below}
    found |= {"rate": round(above / below, 4)} if below else {"rate": None, "reason": reason}
    return found | count_sources(source for source, _, share in listed if share)


Test = Callable[[Judged], bool]


def _share(clips: Sequence[Clip], of: Test, hit: Test, reason: str) -> dict[str, Any]:
    """Of the marks that pass ``of``, those that pass ``hit``."""
    return rate(
        ((clip.source, hit(mark), 1) for clip in clips for mark in clip.marks if of(mark)), reason
    )


def _is(*outcomes: Outcome) -> Test:
    return lambda mark: mark.outcome in outcomes


def _is_visible(mark: Judged) -> bool:
    return mark.state == "visible"


def _is_seen(mark: Judged) -> bool:
    """The performer is in sight on a frame of the engine."""
    return mark.state == "visible" and mark.met()


def _is_absent(mark: Judged) -> bool:
    return mark.state in ("hidden", "outside") and mark.met()


def _coverage(clips: Sequence[Clip]) -> dict[str, Any]:
    """Also of the marks that met no frame and of the clips without a result of the engine."""

    def of_labels(hit: Test) -> dict[str, Any]:
        return _share(clips, Judged.says_something, hit, "only_unknown_labels")

    def of_visible(hit: Test) -> dict[str, Any]:
        return _share(clips, _is_visible, hit, "no_visible_label")

    return {
        "frame_match_coverage": of_labels(Judged.met),
        "missing_frame": of_labels(_is("without_frame")),
        "ambiguous_frame": of_labels(_is("ambiguous_frame")),
        "missing_prediction": of_labels(_is("without_prediction")),
        "judgement_coverage": of_visible(Judged.is_judged),
        "conditional_subject_coverage": _share(clips, _is_seen, _is("correct"), "no_visible_frame"),
        "end_to_end_subject_coverage": of_visible(_is("correct")),
    }


def _frames(clips: Sequence[Clip]) -> dict[str, Any]:
    def of_judged(name: Outcome) -> dict[str, Any]:
        return _share(clips, Judged.is_judged, _is(name), "no_judged_frame")

    def of_wrong(has_angle: bool) -> dict[str, Any]:
        return _share(
            clips, Judged.is_wrong, lambda mark: mark.has_angle is has_angle, "no_wrong_frame"
        )

    def of_seen(name: Outcome) -> dict[str, Any]:
        return _share(clips, _is_seen, _is(name), "no_visible_frame")

    return {
        "correct_subject_tracking": of_judged("correct"),
        "wrong_subject_tracking": of_judged("wrong"),
        "wrong_while_absent": _share(
            clips, _is_absent, _is("wrong_while_absent"), "no_absent_frame"
        ),
        "wrong_subject_accepted": of_wrong(has_angle=True),
        "wrong_subject_withheld": of_wrong(has_angle=False),
        "correct_subject_rejected": _share(
            clips, _is("correct"), lambda mark: not mark.has_angle, "no_correct_frame"
        ),
        "lost_tracking": of_seen("lost"),
        "abstention": of_seen("several"),
        "undecided": of_seen("undecided"),
    }


def _reacquisition(clips: Sequence[Clip]) -> dict[str, Any]:
    losses: list[Part] = []
    open_ended = 0
    delays: list[tuple[str, int]] = []
    """Each with its source: only the clips that came back have one."""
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
                losses.append((clip.source, mark.outcome == "correct", 1))
                if mark.outcome == "correct":
                    since = last.time_ms if absent is None else absent
                    delays.append((clip.source, mark.time_ms - since))
            last, lost, absent = mark, False, None
        open_ended += bool(last and last.outcome == "correct" and lost)
    times = [time for _, time in delays]
    delay = None
    if times:
        delay = {"count": len(times), "median": median(times), "max": max(times)}
        delay |= count_sources(source for source, _ in delays)
    return rate(losses, "no_loss_with_a_later_judgement") | {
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
    right = [clip for clip, wrong in answers if not any(wrong)]
    bad = [clip for clip, wrong in answers if any(wrong)]
    pairs = [
        (clip.source, a.outcome, b.outcome)
        for clip in clips
        for a, b in pairwise(mark for mark in clip.marks if mark.is_judged())
    ]
    switches: dict[str, Any] = {"count": sum(a != b for _, a, b in pairs), "lower_bound": True}
    if not pairs:
        switches |= {"count": None, "reason": "no_judged_pair"}

    def of_all(hit: Callable[[list[bool]], bool]) -> dict[str, Any]:
        return rate(((clip.source, hit(wrong), 1) for clip, wrong in answers), "no_judged_clip")

    by_clip = {
        "clips_all_correct": of_all(lambda wrong: not any(wrong)),
        "clips_any_wrong": of_all(any),
        "clips_all_wrong": of_all(all),
        "wrong_clips_accepted": rate(((c.source, c.measured, 1) for c in bad), "no_wrong_clip"),
        "correct_clips_rejected": rate(
            ((c.source, not c.measured, 1) for c in right), "no_correct_clip"
        ),
        "subject_switches": switches | count_sources(source for source, _, _ in pairs),
        "tracking_consistency": rate(
            ((source, a == b == "correct", 1) for source, a, b in pairs), "no_judged_pair"
        ),
        "reacquisition": _reacquisition(clips),
    }
    wrong_sources = {clip.source for clip in bad}
    share = rate(
        ((source, source in wrong_sources, 1) for source in {clip.source for clip, _ in answers}),
        "no_judged_source",
    )
    return by_clip, {"sources_any_wrong": share}


def _why_not(clips: Sequence[Clip]) -> str | None:
    """Why there is nothing to evaluate; None when there is."""
    if any(clip.met() for clip in clips):
        return None
    if not any(clip.marks for clip in clips):
        return "no_performer_label"
    said = [mark.outcome for clip in clips for mark in clip.marks if mark.says_something()]
    if not said:
        return "only_unknown_labels"
    return "no_prediction" if set(said) == {"without_prediction"} else "no_label_met_a_frame"


def report(clips: Sequence[Clip]) -> dict[str, Any]:
    """The block ``subject``: section 5 for the clips whose label says where the performer is, with
    or without a result of the engine. What the labels cover is said whenever there is one."""
    outcomes = [mark.outcome for clip in clips for mark in clip.marks]
    reason = _why_not(clips)
    block: dict[str, Any] = {
        "status": "NOT EVALUATED" if reason else "EVALUATED",
        "reason": reason,
        "method": METHOD,
        "version": VERSION,
        "method_status": METHOD_STATUS,
        "labels": len(outcomes),
        "labelled_clips": len(clips),
        "outcomes": {name: outcomes.count(name) for name in OUTCOMES},
    }
    if outcomes:
        block["coverage"] = _coverage(clips)
    if reason:
        return block
    by_clip, by_source = _clips(clips)
    return block | {"frames": _frames(clips), "clips": by_clip, "sources": by_source}


_NO_FRAME = "unknown, without_frame, ambiguous_frame and without_prediction"


def _defined(
    metric: str,
    unit: str,
    numerator: str,
    denominator: str,
    *,
    limit: str,
    applies: str = "the denominator is not 0",
    left_out: str = _NO_FRAME,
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
_LABEL = "label"
_SAID = "visible, hidden and outside marks, also of clips without a prediction"
_IN_SIGHT = "visible marks, also of clips without a prediction"
_NOT_IN_SIGHT = "unknown, hidden and outside marks"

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
    {
        "fields": ["sources", "few_sources", "samples"],
        "about": "how many independent sources a number rests on; cuts of one shot, and clips made "
        "from one scene, are one source. sources, beside every rate and every spread of errors or "
        "delays: the sources that add to its own denominator or count. few_sources: they are "
        "fewer than "
        f"{MIN_SOURCES}, so the number describes these clips only. samples, for each group of "
        "metrics (subject.sample is the one of subject): sources_in_dataset, all of the file; "
        "sources_labelled, with a label of the group in this part of the report; "
        "sources_predicted, those of them with a result of the engine for such a clip; "
        "sources_eligible, those of them where a label met an answer. note names the groups with "
        f"labels and fewer than {MIN_SOURCES} eligible sources. {MIN_SOURCES} is a convention of "
        "this project: more sources do not prove that a number is right.",
    },
    _defined(
        "frame_match_coverage",
        _LABEL,
        "marks paired with a frame of the engine",
        _SAID,
        left_out="unknown",
        limit="says that there was a frame, not that the engine saw anybody on it",
    ),
    _defined(
        "missing_frame",
        _LABEL,
        "without_frame: the engine has no frame at that time",
        _SAID,
        left_out="unknown",
        limit="a label at a wrong time looks the same",
    ),
    _defined(
        "ambiguous_frame",
        _LABEL,
        "ambiguous_frame: a frame is near, but it cannot be said whose it is",
        _SAID,
        left_out="unknown",
        limit="a limit of the labels and their times, not of the engine",
    ),
    _defined(
        "missing_prediction",
        _LABEL,
        "without_prediction: the clip has no result of the engine",
        _SAID,
        left_out="unknown",
        limit="does not say why there is none: a run that failed, or one nobody made",
    ),
    _defined(
        "judgement_coverage",
        _LABEL,
        "correct + wrong",
        _IN_SIGHT,
        left_out=_NOT_IN_SIGHT,
        limit="how much could be judged, not how much of it was right",
    ),
    _defined(
        "conditional_subject_coverage",
        _FRAME,
        "correct",
        _VISIBLE,
        left_out=_NOT_IN_SIGHT + "; without_frame, ambiguous_frame and without_prediction",
        limit="never read it alone, only beside end_to_end_subject_coverage: labels without a "
        "frame are not in it, so one frame of eight labels can give 1 of 1. It was called "
        "subject_coverage in version 1 of arty.dataset_evaluation. Undecided frames lower it, "
        "though the engine may have been right there",
    ),
    _defined(
        "end_to_end_subject_coverage",
        _LABEL,
        "correct",
        _IN_SIGHT,
        left_out=_NOT_IN_SIGHT,
        limit="a low share does not say what was missing: read the other rows of coverage and the "
        "outcomes. Undecided frames lower it, though the engine may have been right there",
    ),
    _defined(
        "correct_subject_tracking",
        _FRAME,
        "correct",
        "correct + wrong",
        left_out=_NOT_JUDGED,
        limit="read it with undecided and end_to_end_subject_coverage: what is hard to judge is "
        "left out. Somebody else in the box whom nobody marked as overlapped counts as correct "
        f"when his landmarks span {MIN_EXTENT} of the longer side of the box; how small he may be "
        "depends on his posture and the performer's, so it may be too high",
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
        left_out=_NO_FRAME + "; several on a hidden or outside mark",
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
