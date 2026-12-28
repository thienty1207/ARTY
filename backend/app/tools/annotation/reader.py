"""Takes another person's export only when the export logic itself could have written it.

Nothing is checked field by field. The draft is built again from the ``labels`` of the export, by
the same edits the page makes, on a clip of which only the stated frames are known; exporting that
draft has to give the same export. Standard library only.

Equal meaning is equal: the order of keys, angles, points and occlusions, and 90 for 90.0. Whole
numbers of the contract (times, frames, sizes, versions) are whole here too.

An export of version 1 has no word about the performer. Without that part the rules of both versions
are the same, so it is read as a version 2 that says nothing there, and refused when it does say
something. The file itself stays as it is.

What one export cannot prove, and what is therefore not checked:

- That the person marked the right frame, point or box: a mark, its uncertainty or a note that
  nothing else in the export repeats is their word.
- The frames it does not mention. A mark is held against the frame next to it only when the export
  states that frame too, and a frame's time only against the clock of the other stated frames.
- What only the real dataset knows about the clip: its shot group, what it was made from, split,
  rate, sport, skill, foot, view, given conditions, and the text of its source, licence and limits.
  With an item these three texts have to be the same in both places; without one they stand alone.
  Whether a dataset could hold such values at all is known to ``dataset.py``, and ``compare`` asks
  it.

A dataset item on its own (``dataset.py``) holds no labels, so it cannot be checked this way: an
item changed after it left the export is not noticed there.
"""

import json
import re
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

from app.tools.annotation.labels import (
    EDITS,
    ONE_PERSON,
    READABLE,
    VERSION,
    Json,
    LabelError,
    closing_limit,
    edits_of,
    export,
    new_draft,
)
from app.tools.annotation.session import CLIP_SCHEMA, MAX_FRAMES, check_clip

NO_EXPORT = "not_an_annotation_export"
CONTRADICTION = "export_contradicts_itself"
SHA256 = re.compile(r"[0-9a-f]{64}")
# Degrees between an angle and the same angle worked out here. The last digits of the mathematics
# library differ between machines, which next to 0 and 180 is worth up to about 2e-6. Every other
# number is passed on as it was read, so it comes out equal.
SAME_ANGLE = 1e-5
# Of a dataset item: passed on by the export, and not to be proven from it.
FROM_THE_DATASET = (
    *("shot_group", "split", "fps", "timing", "sport", "skill"),
    *("dominant_foot", "camera_view", "conditions"),
)
SINCE_VERSION_3 = ("made_from",)  # a clip prepared before that dataset version does not have it
PLACE = ("frame_index", "time_ms", "source_pts_ms")


def _once(pairs: list[tuple[str, Any]]) -> Json:
    if len(dict(pairs)) != len(pairs):  # the later value would hide the earlier one
        raise LabelError(NO_EXPORT)
    return dict(pairs)


def read_file(path: Path) -> Any:
    try:
        return json.loads(path.read_bytes(), object_pairs_hook=_once)
    except LabelError:
        raise
    except (ValueError, RecursionError) as error:
        raise LabelError(f"unreadable:{path.name}") from error


def _as_version_2(given: Json) -> Json:
    version = given["schema_version"]
    if type(version) is not int or version not in READABLE:
        raise LabelError(NO_EXPORT)
    if version == VERSION:
        return given
    said, own = given["labels"], given["dataset_item"]
    if own is not None:
        note = own["annotation"]
        if "performer" in note["reference"]:
            raise LabelError(NO_EXPORT)
        own = own | {"annotation": note | {"reference": note["reference"] | {"performer": None}}}
    if "performer" in said:
        raise LabelError(NO_EXPORT)
    now = {"schema_version": VERSION, "labels": said | {"performer": []}, "dataset_item": own}
    return given | now


def _marks(said: Json) -> list[Json]:
    ends = [phase[end] for phase in said["phases"].values() for end in ("start", "end")]
    marks = [*ends, said["contact"]["mark"], said["deepest_knee_bend"]]
    return [mark for mark in marks if mark is not None]


def stated_frames(given: Json) -> dict[int, Json]:
    """The times of the frames the export mentions."""
    said = given["labels"]
    hidden = [span[end] for span in said["occlusions"] for end in ("first", "last")]
    stated: dict[int, Json] = {}
    who = said.get("performer", [])  # version 1 has none
    for place in (*_marks(said), *hidden, *said["points"], *who):
        index = place["frame_index"]
        if type(index) is not int or not 0 <= index < MAX_FRAMES:
            raise LabelError(NO_EXPORT)
        # Another time for the same frame is left out here, so the export cannot come out equal.
        frame = {"source_pts_ms": place["source_pts_ms"], "pts_ms": place["time_ms"]}
        stated.setdefault(index, frame)
    return stated


def _clip_of(given: Json) -> Json:
    """The facts of the clip as far as the export states them; the other frames have no time."""
    stated = stated_frames(given)
    untimed = {"source_pts_ms": None, "pts_ms": None}
    return {
        "schema_name": CLIP_SCHEMA,
        "schema_version": 1,
        "fixture_id": given["fixture_id"],
        "video_sha256": given["video_sha256"],
        "width": given["display_width"],
        "height": given["display_height"],
        "rotation_degrees": given["rotation_degrees"],
        "variable_frame_rate": False,  # not stated, and no label depends on it
        "duration_ms": given["duration_ms"],
        "frames": [
            {"index": index} | stated.get(index, untimed)
            for index in range(max(stated, default=0) + 1)
        ],
    }


