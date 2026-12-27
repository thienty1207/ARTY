"""The labelled evaluation dataset: what a manifest may say, and the metrics it allows.

    python -m app.tools.dataset check MANIFEST
    python -m app.tools.dataset combine ITEM.dataset.json [ITEM.dataset.json ...] --out MANIFEST
    python -m app.tools.dataset evaluate MANIFEST --predictions DIR [--out report.json]

Ground truth only comes from a synthetic generator or a person: a model prediction (the Python
reference included) is never a reference, and a disputed label is kept but not scored. Synthetic,
human and coach labels are reported apart. What has no label is NOT EVALUATED, not zero.

DIR holds ``predictions.json`` (``arty.prediction_set`` v1, written by ``app.tools.pose_spike
--prediction``) and the PoseMotionResult documents it names, nothing else. A prediction belongs to
an item by the checksum of the input it was made from, never by a file name. Without NumPy.

A refusal exits with 2 and says why. The report at ``--out`` is removed first, so the file is there
only when this run wrote it. ``combine`` replaces nothing: its ``--out`` must be a new file.
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.domain import METRICS, PHASE_ORDER, PhaseId, Side
from app.modules.pose.domain import Contract, Float, Int, PoseSequence, Rotation
from app.modules.pose.ports import InputError
from app.tools.annotation.labels import (
    AFTER_LIMIT,
    CLOSES_THE_SWING,
    CONTACT_AFTER_SWING,
    is_clearly_after,
)

SCHEMA = "arty.evaluation_dataset"
PREDICTIONS_FILE = "predictions.json"
ANNOTATIONS = ".annotations"  # ignored by Git, wherever it is
AnnotationStatus = Literal[
    "synthetic", "human", "coach_reviewed", "model_prediction", "unlabeled", "disputed"
]
Method = Literal["generator_formula", "manual_points", "manual_times", "model", "ai_generated"]
MANUAL: tuple[Method, ...] = ("manual_points", "manual_times")
BY_A_MODEL: tuple[Method, ...] = ("model", "ai_generated")
# The statuses that are scored -> their part of the report. The parts are never mixed.
GROUPS: dict[AnnotationStatus, str] = {
    "synthetic": "synthetic",
    "human": "human",
    "coach_reviewed": "coach",
}
Condition = Literal[
    "good_light",
    "low_light",
    "motion_blur",
    "occlusion",
    "out_of_frame",
    "multiple_people",
    "no_people",
    "non_shot_motion",
    "multiple_shots",
    "variable_frame_rate",
    "rotation_metadata",
]
# Categories an accuracy claim would need; the check lists those without a scored item.
NEEDED_CONDITIONS: tuple[Condition, ...] = (
    "good_light",
    "low_light",
    "motion_blur",
    "occlusion",
    "out_of_frame",
    "multiple_people",
    "no_people",
    "non_shot_motion",
    "multiple_shots",
    "variable_frame_rate",
)
CameraView = Literal["side", "front", "rear", "front_diagonal", "rear_diagonal", "unknown"]
# No scraping of social video (Owner's rule): these hosts are refused outright.
BLOCKED_HOSTS = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "x.com")
ANGLE_TOLERANCE = 10.0  # degrees: a given value further than this from the truth counts as wrong
FRAME_MATCH_MS = 1  # a label belongs to a frame; its time may only differ by rounding
USUAL_RATES = (24, 25, 30, 50, 60, 100, 120, 240)
MIN_SHOT_GROUPS = 20  # fewer recorded actions than this describe themselves, not a population

Sha256 = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Name = Annotated[str, Field(min_length=1)]
PlainName = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")]


def _repeats(keys: Iterable[Hashable]) -> bool:
    listed = list(keys)
    return len(set(listed)) != len(listed)


class Source(Contract):
    type: Literal["synthetic_generator", "licensed_download", "owner_recording"]
    description: str
    url: str | None
    author: str | None


class License(Contract):
    name: str
    url: str | None
    redistribution: Literal["allowed", "numbers_only", "not_allowed"]


class PhaseInterval(Contract):
    phase_id: PhaseId
    start_ms: Int | None
    """Null: this boundary is not labelled. At least one of the two is."""
    end_ms: Int | None
    uncertainty_ms: Int


class PhaseReference(Contract):
    scope: Literal["complete", "partial"]
    """Complete: every phase of the clip is listed, so no interval means a confirmed absence."""
    labelled_phase_ids: list[PhaseId] | None
    """Partial only: the phases looked for. One without an interval is confirmed absent."""
    intervals: list[PhaseInterval]

    @model_validator(mode="after")
    def _runs_forward(self) -> Self:
        labelled, listed = self.labelled_phase_ids, [i.phase_id for i in self.intervals]
        if (self.scope == "partial") != bool(labelled) or (labelled is not None and not labelled):
            raise ValueError("phase_scope: a partial list, and only that, names what it covers")
        for ids in (labelled or [], listed):
            if ids != [phase for phase in PHASE_ORDER if phase in ids]:
                raise ValueError("phase_order: each phase is listed once, in the order of a shot")
        if set(listed) - set(self.judged()):
            raise ValueError("phase_scope: an interval of a phase that is not labelled")
        last, last_is_end = -1, False
        for interval in self.intervals:
            start, end = interval.start_ms, interval.end_ms
            if (start is None and end is None) or interval.uncertainty_ms < 0:
                raise ValueError("phase_interval: a boundary and its uncertainty are needed")
            if start is not None:
                # A phase may start where the one before it ends, not where that one starts.
                if start < last or (start == last and not last_is_end):
                    raise ValueError("phase_overlap: phases run forward, one after another")
                last, last_is_end = start, False
            if end is not None:
                if end <= last:
                    raise ValueError("phase_overlap: phases run forward, one after another")
                last, last_is_end = end, True
        return self

    def judged(self) -> list[PhaseId]:
        """The phases this label speaks about."""
        return list(PHASE_ORDER) if self.labelled_phase_ids is None else self.labelled_phase_ids


class AngleReference(Contract):
    metric_id: str
    time_ms: Int
    degrees: Float
    uncertainty_degrees: Float

    @model_validator(mode="after")
    def _the_engine_measures_it(self) -> Self:
        if self.metric_id not in METRICS:
            raise ValueError("unknown_metric: the engine has no such metric")
        _, low, high = METRICS[self.metric_id]
        if not low <= self.degrees <= high or self.uncertainty_degrees < 0:
            raise ValueError(f"value_out_of_range: {self.metric_id}")
        return self


class Reference(Contract):
    phases: PhaseReference | None
    """Null: not labelled. Complete without an interval: confirmed that there is no shot."""
    angles: list[AngleReference]
    contact_ms: Int | None
    contact_uncertainty_ms: Int | None
    kicking_side: Side | None

    @model_validator(mode="after")
    def _agrees_with_itself(self) -> Self:
        if _repeats((a.metric_id, a.time_ms) for a in self.angles):
            raise ValueError("angle_duplicate: one label per metric and time")
        contact, uncertainty = self.contact_ms, self.contact_uncertainty_ms
        if (contact is None) != (uncertainty is None) or (uncertainty or 0) < 0:
            raise ValueError("contact_inconsistent: a contact and its uncertainty come together")
        if self.phases is not None and "swing" in self.phases.judged():
            swing = next((i for i in self.phases.intervals if i.phase_id == "swing"), None)
            if swing is None and (contact is not None or self.kicking_side is not None):
                raise ValueError("contact_inconsistent: no swing, so no contact and no kicking leg")
            start = None if swing is None else swing.start_ms
            if contact is not None and start is not None and contact < start:
                raise ValueError("contact_inconsistent: the contact comes before the swing")
        return self

    def is_empty(self) -> bool:
        said = (self.phases, self.contact_ms, self.kicking_side)
        return not self.angles and all(part is None for part in said)

    def times(self) -> list[int]:
        found = [self.contact_ms, *(a.time_ms for a in self.angles)]
        for interval in self.phases.intervals if self.phases else []:
            found += [interval.start_ms, interval.end_ms]
        return [t for t in found if t is not None]


class Subject(Contract):
    """What the label was made on."""

    fixture_id: Name
    sha256: Sha256


class Annotation(Contract):
    status: AnnotationStatus
    method: Method | None
    annotator: str | None
    """A role or generator name, never a person's name."""
    version: str | None
    subject: Subject | None
    coordinate_space: Literal["display_normalized"] | None
    time_origin: Literal["first_frame"] | None
    reference: Reference | None


