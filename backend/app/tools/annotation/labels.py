"""What one annotator says about one clip: the draft, the edits it takes, and the finished label.

Pure functions over plain JSON values; standard library only, because the tool runs on the host.
A label is only what the person stated. What they did not judge stays null, and an angle that
cannot be computed from their points is null with a reason.

``clip`` is the ``facts.json`` of the prepared clip; a mark names a frame of it, and its time is
that frame's own timestamp, counted from the first frame.

Version 2 also holds who performs the action (``performer``): on a frame, a box around the part of
that person that is seen, or why there is none. It never says who they are. Its definition is in
``tests/evidence/SPEC-003/subject/prompt16-performer-contract.md``.
"""

import copy
import re
from collections.abc import Callable, Iterable
from itertools import pairwise
from typing import Any

from app.tools.annotation.geometry import (
    LANDMARKS,
    METHOD_VERSION,
    METRIC_POINTS,
    Point,
    measure,
    method_of,
)

Json = dict[str, Any]
Moment = tuple[int, int]  # a time and its uncertainty, both in ms

DRAFT_SCHEMA = "arty.annotation_draft"
EXPORT_SCHEMA = "arty.annotation_export"
VERSION = 2
READABLE = (1, VERSION)  # version 1 has no word about the performer
ANNOTATOR = re.compile(r"annotator-[a-z0-9]{1,3}")  # a role, never a name
FIXTURE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
PHASES = ("approach", "preparation", "swing", "follow_through")
ACTIONS = ("not_stated", "one_kick", "no_action", "multiple_actions", "unknown")
SIDES = ("left", "right", "unknown")
NOT_SEEN = ("hidden", "outside", "unknown")  # covered completely, out of the picture, cannot tell
QUESTIONS = ("occluded", "truncated", "overlapped")  # of a performer who is seen
EDGES = ("left", "top", "right", "bottom")
MIN_POINT_ERROR = 0.5  # display pixels: a click cannot say more than its own pixel
ROUNDING_PX = 1e-6  # a share of the picture times its size may miss a whole pixel by a last bit
MAX_NOTE = 1000
PERFORMER_METHOD_VERSION = 1  # of the marks: what a box is around and what the questions ask
SUGGEST_EVERY_MS = 500
SUGGEST_AT_LEAST, SUGGEST_AT_MOST = 5, 12
NOT_LABELLED = "No human annotation yet; model outputs on it are never ground truth."
ONE_PERSON = "Labelled by one annotator; not compared with a second one, not reviewed by a coach."
ACTION_LIMITS = {
    "multiple_actions": "Several actions, so the phases are not labelled.",
    "unknown": "The annotator could not tell the action.",
}
CONTACT_AFTER_SWING = "contact_after_swing"
AFTER_LIMIT = (
    "The contact is marked clearly after the swing; the annotator's note is in the export."
)

# Every code the page has to put into words.
EDIT_ERRORS = (
    "unknown_edit",
    "invalid_frame",
    "frame_without_time",
    "invalid_uncertainty",
    "unknown_landmark",
    "outside_picture",
    "invalid_value",
    "nothing_there",
    "box_too_small",
)
PROBLEMS = (
    "action_not_stated",
    "marks_without_one_kick",
    "phase_without_boundary",
    "phase_overlap",
    "contact_before_swing",
    "contact_without_swing",
    CONTACT_AFTER_SWING,
    "performer_question_open",
    "performer_truncated_inside",
    "nothing_labelled",
)
NO_ANGLE = ("landmark_not_visible", "point_missing", "points_coincide")


