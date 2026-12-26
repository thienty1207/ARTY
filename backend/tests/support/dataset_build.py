"""Build the committed evaluation manifest: synthetic items with analytic truth, licensed clips.

    python -m tests.support.dataset_build OUT_DIR

Synthetic truth comes from the generator's own joint angles (not from the engine's geometry); video
clips carry no labels yet. ``OUT_DIR`` receives dataset.json and dataset.schema.json
(tests/fixtures/football/).
"""

import json
import math
import sys
from collections.abc import Callable, Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any

from app.modules.pose.domain import PoseSequence
from app.tools.dataset import (
    AngleReference,
    Annotation,
    Condition,
    Dataset,
    Item,
    License,
    PhaseInterval,
    PhaseReference,
    Reference,
    Source,
    Subject,
    pose_checksum,
    schema,
)

from tests.support.pose_synthetic import (
    Body,
    _leg,  # pyright: ignore[reportPrivateUsage]
    clip,
    kick,
    smooth,
    standing,
    two_kicks,
    walking,
)

GENERATOR = "tests/support/pose_synthetic.py"
VERSION = "1"
# Arm points relative to the hip: shoulder (0, -150), elbow (20, -80), wrist (60, -50).
ELBOW = math.degrees(math.acos((-20 * 40 - 70 * 30) / (math.hypot(20, 70) * math.hypot(40, 30))))


def _times(fps: float, seconds: float = 2.6) -> list[int]:
    return [round(i * 1000 / fps) for i in range(int(seconds * fps))]


VFR = [t for i, t in enumerate(_times(30)) if i % 3 != 2]


def _kick_joints(t: float) -> tuple[float, float]:
    """(thigh, knee) of the kicking leg, as tests/support/pose_synthetic.kick defines them."""
    stride = 8 * math.sin(2 * math.pi * 1.5 * t) if t < 1.0 else 0.0
    thigh = stride - 30 * smooth(t, 1.0, 1.4) + 120 * smooth(t, 1.4, 1.9)
    knee = 175 - 105 * smooth(t, 1.05, 1.4) + 100 * smooth(t, 1.4, 1.7)
    return thigh, knee


def _walking_joints(t: float, side: str) -> tuple[float, float]:
    phase = 2 * math.pi * 0.9 * t + (0.0 if side == "right" else math.pi)
    return 25 * math.sin(phase), 165 - 20 * max(0.0, math.cos(phase))


def _peak_ankle_ms(joints: Callable[[float], tuple[float, float]]) -> int:
    """The moment the kicking ankle moves fastest relative to its hip, at 1 ms resolution."""

    def ankle(t: float) -> tuple[float, float]:
        return _leg((0.0, 0.0), *joints(t))[1]

    def speed(ms: int) -> float:
        (x0, y0), (x1, y1) = ankle((ms - 1) / 1000), ankle((ms + 1) / 1000)
        return math.hypot(x1 - x0, y1 - y0)

    return max(range(1_200, 2_000), key=speed)


Joints = Callable[[float, str], tuple[float, float]]


def _angles(joints: Joints, times: Sequence[int], sides: dict[str, str]) -> list[AngleReference]:
    """Knee, hip, elbow and trunk truth at every 200 ms; ``sides`` maps metric side -> leg."""
    references: list[AngleReference] = []
    for t in times:
        for side, leg in sides.items():
            thigh, knee = joints(t / 1000, leg)
            for metric, value in (
                (f"{side}_knee_angle", knee),
                (f"{side}_hip_angle", 180 - abs(thigh)),
                (f"{side}_elbow_angle", ELBOW),
            ):
                degrees = round(value, 3)
                references.append(
                    AngleReference(
                        metric_id=metric, time_ms=t, degrees=degrees, uncertainty_degrees=0.5
                    )
                )
        references.append(
            AngleReference(
                metric_id="trunk_lean_image_plane", time_ms=t, degrees=0.0, uncertainty_degrees=0.5
            )
        )
    return references