class Item(Contract):
    fixture_id: Name
    media: Literal["video", "pose_document"]
    """What ``sha256`` is the checksum of: the video file, or ``pose_checksum`` of a pose."""
    sha256: Sha256
    shot_group: Name
    """One recorded action: its cuts, re-encodes and mirrored, rotated, slowed or looped copies."""
    split: Literal["tuning", "holdout", "unassigned"]
    source: Source
    license: License
    width: Int
    """Of the upright picture, after ``rotation_degrees``."""
    height: Int
    coordinate_space: Literal["display_normalized"]
    time_origin: Literal["first_frame"]
    """Every time is in ms from the first frame."""
    fps: Float | None
    timing: Literal["constant", "variable"]
    rotation_degrees: Rotation
    duration_ms: Int
    """The time of the last frame."""
    sport: Literal["football", "australian_rules", "synthetic", "none"]
    skill: Literal["shooting_basic", "punt_kick", "walking", "standing", "none"]
    dominant_foot: Literal["left", "right", "unknown"]
    camera_view: CameraView
    conditions: list[Condition]
    annotation: Annotation
    limits: str

    @model_validator(mode="after")
    def _is_coherent(self) -> Self:
        rate_fits = self.fps is None or self.fps > 0
        if min(self.width, self.height) <= 0 or self.duration_ms < 0 or not rate_fits:
            raise ValueError("invalid_dimensions: sizes and rates are positive")
        host = (urlsplit(self.source.url or "").hostname or "").lower()
        if any(host == blocked or host.endswith(f".{blocked}") for blocked in BLOCKED_HOSTS):
            raise ValueError(f"social video is not a source: {host}")
        if self.source.type == "licensed_download" and not self.license.url:
            raise ValueError("a downloaded file needs its licence URL")
        problem = label_problem(self)
        if problem is not None:
            raise ValueError(problem)
        reference = self.annotation.reference
        if reference and not all(0 <= t <= self.duration_ms for t in reference.times()):
            raise ValueError("label_outside_clip: a label lies outside the clip")
        return self


