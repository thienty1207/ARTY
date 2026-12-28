"""K1 to K4 of the committed selection results, counted again from the rows of that same file.

Written from ``tests/evidence/SPEC-003/subject/prompt16c-criteria.json`` (``clip_rules``,
``success``) and shares no code with the judge that wrote the file. It shows that the stated numbers
follow from the stated rows, not that the rows are right: those need the videos.

The rows hold one letter per frame and nothing about occlusion, size, or whether a frame that is
not judged (``x``) had a pose. So the coverage half of K2 cannot be counted here, and a clip with no
judged frame at all cannot be settled: the criteria do not say whether its poses make it a right
clip.
"""

import json
import re
from pathlib import Path
from typing import Any

SUBJECT = Path(__file__).resolve().parents[3] / "tests" / "evidence" / "SPEC-003" / "subject"
RESULTS = SUBJECT / "prompt16c-select-v1.json"

SETS = {"p15": "another_person", "new": "two_people"}
ONE_PERSON = ("s01-", "s02-", "s05-", "s13-")

Clip = dict[str, Any]


def _rows(data: dict[str, Any], name: str) -> list[Clip]:
    found = [dict(zip(data["columns"], row, strict=True)) for row in data["clips"][f"lite|{name}"]]
    for clip in found:
        clip["letters"] = "".join(
            letter * int(count) for count, letter in re.findall(r"(\d+)(\D)", clip["role"])
        )
    return found


def _poses(clip: Clip) -> int:
    return sum(clip["letters"].count(letter) for letter in "cuona")


def _wrong(clip: Clip) -> bool:
    bad = sum(clip["letters"].count(letter) for letter in "ona")
    return 10 * bad > _poses(clip) > 0


def _count(rows: list[Clip], variant: str) -> tuple[int, int, int]:
    """Wrong accepted, right accepted, and accepted clips that have no judged frame."""
    mine = [clip for clip in rows if clip["variant"] == variant and clip["accepted"]]
    wrong = sum(_wrong(clip) for clip in mine)
    right = sum(_poses(clip) > 0 and not _wrong(clip) for clip in mine)
    unjudged = sum(set(clip["letters"]) == {"x"} for clip in mine)
    return wrong, right, unjudged


def _coverage(rows: list[Clip], variant: str) -> dict[str, int]:
    mine = [clip for clip in rows if clip["variant"] == variant]
    states = "".join(
        letter * int(count)
        for clip in mine
        for count, letter in re.findall(r"(\d+)(\D)", clip["states"])
    )
    return {"n": sum(clip["letters"].count("c") for clip in mine), "of": states.count("v")}


def _data() -> dict[str, Any]:
    return dict(json.loads(RESULTS.read_text(encoding="utf-8")))


def test_k1_wrong_accepted_follows_from_the_rows() -> None:
    data = _data()
    rule = data["success"]["rules"]["K1_wrong_accepted"]
    for name, group in SETS.items():
        rows = [clip for clip in _rows(data, name) if clip["group"] == group]
        a, b, d = (_count(rows, variant)[0] for variant in "ABD")
        holds = 3 * d <= a and d < b
        assert rule["sets"][name] == {"A": a, "B": b, "D": d, "holds": holds}, name


def test_k2_right_kept_follows_from_the_rows_as_far_as_they_reach() -> None:
    data = _data()
    rule = data["success"]["rules"]["K2_right_kept"]
    for name, group in SETS.items():
        rows = [clip for clip in _rows(data, name) if clip["group"] == group]
        stated = rule["sets"][name]
        for variant in "AD":
            _, right, unjudged = _count(rows, variant)
            assert right <= stated[f"right_accepted_{variant}"] <= right + unjudged, (name, variant)
        coverage = stated["uncovered_large_D"]
        kept = stated["right_accepted_D"] >= stated["right_accepted_A"]
        assert stated["holds"] == (kept and 10 * coverage["n"] >= 6 * coverage["of"]), name
    assert rule["holds"] == all(rule["sets"][name]["holds"] for name in SETS)


def test_k3_no_new_person_follows_from_the_rows() -> None:
    data = _data()
    rule = data["success"]["rules"]["K3_no_new_person"]
    rows = [c for c in _rows(data, "new") if c["group"] == "two_people" and c["variant"] == "D"]
    wrong = sum(clip["letters"].count(letter) for clip in rows for letter in "ona")
    frames = sum(len(clip["letters"]) for clip in rows)
    assert (rule["D"]["n"], rule["D"]["of"]) == (wrong, frames)
    assert rule["holds"] == (100 * wrong <= 2 * frames)


def test_k4_one_person_follows_from_the_rows() -> None:
    data = _data()
    rule = data["success"]["rules"]["K4_one_person"]
    rows = [clip for clip in _rows(data, "new") if clip["name"].startswith(ONE_PERSON)]
    a, d = _coverage(rows, "A"), _coverage(rows, "D")
    assert {k: rule["A"][k] for k in a} == a
    assert {k: rule["D"][k] for k in d} == d
    assert rule["holds"] == (d["n"] / d["of"] >= a["n"] / a["of"] - 0.05)
