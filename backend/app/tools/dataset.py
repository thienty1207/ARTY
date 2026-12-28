"""The labelled evaluation dataset: what a manifest may say, and the metrics it allows.

    python -m app.tools.dataset check MANIFEST
    python -m app.tools.dataset combine ITEM.dataset.json [ITEM.dataset.json ...] --out MANIFEST
    python -m app.tools.dataset evaluate MANIFEST --predictions DIR [--out report.json]

Ground truth only comes from a synthetic generator or a person: a model prediction (the Python
reference included) is never a reference, and a disputed label is kept but not scored. Labels of a
generator, of people on made clips, of people on real footage and of coaches are reported apart.
What has no label is NOT EVALUATED, not zero.

Version 3 is written, 2 and 3 are read. A version 2 file with something only version 3 has (a
performer, composed footage, boxes alone) is refused: a reader of version 2 would refuse it too.

DIR holds ``predictions.json`` (``arty.prediction_set`` v1, written by ``app.tools.pose_spike
--prediction``) and the PoseMotionResult documents it names, nothing else. A prediction belongs to
an item by the checksum of the input it was made from, never by a file name. Without NumPy.

A refusal exits with 2 and says why. The report at ``--out`` is removed first, so the file is there
only when this run wrote it. ``combine`` replaces nothing: its ``--out`` must be a new file. A run
that private data stops (``private_data``) is refused before that and touches no file.
"""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from urllib.parse import urlsplit

from pydantic import BeforeValidator, Field, Strict, model_validator

from app.modules.analysis.result import ClipAnalysis, PoseMotionResult
from app.modules.motion.domain import METRICS, PHASE_ORDER, PhaseId, Side
from app.modules.pose.domain import (
    Contract,
    Float,
    Int,
    PoseFrame,
    PoseSequence,
    Rotation,
    SchemaVersion,
)
from app.modules.pose.ports import InputError
from app.tools import performer
from app.tools.annotation.labels import (
    AFTER_LIMIT,
    CLOSES_THE_SWING,
    CONTACT_AFTER_SWING,
    MIN_POINT_ERROR,
    is_clearly_after,
)
from app.tools.private_data import keep_private, keep_recordings_private, refuse_agent

SCHEMA = "arty.evaluation_dataset"
PREDICTIONS_FILE = "predictions.json"
AnnotationStatus = Literal[
    "synthetic", "human", "coach_reviewed", "model_prediction", "unlabeled", "disputed"
]
Method = Literal[
    "generator_formula", "manual_points", "manual_times", "manual_boxes", "model", "ai_generated"
]
MANUAL: tuple[Method, ...] = ("manual_points", "manual_times", "manual_boxes")
BY_A_MODEL: tuple[Method, ...] = ("model", "ai_generated")
# The parts of the report, never mixed. Only the last two say anything about real video.
Part = Literal["synthetic", "composed", "practice", "human", "coach"]
PARTS: tuple[Part, ...] = ("synthetic", "composed", "practice", "human", "coach")
Footage = Literal["drawn", "composed", "real"]
# The sources that are not real footage.
FOOTAGE: dict[str, Footage] = {"synthetic_generator": "drawn", "composed_footage": "composed"}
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
MIN_SOURCES = 20  # fewer independent sources than this describe themselves, not a population

Sha256 = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Name = Annotated[str, Field(min_length=1)]
PlainName = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")]
YesNo = Annotated[bool, Strict()]
_ROUNDING_PX = 1e-6  # a share of the picture times its size may miss a whole pixel by a last bit


def _repeats(keys: Iterable[Hashable]) -> bool:
    listed = list(keys)
    return len(set(listed)) != len(listed)


class Source(Contract):
    type: Literal["synthetic_generator", "composed_footage", "licensed_download", "owner_recording"]
    """Composed: a program put licensed scenes together, so it knows where it placed the people."""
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


class PerformerBox(Contract):
    """Shares of the upright picture around the part of the performer that is seen."""

    left: Float
    top: Float
    right: Float
    bottom: Float

    @model_validator(mode="after")
    def _lies_in_the_picture(self) -> Self:
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError("performer_box: left to right and top to bottom, from 0 to 1")
        return self


