"""Numbers of one method version are never reported as another's (W39): the runner stamps what made
each result, and the judge and the summariser refuse what is mixed, unnamed or not what the caller
says. Every record here is made up."""

import json
from pathlib import Path
from typing import Any

import pytest
from app.tools import subject_select

from tests.support import select_judge17 as j
from tests.support import select_run, select_summary, select_work
from tests.unit.test_select_judge17 import made_work, result, stamp, write

SPEC = type("Spec", (), {"variant": "lite", "sha256": "d" * 64})()


def drop_stamp(path: Path) -> None:
    content = json.loads(path.read_text(encoding="utf-8"))
    del content["made_by"]
    write(path, content)


def restamp(path: Path, maker: dict[str, Any]) -> None:
    write(path, json.loads(path.read_text(encoding="utf-8")) | {"made_by": maker})


# ---- the runner ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("variant", "alone", "version"),
    [("D", False, 3), ("R", False, 3), ("D", True, 7), ("R", True, 7), ("C", True, 3)],
)
def test_the_maker_is_the_version_that_ran(variant: str, alone: bool, version: int) -> None:
    told = select_run.made_by(variant, alone, SPEC)
    assert told["method"]["name"] == "subject_select"
    assert told["method"]["version"] == version
    assert len(told["method"]["code_sha256"]) == 64
    assert told["model"] == {"variant": "lite", "sha256": "d" * 64}


def test_the_whole_picture_has_no_method_version() -> None:
    assert select_run.made_by("A", True, SPEC)["method"]["version"] is None


def test_a_module_that_does_not_say_its_version_is_not_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subject_select, "__doc__", "A method.")
    with pytest.raises(SystemExit, match="which version"):
        select_run.made_by("D", False, SPEC)


# ---- the judge -----------------------------------------------------------------------------------


def judged(work: Path, out: Path, *more: str) -> int:
    command = ["judge", "--work", str(work), "--set", "final17", "--results", "v1"]
    return j.main([*command, *more, "--out", str(out)])


def run_of_one(tmp_path: Path) -> tuple[Path, str]:
    work, (one, _) = made_work(tmp_path)
    for variant in ("A", "D", "R"):
        result(work, "v1", variant, one, "ffffff")
    return work, one


def test_a_correct_folder_becomes_a_table_that_names_its_maker(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("numpy")
    work, _ = run_of_one(tmp_path)
    assert judged(work, tmp_path / "records.json") == 0
    assert "subject_select version 7" in capsys.readouterr().out
    command = ["--records", str(tmp_path / "records.json"), "--version", "7"]
    # The second clip of the made world has no result: the table says so and does not exit 0.
    assert select_summary.main([*command, "--out", str(tmp_path / "table.json")]) == 1
    table = json.loads((tmp_path / "table.json").read_text(encoding="utf-8"))
    assert table["made_by"] == {
        "method": stamp("D")["method"],
        "whole_picture": stamp("A")["method"],
        "model": {"variant": "lite", "sha256": "d" * 64},
    }
    assert set(table["runs"]) == {"A", "v7 D", "v7 R"}
    assert table["complete"] is False and table["without_result"]


@pytest.mark.parametrize(
    ("variant", "maker", "says"),
    [
        ("R", stamp("R", version=3), "more than one method"),
        ("R", stamp("R", sha256="e" * 64), "more than one model"),
        ("D", stamp("D") | {"method": stamp("D")["method"] | {"code_sha256": "e" * 64}}, "method"),
        ("A", stamp("D"), "names no method version"),
    ],
    ids=["version", "model", "code", "a method's stamp on the whole picture"],
)
def test_a_folder_that_mixes_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    variant: str,
    maker: dict[str, Any],
    says: str,
) -> None:
    work, one = run_of_one(tmp_path)
    restamp(work / "v1" / "lite" / variant / f"{one}.json", maker)
    with pytest.raises(SystemExit):
        judged(work, tmp_path / "records.json")
    assert says in capsys.readouterr().err
    assert not (tmp_path / "records.json").exists()


def test_a_later_round_of_another_version_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work, one = run_of_one(tmp_path)
    result(work, "v2", "R", one, "ffffff")
    restamp(work / "v2" / "lite" / "R" / f"{one}.json", stamp("R", version=3))
    with pytest.raises(SystemExit):
        judged(work, tmp_path / "records.json", "--results-r", "v2")
    assert "more than one method" in capsys.readouterr().err


def test_a_result_that_names_no_version_is_refused_by_judge_and_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    work, one = run_of_one(tmp_path)
    result(work, "v1", "D", one, "ffllll")  # `again` would choose for this one
    drop_stamp(work / "v1" / "lite" / "D" / f"{one}.json")
    before = (work / "open" / "selections.json").read_bytes()
    with pytest.raises(SystemExit):
        judged(work, tmp_path / "records.json")
    assert "was made before a result named what made it" in capsys.readouterr().err
    with pytest.raises(select_work.WorkError, match="names no method version"):
        j.again(work, "v1", 2)
    assert (work / "open" / "selections.json").read_bytes() == before


# ---- the summariser ------------------------------------------------------------------------------

STEPS = list(range(0, 1000, 100))


def entry(name: str, group: str, set_name: str = "confirm", drawn: bool = True) -> dict[str, Any]:
    why = None if drawn else "no room"
    return {"set": set_name, "group": group, "name": name, "drawn": drawn, "why": why}


