"""The committed results of versions 3 and 4 of the subject selection, counted again from the rows
of the same files.

Written from ``prompt17-criteria.json`` (``judge``, ``success``); shares no code with the judge that
wrote the files. It shows that the stated numbers follow from the stated rows, not that the rows are
right: those need the videos.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

EVIDENCE = Path(
    os.environ.get("ARTY_EVIDENCE", Path(__file__).resolve().parents[3] / "tests/evidence/SPEC-003")
)
FILES = ("prompt17-select-v3.json", "prompt17-select-v4.json")
BAD = "onwa"
"""Another person, nobody's place, or somebody while he is absent."""

Clip = dict[str, Any]


def _letters(text: str) -> str:
    return "".join(letter * int(count) for count, letter in re.findall(r"(\d+)(\D)", text))


class Results:
    def __init__(self, name: str) -> None:
        self.data: dict[str, Any] = json.loads(
            (EVIDENCE / "subject" / name).read_text(encoding="utf-8")
        )
        self.clips: list[Clip] = []
        for which, rows in self.data["clips"].items():
            for row in rows:
                clip = dict(zip(self.data["columns"], row, strict=True)) | {"set": which}
                clip |= {key: _letters(clip[key]) for key in ("states", "role", "one_pose")}
                clip["angles"] = _letters(clip["angles"])
                self.clips.append(clip)
        self.rules: dict[str, Any] = self.data["rules"]

    def of(self, **where: Any) -> list[Clip]:
        return [c for c in self.clips if all(c[key] == value for key, value in where.items())]


@pytest.fixture(params=FILES, scope="module")
def results(request: pytest.FixtureRequest) -> Results:
    return Results(request.param)


def _count(clip: Clip, letters: str) -> int:
    return sum(clip["role"].count(letter) for letter in letters)


def _wrong(clip: Clip) -> bool:
    return 10 * _count(clip, BAD) > clip["one_pose"].count("y") > 0


def _right(clip: Clip) -> bool:
    correct = _count(clip, "c")
    return correct > 0 and not _wrong(clip) and 2 * correct >= clip["one_pose"].count("y")


def _accepted(clips: list[Clip], judged: Any) -> int:
    return sum(judged(clip) and clip["accepted"] for clip in clips)


def _coverage(clips: list[Clip]) -> tuple[int, int]:
    return sum(_count(c, "c") for c in clips), sum(c["states"].count("v") for c in clips)


def test_every_clip_was_run_by_every_variant(results: Results) -> None:
    for which, planned in results.data["planned_clips"].items():
        drawn = {c["name"] for c in results.clips if c["set"] == which}
        for variant in "ADR":
            mine = [c["name"] for c in results.of(set=which, variant=variant)]
            assert len(mine) == len(set(mine)) == len(drawn) and set(mine) == drawn
        assert len(drawn | set(results.data["not_drawn"])) >= planned
    assert not results.data["without_result"]
    assert all(clip["failed"] is None for clip in results.clips)


def test_the_groups_follow_from_the_rows(results: Results) -> None:
    assert len(results.data["groups"]) == 27
    for stated in results.data["groups"]:
        mine = results.of(set=stated["set"], group=stated["group"], variant=stated["variant"])
        correct, shown = _coverage(mine)
        assert mine
        assert (stated["coverage"]["n"], stated["coverage"]["of"]) == (correct, shown)
        assert {key: stated[key] for key in ("right", "wrong", "accepted")} == {
            "right": sum(map(_right, mine)),
            "wrong": sum(map(_wrong, mine)),
            "accepted": sum(clip["accepted"] for clip in mine),
        }
        assert stated["right_accepted"] == _accepted(mine, _right)
        assert stated["wrong_accepted"] == _accepted(mine, _wrong)


def test_s1_nobody_else_after_a_right_choice(results: Results) -> None:
    assert results.rules["S1_nobody_else"]["holds"] is True
    for clip in results.clips:
        if clip["variant"] in "DR" and clip["group"] != "wrong_choice":
            assert not (_wrong(clip) and clip["accepted"]), clip["name"]
    today = [c for c in results.clips if c["variant"] == "A" and c["group"] != "wrong_choice"]
    assert _accepted(today, _wrong) > 90  # the same clips do confuse the engine of today


def test_s2_no_wrong_frame_with_an_angle(results: Results) -> None:
    for part in results.rules["S2_wrong_frames"]["parts"]:
        mine = results.of(set="final17", group=part["group"], variant=part["variant"])
        measured = sum(
            role in BAD and angle == "y"
            for clip in mine
            for role, angle in zip(clip["role"], clip["angles"], strict=True)
        )
        frames = sum(len(clip["role"]) for clip in mine)
        assert (part["wrong_and_measured"], part["of_frames"]) == (measured, frames)
        assert part["holds"] is (200 * measured <= frames)


def test_s3_plain_shirts_against_his_own(results: Results) -> None:
    parts = results.rules["S3_plain_shirts"]["parts"]
    assert len(parts) == 6
    letter = {"real_single_kick": "A", "real_punt": "B"}
    plain = results.of(set="final17", group="plain_clothes", variant="D")
    for part in parts:
        side = letter[part["performer"]]
        for key, colour in (("coverage_D", part["colour"]), ("coverage_own", "own")):
            mine = [clip for clip in plain if clip["name"].endswith(f"-{colour}_{side}")]
            assert (part[key]["n"], part[key]["of"]) == _coverage(mine)
        a, b = part["coverage_D"], part["coverage_own"]
        assert part["holds"] is (a["n"] / a["of"] >= b["n"] / b["of"] - 0.1)


def test_s4_to_s6_follow_from_the_rows(results: Results) -> None:
    beside = [
        clip
        for clip in results.of(set="final17", variant="R")
        if clip["name"].split("-")[1] in ("t01", "t02", "t08")
    ]
    assert len(beside) == 12
    assert results.rules["S4_useful_beside_a_double"]["holds"] is (_accepted(beside, _right) >= 9)
    for part in results.rules["S5_nothing_lost"]["parts"]:
        mine = results.of(set=part["set"], group=part["group"], variant="D")
        assert part["right_accepted_D"] == _accepted(mine, _right)
        assert part["holds"] is (part["right_accepted_D"] >= part["needed"])
    for part in results.rules["S6_choosing_again"]["parts"]:
        once, again = (
            results.of(set="confirm", group=part["group"], variant=variant) for variant in "DR"
        )
        right = [_accepted(mine, _right) for mine in (once, again)]
        assert [part["right_accepted_D"], part["right_accepted_R"]] == right
        assert part["holds"] is (right[1] > right[0] and not _accepted(again, _wrong))


def test_the_decision_is_the_one_of_the_criteria(results: Results) -> None:
    held = [results.rules[name]["holds"] for name in results.rules if name[:2] != "S8"]
    assert len(held) == 7
    assert (results.data["decision"] == "READY TO PROPOSE FOR THE APP") is all(held)