class PerformerMark(Contract):
    """Where the performer is on one frame. ``performer`` is the person; ``annotation.subject`` is
    the file a label was made on."""

    time_ms: Int
    state: Literal["visible", "hidden", "outside", "unknown"]
    """Hidden: covered completely. Outside: out of the picture. Unknown: looked, cannot tell."""
    box: PerformerBox | None
    uncertainty_px: Float | None
    """How far each edge of the box may be off, in pixels of the upright picture."""
    occluded: YesNo | None
    """Something or somebody covers a part of the body."""
    truncated: YesNo | None
    """A part of the body is out of the picture."""
    overlapped: YesNo | None
    """Another person is inside the box."""

    @model_validator(mode="after")
    def _only_who_is_seen_has_a_box(self) -> Self:
        seen = (self.box, self.uncertainty_px, self.occluded, self.truncated, self.overlapped)
        if any((part is None) == (self.state == "visible") for part in seen):
            raise ValueError("performer_state: visible answers every question, the others none")
        if self.uncertainty_px is not None and self.uncertainty_px < 0:
            raise ValueError("performer_uncertainty: it is not negative")
        return self


class PerformerReference(Contract):
    method_version: SchemaVersion
    marks: list[PerformerMark]

    @model_validator(mode="after")
    def _runs_forward(self) -> Self:
        times = [mark.time_ms for mark in self.marks]
        if not times or any(b <= a for a, b in pairwise(times)):
            raise ValueError("performer_marks: at least one, in order of time, one per time")
        return self

    def says_something(self) -> bool:
        return any(mark.state != "unknown" for mark in self.marks)


class Reference(Contract):
    phases: PhaseReference | None
    """Null: not labelled. Complete without an interval: confirmed that there is no shot."""
    angles: list[AngleReference]
    contact_ms: Int | None
    contact_uncertainty_ms: Int | None
    kicking_side: Side | None
    performer: PerformerReference | None = None
    """Null: nobody said who the performer is. Version 3 only."""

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
        """Marks that are all ``unknown`` answer nothing, so alone they are not a label. Beside
        another answer they stay: somebody looked at those frames and could not tell."""
        return self.only_says_who() and not (self.performer and self.performer.says_something())

    def only_says_who(self) -> bool:
        said = (self.phases, self.contact_ms, self.kicking_side)
        return not self.angles and all(part is None for part in said)

    def times(self) -> list[int]:
        found = [self.contact_ms, *(a.time_ms for a in self.angles)]
        found += [mark.time_ms for mark in self.performer.marks] if self.performer else []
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
    made_from: list[Name] = Field(default_factory=list[Name])
    """The other shot groups with pictures in this composed clip. Version 3 only."""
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
        if self.source.type in ("licensed_download", "composed_footage") and not self.license.url:
            raise ValueError("downloaded and composed footage needs its licence URL")
        if self.made_from and self.source.type != "composed_footage":
            raise ValueError("made_from: only composed footage is made from other recordings")
        if self.shot_group in self.made_from or _repeats(self.made_from):
            raise ValueError("made_from: every other shot group once, and never its own")
        problem = label_problem(self)
        if problem is not None:
            raise ValueError(problem)
        reference = self.annotation.reference
        if reference and not all(0 <= t <= self.duration_ms for t in reference.times()):
            raise ValueError("label_outside_clip: a label lies outside the clip")
        if (problem := _performer_problem(self)) is not None:
            raise ValueError(problem)
        return self


def footage(item: Item) -> Footage:
    """Where the pictures come from. Only ``real`` footage says anything about real video."""
    return FOOTAGE.get(item.source.type, "real")