def label_problem(item: Item) -> str | None:
    """Why this label may not stand on this item. The manifest and the evaluator both ask."""
    note = item.annotation
    synthetic = (
        note.status == "synthetic",
        note.method == "generator_formula",
        item.source.type == "synthetic_generator",
        item.media == "pose_document",
    )
    if any(synthetic) and not all(synthetic):
        return "synthetic_mismatch: generator, pose document, formula and status go together"
    made = (note.method, note.subject, note.coordinate_space, note.time_origin)
    if note.status == "unlabeled":
        said = (*made, note.annotator, note.version, note.reference)
        if any(part is not None for part in said):
            return "label_inconsistent: unlabeled carries no label"
        return None
    if None in made or not note.annotator or not note.version:
        return f"label_incomplete: {note.status} says who made it, how, and on what"
    if note.subject != Subject(fixture_id=item.fixture_id, sha256=item.sha256):
        return "label_of_another_file: the label was not made on this item"
    if (note.coordinate_space, note.time_origin) != (item.coordinate_space, item.time_origin):
        return "label_space_mismatch: the label counts from another origin"
    if note.status == "model_prediction":
        if note.method not in BY_A_MODEL or note.reference is not None:
            return "label_inconsistent: model_prediction carries no ground truth"
        return None
    if note.status in ("human", "coach_reviewed") and note.method not in MANUAL:
        return f"label_from_a_model: {note.status} needs a manual method"
    if note.reference is None or note.reference.is_empty():
        return f"label_incomplete: {note.status} needs a reference"
    if note.method == "manual_times" and note.reference.angles:
        return "label_inconsistent: an angle needs marked points, not only times"
    return None


class Dataset(Contract):
    schema_name: Literal["arty.evaluation_dataset"]
    schema_version: Literal[2]
    items: list[Item]

    @model_validator(mode="after")
    def _items_are_apart(self) -> Self:
        if _repeats(item.fixture_id for item in self.items):
            raise ValueError("fixture ids must be unique")
        splits: dict[str, set[str]] = {}
        files: dict[str, str] = {}
        for item in self.items:
            splits.setdefault(item.shot_group, set()).add(item.split)
            if files.setdefault(item.sha256, item.shot_group) != item.shot_group:
                raise ValueError("shot_group_mismatch: one file is one recorded action")
        for group, used in splits.items():
            if {"tuning", "holdout"} <= used:
                raise ValueError(f"split_leak: {group} is in tuning and in holdout")
        if len(files) != len(self.items):
            raise ValueError("media_duplicate: one file is one item, or it counts twice")
        return self


class PredictionEntry(Contract):
    fixture_id: Name
    input_sha256: Sha256
    """Of the input the prediction was made from, as the producer read it."""
    result_file: PlainName
    result_sha256: Sha256
    clip_id: Name

    @model_validator(mode="after")
    def _names_a_result(self) -> Self:
        if self.result_file.casefold() == PREDICTIONS_FILE:
            raise ValueError("result_file: the list is not a result")
        return self