def _kick(t: float, leg: str) -> tuple[float, float]:
    return _kick_joints(t) if leg == "right" else (0.0, 176.0)


def _standing(_t: float, _leg_name: str) -> tuple[float, float]:
    return 0.0, 178.0


def _walk(t: float, leg: str) -> tuple[float, float]:
    return _walking_joints(t, leg)


NO_SHOT = PhaseReference(scope="complete", labelled_phase_ids=None, intervals=[])


def _phases(times: Sequence[int]) -> PhaseReference:
    frame = max(1, round((times[-1] - times[0]) / (len(times) - 1)))
    peak = _peak_ankle_ms(_kick_joints)
    intervals = [
        PhaseInterval(phase_id="approach", start_ms=0, end_ms=1_050, uncertainty_ms=100),
        PhaseInterval(phase_id="preparation", start_ms=1_050, end_ms=1_400, uncertainty_ms=frame),
        PhaseInterval(phase_id="swing", start_ms=1_400, end_ms=peak, uncertainty_ms=frame),
        PhaseInterval(phase_id="follow_through", start_ms=peak, end_ms=None, uncertainty_ms=frame),
    ]
    return PhaseReference(scope="complete", labelled_phase_ids=None, intervals=intervals)


def _mirrored(motion: Callable[[float], Body]) -> Callable[[float], Body]:
    swap = {"left": "right", "right": "left"}

    def body(t: float) -> Body:
        return {f"{swap[k.split('_')[0]]}_{k.split('_', 1)[1]}": v for k, v in motion(t).items()}

    return body


def _shifted(motion: Callable[[float], Body], dx: float) -> Callable[[float], Body]:
    return lambda t: {k: (x + dx, y) for k, (x, y) in motion(t).items()}


def synthetic() -> list[tuple[str, PoseSequence, dict[str, Any]]]:
    """(fixture id, the pose document a model would give, the manifest facts) per item.

    Every item made from ``kick`` is a copy of one action, so they share a shot group.
    """
    specs: list[dict[str, Any]] = [
        {"id": "syn-kick-30fps", "times": _times(30)},
        {"id": "syn-kick-24fps", "times": _times(24)},
        {"id": "syn-kick-25fps", "times": _times(25)},
        {"id": "syn-kick-60fps", "times": _times(60)},
        {"id": "syn-kick-vfr", "times": VFR, "conditions": ["variable_frame_rate"]},
        {"id": "syn-kick-left", "times": _times(30), "motion": _mirrored(kick), "foot": "left"},
        {
            "id": "syn-kick-arm-occluded",
            "times": _times(30),
            "hidden": {i: ("right_elbow",) for i in range(32, 44)},
            "conditions": ["occlusion"],
        },
        {
            "id": "syn-kick-second-person",
            "times": _times(30),
            "people": {44: 2},
            "conditions": ["multiple_people"],
        },
        {
            "id": "syn-kick-out-of-frame",
            "times": _times(30),
            "motion": _shifted(kick, 650.0),
            "conditions": ["out_of_frame"],
        },
        {
            "id": "syn-nobody",
            "times": _times(30),
            "people": {i: 0 for i in range(78)},
            "phases": NO_SHOT,
            "side": None,
            "group": "syn-nobody",
            "sampled": [],
            "skill": "none",
            "conditions": ["no_people"],
            "foot": "unknown",
        },
        {
            "id": "syn-two-kicks",
            "times": _times(30, 4.2),
            "motion": two_kicks,
            "joints": lambda t, leg: _kick(t if t < 2.2 else t - 1.5, leg),
            # Two shots: the engine states each phase once, so neither shot can be its label.
            "phases": None,
            "limits": " Two shots, so the phases are not labelled.",
            "conditions": ["multiple_shots"],
        },
        {
            "id": "syn-walking",
            "times": _times(30),
            "motion": walking,
            "joints": _walk,
            "phases": NO_SHOT,
            "side": None,
            "group": "syn-walking",
            "skill": "walking",
            "conditions": ["non_shot_motion"],
            "foot": "unknown",
        },
        {
            "id": "syn-standing",
            "times": _times(30),
            "motion": standing,
            "joints": _standing,
            "phases": NO_SHOT,
            "side": None,
            "group": "syn-standing",
            "skill": "standing",
            "conditions": ["non_shot_motion"],
            "foot": "unknown",
        },
    ]
    items: list[tuple[str, PoseSequence, dict[str, Any]]] = []
    for spec in specs:
        times: list[int] = spec["times"]
        hidden: dict[int, tuple[str, ...]] = spec.get("hidden", {})
        people: dict[int, int] = spec.get("people", {})
        pose = clip(
            spec.get("motion", kick),
            pts_ms=times,
            hidden=lambda i, hidden=hidden: hidden.get(i, ()),
            people=lambda i, people=people: people.get(i, 1),
        )
        joints: Joints = spec.get("joints", _kick)
        legs = (
            {"left": "right", "right": "left"}
            if spec.get("foot") == "left"
            else {
                "left": "left",
                "right": "right",
            }
        )
        phases = spec["phases"] if "phases" in spec else _phases(times)
        sampled = spec.get("sampled")
        if sampled is None:
            sampled = [t for t in times if t % 200 < (times[1] - times[0])]
        items.append(
            (
                spec["id"],
                pose,
                {
                    "foot": spec.get("foot", "right"),
                    "skill": spec.get("skill", "shooting_basic"),
                    "conditions": spec.get("conditions", []),
                    "reference": Reference(
                        phases=phases,
                        angles=_angles(joints, sampled, legs),
                        contact_ms=None,
                        contact_uncertainty_ms=None,
                        kicking_side=spec.get("side", spec.get("foot", "right")),
                    ),
                    "group": spec.get("group", "syn-kick"),
                    "limits": spec.get("limits", ""),
                    "times": times,
                },
            )
        )
    return items


