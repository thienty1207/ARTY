"""A second counter of the performer metrics (Prompt 16B, P16B-QA-1).

Written from ``tests/evidence/SPEC-003/subject/prompt16-performer-contract.md``
(sections 1-5 and the later clarifications) before ``performer.py`` and
``dataset.py`` were read, so that ``evaluate`` can be compared with it. It takes
the outcome of the pose match as given and shares no code with the product.

A ratio is ``(numerator, denominator, value)``; a zero denominator gives null.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

PARTS = ("synthetic", "composed", "practice", "human", "coach")
FRAME_TOLERANCE_MS = 1.0

Ratio = tuple[int, int, float | None]


@dataclass(frozen=True)
class Mark:
    time_ms: float
    state: str  # visible | hidden | outside | unknown
    verdict: str  # of this box against one pose: correct | wrong | undecided


@dataclass(frozen=True)
class Frame:
    time_ms: float
    people: int
    angles: bool  # the engine gave at least one angle at this frame


@dataclass(frozen=True)
class Clip:
    part: str
    shot_group: str
    made_from: tuple[str, ...]
    measured: bool  # the engine gave at least one measurement for the clip
    marks: tuple[Mark, ...]
    frames: tuple[Frame, ...]


def ratio(numerator: int, denominator: int) -> Ratio:
    return (numerator, denominator, numerator / denominator if denominator else None)


def outcome(mark: Mark, frames: Sequence[Frame]) -> tuple[str, Frame | None]:
    """Section 4: one labelled time and one outcome."""
    if mark.state == "unknown":
        return "not_scored", None
    near = [f for f in frames if abs(f.time_ms - mark.time_ms) <= FRAME_TOLERANCE_MS]
    if not near:
        return "without_frame", None
    frame = min(near, key=lambda f: abs(f.time_ms - mark.time_ms))
    if frame.people > 1:
        return "several", frame
    if mark.state == "visible":
        return ("lost" if frame.people == 0 else mark.verdict), frame
    return ("rightly_empty" if frame.people == 0 else "wrong_while_absent"), frame


def sources(clips: Sequence[Clip]) -> dict[str, str]:
    """Section 3: groups joined by made_from are one independent source."""
    parent: dict[str, str] = {}

    def find(group: str) -> str:
        parent.setdefault(group, group)
        while parent[group] != group:
            group = parent[group]
        return group

    for clip in clips:
        root = find(clip.shot_group)
        for other in clip.made_from:
            parent[find(other)] = root
            root = find(root)
    return {group: find(group) for group in list(parent)}


def count_part(clips: Sequence[Clip], roots: dict[str, str]) -> dict[str, object]:
    """Section 5 for the clips of one part."""
    n: dict[str, int] = dict.fromkeys(
        (
            "correct",
            "wrong",
            "undecided",
            "lost",
            "several",
            "several_visible",
            "rightly_empty",
            "wrong_while_absent",
            "without_frame",
            "not_scored",
            "visible_with_frame",
            "absent_with_frame",
            "wrong_accepted",
            "wrong_withheld",
            "correct_rejected",
            "switches",
            "pairs",
            "pairs_correct",
            "losses",
            "reacquired",
            "losses_at_end",
            "clips_scored",
            "clips_all_correct",
            "clips_any_wrong",
            "clips_all_wrong",
            "wrong_clips_accepted",
            "correct_clips_rejected",
        ),
        0,
    )
    scored_sources: set[str] = set()
    wrong_sources: set[str] = set()

    for clip in clips:
        graded: list[bool] = []
        absent_wrong = 0
        following = False  # the last graded frame was correct and nothing lost it
        pending = False  # a loss that no graded frame has followed yet
        for mark in sorted(clip.marks, key=lambda m: m.time_ms):
            what, frame = outcome(mark, clip.frames)
            n[what] += 1
            if frame is not None and mark.state == "visible":
                n["visible_with_frame"] += 1
                n["several_visible"] += what == "several"
            if frame is not None and mark.state in ("hidden", "outside"):
                n["absent_with_frame"] += 1
            if frame is not None and what in ("wrong", "wrong_while_absent"):
                n["wrong_accepted" if frame.angles else "wrong_withheld"] += 1
            if frame is not None and what == "correct" and not frame.angles:
                n["correct_rejected"] += 1
            absent_wrong += what == "wrong_while_absent"

            if following and (mark.state in ("hidden", "outside") or what in ("lost", "several")):
                following, pending = False, True
            if what in ("correct", "wrong"):
                good = what == "correct"
                if pending:
                    n["losses"] += 1
                    n["reacquired"] += good
                    pending = False
                graded.append(good)
                following = good
        n["losses_at_end"] += pending

        for before, after in pairwise(graded):
            n["pairs"] += 1
            n["switches"] += before != after
            n["pairs_correct"] += before and after

        if not graded and not absent_wrong:
            continue
        source = roots[clip.shot_group]
        scored_sources.add(source)
        n["clips_scored"] += 1
        any_wrong = absent_wrong > 0 or not all(graded)
        all_correct = not any_wrong
        all_wrong = not any(graded)
        n["clips_any_wrong"] += any_wrong
        n["clips_all_correct"] += all_correct
        n["clips_all_wrong"] += all_wrong
        n["wrong_clips_accepted"] += any_wrong and clip.measured
        n["correct_clips_rejected"] += all_correct and not clip.measured
        if any_wrong:
            wrong_sources.add(source)

    done = n["correct"] + n["wrong"]
    seen = n["visible_with_frame"]
    bad = n["wrong"] + n["wrong_while_absent"]
    return {
        "correct_subject_tracking": ratio(n["correct"], done),
        "wrong_subject_tracking": ratio(n["wrong"], done),
        "wrong_while_absent": ratio(n["wrong_while_absent"], n["absent_with_frame"]),
        "wrong_subject_accepted": ratio(n["wrong_accepted"], bad),
        "wrong_subject_withheld": ratio(n["wrong_withheld"], bad),
        "correct_subject_rejected": ratio(n["correct_rejected"], n["correct"]),
        "lost_tracking": ratio(n["lost"], seen),
        "abstention": ratio(n["several_visible"], seen),
        "undecided": ratio(n["undecided"], seen),
        "subject_coverage": ratio(n["correct"], seen),
        "clips_all_correct": ratio(n["clips_all_correct"], n["clips_scored"]),
        "clips_any_wrong": ratio(n["clips_any_wrong"], n["clips_scored"]),
        "clips_all_wrong": ratio(n["clips_all_wrong"], n["clips_scored"]),
        "wrong_clips_accepted": ratio(n["wrong_clips_accepted"], n["clips_any_wrong"]),
        "correct_clips_rejected": ratio(n["correct_clips_rejected"], n["clips_all_correct"]),
        "subject_switches": n["switches"],
        "tracking_consistency": ratio(n["pairs_correct"], n["pairs"]),
        "reacquisition": ratio(n["reacquired"], n["losses"]),
        "losses_without_later_label": n["losses_at_end"],
        "sources_any_wrong": ratio(len(wrong_sources), len(scored_sources)),
        "frames": {
            key: n[key]
            for key in (
                "correct",
                "wrong",
                "undecided",
                "lost",
                "several",
                "rightly_empty",
                "wrong_while_absent",
                "without_frame",
                "not_scored",
            )
        },
    }


def count(clips: Sequence[Clip], everything: Sequence[Clip]) -> dict[str, dict[str, object]]:
    """One block per part that has clips; parts are never added together. ``everything`` is
    every item of the dataset: a link through an item that is not scored still joins two."""
    roots = sources(everything)
    return {
        part: count_part([c for c in clips if c.part == part], roots)
        for part in PARTS
        if any(c.part == part for c in clips)
    }