class LabelError(ValueError):
    """An edit or a file that cannot be taken; ``code`` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def new_draft(clip: Json, annotator: str) -> Json:
    if not ANNOTATOR.fullmatch(annotator):
        raise LabelError("annotator_id")
    return {
        "schema_name": DRAFT_SCHEMA,
        "schema_version": VERSION,
        "fixture_id": clip["fixture_id"],
        "video_sha256": clip["video_sha256"],
        "annotator": annotator,
        "action": "not_stated",
        "phases": {p: {"state": "unlabelled", "start": None, "end": None} for p in PHASES},
        "contact": {"state": "unlabelled", "mark": None},
        "deepest_knee_bend": None,
        "kicking_side": None,
        "occlusions": [],
        "points": {},
        "performer": {},
        "note": "",
    }


def time_of(clip: Json, frame: int) -> int | None:
    return clip["frames"][frame]["pts_ms"]


def frame_interval(clip: Json, frame: int) -> int:
    """The longer of the gaps to the timed frames around ``frame``: the least a mark can be off."""
    times = [f["pts_ms"] for f in clip["frames"] if f["pts_ms"] is not None]
    here = time_of(clip, frame)
    return max((b - a for a, b in pairwise(times) if here in (a, b)), default=1)


def suggested_frames(clip: Json) -> list[int]:
    """The frames every annotator is asked to mark the performer on, from the times of the clip
    alone: evenly spaced from its first to its last timed frame, one per ``SUGGEST_EVERY_MS``
    within the two limits, for each the nearest timed frame (the earlier of two). A gap in the
    times can make them fewer; a clip with no more timed frames than that suggests them all."""
    timed = [(f["pts_ms"], f["index"]) for f in clip["frames"] if f["pts_ms"] is not None]
    if not timed:
        return []
    first, length = timed[0][0], timed[-1][0] - timed[0][0]
    count = min(max(length // SUGGEST_EVERY_MS + 1, SUGGEST_AT_LEAST), SUGGEST_AT_MOST)
    if len(timed) <= count:
        return [index for _, index in timed]
    steps = count - 1  # whole numbers only, so that every machine finds the same frames
    nearest = (
        min(timed, key=lambda frame: abs((frame[0] - first) * steps - step * length))
        for step in range(count)
    )
    return sorted({index for _, index in nearest})


def _frame(clip: Json, value: Any) -> int:
    if type(value) is not int or not 0 <= value < len(clip["frames"]):
        raise LabelError("invalid_frame")
    if time_of(clip, value) is None:
        raise LabelError("frame_without_time")
    return value


def _number(value: Any, low: float, high: float, code: str) -> float:
    if type(value) not in (int, float) or not low <= value <= high:  # NaN is not within either
        raise LabelError(code)
    return value


def _one_of(value: Any, allowed: Iterable[Any], code: str = "invalid_value") -> Any:
    if not isinstance(value, str) or value not in allowed:
        raise LabelError(code)
    return value


def _mark(clip: Json, edit: Json) -> Json:
    """A frame and how far off it may be; never less than the distance to the next frame."""
    frame = _frame(clip, edit.get("frame"))
    least = frame_interval(clip, frame)
    given = edit.get("uncertainty_ms")
    if given is None:
        given = least
    longest = max(least, clip["duration_ms"])
    if type(given) is not int or not least <= given <= longest:
        raise LabelError("invalid_uncertainty")
    return {"frame": frame, "uncertainty_ms": given}


def _place_point(draft: Json, clip: Json, edit: Json) -> None:
    frame = _frame(clip, edit.get("frame"))
    name = _one_of(edit.get("landmark"), LANDMARKS, "unknown_landmark")
    spot = {axis: _number(edit.get(axis), 0, 1, "outside_picture") for axis in ("x", "y")}
    size = max(clip["width"], clip["height"])
    error = _number(edit.get("uncertainty_px"), MIN_POINT_ERROR, size, "invalid_uncertainty")
    draft["points"].setdefault(str(frame), {})[name] = {**spot, "uncertainty_px": error}


def _mark_not_visible(draft: Json, clip: Json, edit: Json) -> None:
    frame = _frame(clip, edit.get("frame"))
    name = _one_of(edit.get("landmark"), LANDMARKS, "unknown_landmark")
    draft["points"].setdefault(str(frame), {})[name] = {"not_visible": True}


def _remove_point(draft: Json, clip: Json, edit: Json) -> None:
    key = str(_frame(clip, edit.get("frame")))
    name = _one_of(edit.get("landmark"), LANDMARKS, "unknown_landmark")
    if name not in draft["points"].get(key, {}):
        raise LabelError("nothing_there")
    del draft["points"][key][name]
    if not draft["points"][key]:
        del draft["points"][key]


def _set_phase(draft: Json, _clip: Json, edit: Json) -> None:
    """Not judged, looked at without an answer, or confirmed absent. Marks make it ``marked``."""
    phase = _one_of(edit.get("phase"), PHASES)
    state = _one_of(edit.get("state"), ("unlabelled", "unknown", "absent"))
    draft["phases"][phase] = {"state": state, "start": None, "end": None}


def _set_boundary(draft: Json, clip: Json, edit: Json) -> None:
    phase = draft["phases"][_one_of(edit.get("phase"), PHASES)]
    end = _one_of(edit.get("boundary"), ("start", "end"))
    phase[end], phase["state"] = _mark(clip, edit), "marked"


def _clear_boundary(draft: Json, _clip: Json, edit: Json) -> None:
    phase = draft["phases"][_one_of(edit.get("phase"), PHASES)]
    end = _one_of(edit.get("boundary"), ("start", "end"))
    if phase[end] is None:
        raise LabelError("nothing_there")
    phase[end] = None
    if phase["start"] is None and phase["end"] is None:
        phase["state"] = "unlabelled"


def _set_contact(draft: Json, clip: Json, edit: Json) -> None:
    state = _one_of(edit.get("state"), ("unlabelled", "marked", "not_visible"))
    mark = _mark(clip, edit) if state == "marked" else None
    draft["contact"] = {"state": state, "mark": mark}


def _set_deepest(draft: Json, clip: Json, edit: Json) -> None:
    draft["deepest_knee_bend"] = None if edit.get("frame") is None else _mark(clip, edit)


def _set_action(draft: Json, _clip: Json, edit: Json) -> None:
    draft["action"] = _one_of(edit.get("value"), ACTIONS)


def _set_side(draft: Json, _clip: Json, edit: Json) -> None:
    value = edit.get("value")
    draft["kicking_side"] = None if value is None else _one_of(value, SIDES)


def _add_occlusion(draft: Json, clip: Json, edit: Json) -> None:
    first, last = _frame(clip, edit.get("first")), _frame(clip, edit.get("last"))
    if first > last or any(first <= b and a <= last for a, b in draft["occlusions"]):
        raise LabelError("invalid_value")
    draft["occlusions"] = sorted([*draft["occlusions"], [first, last]])


def _remove_occlusion(draft: Json, _clip: Json, edit: Json) -> None:
    spans = [edit.get("first"), edit.get("last")]
    if spans not in draft["occlusions"]:
        raise LabelError("nothing_there")
    draft["occlusions"].remove(spans)


def _set_performer(draft: Json, clip: Json, edit: Json) -> None:
    key = str(_frame(clip, edit.get("frame")))
    draft["performer"][key] = {"state": _one_of(edit.get("state"), NOT_SEEN)}


def _set_performer_box(draft: Json, clip: Json, edit: Json) -> None:
    """Around what is seen of them. Drawn again, it keeps the answers given about this frame."""
    key = str(_frame(clip, edit.get("frame")))
    box = {edge: _number(edit.get(edge), 0, 1, "outside_picture") for edge in EDGES}
    if box["left"] > box["right"] or box["top"] > box["bottom"]:
        raise LabelError("invalid_value")
    size = (
        (box["right"] - box["left"]) * clip["width"],
        (box["bottom"] - box["top"]) * clip["height"],
    )
    if min(size) < 1 - ROUNDING_PX:
        raise LabelError("box_too_small")
    longest = max(clip["width"], clip["height"])
    error = _number(edit.get("uncertainty_px"), MIN_POINT_ERROR, longest, "invalid_uncertainty")
    before = draft["performer"].get(key, {})
    draft["performer"][key] = {
        "state": "visible",
        "box": box,
        "uncertainty_px": error,
        **{question: before.get(question) for question in QUESTIONS},
    }


def _answer_performer(draft: Json, clip: Json, edit: Json) -> None:
    mark = draft["performer"].get(str(_frame(clip, edit.get("frame"))))
    question, value = _one_of(edit.get("question"), QUESTIONS), edit.get("value")
    if type(value) is not bool:
        raise LabelError("invalid_value")
    if mark is None or mark["state"] != "visible":
        raise LabelError("nothing_there")
    mark[question] = value


def _remove_performer(draft: Json, clip: Json, edit: Json) -> None:
    if draft["performer"].pop(str(_frame(clip, edit.get("frame"))), None) is None:
        raise LabelError("nothing_there")


def _set_note(draft: Json, _clip: Json, edit: Json) -> None:
    text = edit.get("text")
    if not isinstance(text, str) or len(text) > MAX_NOTE:
        raise LabelError("invalid_value")
    draft["note"] = text


EDITS: dict[str, Callable[[Json, Json, Json], None]] = {
    "place_point": _place_point,
    "mark_not_visible": _mark_not_visible,
    "remove_point": _remove_point,
    "set_phase": _set_phase,
    "set_boundary": _set_boundary,
    "clear_boundary": _clear_boundary,
    "set_contact": _set_contact,
    "set_deepest_knee_bend": _set_deepest,
    "set_action": _set_action,
    "set_kicking_side": _set_side,
    "add_occlusion": _add_occlusion,
    "remove_occlusion": _remove_occlusion,
    "set_performer": _set_performer,
    "set_performer_box": _set_performer_box,
    "answer_performer": _answer_performer,
    "remove_performer": _remove_performer,
    "set_note": _set_note,
}


def apply(draft: Json, clip: Json, edit: Json) -> Json:
    """The draft after one edit; the one given stays as it was."""
    change = EDITS.get(str(edit.get("type")))
    if change is None:
        raise LabelError("unknown_edit")
    changed = copy.deepcopy(draft)
    change(changed, clip, edit)
    return changed


def edits_of(draft: Json) -> Iterable[Json]:
    """The edits that make this draft out of a new one."""
    yield {"type": "set_action", "value": draft["action"]}
    yield {"type": "set_kicking_side", "value": draft["kicking_side"]}
    yield {"type": "set_note", "text": draft["note"]}
    contact = draft["contact"]
    yield {"type": "set_contact", "state": contact["state"], **(contact["mark"] or {})}
    yield {"type": "set_deepest_knee_bend", **(draft["deepest_knee_bend"] or {})}
    for phase, said in draft["phases"].items():
        if said["state"] != "marked":
            yield {"type": "set_phase", "phase": phase, "state": said["state"]}
        for end in ("start", "end"):
            if said[end] is not None:
                yield {"type": "set_boundary", "phase": phase, "boundary": end, **said[end]}
    for first, last in draft["occlusions"]:
        yield {"type": "add_occlusion", "first": first, "last": last}
    for frame, landmarks in draft["points"].items():
        for name, spot in landmarks.items():
            what = "mark_not_visible" if "not_visible" in spot else "place_point"
            yield {"type": what, "frame": int(frame), "landmark": name, **spot}
    for frame, mark in draft["performer"].items():
        here = {"frame": int(frame)}
        if mark["state"] != "visible":
            yield {"type": "set_performer", **here, "state": mark["state"]}
            continue
        error = {"uncertainty_px": mark["uncertainty_px"]}
        yield {"type": "set_performer_box", **here, **mark["box"], **error}
        for question in QUESTIONS:
            if mark[question] is not None:
                value = mark[question]
                yield {"type": "answer_performer", **here, "question": question, "value": value}


def _as_version_2(draft: Json) -> Json:
    """A draft of version 1 says nothing about the performer; the rest is the same."""
    if type(draft["schema_version"]) is not int or draft["schema_version"] != 1:
        return draft
    if "performer" in draft:
        raise LabelError("draft_invalid")
    return draft | {"schema_version": VERSION, "performer": {}}


def read_draft(value: Any, clip: Json, annotator: str) -> Json:
    """A saved draft, taken only if it is of this clip and person and could have been made by
    edits: replaying its content has to give the same draft. Version 1 comes back as version 2."""
    fresh = new_draft(clip, annotator)
    try:
        for key in ("fixture_id", "video_sha256", "annotator"):
            if value[key] != fresh[key]:
                raise LabelError("draft_of_another_clip")
        value = _as_version_2(value)
        for edit in edits_of(value):
            fresh = apply(fresh, clip, edit)
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        code = error.code if isinstance(error, LabelError) else "draft_invalid"
        raise LabelError(code if code == "draft_of_another_clip" else "draft_invalid") from error
    if fresh != value:
        raise LabelError("draft_invalid")
    return fresh


def angles(draft: Json, clip: Json) -> list[Json]:
    """Every angle the points speak about: a value with its uncertainty, or null with a reason."""
    width, height = clip["width"], clip["height"]
    found: list[Json] = []
    for key in sorted(draft["points"], key=int):
        placed = draft["points"][key]
        spots = {
            name: Point(p["x"] * width, p["y"] * height, p["uncertainty_px"])
            for name, p in placed.items()
            if "not_visible" not in p
        }
        for metric, needed in METRIC_POINTS.items():
            if not any(name in placed for name in needed):
                continue
            value = reason = None
            if any("not_visible" in placed.get(name, {}) for name in needed):
                reason = "landmark_not_visible"
            elif any(name not in placed for name in needed):
                reason = "point_missing"
            else:
                value = measure(metric, spots)
                reason = "points_coincide" if value is None else None
            found.append(
                {
                    "metric_id": metric,
                    "method": method_of(metric),
                    "method_version": METHOD_VERSION,
                    "frame_index": int(key),
                    "time_ms": time_of(clip, int(key)),
                    "degrees": None if value is None else value[0],
                    "uncertainty_degrees": None if value is None else value[1],
                    "reason": reason,
                }
            )
    return found


def _says_something(draft: Json, clip: Json) -> bool:
    judged = any(p["state"] in ("marked", "absent") for p in draft["phases"].values())
    side = draft["kicking_side"] in ("left", "right")
    measured = any(a["degrees"] is not None for a in angles(draft, clip))
    # "Several kicks" and "cannot tell" are answers too, although the dataset has no field for them.
    stated = draft["action"] in ("no_action", "multiple_actions", "unknown")
    touched = draft["contact"]["state"] == "marked"
    return judged or side or measured or stated or touched or _says_who(draft)


def _says_who(draft: Json) -> bool:
    """``unknown`` answers nothing: marks that all say so are not a label on their own."""
    return any(mark["state"] != "unknown" for mark in draft["performer"].values())


# The marks by which the swing is over, the nearest to its end first: the phases have one order.
CLOSES_THE_SWING = (("swing", "end"), ("follow_through", "start"), ("follow_through", "end"))


def is_clearly_after(contact: Moment | None, closing: Iterable[Moment | None]) -> bool:
    """The whole interval of the contact (time +- uncertainty) lies after the whole interval of the
    first stated mark of ``closing``, given as in ``CLOSES_THE_SWING``. Touching is not after, and
    without a mark nothing is known. Only the annotator's own uncertainties count. No coach approved
    a rule, so this is a sign to look again, not an error."""
    closed = next(filter(None, closing), None)
    if contact is None or closed is None:
        return False
    return contact[0] - contact[1] > closed[0] + closed[1]


def _contact_is_late(draft: Json, clip: Json) -> bool:
    def moment(mark: Json | None) -> Moment | None:
        return (time_of(clip, mark["frame"]) or 0, mark["uncertainty_ms"]) if mark else None

    phases = draft["phases"]
    if phases["swing"]["state"] == "absent":  # then any contact is wrong already
        return False
    closing = (moment(phases[phase][end]) for phase, end in CLOSES_THE_SWING)
    return is_clearly_after(moment(draft["contact"]["mark"]), closing)


def _performer_marks(draft: Json) -> Iterable[tuple[int, Json]]:
    return sorted((int(frame), mark) for frame, mark in draft["performer"].items())


def _is_away_from_every_edge(clip: Json, mark: Json) -> bool:
    """Further than the box may be off, so the picture cannot have cut the person."""
    box, width, height = mark["box"], clip["width"], clip["height"]
    gaps = (box["left"] * width, box["top"] * height)
    gaps += ((1 - box["right"]) * width, (1 - box["bottom"]) * height)
    return min(gaps) > mark["uncertainty_px"] + ROUNDING_PX


def problems(draft: Json, clip: Json) -> list[Json]:
    """Everything that stops the export, each with the place to look at."""
    found: list[Json] = []

    def add(code: str, where: str) -> None:
        found.append({"code": code, "where": where})

    phases, contact, side = draft["phases"], draft["contact"], draft["kicking_side"]
    timed = [p for p in PHASES if phases[p]["state"] != "unlabelled"]
    marks = [
        *(f"phase:{p}" for p in timed),
        *(["contact"] if contact["state"] != "unlabelled" else []),
        *(["kicking_side"] if side is not None else []),
        *(["deepest_knee_bend"] if draft["deepest_knee_bend"] else []),
    ]
    if draft["action"] == "not_stated":
        add("action_not_stated", "action")
    elif draft["action"] != "one_kick":
        for where in marks:
            add("marks_without_one_kick", where)

    last, last_is_end = -1, False
    for phase in PHASES:
        for end in ("start", "end"):
            mark = phases[phase][end]
            if mark is None:
                continue
            now = time_of(clip, mark["frame"]) or 0
            # A phase may start where the one before it ends, not where that one starts.
            if now < last or (now == last and not (end == "start" and last_is_end)):
                add("phase_overlap", f"phase:{phase}")
            last, last_is_end = max(now, last), end == "end"
    swing = phases["swing"]
    if swing["state"] == "absent":
        for where in ("contact", "kicking_side"):
            if where in marks and (contact["mark"] if where == "contact" else side != "unknown"):
                add("contact_without_swing", where)
    if contact["mark"] and swing["start"]:
        start, touch = (time_of(clip, m["frame"]) or 0 for m in (swing["start"], contact["mark"]))
        if touch < start:
            add("contact_before_swing", "contact")
    # Phases that contradict each other say nothing about the contact until they are put right.
    in_order = all(problem["code"] != "phase_overlap" for problem in found)
    if in_order and _contact_is_late(draft, clip) and not draft["note"].strip():
        add(CONTACT_AFTER_SWING, "contact")
    for frame, mark in _performer_marks(draft):  # whatever the action is
        if mark["state"] != "visible":
            continue
        if any(mark[question] is None for question in QUESTIONS):
            add("performer_question_open", f"performer:{frame}")
        if mark["truncated"] and _is_away_from_every_edge(clip, mark):
            add("performer_truncated_inside", f"performer:{frame}")
    if not _says_something(draft, clip):
        add("nothing_labelled", "action")
    return found


def _phase_reference(draft: Json, clip: Json) -> Json | None:
    if draft["action"] == "no_action":  # looked at the whole clip: none of the four is there
        return {"scope": "complete", "labelled_phase_ids": None, "intervals": []}
    judged = [p for p in PHASES if draft["phases"][p]["state"] in ("marked", "absent")]
    if not judged:
        return None
    intervals: list[Json] = []
    for phase in judged:
        start, end = draft["phases"][phase]["start"], draft["phases"][phase]["end"]
        if start or end:
            intervals.append(
                {
                    "phase_id": phase,
                    "start_ms": time_of(clip, start["frame"]) if start else None,
                    "end_ms": time_of(clip, end["frame"]) if end else None,
                    "uncertainty_ms": max(m["uncertainty_ms"] for m in (start, end) if m),
                }
            )
    whole = len(judged) == len(PHASES)
    return {
        "scope": "complete" if whole else "partial",
        "labelled_phase_ids": None if whole else judged,
        "intervals": intervals,
    }


def _performer_reference(draft: Json, clip: Json) -> Json | None:
    if not draft["performer"]:
        return None
    not_seen = dict.fromkeys(("box", "uncertainty_px", *QUESTIONS))
    marks = [
        {"time_ms": time_of(clip, frame), **not_seen, **mark}
        for frame, mark in _performer_marks(draft)
    ]
    return {"method_version": PERFORMER_METHOD_VERSION, "marks": marks}


def _is_said(value: Any) -> bool:
    return value is not None and value != []


def reference(draft: Json, clip: Json) -> Json | None:
    """The labels as ``arty.evaluation_dataset`` holds them; None when it has no field for them."""
    contact = draft["contact"]["mark"]
    said = {
        "phases": _phase_reference(draft, clip),
        "angles": [
            {k: a[k] for k in ("metric_id", "time_ms", "degrees", "uncertainty_degrees")}
            for a in angles(draft, clip)
            if a["degrees"] is not None
        ],
        "contact_ms": time_of(clip, contact["frame"]) if contact else None,
        "contact_uncertainty_ms": contact["uncertainty_ms"] if contact else None,
        "kicking_side": None if draft["kicking_side"] == "unknown" else draft["kicking_side"],
    }
    if not any(map(_is_said, said.values())) and not _says_who(draft):
        return None
    return said | {"performer": _performer_reference(draft, clip)}


def _method(draft: Json, truth: Json | None) -> str:
    if truth and not any(_is_said(said) for part, said in truth.items() if part != "performer"):
        return "manual_boxes"
    return "manual_points" if draft["points"] else "manual_times"


def _where(clip: Json, frame: int) -> Json:
    return {
        "frame_index": frame,
        "time_ms": time_of(clip, frame),
        "source_pts_ms": clip["frames"][frame]["source_pts_ms"],
    }


def _stated(clip: Json, mark: Json | None) -> Json | None:
    if mark is None:
        return None
    return {**_where(clip, mark["frame"]), "uncertainty_ms": mark["uncertainty_ms"]}


def closing_limit(draft: Json, clip: Json) -> str:
    """What the limits say last: something about these labels the dataset has no field for."""
    late = _contact_is_late(draft, clip)
    return AFTER_LIMIT if late else ACTION_LIMITS.get(draft["action"], "")


def _limits(draft: Json, clip: Json, item: Json) -> str:
    about_the_clip = item["limits"].replace(NOT_LABELLED, "").replace(AFTER_LIMIT, "").strip()
    return " ".join(filter(None, (ONE_PERSON, about_the_clip, closing_limit(draft, clip))))


def labels(draft: Json, clip: Json) -> Json:
    """The part of an export the person made; equal labels are one version."""
    phases = _phase_reference(draft, clip)
    return {
        "action": draft["action"],
        "scope": phases["scope"] if phases else None,
        "phases": {
            p: {
                "state": said["state"],
                "start": _stated(clip, said["start"]),
                "end": _stated(clip, said["end"]),
            }
            for p, said in draft["phases"].items()
        },
        "contact": {
            "state": draft["contact"]["state"],
            "mark": _stated(clip, draft["contact"]["mark"]),
        },
        "deepest_knee_bend": _stated(clip, draft["deepest_knee_bend"]),
        "kicking_side": draft["kicking_side"],
        "occlusions": [
            {"first": _where(clip, a), "last": _where(clip, b)} for a, b in draft["occlusions"]
        ],
        "points": [
            {**_where(clip, int(key)), "landmarks": draft["points"][key]}
            for key in sorted(draft["points"], key=int)
        ],
        "angles": angles(draft, clip),
        "performer": [{**_where(clip, frame), **mark} for frame, mark in _performer_marks(draft)],
        "note": draft["note"],
    }


def dataset_file(item: Json) -> Json:
    return {"schema_name": "arty.evaluation_dataset", "schema_version": 3, "items": [item]}


def export(draft: Json, clip: Json, item: Json, version: int) -> Json:
    """The finished ``arty.annotation_export``; ``dataset_item`` is null when the dataset has no
    field for what was said. Refused while ``problems`` lists anything."""
    if problems(draft, clip):
        raise LabelError("not_valid")
    said, truth = labels(draft, clip), reference(draft, clip)
    method = _method(draft, truth)
    labelled = None
    if truth is not None:
        extra = [
            *(["occlusion"] if draft["occlusions"] else []),
            *(["multiple_shots"] if draft["action"] == "multiple_actions" else []),
        ]
        labelled = {
            **item,
            "conditions": [*item["conditions"], *(c for c in extra if c not in item["conditions"])],
            "limits": _limits(draft, clip, item),
            "annotation": {
                "status": "human",
                "method": method,
                "annotator": draft["annotator"],
                "version": str(version),
                "subject": {"fixture_id": clip["fixture_id"], "sha256": clip["video_sha256"]},
                "coordinate_space": "display_normalized",
                "time_origin": "first_frame",
                "reference": truth,
            },
        }
    return {
        "schema_name": EXPORT_SCHEMA,
        "schema_version": VERSION,
        "fixture_id": clip["fixture_id"],
        "video_sha256": clip["video_sha256"],
        "annotator": draft["annotator"],
        "annotation_version": version,
        "status": "human",
        "method": method,
        "coordinate_space": "display_normalized",
        "time_origin": "first_frame",
        "display_width": clip["width"],
        "display_height": clip["height"],
        "rotation_degrees": clip["rotation_degrees"],
        "duration_ms": clip["duration_ms"],
        "source": item["source"],
        "license": item["license"],
        "limits": _limits(draft, clip, item),
        "labels": said,
        "dataset_item": labelled,
    }