class PredictionSet(Contract):
    schema_name: Literal["arty.prediction_set"]
    schema_version: Literal[1]
    entries: list[PredictionEntry]

    @model_validator(mode="after")
    def _one_prediction_each(self) -> Self:
        if _repeats(e.fixture_id for e in self.entries):
            raise ValueError("prediction_duplicate: a fixture has one prediction")
        if _repeats((e.result_file, e.clip_id) for e in self.entries):
            raise ValueError("prediction_reused: a clip is the prediction of one fixture")
        return self


@dataclass(frozen=True)
class Prediction:
    input_sha256: str
    clip: ClipAnalysis


def schema() -> dict[str, Any]:
    return Dataset.model_json_schema()


def load(path: Path) -> Dataset:
    return Dataset.model_validate_json(path.read_bytes())


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, list | tuple):
        return [_rounded(v) for v in value]  # pyright: ignore[reportUnknownVariableType]
    return value


def pose_checksum(pose: PoseSequence) -> str:
    """The ``sha256`` of a ``pose_document`` item. Floats have 6 decimals, so that it does not
    depend on the last bit of a platform."""
    document = json.dumps(_rounded(pose.model_dump(mode="json")), sort_keys=True)
    return hashlib.sha256(document.encode()).hexdigest()


def read_prediction_set(folder: Path) -> PredictionSet | None:
    path = folder / PREDICTIONS_FILE
    return PredictionSet.model_validate_json(path.read_bytes()) if path.is_file() else None


def with_result(
    known: PredictionSet | None,
    result_file: str,
    content: bytes,
    clips: Mapping[str, Mapping[str, str]],
) -> PredictionSet:
    """``known`` after ``result_file`` was written with ``content``. ``clips`` maps the clip id to
    the ``fixture_id`` and ``input_sha256`` it answers. What the file said before is replaced; a
    fixture that another file already answers is refused."""
    kept = [e for e in known.entries if e.result_file != result_file] if known else []
    digest = hashlib.sha256(content).hexdigest()
    new = [
        PredictionEntry(
            fixture_id=facts["fixture_id"],
            input_sha256=facts["input_sha256"],
            result_file=result_file,
            result_sha256=digest,
            clip_id=clip_id,
        )
        for clip_id, facts in clips.items()
    ]
    return PredictionSet(schema_name="arty.prediction_set", schema_version=1, entries=kept + new)


def load_predictions(folder: Path) -> dict[str, Prediction]:
    """The clips ``predictions.json`` names. A missing, changed or extra file is an error."""
    listed = read_prediction_set(folder)
    if listed is None:
        raise ValueError(f"prediction_set_missing: no {PREDICTIONS_FILE}")
    names = {entry.result_file for entry in listed.entries}
    found = {path.name for path in folder.iterdir()} - {PREDICTIONS_FILE}
    if found != names:
        raise ValueError(
            f"prediction_files: missing {sorted(names - found)}, not listed {sorted(found - names)}"
        )
    predictions: dict[str, Prediction] = {}
    for entry in listed.entries:
        content = (folder / entry.result_file).read_bytes()
        if hashlib.sha256(content).hexdigest() != entry.result_sha256:
            raise ValueError(
                f"result_checksum: {entry.result_file} is not the file that was listed"
            )
        clips = PoseMotionResult.model_validate_json(content).clips
        clip = next((c for c in clips if c.pose.clip_id == entry.clip_id), None)
        if clip is None:
            raise ValueError(f"clip_missing: {entry.result_file} has no clip {entry.clip_id}")
        predictions[entry.fixture_id] = Prediction(entry.input_sha256, clip)
    return predictions


def check_prediction(item: Item, prediction: Prediction) -> None:
    """The prediction was made from this item's input, and what it states agrees with the item."""
    pose, where = prediction.clip.pose, item.fixture_id
    if prediction.input_sha256 != item.sha256:
        raise ValueError(f"input_checksum: {where}, the prediction is of another input")
    if (pose.source == "fake") != (item.media == "pose_document"):
        raise ValueError(f"media_mismatch: {where}, a {pose.source} pose and a {item.media}")
    if item.media == "pose_document" and pose_checksum(pose) != item.sha256:
        raise ValueError(f"input_checksum: {where}, the prediction holds another pose")
    if (pose.display_width, pose.display_height) != (item.width, item.height):
        raise ValueError(f"size_mismatch: {where}")
    if pose.decoder.rotation_degrees != item.rotation_degrees:
        raise ValueError(f"rotation_mismatch: {where}")
    times = [f.pts_ms for f in pose.frames if f.pts_ms is not None]
    last_gap = times[-1] - times[-2] if len(times) > 1 else 0
    if abs(pose.duration_ms - item.duration_ms) > last_gap:
        raise ValueError(f"duration_mismatch: {where}")