def _synthetic_item(fixture_id: str, pose: PoseSequence, facts: dict[str, Any]) -> Item:
    times: list[int] = facts["times"]
    steps = {b - a for a, b in pairwise(times)}
    checksum = pose_checksum(pose)
    conditions: list[Condition] = facts["conditions"]
    return Item(
        fixture_id=fixture_id,
        media="pose_document",
        shot_group=facts["group"],
        split="unassigned",
        coordinate_space="display_normalized",
        time_origin="first_frame",
        source=Source(type="synthetic_generator", description=GENERATOR, url=None, author="ARTY"),
        license=License(name="ARTY project", url=None, redistribution="allowed"),
        sha256=checksum,
        width=pose.display_width,
        height=pose.display_height,
        fps=None if max(steps) - min(steps) > 1 else round(1000 / (sum(steps) / len(steps)), 3),
        timing="variable" if max(steps) - min(steps) > 1 else "constant",
        rotation_degrees=0,
        duration_ms=pose.duration_ms,
        sport="synthetic",
        skill=facts["skill"],
        dominant_foot=facts["foot"],
        camera_view="side",
        conditions=conditions,
        annotation=Annotation(
            status="synthetic",
            method="generator_formula",
            annotator="generator",
            version=VERSION,
            subject=Subject(fixture_id=fixture_id, sha256=checksum),
            coordinate_space="display_normalized",
            time_origin="first_frame",
            reference=facts["reference"],
        ),
        limits="A 2D skeleton without a video or a model: it tests the computation, never a model."
        + facts["limits"],
    )


