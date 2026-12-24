"""The labelled evaluation dataset: what a manifest may say, and the metrics it allows (Prompt 13).

    python -m app.tools.dataset check MANIFEST
    python -m app.tools.dataset evaluate MANIFEST --predictions DIR [--out report.json]

Ground truth only comes from a synthetic generator or a person: a model prediction (the Python
reference included) is never a reference, and a disputed label is kept but not scored. A metric with
no labelled item is NOT EVALUATED, not zero. ``--predictions`` holds ``<fixture_id>.json``
PoseMotionResult documents (the first clip is scored).
"""

import argparse
import json
import sys
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, Self
from urllib.parse import urlsplit

from pydantic import model_validator

from app.modules.analysis.result import PoseMotionResult
from app.modules.motion.domain import PhaseId
from app.modules.pose.domain import Contract

SCHEMA = "arty.evaluation_dataset"
AnnotationStatus = Literal[
    "synthetic", "human", "coach_reviewed", "model_prediction", "unlabeled", "disputed"
]
SCORED: tuple[AnnotationStatus, ...] = ("synthetic", "human", "coach_reviewed")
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


class Source(Contract):
    type: Literal["synthetic_generator", "licensed_download", "owner_recording"]
    description: str
    url: str | None
    author: str | None


class License(Contract):
    name: str
    url: str | None
    redistribution: Literal["allowed", "numbers_only", "not_allowed"]


class PhaseReference(Contract):
    phase_id: PhaseId
    start_ms: int | None
    end_ms: int | None
    uncertainty_ms: int


class AngleReference(Contract):
    metric_id: str
    time_ms: int
    degrees: float
    uncertainty_degrees: float


class Reference(Contract):
    phases: list[PhaseReference] | None
    """None: phases not labelled. Empty: no shot, so no phase is expected."""
    angles: list[AngleReference]
    contact_ms: int | None
    contact_uncertainty_ms: int | None


class Annotation(Contract):
    status: AnnotationStatus
    annotator: str | None
    """A role or generator name, never a person's name."""
    version: str | None
    reference: Reference | None


class Item(Contract):
    fixture_id: str
    source: Source
    license: License
    sha256: str
    width: int
    height: int
    fps: float | None
    timing: Literal["constant", "variable"]
    rotation_degrees: Literal[0, 90, 180, 270]
    duration_ms: int
    sport: Literal["football", "australian_rules", "synthetic", "none"]
    skill: Literal["shooting_basic", "punt_kick", "walking", "standing", "none"]
    dominant_foot: Literal["left", "right", "unknown"]
    camera_view: CameraView
    conditions: list[Condition]
    annotation: Annotation
    limits: str

    @model_validator(mode="after")
    def _is_coherent(self) -> Self:
        if len(self.sha256) != 64 or any(c not in "0123456789abcdef" for c in self.sha256):
            raise ValueError("sha256 must be 64 lowercase hex digits")
        host = (urlsplit(self.source.url or "").hostname or "").lower()
        if any(host == blocked or host.endswith(f".{blocked}") for blocked in BLOCKED_HOSTS):
            raise ValueError(f"social video is not a source: {host}")
        if self.source.type == "licensed_download" and not self.license.url:
            raise ValueError("a downloaded file needs its licence URL")
        note = self.annotation
        if note.status in ("unlabeled", "model_prediction") and note.reference is not None:
            raise ValueError(f"{note.status} carries no ground truth")
        if note.status in ("human", "coach_reviewed", "synthetic") and (
            note.reference is None or not note.annotator or not note.version
        ):
            raise ValueError(f"{note.status} needs a reference, an annotator and a version")
        if note.reference is not None:
            self._check_reference(note.reference)
        return self

    def _check_reference(self, reference: Reference) -> None:
        def inside(value: int | None) -> bool:
            return value is None or 0 <= value <= self.duration_ms

        for phase in reference.phases or []:
            if not inside(phase.start_ms) or not inside(phase.end_ms) or phase.uncertainty_ms < 0:
                raise ValueError("a phase reference lies outside the clip")
            start, end = phase.start_ms, phase.end_ms
            if start is not None and end is not None and start >= end:
                raise ValueError("a phase must end after it starts")
        for a, b in pairwise(p for p in reference.phases or [] if p.start_ms is not None):
            if a.end_ms is not None and b.start_ms is not None and b.start_ms < a.end_ms:
                raise ValueError("phase references must not overlap")
        if any(
            not inside(angle.time_ms) or angle.uncertainty_degrees < 0 for angle in reference.angles
        ):
            raise ValueError("an angle reference lies outside the clip")
        if not inside(reference.contact_ms):
            raise ValueError("the contact reference lies outside the clip")