def _performer_problem(item: Item) -> str | None:
    """What only the size of the picture and the maker of the label can tell about a mark."""
    reference = item.annotation.reference
    performer = reference.performer if reference else None
    for mark in performer.marks if performer else []:
        if mark.box is None or mark.uncertainty_px is None:
            continue
        box, width, height = mark.box, item.width, item.height
        size = ((box.right - box.left) * width, (box.bottom - box.top) * height)
        if min(size) < 1 - _ROUNDING_PX:
            return f"performer_box_too_small: narrower than a pixel at {mark.time_ms} ms"
        if item.annotation.status != "synthetic" and mark.uncertainty_px < MIN_POINT_ERROR:
            return f"performer_uncertainty: a person is not surer than {MIN_POINT_ERROR} px"
        if mark.uncertainty_px > max(width, height):
            return f"performer_uncertainty: at {mark.time_ms} ms it is more than the picture"
        edges = (box.left * width, box.top * height)
        edges += ((1 - box.right) * width, (1 - box.bottom) * height)
        if mark.truncated and min(edges) > mark.uncertainty_px + _ROUNDING_PX:
            return f"performer_truncated: the box at {mark.time_ms} ms is away from every edge"
    return None


def label_problem(item: Item) -> str | None:
    """Why this label may not stand on this item. The manifest and the evaluator both ask."""
    note = item.annotation
    generated = note.status == "synthetic"
    if generated != (note.method == "generator_formula"):
        return "synthetic_mismatch: the status synthetic and a generator's formula go together"
    if generated and footage(item) == "real":
        return "synthetic_mismatch: no generator knows what is in real footage"
    if item.media == "pose_document" and not (generated and footage(item) == "drawn"):
        return "synthetic_mismatch: a pose document has a generator, and its label"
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
    if note.method == "manual_boxes" and not note.reference.only_says_who():
        return "label_inconsistent: manual_boxes only says where the performer is"
    return None


def independent_sources(items: Iterable[Item]) -> dict[str, str]:
    """Fixture id -> its independent source, named after the first shot group in it by name. Two
    items are one source when they share a shot group or are linked through ``made_from``, however
    long the chain, and whether or not a group between them is itself an item."""
    listed = list(items)
    source = {group: group for item in listed for group in (item.shot_group, *item.made_from)}
    for item in listed:
        joined = {source[group] for group in (item.shot_group, *item.made_from)}
        first = min(joined)
        source = {group: first if name in joined else name for group, name in source.items()}
    return {item.fixture_id: source[item.shot_group] for item in listed}


def _only_in_version_3(item: Item) -> str | None:
    """``made_from`` needs no line of its own: only composed footage has it."""
    reference = item.annotation.reference
    if item.source.type == "composed_footage":
        return "composed_footage"
    if item.annotation.method == "manual_boxes":
        return "manual_boxes"
    return "performer" if reference and reference.performer else None


def _whole_version(value: object) -> object:
    """``Literal`` compares with ``==``, so it would take 3.0 for 3."""
    if type(value) is not int:
        raise ValueError("expected an integer")
    return value


def _spelling(name: str) -> str:
    """What two names have in common that a reader takes for one: letter case, spaces, control and
    format characters and other ways to write the same letter do not count. Letters of another
    alphabet, punctuation and the rarer unseen characters (variation selectors, fillers) do."""
    seen = "".join(
        char
        for char in unicodedata.normalize("NFKC", name)
        if char.isspace() or unicodedata.category(char) not in ("Cc", "Cf")
    )
    return unicodedata.normalize("NFKC", " ".join(seen.split()).casefold())


class Dataset(Contract):
    schema_name: Literal["arty.evaluation_dataset"]
    schema_version: Annotated[Literal[2, 3], BeforeValidator(_whole_version)]
    items: list[Item]

    @model_validator(mode="after")
    def _items_are_apart(self) -> Self:
        for item in self.items if self.schema_version == 2 else []:
            if (name := _only_in_version_3(item)) is not None:
                raise ValueError(f"version_mismatch: {item.fixture_id} has {name}, of version 3")
        if _repeats(item.fixture_id for item in self.items):
            raise ValueError("fixture ids must be unique")
        spelled: dict[str, str] = {}
        for group in (g for item in self.items for g in (item.shot_group, *item.made_from)):
            if (first := spelled.setdefault(_spelling(group), group)) != group:
                raise ValueError(f"shot_group_name: {first!r} and {group!r} are one name")
        sources = independent_sources(self.items)
        splits: dict[str, set[str]] = {}
        files: dict[str, str] = {}
        for item in self.items:
            splits.setdefault(sources[item.fixture_id], set()).add(item.split)
            if files.setdefault(item.sha256, item.shot_group) != item.shot_group:
                raise ValueError("shot_group_mismatch: one file is one recorded action")
        for source, used in splits.items():
            if {"tuning", "holdout"} <= used:
                raise ValueError(f"split_leak: {source} is in tuning and in holdout")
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