def record(
    of: dict[str, Any], states: str = "v" * 10, role: str = "c" * 10, **changes: Any
) -> dict[str, Any]:
    return {
        **{k: of[k] for k in ("set", "group", "name")},
        "variant": "D",
        "failed": None,
        "states": states,
        "role": role,
        "times_ms": STEPS,
        "diffs": {"knee": [None] * 10},
        "clip": {"accepted": True, "right": True, "wrong": False},
        "switches": {"role": 0},
        "choices": 1,
        "total_ms": 100.0,
        "frames": 10,
    } | changes


def content(
    entries: list[dict[str, Any]], records: list[dict[str, Any]], version: int = 7
) -> dict[str, Any]:
    maker = {"method": stamp("D", version)["method"], "model": stamp("D")["model"]}
    return {"made_by": maker, "planned": entries, "records": records}


def test_the_numbers_of_a_row_by_hand() -> None:
    a, b, c = (entry(name, "one_person") for name in "abc")
    knee: dict[str, Any] = {"knee": [[1.0, 3.0], None, [None, 5.0], *[None] * 7]}
    table = select_summary.summarize(
        [
            content(
                [a, b, c],
                [
                    # 100 to 700 ms: 600 ms, long, and found again on the performer.
                    record(a, role="c" + "l" * 7 + "cc", diffs=knee, total_ms=200.0),
                    # 100 to 600 ms: 500 ms, which is not more than 500.
                    record(b, role="c" + "l" * 6 + "ccc"),
                    # From 100 ms to the end, through a frame in which he is outside the picture.
                    record(
                        c,
                        states="vvvvtvvvvv",
                        role="cuuueuuuuu",
                        clip={"accepted": False, "right": True, "wrong": False},
                    ),
                ],
            )
        ],
        7,
    )
    found = table["runs"]["v7 D"]["one person"]
    # Visible frames 10 + 10 + 9 = 29: correct 3 + 4 + 1 = 8, lost 7 + 6 = 13, undecided 8.
    assert (found["visible_frames"], found["correct"], found["lost"], found["undecided"]) == (
        29,
        round(8 / 29, 4),
        round(13 / 29, 4),
        round(8 / 29, 4),
    )
    assert (found["long_losses"], found["back_right"], found["never_back"]) == (2, 1, 1)
    assert (found["accepted_right"], found["right_but_not_accepted"]) == (2, 1)
    assert (found["knee_n"], found["knee_abs_diff_median"]) == (3, 3.0)
    assert found["ms_per_frame_median"] == 10.0


def test_the_clips_of_the_plan_and_those_left_out() -> None:
    """The plan of the three sets, all drawn: the choice is the test in 24 clips. In the run of
    Prompt 18 besides, 32 clips of another_person and 14 of distance could not be drawn."""
    plan = j.plan(("final17", "p15", "confirm"))
    entries = [entry(p.item.name, p.item.group, p.item.set) for p in plan]
    table = select_summary.summarize([content(entries, [record(e) for e in entries])], 7)
    assert table["clips"] == {
        "planned": 496,
        "drawn": 496,
        "in_table": 472,
        "left_out": 24,
        "not_drawn": 0,
    }
    assert table["clips_per_group"]["selection"] == 16
    assert table["clips_per_group"]["wrong_choice"] == 8
    rows = table["runs"]["v7 D"]
    assert rows["one person"]["clips"] == 146 + 14
    assert rows["others in the clip"]["clips"] == 280 + 32
    assert table["complete"] is True


def test_development_not_drawn_and_unjudged_clips_are_said() -> None:
    kept, unjudged = entry("a", "one_person"), entry("b", "two_people")
    developed = entry("c", "one_person", "development17")
    absent = entry("d", "distance", "p15", drawn=False)
    records = [record(kept), record(unjudged, failed="no result file"), record(developed)]
    table = select_summary.summarize([content([kept, unjudged, developed, absent], records)], 7)
    assert [e["name"] for e in table["left_out"]] == ["c"]
    assert [e["why"] for e in table["not_drawn"]] == ["no room"]
    assert table["without_result"][0]["why"] == "no result file"
    assert table["complete"] is False
    assert table["runs"]["v7 D"]["others in the clip"]["clips"] == 0


def refused(judged_files: list[dict[str, Any]], version: int = 7) -> str:
    with pytest.raises(select_work.WorkError) as error:
        select_summary.summarize(judged_files, version)
    return str(error.value)


def test_another_version_than_the_one_reported_is_refused() -> None:
    one = entry("a", "one_person")
    assert "of version 7, not of version 3" in refused([content([one], [record(one)])], 3)


def test_records_of_two_versions_are_refused() -> None:
    one, two = entry("a", "one_person"), entry("b", "one_person")
    mixed = [content([one], [record(one)]), content([two], [record(two)], 3)]
    assert "more than one method" in refused(mixed)


def test_old_records_without_a_version_are_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    one = entry("a", "one_person")
    old = content([one], [record(one)])
    del old["made_by"]
    write(tmp_path / "old.json", old)
    command = ["--records", str(tmp_path / "old.json"), "--version", "7"]
    with pytest.raises(SystemExit):
        select_summary.main([*command, "--out", str(tmp_path / "table.json")])
    assert "name no method version" in capsys.readouterr().err
    assert not (tmp_path / "table.json").exists()


def test_a_clip_twice_or_a_variant_that_misses_one_is_refused() -> None:
    one, two = entry("a", "one_person"), entry("b", "one_person")
    assert "judged twice" in refused([content([one], [record(one), record(one)])])
    part = [record(one), record(two), record(one, variant="R")]
    assert "not every drawn clip" in refused([content([one, two], part)])