# The licensed clips cut by scripts/prepare_pose_fixtures.py (facts recorded there); unlabelled.
# ``size`` is that of the upright picture. The punt clips are one kick, cut three ways.
VIDEO: tuple[dict[str, Any], ...] = (
    {
        "id": "lic-punt",
        "group": "punt",
        "file": "real_punt.mp4",
        "sha256": "388800a88eaa5c8de31d2d94f53b0ebacf70ba206b27f5fff5c3e7dd0511965b",
        "size": (1280, 720),
        "duration_ms": 3200,
        "fps": 30.0,
        "source": "punt",
        "sport": "australian_rules",
        "skill": "punt_kick",
        "conditions": ["good_light", "multiple_people"],
        "redistribution": "numbers_only",
    },
    {
        "id": "lic-punt-vfr",
        "group": "punt",
        "file": "real_punt_vfr.mp4",
        "sha256": "5cd625ce98180a8e6d7c017f08b31579aca02663dc34db5f77159b08a514faad",
        "size": (1280, 720),
        "duration_ms": 3200,
        "fps": None,
        "source": "punt",
        "sport": "australian_rules",
        "skill": "punt_kick",
        "conditions": ["good_light", "multiple_people", "variable_frame_rate"],
        "redistribution": "numbers_only",
    },
    {
        "id": "lic-punt-rotated",
        "group": "punt",
        "file": "real_punt_rotated.mp4",
        "sha256": "954877fcd0848267ea617780f700011f86799484cba46de137ed6635d0edc5c8",
        "size": (1280, 720),
        "rotation": 90,
        "duration_ms": 3200,
        "fps": 30.0,
        "source": "punt",
        "sport": "australian_rules",
        "skill": "punt_kick",
        "conditions": ["good_light", "multiple_people", "rotation_metadata"],
        "redistribution": "numbers_only",
    },
    {
        "id": "lic-single-kick",
        "group": "army-tour-kick",
        "file": "real_single_kick.mp4",
        "sha256": "e4ac5cb656bed38600d121975de7e63d3f9f21af1c0c10d0d6fd4d3829f03099",
        "size": (1080, 1920),
        "duration_ms": 567,
        "fps": 29.982,
        "source": "army-tour",
        "sport": "football",
        "skill": "shooting_basic",
        "conditions": ["good_light"],
    },
    {
        "id": "lic-two-people",
        "group": "army-tour-two-people",
        "file": "real_two_people.mp4",
        "sha256": "6ad4fddf69caf70d22bab8814f3ca8f74e5bb9ecbe8c2dff6daf871943451a26",
        "size": (1080, 1920),
        "duration_ms": 567,
        "fps": 29.982,
        "source": "army-tour",
        "sport": "football",
        "skill": "none",
        "conditions": ["good_light", "multiple_people"],
    },
    {
        "id": "lic-beach-penalty-a",
        "group": "beach-31",
        "file": "real_beach_penalty_a.mp4",
        "sha256": "d159e3387ea686ff374f29c8f038c6ddc2ec71e27f7c85e68048100e1c50e8f5",
        "size": (1920, 1080),
        "duration_ms": 1160,
        "fps": 25.0,
        "source": "beach-31",
        "sport": "football",
        "skill": "shooting_basic",
        "conditions": ["good_light", "multiple_people", "out_of_frame"],
        "redistribution": "numbers_only",
        "limits": (
            "Beach soccer: barefoot, on sand. The kicker enters the picture during the "
            "run-up; the kicking leg is slightly blurred; the camera pans."
        ),
    },
    {
        "id": "lic-beach-penalty-b",
        "group": "beach-32",
        "file": "real_beach_penalty_b.mp4",
        "sha256": "5f4382b7261b0481c5fb67d020baf711a9ab6c002901932361663e03f453d2ed",
        "size": (1920, 1080),
        "duration_ms": 1440,
        "fps": 25.0,
        "source": "beach-32",
        "sport": "football",
        "skill": "shooting_basic",
        "conditions": ["motion_blur", "multiple_people", "out_of_frame"],
        "redistribution": "numbers_only",
        "limits": (
            "Beach soccer: barefoot, on sand. The kicker is small and enters the picture "
            "during the run-up; the camera shakes and pans."
        ),
    },
    {
        "id": "lic-set-piece-60fps",
        "group": "set-piece-60fps",
        "file": "real_set_piece_60fps.mp4",
        "sha256": "d5520d7877c45449881b3013fcdeffbd109d8f0ee9f33aee7e97bedad2765561",
        "size": (1080, 1920),
        "duration_ms": 1685,
        "fps": 59.941,
        "source": "set-piece-60fps",
        "sport": "football",
        "skill": "none",
        "conditions": ["multiple_people"],
        "redistribution": "numbers_only",
        "limits": (
            "A lofted set piece, not a shot at goal, seen from behind under floodlights; "
            "the camera pans."
        ),
    },
    {
        "id": "lic-penalty-50fps",
        "group": "penalty-50fps",
        "file": "real_penalty_50fps.mp4",
        "sha256": "ad32f6cf84e1da660d7a6e4ad3981f696ff196f35af8d2a68f722387aa51cdcb",
        "size": (1920, 1080),
        "duration_ms": 1580,
        "fps": 50.0,
        "source": "penalty-50fps",
        "sport": "football",
        "skill": "shooting_basic",
        "conditions": ["good_light", "multiple_people"],
        "redistribution": "numbers_only",
        "limits": (
            "The kicker is about 130 of 1080 pixels tall; spectators in front of the "
            "camera are larger."
        ),
    },
    {
        "id": "lic-penalty-480p",
        "group": "penalty-cup-2010",
        "file": "real_penalty_480p.mp4",
        "sha256": "d1f9d1fb2ea1e0a8f3e2fd9ab2b2eb0298da61eb7ca444353b65de90bc302108",
        "size": (640, 480),
        "duration_ms": 1467,
        "fps": 29.993,
        "source": "penalty-cup-2010",
        "sport": "football",
        "skill": "shooting_basic",
        "conditions": ["good_light", "multiple_people", "occlusion"],
        "redistribution": "numbers_only",
        "limits": (
            "The kicker is about 80 of 480 pixels tall; the referee passes in front of "
            "him before the kick; the camera pans."
        ),
    },
)