def part_of(item: Item) -> Part | None:
    """The part of the report this item is scored in; None when its label is not scored. What
    people say about drawn or composed clips is practice with the tool, whoever they are."""
    status, kind = item.annotation.status, footage(item)
    if status == "synthetic":
        return "composed" if kind == "composed" else "synthetic"
    if status not in ("human", "coach_reviewed"):
        return None
    if kind != "real":
        return "practice"
    return "human" if status == "human" else "coach"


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

    def by_footage(chosen: Iterable[Item]) -> dict[str, int]:
        found = [footage(i) for i in chosen]
        return {kind: found.count(kind) for kind in ("drawn", "composed", "real")}

    scored = [i for i in items if part_of(i) is not None]
    real = [i for i in items if footage(i) == "real"]
    by_people = [i for i in real if part_of(i) in ("human", "coach")]
    covered = {c for i in by_people for c in i.conditions}
    anywhere = {c for i in scored for c in i.conditions}
    return {
        "items": len(items),
        "by_status": count([i.annotation.status for i in items]),
        "by_split": count([i.split for i in items]),
        "by_footage": by_footage(items),
        "independent_sources": len(set(independent_sources(items).values())),
        "synthetic": sum(footage(i) == "drawn" for i in items),
        "licensed_or_owned_video": len(real),
        "football_video": sum(i.sport == "football" for i in real),
        "video_shot_groups": len({i.shot_group for i in real}),
        "video_labelled_by_people": len(by_people),
        "video_shot_groups_labelled_by_people": len({i.shot_group for i in by_people}),
        "video_coach_reviewed": sum(i.annotation.status == "coach_reviewed" for i in real),
        # Of the labels that are scored, those that say on one frame at least who is meant.
        "items_with_performer_marks": by_footage(
            i
            for i in scored
            if (said := i.annotation.reference)
            and said.performer
            and said.performer.says_something()
        ),
        # Allowed, for it may show one scene only; but a source may be missing.
        "composed_without_made_from": sorted(
            i.fixture_id for i in items if footage(i) == "composed" and not i.made_from
        ),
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
    source: str
    """The independent source of the item, in the whole dataset."""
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
    subject: performer.Clip | None
    """None when the label does not say where the performer is."""

    def compared(self) -> bool:
        """Whether an answer of the engine met a label at all."""
        side = self.side is not None and self.side != "given_by_user"
        subject = self.subject is not None and self.subject.met()
        numbers = self.angle_errors or self.angles_unknown or self.phases_judged
        return bool(numbers) or side or subject


def _side(expected: Side | None, clip: ClipAnalysis) -> SideAnswer | None:
    found = clip.motion.kicking_side
    if expected is None:
        return None
    if found.source == "user_dominant_foot":  # an input that comes back is not an answer
        return "given_by_user"
    if found.side is None:
        return "unknown"
    return "correct" if found.side == expected else "wrong"


def _frame_at(clip: ClipAnalysis, time_ms: int) -> PoseFrame | None:
    """The frame a label was made on: the nearest one, if it is not more than a millisecond off."""
    timed = [(abs(f.pts_ms - time_ms), f.index) for f in clip.pose.frames if f.pts_ms is not None]
    off, index = min(timed, default=(FRAME_MATCH_MS + 1, 0))
    return clip.pose.frames[index] if off <= FRAME_MATCH_MS else None


def _subject(item: Item, source: str, clip: ClipAnalysis) -> performer.Clip | None:
    reference = item.annotation.reference
    if reference is None or reference.performer is None:
        return None
    marks: list[performer.Judged] = []
    for mark in reference.performer.marks:
        frame = _frame_at(clip, mark.time_ms)
        marks.append(
            performer.Judged(
                mark.time_ms,
                mark.state,
                performer.outcome(mark, frame, (item.width, item.height)),
                has_angle=frame is not None
                and any(s.values[frame.index] is not None for s in clip.motion.series),
            )
        )
    measured = any(o.validity == "measured" for o in clip.motion.observations)
    return performer.Clip(source, measured=measured, marks=tuple(marks))


def _score(item: Item, source: str, clip: ClipAnalysis) -> _Score:
    reference = item.annotation.reference
    assert reference is not None  # noqa: S101 - label_problem has refused it
    series = {s.metric_id: s.values for s in clip.motion.series}
    errors: list[float] = []
    wrong = unknown = without_frame = 0
    for angle in reference.angles:
        frame = _frame_at(clip, angle.time_ms)
        if frame is None:
            without_frame += 1
            continue
        values = series.get(angle.metric_id)
        value = None if values is None else values[frame.index]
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
        source=source,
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
        subject=_subject(item, source, clip),
    )