class Dataset(Contract):
    schema_name: Literal["arty.evaluation_dataset"] = "arty.evaluation_dataset"
    schema_version: Literal[1] = 1
    items: list[Item]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        ids = [item.fixture_id for item in self.items]
        if len(set(ids)) != len(ids):
            raise ValueError("fixture ids must be unique")
        return self


def schema() -> dict[str, Any]:
    return Dataset.model_json_schema()


def load(path: Path) -> Dataset:
    return Dataset.model_validate_json(path.read_bytes())


def inventory(dataset: Dataset) -> dict[str, Any]:
    """What the dataset can and cannot support."""
    items = dataset.items

    def count(values: Sequence[str]) -> dict[str, int]:
        return {value: values.count(value) for value in sorted(set(values))}

    scored = [i for i in items if i.annotation.status in SCORED]
    real = [i for i in items if i.source.type != "synthetic_generator"]
    football = [i for i in real if i.sport == "football"]
    covered = {c for i in scored if i.source.type != "synthetic_generator" for c in i.conditions}
    synthetic = {c for i in scored for c in i.conditions}
    return {
        "items": len(items),
        "by_status": count([i.annotation.status for i in items]),
        "synthetic": len(items) - len(real),
        "licensed_or_owned_video": len(real),
        "football_video": len(football),
        "video_labelled_by_people": sum(
            i.annotation.status in ("human", "coach_reviewed") for i in real
        ),
        "video_coach_reviewed": sum(i.annotation.status == "coach_reviewed" for i in real),
        "conditions_without_labelled_video": [c for c in NEEDED_CONDITIONS if c not in covered],
        "conditions_without_any_labelled_item": [
            c for c in NEEDED_CONDITIONS if c not in synthetic
        ],
        "views_without_labelled_video": [
            view
            for view in ("side", "front_diagonal", "rear_diagonal")
            if not any(i.camera_view == view for i in scored if i in real)
        ],
    }


def _spread(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "mae": None, "median": None, "p95": None, "max": None}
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
        "p95": round(at(0.95), 3),
        "max": round(ordered[-1], 3),
    }