NOT_LABELLED = "No human annotation yet; model outputs on it are never ground truth."
UNLABELED = Annotation(
    status="unlabeled",
    method=None,
    annotator=None,
    version=None,
    subject=None,
    coordinate_space=None,
    time_origin=None,
    reference=None,
)


def _video_item(spec: dict[str, Any], sources: dict[str, dict[str, Any]]) -> Item:
    source = sources[spec["source"]]
    width, height = spec["size"]
    return Item(
        fixture_id=spec["id"],
        media="video",
        shot_group=spec["group"],
        split="unassigned",
        coordinate_space="display_normalized",
        time_origin="first_frame",
        source=Source(
            type="licensed_download",
            description=f"{source['title']} ({spec['file']}, cut by cut_clip)",
            url=source["page"],
            author=source["author"],
        ),
        license=License(
            name=source["license"],
            url=source["license_url"],
            redistribution=spec.get("redistribution", "allowed"),
        ),
        sha256=spec["sha256"],
        width=width,
        height=height,
        fps=spec["fps"],
        timing="variable" if spec["fps"] is None else "constant",
        rotation_degrees=spec.get("rotation", 0),
        duration_ms=spec["duration_ms"],
        sport=spec["sport"],
        skill=spec["skill"],
        dominant_foot="unknown",
        camera_view="unknown",
        conditions=spec["conditions"],
        annotation=UNLABELED,
        limits=" ".join([NOT_LABELLED, *([spec["limits"]] if "limits" in spec else [])]),
    )


def build_dataset(sources_file: Path) -> Dataset:
    listing = json.loads(sources_file.read_text(encoding="utf-8"))
    sources = {s["id"]: s for s in listing["sources"]}
    items = [_synthetic_item(*entry) for entry in synthetic()]
    items += [_video_item(spec, sources) for spec in VIDEO]
    return Dataset(schema_name="arty.evaluation_dataset", schema_version=2, items=items)


def write(folder: Path, sources_file: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    dataset = build_dataset(sources_file)
    (folder / "dataset.json").write_text(
        dataset.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    (folder / "dataset.schema.json").write_text(
        json.dumps(schema(), indent=1) + "\n", encoding="utf-8", newline="\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 1:
        raise SystemExit(__doc__)
    root = Path(__file__).resolve().parents[3]
    write(Path(arguments[0]), root / "tests" / "fixtures" / "pose" / "sources.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