def _combine(scores: Sequence[_Score]) -> dict[str, Any]:
    def total(count: Callable[[_Score], int]) -> int:
        return sum(count(s) for s in scores)

    errors = [e for s in scores for e in s.angle_errors]
    per_clip = [s for s in scores if s.angle_errors]
    groups = len({s.item.shot_group for s in scores})
    sources = len({s.source for s in scores})
    counted = "shot groups" if sources == groups else "independent sources"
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
        "independent_sources": sources,
        "note": f"fewer than {MIN_SOURCES} {counted}: these numbers describe these clips only"
        if sources < MIN_SOURCES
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
        "subject": performer.report([s.subject for s in scores if s.subject is not None]),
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


def _report(
    items: Sequence[Item], sources: Mapping[str, str], predictions: Mapping[str, Prediction]
) -> dict[str, Any]:
    """One kind of label. NOT EVALUATED, with the reason, when no label met an answer."""
    scores = [
        _score(i, sources[i.fixture_id], predictions[i.fixture_id].clip)
        for i in items
        if i.fixture_id in predictions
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
    """The parts of ``part_of`` apart; only ``human`` and ``coach`` say anything about video."""
    in_order = sorted(dataset.items, key=lambda item: item.fixture_id)
    dataset = dataset.model_copy(update={"items": in_order})
    items = {item.fixture_id: item for item in dataset.items}
    for fixture_id, prediction in predictions.items():
        if fixture_id not in items:
            raise ValueError(f"unknown_fixture: {fixture_id} is not in the manifest")
        check_prediction(items[fixture_id], prediction)
    scored: dict[Part, list[Item]] = {part: [] for part in PARTS}
    excluded: list[dict[str, str]] = []
    for item in dataset.items:
        part = part_of(item)
        problem = item.annotation.status if part is None else label_problem(item)
        if part is None or problem is not None:
            excluded.append({"fixture_id": item.fixture_id, "reason": str(problem)})
        else:
            scored[part].append(item)
    sources = independent_sources(dataset.items)
    return {
        "dataset": f"{dataset.schema_name} {dataset.schema_version}",
        "angle_tolerance_degrees": ANGLE_TOLERANCE,
        "frame_match_ms": FRAME_MATCH_MS,
        **{part: _report(members, sources, predictions) for part, members in scored.items()},
        "excluded": excluded,
        "review": review(dataset),
        "definitions": performer.DEFINITIONS,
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


def combine(parts: Iterable[Dataset]) -> Dataset:
    """One dataset of several, such as the one-item files the labelling page exports. The rules of
    a dataset hold for the whole: two labels of one clip are refused, agree on one first. The parts
    may be of version 2 or 3, the whole is of version 3."""
    items = sorted((i for part in parts for i in part.items), key=lambda item: item.fixture_id)
    return Dataset(schema_name=SCHEMA, schema_version=3, items=items)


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
        inputs = [*args.manifest, *([args.predictions] if args.predictions else [])]
        made = [args.out] if args.out else []
        refuse_agent([*inputs, *made])
        keep_private(inputs, made)
        keep_recordings_private(args.manifest, args.out, "report_path: --out")
        if args.command == "combine":
            return _write_combined(args.manifest, args.out)
        if len(args.manifest) != 1:
            raise ValueError(f"{args.command} takes one manifest")
        clear_report(args.out, inputs, REPORT_KEYS[args.command])
        if args.command == "evaluate" and args.predictions is None:
            raise ValueError("evaluate needs --predictions")
        dataset = load(args.manifest[0])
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