def _contact_is_late(said: Reference) -> bool:
    if said.contact_ms is None or said.contact_uncertainty_ms is None or said.phases is None:
        return False
    marks = {
        (i.phase_id, end): (time, i.uncertainty_ms)
        for i in said.phases.intervals
        for end, time in (("start", i.start_ms), ("end", i.end_ms))
        if time is not None
    }
    contact = (said.contact_ms, said.contact_uncertainty_ms)
    return is_clearly_after(contact, (marks.get(mark) for mark in CLOSES_THE_SWING))


def review(dataset: Dataset) -> list[dict[str, str]]:
    """Labels a person should look at again. A sign, not a refusal: they are scored like any other.
    An interval has one uncertainty, the wider of its two ends, so a contact that was late for the
    annotator may not be by these numbers; then the limits of the item still say so."""
    return [
        {"fixture_id": item.fixture_id, "code": CONTACT_AFTER_SWING}
        for item in dataset.items
        if (said := item.annotation.reference) is not None
        and (_contact_is_late(said) or AFTER_LIMIT in item.limits)
    ]


def inventory(dataset: Dataset) -> dict[str, Any]:
    """What the dataset can and cannot support."""
    items = dataset.items

    def count(values: Sequence[str]) -> dict[str, int]:
        return {value: values.count(value) for value in sorted(set(values))}

    scored = [i for i in items if i.annotation.status in GROUPS]
    real = [i for i in items if i.media == "video"]
    by_people = [i for i in real if i.annotation.status in ("human", "coach_reviewed")]
    covered = {c for i in by_people for c in i.conditions}
    anywhere = {c for i in scored for c in i.conditions}
    return {
        "items": len(items),
        "by_status": count([i.annotation.status for i in items]),
        "by_split": count([i.split for i in items]),
        "synthetic": len(items) - len(real),
        "licensed_or_owned_video": len(real),
        "football_video": sum(i.sport == "football" for i in real),
        "video_shot_groups": len({i.shot_group for i in real}),
        "video_labelled_by_people": len(by_people),
        "video_shot_groups_labelled_by_people": len({i.shot_group for i in by_people}),
        "video_coach_reviewed": sum(i.annotation.status == "coach_reviewed" for i in real),
        "conditions_without_labelled_video": [c for c in NEEDED_CONDITIONS if c not in covered],
        "conditions_without_any_labelled_item": [c for c in NEEDED_CONDITIONS if c not in anywhere],
        "views_without_labelled_video": [
            view
            for view in ("side", "front_diagonal", "rear_diagonal")
            if not any(i.camera_view == view for i in by_people)
        ],
        "review": review(dataset),
    }


