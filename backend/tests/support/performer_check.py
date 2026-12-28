"""A second counter of the performer metrics (Prompt 16B, P16B-QA-1; version 2 in 16C, P16C-QA-1).

Written from ``tests/evidence/SPEC-003/subject/prompt16-performer-contract.md``
(sections 3-5) and ``prompt16c-evaluation.md`` (evaluation method 2) before the counting code
of ``performer.py`` and ``dataset.py`` was read, so that ``evaluate`` can be compared with it.
It takes the outcome of the pose match as given and shares no code with the product.

A ratio is ``(numerator, denominator, value)``; a zero denominator gives null. Next to the ratios
of a part, ``of`` says how many independent sources stand in each denominator.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

PARTS = ("synthetic", "composed", "practice", "human", "coach")
FRAME_TOLERANCE_MS = 1.0
FEW_SOURCES = 20
ABSENT = ("hidden", "outside")
SCORABLE = ("visible", *ABSENT)  # "C" of the page: every label that is not "unknown"
UNPAIRED = ("without_frame", "ambiguous_frame", "without_prediction")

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
    predicted: bool = True  # False: the engine has no result for this clip


def ratio(numerator: int, denominator: int) -> Ratio:
    return (numerator, denominator, numerator / denominator if denominator else None)


def pair(clip: Clip) -> list[tuple[Mark, str | None, Frame | None]]:
    """Method 2, section 1: each mark with its frame, or with why it has none.

    The marks of one clip are one question, so a frame answers at most one of them.
    """
    if not clip.predicted:
        return [(m, "without_prediction", None) for m in clip.marks]
    frames = {f.time_ms: f for f in clip.frames}
    exact = {m.time_ms for m in clip.marks if m.time_ms in frames}
    rest = [m for m in clip.marks if m.time_ms not in frames]
    reach = {
        m.time_ms: [t for t in frames if abs(t - m.time_ms) <= FRAME_TOLERANCE_MS] for m in rest
    }
    paired: list[tuple[Mark, str | None, Frame | None]] = []
    for mark in clip.marks:
        if mark.time_ms in frames:
            paired.append((mark, None, frames[mark.time_ms]))
            continue
        near = reach[mark.time_ms]
        free = [t for t in near if t not in exact]
        if not near:
            paired.append((mark, "without_frame", None))
        elif len(free) == 1 and sum(free[0] in other for other in reach.values()) == 1:
            paired.append((mark, None, frames[free[0]]))
        else:
            paired.append((mark, "ambiguous_frame", None))
    return paired


def outcome(mark: Mark, why_not: str | None, frame: Frame | None) -> str:
    """Section 4 of the label contract, after the pairing."""
    if mark.state == "unknown":
        return "unknown"
    if frame is None:
        assert why_not is not None
        return why_not
    if frame.people > 1:
        return "several"
    if mark.state == "visible":
        return "lost" if frame.people == 0 else mark.verdict
    return "rightly_empty" if frame.people == 0 else "wrong_while_absent"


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


OUTCOMES = (
    "correct",
    "wrong",
    "undecided",
    "lost",
    "several",
    "rightly_empty",
    "wrong_while_absent",
    "without_frame",
    "ambiguous_frame",
    "without_prediction",
    "unknown",
)


def not_evaluated(clips: Sequence[Clip]) -> str | None:
    """Why the subject block of these clips has no numbers; None: it has them, or the page
    does not say which of two reasons comes first."""
    scorable = [c for c in clips if any(m.state in SCORABLE for m in c.marks)]
    if not any(c.marks for c in clips):
        return "no_performer_label"
    if not scorable:
        return "only_unknown_labels" if any(c.predicted for c in clips) else None
    if not any(c.predicted for c in scorable):
        return "no_prediction"
    met = any(m.state in SCORABLE and f is not None for c in scorable for m, _, f in pair(c))
    return None if met else "no_label_met_a_frame"


def count_part(
    clips: Sequence[Clip], roots: dict[str, str], everything: Sequence[Clip]
) -> dict[str, object]:
    """Section 5 of the label contract and sections 2-3 of method 2, for the clips of one part."""
    n: dict[str, int] = dict.fromkeys(
        (
            *OUTCOMES,
            "several_visible",
            "scorable",
            "scorable_paired",
            "visible",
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
    # the sources that stand in a denominator, by the name of what is divided by it
    held: dict[str, set[str]] = {
        key: set()
        for key in (
            "done",
            "seen",
            "bad",
            "correct",
            "absent",
            "scorable",
            "visible",
            "pairs",
            "losses",
            "any_wrong",
            "all_correct",
        )
    }
    sample: dict[str, set[str]] = {key: set() for key in ("labelled", "predicted", "eligible")}

    for clip in clips:
        graded: list[bool] = []
        absent_wrong = 0
        following = False  # the last graded frame was correct and nothing lost it
        pending = False  # a loss that no graded frame has followed yet
        source = roots[clip.shot_group]
        for mark, why_not, frame in sorted(pair(clip), key=lambda p: p[0].time_ms):
            what = outcome(mark, why_not, frame)
            n[what] += 1
            if mark.state in SCORABLE:
                n["scorable"] += 1
                held["scorable"].add(source)
                sample["labelled"].add(source)
                if clip.predicted:
                    sample["predicted"].add(source)
                if frame is not None:
                    n["scorable_paired"] += 1
                    sample["eligible"].add(source)
            if mark.state == "visible":
                n["visible"] += 1
                held["visible"].add(source)
                if frame is not None:
                    n["visible_with_frame"] += 1
                    n["several_visible"] += what == "several"
                    held["seen"].add(source)
            if frame is not None and mark.state in ABSENT:
                n["absent_with_frame"] += 1
                held["absent"].add(source)
            if frame is not None and what in ("wrong", "wrong_while_absent"):
                n["wrong_accepted" if frame.angles else "wrong_withheld"] += 1
                held["bad"].add(source)
            if frame is not None and what == "correct":
                n["correct_rejected"] += not frame.angles
                held["correct"].add(source)
            if what in ("correct", "wrong"):
                held["done"].add(source)
            absent_wrong += what == "wrong_while_absent"

            if following and (mark.state in ABSENT or what in ("lost", "several")):
                following, pending = False, True
            if what in ("correct", "wrong"):
                good = what == "correct"
                if pending:
                    n["losses"] += 1
                    held["losses"].add(source)
                    n["reacquired"] += good
                    pending = False
                graded.append(good)
                following = good
        n["losses_at_end"] += pending

        for before, after in pairwise(graded):
            held["pairs"].add(source)
            n["pairs"] += 1
            n["switches"] += before != after
            n["pairs_correct"] += before and after

        if not graded and not absent_wrong:
            continue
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
        if all_correct:
            held["all_correct"].add(source)
        if any_wrong:
            held["any_wrong"].add(source)
            wrong_sources.add(source)

    done = n["correct"] + n["wrong"]
    seen = n["visible_with_frame"]
    bad = n["wrong"] + n["wrong_while_absent"]
    frames = {
        "correct_subject_tracking": (ratio(n["correct"], done), "done"),
        "wrong_subject_tracking": (ratio(n["wrong"], done), "done"),
        "wrong_while_absent": (
            ratio(n["wrong_while_absent"], n["absent_with_frame"]),
            "absent",
        ),
        "wrong_subject_accepted": (ratio(n["wrong_accepted"], bad), "bad"),
        "wrong_subject_withheld": (ratio(n["wrong_withheld"], bad), "bad"),
        "correct_subject_rejected": (ratio(n["correct_rejected"], n["correct"]), "correct"),
        "lost_tracking": (ratio(n["lost"], seen), "seen"),
        "abstention": (ratio(n["several_visible"], seen), "seen"),
        "undecided": (ratio(n["undecided"], seen), "seen"),
    }
    clip_ratios = {
        "clips_all_correct": ratio(n["clips_all_correct"], n["clips_scored"]),
        "clips_any_wrong": ratio(n["clips_any_wrong"], n["clips_scored"]),
        "clips_all_wrong": ratio(n["clips_all_wrong"], n["clips_scored"]),
        "wrong_clips_accepted": ratio(n["wrong_clips_accepted"], n["clips_any_wrong"]),
        "correct_clips_rejected": ratio(n["correct_clips_rejected"], n["clips_all_correct"]),
        "tracking_consistency": ratio(n["pairs_correct"], n["pairs"]),
        "reacquisition": ratio(n["reacquired"], n["losses"]),
    }
    coverage = {
        "frame_match_coverage": (ratio(n["scorable_paired"], n["scorable"]), "scorable"),
        "missing_frame": (ratio(n["without_frame"], n["scorable"]), "scorable"),
        "ambiguous_frame": (ratio(n["ambiguous_frame"], n["scorable"]), "scorable"),
        "missing_prediction": (ratio(n["without_prediction"], n["scorable"]), "scorable"),
        "judgement_coverage": (ratio(done, n["visible"]), "visible"),
        "conditional_subject_coverage": (ratio(n["correct"], seen), "seen"),
        "end_to_end_subject_coverage": (ratio(n["correct"], n["visible"]), "visible"),
    }
    of = {name: len(held[key]) for name, (_, key) in {**frames, **coverage}.items()}
    of |= dict.fromkeys(
        ("clips_all_correct", "clips_any_wrong", "clips_all_wrong"), len(scored_sources)
    )
    of |= {
        "wrong_clips_accepted": len(held["any_wrong"]),
        "correct_clips_rejected": len(held["all_correct"]),
        "tracking_consistency": len(held["pairs"]),
        "subject_switches": len(held["pairs"]),
        "reacquisition": len(held["losses"]),
        "sources_any_wrong": len(scored_sources),
    }
    return {
        "frames": {name: value for name, (value, _) in frames.items()},
        "clips": clip_ratios,
        "coverage": {name: value for name, (value, _) in coverage.items()},
        "of": of,
        "subject_switches": n["switches"],
        "losses_without_later_label": n["losses_at_end"],
        "sources_any_wrong": ratio(len(wrong_sources), len(scored_sources)),
        "outcomes": {key: n[key] for key in OUTCOMES},
        "reason": not_evaluated(clips),
        "evaluated": n["scorable_paired"] > 0,
        "sample": {
            "sources_in_dataset": len({roots[c.shot_group] for c in everything}),
            **{f"sources_{key}": len(found) for key, found in sample.items()},
        },
    }


def count(clips: Sequence[Clip], everything: Sequence[Clip]) -> dict[str, dict[str, object]]:
    """One block per part that has clips; parts are never added together. ``clips`` are all the
    labelled ones, with and without a result of the engine. ``everything`` is every item of the
    dataset: a link through an item that is not scored still joins two."""
    roots = sources(everything)
    return {
        part: count_part([c for c in clips if c.part == part], roots, everything)
        for part in PARTS
        if any(c.part == part for c in clips)
    }
