"""Turns the records of `select_judge17 judge` into the published table of the selection benchmark
(arty.selection_benchmark), and says which method and model made the numbers.

    python -m tests.support.select_summary --records OUT.json --version 7 --out TABLE.json

It refuses records that name no method version, records of more than one method or model, and a
version other than the one the caller says he reports (W39). The clips in which the choice is put
off, falls on nobody or falls on the wrong person on purpose are not in the table; they are listed
with that reason, as are the clips without a judged result. Records of ``select_run --fewer-looks``
need ``--fewer-looks`` here too, and every row of them says so: shares count the pictures looked at,
and the time of a picture is that of a decoded one. Standard library only.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from statistics import fmean, median
from typing import Any

from app.tools.private_data import is_protected

from tests.support import select_work

GROUPS = {
    "one person": ("one_person", "plain_clothes", "distance"),
    "others in the clip": ("two_people", "another_person", "same_clothes", "trunk_only"),
}
LEFT_OUT = {
    "selection": "the choice is put off or falls on nobody: it tests choosing, not following",
    "wrong_choice": "the user chooses another person on purpose: right and wrong are not his",
}
DEVELOPMENT = "a clip the method was developed on"
DEFINITIONS = {
    "shares": "of the frames in which the performer is visible, over the clips of the row",
    "lost": "the method follows nobody there; undecided: it cannot be said whom it follows",
    "loss": "from a visible frame on which nobody is followed to the next visible one on which "
    "somebody is; long when the frames without reach more than 500 ms",
    "ms_per_frame_median": "the median over the clips of the clip's time over its frames",
    "knee_abs_diff_median": "degrees, each knee of each frame that has both angles",
}
FEWER_LOOKS = {
    "frames": "the shares and losses count only the pictures that were looked at; a skipped one is "
    "no observation",
    "ms_per_frame_median": "the median over the clips of the clip's time over its decoded frames",
}
FOLLOWED = {"c": "correct", "o": "wrong", "n": "wrong", "w": "wrong"}
UNFOLLOWED = {"l": "lost", "u": "undecided", "s": "undecided"}
LONG_MS = 500


def losses(record: dict[str, Any]) -> list[tuple[int, str | None]]:
    """(milliseconds, the letter with which he is followed again or None) of each loss."""
    found: list[tuple[int, str | None]] = []
    since = last = None
    for state, letter, time in zip(
        record["states"], record["role"], record["times_ms"], strict=True
    ):
        if state != "v":
            continue
        if letter in UNFOLLOWED:
            since, last = time if since is None else since, time
        elif since is not None:
            found.append((last - since, letter))
            since = None
    if since is not None:
        found.append((last - since, None))
    return found


def row(records: Sequence[dict[str, Any]], variant: str) -> dict[str, Any]:
    seen = {"correct": 0, "wrong": 0, "lost": 0, "undecided": 0}
    knees: list[float] = []
    for record in records:
        for state, letter in zip(record["states"], record["role"], strict=True):
            if state != "v":
                continue
            kind = FOLLOWED.get(letter) or UNFOLLOWED.get(letter)
            if kind is None:
                raise select_work.WorkError(f"{record['name']}: a visible frame marked {letter!r}")
            seen[kind] += 1
        knees += [v for pair in record["diffs"]["knee"] if pair for v in pair if v is not None]
    visible = sum(seen.values())
    long = [back for r in records for length, back in losses(r) if length > LONG_MS]
    spent = [
        r["total_ms"] / r.get("decoded", r["frames"]) for r in records if r["total_ms"] is not None
    ]
    looks = {k: sum(r[k] for r in records if k in r) for k in ("decoded", "looked_at")}
    clips = [r["clip"] for r in records]
    return {
        "clips": len(records),
        "accepted_right": sum(c["accepted"] and c["right"] for c in clips),
        "accepted_wrong": sum(c["accepted"] and c["wrong"] for c in clips),
        "right_but_not_accepted": sum(c["right"] and not c["accepted"] for c in clips),
        "visible_frames": visible,
        **{kind: round(n / visible, 4) if visible else None for kind, n in seen.items()},
        "switches": sum(r["switches"]["role"] for r in records),
        "long_losses": len(long),
        "back_right": sum(back == "c" for back in long),
        "back_wrong": sum(back is not None and back != "c" for back in long),
        "never_back": sum(back is None for back in long),
        "choices_again_per_clip": (
            round(fmean(r["choices"] - 1 for r in records), 3)
            if variant == "R" and records
            else None
        ),
        "ms_per_frame_median": round(median(spent), 1) if spent else None,
        "knee_abs_diff_median": round(median(knees), 2) if knees else None,
        "knee_n": len(knees),
        **(looks if any("looked_at" in r for r in records) else {}),
    }


def summarize(
    judged: Sequence[dict[str, Any]], version: int, fewer_looks: bool = False
) -> dict[str, Any]:
    """``judged``: the contents of one or more files that `select_judge17 judge` wrote."""
    for content in judged:
        named: dict[str, Any] = content.get("made_by") or {}
        if not named.get("method"):
            raise select_work.WorkError(
                "these records name no method version: they were made before a result named what "
                "made it, and nobody may guess it. Run the clips again and judge them again."
            )
    maker = judged[0]["made_by"]
    if any(content["made_by"] != maker for content in judged):
        raise select_work.WorkError("the records are of more than one method or model")
    if maker["method"]["version"] != version:
        raise select_work.WorkError(
            f"these records are of version {maker['method']['version']}, not of version {version}"
        )
    if ("rate" in maker["method"]) != fewer_looks:
        raise select_work.WorkError(
            "these records are of fewer looks: say --fewer-looks"
            if not fewer_looks
            else "these records are of every picture, not of fewer looks"
        )
    planned: dict[tuple[str, str], dict[str, Any]] = {}
    records: dict[tuple[str, str, str], dict[str, Any]] = {}
    for content in judged:
        for entry in content["planned"]:
            key = (entry["set"], entry["name"])
            if entry["drawn"] or key not in planned:
                planned[key] = entry
        for record in content["records"]:
            key = (record["variant"], record["set"], record["name"])
            if key in records:
                raise select_work.WorkError(f"a clip is judged twice: {' '.join(key)}")
            records[key] = record
    drawn = {key: e for key, e in planned.items() if e["drawn"]}
    variants = sorted({variant for variant, _, _ in records})
    if not drawn or set(records) != {(v, *key) for v in variants for key in drawn}:
        raise select_work.WorkError("not every drawn clip has a record of every variant")
    group_of = {g: name for name, groups in GROUPS.items() for g in groups}
    left_out: list[dict[str, Any]] = []
    kept: dict[tuple[str, str], str] = {}
    per_group = dict.fromkeys([*group_of, *LEFT_OUT], 0)
    for (set_name, name), entry in drawn.items():
        group = entry["group"]
        if group not in per_group:
            raise select_work.WorkError(f"a group the table does not know: {group}")
        per_group[group] += 1
        why = DEVELOPMENT if set_name == "development17" else LEFT_OUT.get(group)
        if why:
            left_out.append({"set": set_name, "group": group, "name": name, "why": why})
        else:
            kept[(set_name, name)] = group_of[group]
    failed: list[dict[str, Any]] = []
    runs: dict[str, dict[str, Any]] = {}
    for variant in variants:
        label = variant if variant == "A" else f"v{version} {variant}"
        label += " fewer looks" if fewer_looks else ""
        runs[label] = {}
        for title in GROUPS:
            mine: list[dict[str, Any]] = []
            for key in (k for k, t in kept.items() if t == title):
                record = records[(variant, *key)]
                if record["failed"] is None:
                    mine.append(record)
                else:
                    failed.append(
                        {"variant": variant, "set": key[0], "name": key[1], "why": record["failed"]}
                    )
            runs[label][title] = row(mine, variant)
    return {
        "schema": "arty.selection_benchmark/2",
        "made_by": maker,
        "groups_of_clips": {title: list(groups) for title, groups in GROUPS.items()},
        "clips": {
            "planned": len(planned),
            "drawn": len(drawn),
            "in_table": len(kept),
            "left_out": len(left_out),
            "not_drawn": len(planned) - len(drawn),
        },
        "clips_per_group": per_group,
        "complete": not failed,
        "definitions": DEFINITIONS | (FEWER_LOOKS if fewer_looks else {}),
        "runs": runs,
        "without_result": failed,
        "left_out": left_out,
        "not_drawn": [
            {k: e[k] for k in ("set", "group", "name", "why")}
            for e in planned.values()
            if not e["drawn"]
        ],
    }


def told(table: dict[str, Any]) -> str:
    method, model = table["made_by"]["method"], table["made_by"]["model"]
    counts = table["clips"]
    lines = [
        f"{method['name']} version {method['version']}, code {method['code_sha256'][:16]}"
        + (", FEWER LOOKS" if "rate" in method else ""),
        f"model {model['variant']} sha256 {model['sha256']}",
        ", ".join(f"{name} {n}" for name, n in counts.items()),
        ", ".join(f"{group} {n}" for group, n in table["clips_per_group"].items()),
    ]
    for label, groups in table["runs"].items():
        for title, found in groups.items():
            shown = ("clips", "accepted_right", "accepted_wrong", "correct", "lost", "never_back")
            if "looked_at" in found:
                shown += ("choices_again_per_clip", "decoded", "looked_at")
            lines.append(
                f"{label:6}"
                + " " * (len(label) > 6)
                + f"{title:20}"
                + " ".join(f"{k}={found[k]}" for k in shown)
            )
    if not table["complete"]:
        lines.append(f"INCOMPLETE: {len(table['without_result'])} results missing or unreadable")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=Path, nargs="+", required=True)
    parser.add_argument("--version", type=int, required=True, help="the version being reported")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fewer-looks", action="store_true", help="the rate was lowered (S4)")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if any(is_protected(path) for path in (*args.records, args.out)):
        parser.error("this is for clips that the repository draws, not for a protected folder")
    try:
        select_work.new_outputs([args.out])
        judged = [json.loads(path.read_text(encoding="utf-8")) for path in args.records]
        table = summarize(judged, args.version, args.fewer_looks)
        select_work.write_new(args.out, json.dumps(table, indent=1))
    except select_work.WorkError as error:
        parser.error(str(error))
    print(told(table), end="")
    return 0 if table["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