def _spread(values: Sequence[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "mae": None, "median": None, "p90": None, "p95": None, "max": None}
    ordered = sorted(values)

    def at(share: float) -> float:
        position = share * (len(ordered) - 1)
        low = int(position)
        high = min(low + 1, len(ordered) - 1)
        return ordered[low] + (ordered[high] - ordered[low]) * (position - low)

    return {
        "count": len(ordered),
        "mae": round(sum(ordered) / len(ordered), 3),
        "median": round(at(0.5), 3),
        "p90": round(at(0.9), 3),
        "p95": round(at(0.95), 3),
        "max": round(ordered[-1], 3),
    }


def _rate(numerator: int, denominator: int) -> dict[str, float | int | None]:
    share = round(numerator / denominator, 4) if denominator else None
    return {"numerator": numerator, "denominator": denominator, "rate": share}


SideAnswer = Literal["correct", "wrong", "unknown", "given_by_user"]


@dataclass(frozen=True)
class _Score:
    """The counts of one clip; every number of the report is a sum over these."""

    item: Item
    clip: ClipAnalysis
    angle_errors: list[float]
    angles_wrong: int
    angles_unknown: int
    angles_without_frame: int
    boundary_errors_ms: list[float]
    boundaries_from_user_mark: int
    phases_labelled: int
    phases_missed: int
    phases_judged: int
    phases_absent: int
    phases_extra: int
    phases_not_judged: int
    side: SideAnswer | None

    def compared(self) -> bool:
        """Whether an answer of the engine met a label at all."""
        side = self.side is not None and self.side != "given_by_user"
        return bool(self.angle_errors or self.angles_unknown or self.phases_judged) or side


def _side(expected: Side | None, clip: ClipAnalysis) -> SideAnswer | None:
    found = clip.motion.kicking_side
    if expected is None:
        return None
    if found.source == "user_dominant_foot":  # an input that comes back is not an answer
        return "given_by_user"
    if found.side is None:
        return "unknown"
    return "correct" if found.side == expected else "wrong"


def _score(item: Item, clip: ClipAnalysis) -> _Score:
    reference = item.annotation.reference
    assert reference is not None  # noqa: S101 - label_problem has refused it
    frames = [(f.pts_ms, f.index) for f in clip.pose.frames if f.pts_ms is not None]
    series = {s.metric_id: s.values for s in clip.motion.series}
    errors: list[float] = []
    wrong = unknown = without_frame = 0
    for angle in reference.angles:
        off, frame = min(((abs(t - angle.time_ms), i) for t, i in frames), default=(None, 0))
        if off is None or off > FRAME_MATCH_MS:
            without_frame += 1
            continue
        values = series.get(angle.metric_id)
        value = None if values is None else values[frame]
        if value is None:
            unknown += 1
            continue
        apart = abs(value - angle.degrees)
        error = min(apart, 360 - apart)  # a directed angle: -179 and 179 are 2 degrees apart
        errors.append(error)
        wrong += error > max(ANGLE_TOLERANCE, angle.uncertainty_degrees)

    observed = {p.phase_id: p for p in clip.motion.phases if p.status == "observed"}
    intervals = reference.phases.intervals if reference.phases else []
    judged = set(reference.phases.judged()) if reference.phases else set[PhaseId]()
    absent = judged - {interval.phase_id for interval in intervals}
    boundary: list[float] = []
    from_mark = missed = 0
    for interval in intervals:
        found = observed.get(interval.phase_id)
        if found is None:
            missed += 1
            continue
        for truth, got, event in (
            (interval.start_ms, found.start_pts_ms, found.start_event),
            (interval.end_ms, found.end_pts_ms, found.end_event),
        ):
            if truth is None or got is None:
                continue
            if event == "user_contact_mark":
                from_mark += 1
            else:
                boundary.append(abs(got - truth))
    return _Score(
        item=item,
        clip=clip,
        angle_errors=errors,
        angles_wrong=wrong,
        angles_unknown=unknown,
        angles_without_frame=without_frame,
        boundary_errors_ms=boundary,
        boundaries_from_user_mark=from_mark,
        phases_labelled=len(intervals),
        phases_missed=missed,
        phases_judged=len(judged),
        phases_absent=len(absent),
        phases_extra=len(absent & set(observed)),
        phases_not_judged=len(set(observed) - judged),
        side=_side(reference.kicking_side, clip),
    )


def _combine(scores: Sequence[_Score]) -> dict[str, Any]:
    def total(count: Callable[[_Score], int]) -> int:
        return sum(count(s) for s in scores)

    errors = [e for s in scores for e in s.angle_errors]
    per_clip = [s for s in scores if s.angle_errors]
    groups = len({s.item.shot_group for s in scores})
    unknown = total(lambda s: s.angles_unknown)
    without_frame = total(lambda s: s.angles_without_frame)
    judged = total(lambda s: s.phases_judged)
    observations = [o for s in scores for o in s.clip.motion.observations]
    measured = sum(o.validity == "measured" for o in observations)
    sides = [s.side for s in scores if s.side is not None]
    contacts = [
        s for s in scores if (r := s.item.annotation.reference) and r.contact_ms is not None
    ]
    answers: tuple[SideAnswer, ...] = ("correct", "wrong", "unknown", "given_by_user")
    return {
        "items": len(scores),
        "shot_groups": groups,
        "note": f"fewer than {MIN_SHOT_GROUPS} shot groups: these numbers describe these clips only"
        if groups < MIN_SHOT_GROUPS
        else None,
        "angle_labels": {
            "total": len(errors) + unknown + without_frame,
            "measured": len(errors),
            "unknown": unknown,
            "without_frame": without_frame,
        },
        "angle_error_degrees": _spread(errors),
        # The spread of one mean error per clip, so that a long clip does not outweigh a short one.
        "angle_error_degrees_per_clip": {
            **_spread([sum(s.angle_errors) / len(s.angle_errors) for s in per_clip]),
            "shot_groups": len({s.item.shot_group for s in per_clip}),
        },
        "false_acceptance": _rate(total(lambda s: s.angles_wrong), len(errors)),
        "false_rejection": _rate(unknown, len(errors) + unknown),
        "phase_boundary_error_ms": _spread([e for s in scores for e in s.boundary_errors_ms]),
        "phase_boundaries_from_user_mark": total(lambda s: s.boundaries_from_user_mark),
        "phases_missed": _rate(
            total(lambda s: s.phases_missed), total(lambda s: s.phases_labelled)
        ),
        # Of the phases confirmed absent, those the engine observed.
        "phases_that_should_not_exist": _rate(
            total(lambda s: s.phases_extra), total(lambda s: s.phases_absent)
        )
        if judged
        else "not judged",
        "phases_observed_without_label": total(lambda s: s.phases_not_judged),
        "kicking_side": {"labels": len(sides), **{a: sides.count(a) for a in answers}},
        "contact": {
            "labels": len(contacts),
            "marked_by_user": sum(s.clip.motion.contact.status == "user_marked" for s in contacts),
            "score": None,
            "reason": "the engine does not predict contact; a user's mark is an input",
        },
        "subject": {
            "labels": 0,
            "wrong_person_accepted": None,
            "reason": "no label says which person in the picture is meant (P14-22)",
        },
        "pose_coverage": _rate(
            total(lambda s: s.clip.pose.coverage.frames_with_one_pose),
            total(lambda s: s.clip.pose.coverage.frames_decoded),
        ),
        "observations_measured": _rate(measured, len(observations)),
        "observations_unknown": _rate(len(observations) - measured, len(observations)),
    }


def orientation(width: int, height: int) -> str:
    """Of the picture as it is shown: the sizes of an item are the upright ones."""
    return "square" if width == height else "landscape" if width > height else "portrait"


def _frame_rate(item: Item) -> str:
    """29.97 and 30 are one kind of recording, and times in whole milliseconds blur the rate."""
    if item.timing == "variable":
        return "variable"
    if item.fps is None:
        return "not_stated"
    fps = item.fps
    usual = min(USUAL_RATES, key=lambda rate: abs(rate - fps))
    return str(usual if abs(usual - fps) <= usual * 0.02 else round(fps))


def _by(scores: Sequence[_Score], kind: Callable[[Item], str]) -> dict[str, Any]:
    kinds = sorted({kind(s.item) for s in scores})
    return {k: _combine([s for s in scores if kind(s.item) == k]) for k in kinds}


def _producer(clip: ClipAnalysis) -> str:
    model = clip.pose.model
    return f"{clip.pose.source}: {model.model_id} {model.variant} {model.version}"


def _report(items: Sequence[Item], predictions: Mapping[str, Prediction]) -> dict[str, Any]:
    """One kind of label. NOT EVALUATED, with the reason, when no label met an answer."""
    scores = [
        _score(i, predictions[i.fixture_id].clip) for i in items if i.fixture_id in predictions
    ]
    report: dict[str, Any] = {
        "status": "EVALUATED",
        "reason": None,
        "labelled_items": len(items),
        "without_prediction": [i.fixture_id for i in items if i.fixture_id not in predictions],
    }
    if not any(s.compared() for s in scores):
        report["status"] = "NOT EVALUATED"
        report["reason"] = (
            "no_labelled_item" if not items else "no_label_compared" if scores else "no_prediction"
        )
        return report
    conditions = sorted({c for s in scores for c in s.item.conditions})
    return report | {
        "predicted_by": sorted({_producer(s.clip) for s in scores}),
        "all": _combine(scores),
        "by_condition": {
            c: _combine([s for s in scores if c in s.item.conditions]) for c in conditions
        },
        "by_split": _by(scores, lambda item: item.split),
        "by_fps": _by(scores, _frame_rate),
        "by_orientation": _by(scores, lambda item: orientation(item.width, item.height)),
    }


def evaluate(dataset: Dataset, predictions: Mapping[str, Prediction]) -> dict[str, Any]:
    """Synthetic, human and coach labels apart; only the last two say anything about video."""
    items = {item.fixture_id: item for item in dataset.items}
    for fixture_id, prediction in predictions.items():
        if fixture_id not in items:
            raise ValueError(f"unknown_fixture: {fixture_id} is not in the manifest")
        check_prediction(items[fixture_id], prediction)
    scored: dict[str, list[Item]] = {group: [] for group in GROUPS.values()}
    excluded: list[dict[str, str]] = []
    for item in dataset.items:
        group = GROUPS.get(item.annotation.status)
        problem = item.annotation.status if group is None else label_problem(item)
        if group is None or problem is not None:
            excluded.append({"fixture_id": item.fixture_id, "reason": str(problem)})
        else:
            scored[group].append(item)
    return {
        "dataset": f"{dataset.schema_name} {dataset.schema_version}",
        "angle_tolerance_degrees": ANGLE_TOLERANCE,
        "frame_match_ms": FRAME_MATCH_MS,
        **{group: _report(members, predictions) for group, members in scored.items()},
        "excluded": excluded,
        "review": review(dataset),
    }


EXPORT_NAME = re.compile(r"(.+\.v)([1-9][0-9]*)((?:\.disputed)?\.(?:annotation|dataset)\.json)")


def newer_export(path: Path) -> int | None:
    """The latest version beside ``path``, when that is not ``path``. Whoever exports again has
    corrected themselves, so an earlier version is not what they say any more."""
    if (named := EXPORT_NAME.fullmatch(path.name.casefold())) is None or not path.parent.is_dir():
        return None
    person, version, kind = named.groups()
    beside = (EXPORT_NAME.fullmatch(other.name.casefold()) for other in path.parent.iterdir())
    latest = max((int(n[2]) for n in beside if n and (n[1], n[3]) == (person, kind)), default=0)
    return latest if latest > int(version) else None


def _check_private(dataset: Dataset, out: Path | None) -> None:
    """Labels of a clip that may not be passed on stay out of a checkout, where one ``git add``
    would publish them."""
    if out is None or all(i.license.redistribution != "not_allowed" for i in dataset.items):
        return
    folders = out.resolve().parents
    if any((f / ".git").exists() for f in folders) and all(f.name != ANNOTATIONS for f in folders):
        raise ValueError(f"report_path: this is about private clips and belongs in {ANNOTATIONS}")


def combine(parts: Iterable[Dataset]) -> Dataset:
    """One dataset of several, such as the one-item files the labelling page exports. The rules of
    a dataset hold for the whole: two labels of one clip are refused, agree on one first."""
    items = sorted((i for part in parts for i in part.items), key=lambda item: item.fixture_id)
    return Dataset(schema_name=SCHEMA, schema_version=2, items=items)


REPORT_KEYS = {
    "check": {"items", "by_status", "by_split"},
    "evaluate": {"angle_tolerance_degrees", "frame_match_ms", "excluded"},
}


def clear_report(out: Path | None, inputs: Iterable[Path], report_keys: set[str]) -> None:
    """Removes the report of an earlier run before this one starts, so that a refused run leaves
    none behind. Any other file at ``out`` (a mistyped path) stops the run and stays as it is; a
    report never goes into an input folder."""
    if out is None:
        return
    if out.is_dir():
        raise ValueError("report_path: --out is a folder")
    for path in inputs:
        same = out.exists() and path.exists() and out.samefile(path)
        if same or path.resolve() in out.resolve().parents:
            raise ValueError("report_path: --out is one of the inputs")
    if not out.exists():
        return
    try:
        earlier = json.loads(out.read_bytes())
    except ValueError, RecursionError:
        earlier = None
    if not (isinstance(earlier, dict) and report_keys <= earlier.keys()):
        raise ValueError("report_path: --out exists and is not a report of this tool")
    out.unlink()


def _write_combined(parts: Sequence[Path], out: Path | None) -> int:
    if out is None:
        raise ValueError("combine needs --out")
    for path in parts:
        if (latest := newer_export(path)) is not None:
            raise ValueError(f"newer_export_exists: {path.name} was replaced by v{latest}")
    dataset = combine(load(path) for path in parts)
    _check_private(dataset, out)
    try:
        with out.open("x", encoding="utf-8", newline="\n") as file:
            file.write(dataset.model_dump_json(indent=2) + "\n")
    except FileExistsError:
        raise ValueError("report_path: --out exists; combine replaces nothing") from None
    print(json.dumps(inventory(dataset), indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("command", choices=["check", "combine", "evaluate"])
    parser.add_argument("manifest", type=Path, nargs="+")
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.command == "combine":
            return _write_combined(args.manifest, args.out)
        if len(args.manifest) != 1:
            raise ValueError(f"{args.command} takes one manifest")
        inputs = [*args.manifest, *([args.predictions] if args.predictions else [])]
        clear_report(args.out, inputs, REPORT_KEYS[args.command])
        if args.command == "evaluate" and args.predictions is None:
            raise ValueError("evaluate needs --predictions")
        dataset = load(args.manifest[0])
        _check_private(dataset, args.out)
        report = (
            inventory(dataset)
            if args.command == "check"
            else evaluate(dataset, load_predictions(args.predictions))
        )
        text = json.dumps(report, indent=2)
        if args.out:
            args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    except (ValueError, OSError, InputError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