def _score(item: Item, result: PoseMotionResult) -> dict[str, Any]:
    reference = item.annotation.reference
    assert reference is not None  # noqa: S101
    clip = result.clips[0]
    times = [(f.pts_ms, f.index) for f in clip.pose.frames if f.pts_ms is not None]
    series = {s.metric_id: s.values for s in clip.motion.series}
    step = max(1, item.duration_ms // max(1, len(times) - 1))
    errors: list[float] = []
    missing = wrong = 0
    for angle in reference.angles:
        nearest = min(times, key=lambda t: abs(t[0] - angle.time_ms), default=None)
        value = None
        if nearest is not None and abs(nearest[0] - angle.time_ms) <= step:
            value = series.get(angle.metric_id, [None] * len(clip.pose.frames))[nearest[1]]
        if value is None:
            missing += 1
            continue
        error = abs(value - angle.degrees)
        errors.append(error)
        wrong += error > max(ANGLE_TOLERANCE, angle.uncertainty_degrees)
    boundary: list[float] = []
    missed = extra = 0
    if reference.phases is not None:
        observed = {p.phase_id: p for p in clip.motion.phases if p.status == "observed"}
        expected = {p.phase_id for p in reference.phases}
        extra = len(set(observed) - expected) if not reference.phases else 0
        for phase in reference.phases:
            found = observed.get(phase.phase_id)
            if found is None:
                missed += 1
                continue
            for truth, got in (
                (phase.start_ms, found.start_pts_ms),
                (phase.end_ms, found.end_pts_ms),
            ):
                if truth is not None and got is not None:
                    boundary.append(abs(got - truth))
    observations = clip.motion.observations
    coverage = clip.pose.coverage
    return {
        "angle_errors": errors,
        "references_unknown": missing,
        "references_wrong": wrong,
        "boundary_errors_ms": boundary,
        "phases_missed": missed,
        "phases_that_should_not_exist": extra,
        "measured": sum(o.validity == "measured" for o in observations),
        "observations": len(observations),
        "frames_with_pose": coverage.frames_with_one_pose,
        "frames": coverage.frames_decoded,
    }


def _combine(scores: list[dict[str, Any]]) -> dict[str, Any]:
    errors = [e for s in scores for e in s["angle_errors"]]
    boundary = [float(e) for s in scores for e in s["boundary_errors_ms"]]
    referenced = len(errors) + sum(s["references_unknown"] for s in scores)
    observations = sum(s["observations"] for s in scores)
    frames = sum(s["frames"] for s in scores)
    return {
        "items": len(scores),
        "angle_error_degrees": _spread(errors),
        "false_accept_share": None
        if not errors
        else round(sum(s["references_wrong"] for s in scores) / len(errors), 4),
        "false_reject_share": None
        if not referenced
        else round(sum(s["references_unknown"] for s in scores) / referenced, 4),
        "phase_boundary_error_ms": _spread(boundary),
        "phases_missed": sum(s["phases_missed"] for s in scores),
        "phases_that_should_not_exist": sum(s["phases_that_should_not_exist"] for s in scores),
        "coverage": None
        if not frames
        else round(sum(s["frames_with_pose"] for s in scores) / frames, 4),
        "valid_rate": None
        if not observations
        else round(sum(s["measured"] for s in scores) / observations, 4),
        "unknown_rate": None
        if not observations
        else round(1 - sum(s["measured"] for s in scores) / observations, 4),
    }


def evaluate(dataset: Dataset, predictions: dict[str, PoseMotionResult]) -> dict[str, Any]:
    """Real video and synthetic items are reported apart: synthetic numbers are not accuracy."""
    report: dict[str, Any] = {}
    for label, synthetic in (("video", False), ("synthetic", True)):
        items = [
            i
            for i in dataset.items
            if (i.source.type == "synthetic_generator") == synthetic
            and i.annotation.status in SCORED
        ]
        scored = [
            (i, _score(i, predictions[i.fixture_id])) for i in items if i.fixture_id in predictions
        ]
        if not scored:
            report[label] = {"status": "NOT EVALUATED", "labelled_items": len(items)}
            continue
        conditions = sorted({c for i, _ in scored for c in i.conditions})
        report[label] = {
            "status": "EVALUATED",
            "labelled_items": len(items),
            "missing_predictions": [i.fixture_id for i in items if i.fixture_id not in predictions],
            "all": _combine([s for _, s in scored]),
            "by_condition": {
                c: _combine([s for i, s in scored if c in i.conditions]) for c in conditions
            },
        }
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("command", choices=["check", "evaluate"])
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    dataset = load(args.manifest)
    if args.command == "check":
        report: dict[str, Any] = inventory(dataset)
    else:
        if args.predictions is None:
            parser.error("evaluate needs --predictions")
        predictions = {
            path.stem: PoseMotionResult.model_validate_json(path.read_bytes())
            for path in sorted(args.predictions.glob("*.json"))
        }
        report = evaluate(dataset, predictions)
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