def _clock_runs(clip: Json) -> bool:
    """As ``prepare`` counts: from the first timed frame, forward only, up to the last one, always
    the same distance from the clock of the file."""
    timed = [frame for frame in clip["frames"] if frame["pts_ms"] is not None]
    times = [frame["pts_ms"] for frame in timed]
    origins = {frame["source_pts_ms"] - frame["pts_ms"] for frame in timed}
    return (
        len(origins) <= 1
        and all(a < b for a, b in pairwise(times))
        and all(0 <= time <= clip["duration_ms"] for time in times)
        and clip["frames"][0]["pts_ms"] in (None, 0)
    )


def _item_of(given: Json, clip: Json) -> Json:
    """The dataset item the person was given, before the export added their answer. Its limits still
    have the sentences the export put around them."""
    own = given["dataset_item"]
    known: Json = {"conditions": []}
    if own is not None:
        known = {key: own[key] for key in FROM_THE_DATASET}
        known |= {key: own[key] for key in SINCE_VERSION_3 if key in own}
    return known | {
        "fixture_id": clip["fixture_id"],
        "media": "video",
        "sha256": clip["video_sha256"],
        "coordinate_space": "display_normalized",
        "time_origin": "first_frame",
        "source": given["source"],
        "license": given["license"],
        "limits": given["limits"],
        **{key: clip[key] for key in ("width", "height", "rotation_degrees", "duration_ms")},
    }


def _draft_of(given: Json, clip: Json) -> Json:
    """The person's draft, made again by edits; refused when no edits lead to it."""

    def mark(place: Json | None) -> Json | None:
        if place is None:
            return None
        return {"frame": place["frame_index"], "uncertainty_ms": place["uncertainty_ms"]}

    said = given["labels"]
    fresh = new_draft(clip, given["annotator"])
    spans = [[span[end]["frame_index"] for end in ("first", "last")] for span in said["occlusions"]]
    stated = fresh | {
        "action": said["action"],
        "phases": {
            phase: {"state": p["state"], "start": mark(p["start"]), "end": mark(p["end"])}
            for phase, p in said["phases"].items()
        },
        "contact": {"state": said["contact"]["state"], "mark": mark(said["contact"]["mark"])},
        "deepest_knee_bend": mark(said["deepest_knee_bend"]),
        "kicking_side": said["kicking_side"],
        "occlusions": sorted(spans),
        "points": {str(p["frame_index"]): p["landmarks"] for p in said["points"]},
        "performer": {
            str(mark["frame_index"]): {key: mark[key] for key in mark if key not in PLACE}
            for mark in said["performer"]
        },
        "note": said["note"],
    }
    for edit in edits_of(stated):
        seen = clip
        if "uncertainty_ms" in edit:
            # A mark is no surer than the next timed frame. Between two stated frames there may be
            # others, so only the frames directly beside it show how far that is.
            near = range(edit["frame"] - 1, edit["frame"] + 2)
            frames = [f if f["index"] in near else f | {"pts_ms": None} for f in clip["frames"]]
            seen = clip | {"frames": frames}
        EDITS[edit["type"]](fresh, seen, edit)
    if fresh != stated:
        raise LabelError(NO_EXPORT)
    return fresh


def _ordered(whole: Json) -> Json:
    """A copy with the lists that have no order of their own in one order."""
    said, own = whole["labels"], whole["dataset_item"]
    lists = {
        "angles": sorted(said["angles"], key=lambda a: (a["frame_index"], a["metric_id"])),
        "points": sorted(said["points"], key=lambda p: p["frame_index"]),
        "occlusions": sorted(said["occlusions"], key=lambda span: span["first"]["frame_index"]),
    }
    if own is not None:
        truth = own["annotation"]["reference"]
        angles = sorted(truth["angles"], key=lambda a: (a["time_ms"], a["metric_id"]))
        own = own | {"annotation": own["annotation"] | {"reference": truth | {"angles": angles}}}
    return whole | {"labels": said | lists, "dataset_item": own}


def _same(given: Any, made: Any) -> bool:
    kind = cast(type[Any], type(made))
    if kind is float:
        return type(given) in (int, float) and abs(given - made) <= SAME_ANGLE
    if type(given) is not kind:
        return False
    if kind is dict:
        return given.keys() == made.keys() and all(_same(given[key], made[key]) for key in made)
    if kind is list:
        return len(given) == len(made) and all(map(_same, given, made, strict=True))
    return given == made


def check_export(given: Any) -> None:
    """Refuses what no ``labels.export`` could have written; changes nothing."""
    try:
        json.dumps(given, allow_nan=False)
        given = _as_version_2(given)
        clip = _clip_of(given)
        item = _item_of(given, clip)
        check_clip(clip, item)
        if not SHA256.fullmatch(given["video_sha256"]):
            raise LabelError(NO_EXPORT)
        same = _clock_runs(clip)
        if same:
            draft = _draft_of(given, clip)
            own = item["limits"].removeprefix(ONE_PERSON).removesuffix(closing_limit(draft, clip))
            item |= {"limits": own.strip()}
            made = export(draft, clip, item, given["annotation_version"])
            same = _same(_ordered(given), _ordered(made))
    except (
        KeyError,
        TypeError,
        AttributeError,
        ValueError,
        OverflowError,
        RecursionError,
    ) as error:
        raise LabelError(NO_EXPORT) from error
    if not same:
        raise LabelError(CONTRADICTION)
