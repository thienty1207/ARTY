"""P16C-QA-2: the angle, phase and kicking-side groups of ``evaluate`` against a second counter
written from ``prompt16c-evaluation.md`` and the metric definitions of the football fixtures README,
in ``all``, ``by_split`` and ``by_condition``. The engine's results are hand-made and are the input
of both counters. Everything here is made up; no number says anything about real video."""

import random
from typing import Any

from app.tools.dataset import Prediction, evaluate

from tests.support import performer_check as check
from tests.unit.test_dataset import _angle, _clip, _dataset, _phases, _reference, _video

PHASES = ("approach", "preparation", "swing", "follow_through")
# metric -> (labelled value, values of the engine around the two limits of "false acceptance")
METRIC = {
    "left_knee_angle": (90.0, (90.0, 100.0, 100.5, 104.0, 106.0, 121.0, None)),
    "right_knee_angle": (90.0, (90.0, 80.0, 79.5, 105.0, 105.5, None)),
    "trunk_lean_image_plane": (179.0, (179.0, -179.0, -171.0, -170.0, 0.0, None)),
}
Ratio = tuple[int, int, int]  # numerator, denominator, sources of the denominator


def _rate(found: list[tuple[str, bool]]) -> Ratio:
    """One (source, counts in the numerator) per thing of the denominator."""
    return sum(hit for _, hit in found), len(found), len({source for source, _ in found})


def _angles(one: dict[str, Any], out: dict[str, Any]) -> None:
    said, motion, times = one["said"], one["motion"], one["times"]
    for metric, (truth, _) in METRIC.items():
        marks = [a for a in said["angles"] if a["metric_id"] == metric]
        clip = check.Clip(  # one metric of one clip is one question (W30)
            "-",
            "-",
            (),
            True,
            tuple(check.Mark(a["time_ms"], "visible", "") for a in marks),
            tuple(check.Frame(t, 1, True) for t in times),
        )
        series = next(s.values for s in motion.motion.series if s.metric_id == metric)
        values = dict(zip(times, series, strict=True))
        for label, (_, why_not, frame) in zip(marks, check.pair(clip), strict=True):
            out["labels"].append(
                why_not or ("measured" if values[frame.time_ms] is not None else "unknown")
            )
            if frame is None:
                continue
            value = values[frame.time_ms]
            out["rejected"].append((one["source"], value is None))
            if value is not None:
                turn = abs(value - truth) % 360
                error = min(turn, 360 - turn)
                wrong = error > max(10.0, label["uncertainty_degrees"])
                out["accepted"].append((one["source"], wrong))
                out["errors"].append((one["source"], one["name"]))


def _phase(one: dict[str, Any], out: dict[str, Any]) -> None:
    label, seen = one["said"]["phases"], one["spans"]
    if label is None:
        return
    judged = PHASES if label["scope"] == "complete" else label["labelled_phase_ids"]
    drawn = {i["phase_id"]: i for i in label["intervals"]}
    for phase in judged:
        if phase not in drawn:
            out["extra"].append((one["source"], phase in seen))
            continue
        out["missed"].append((one["source"], phase not in seen))
        ends = (drawn[phase]["start_ms"], drawn[phase]["end_ms"])
        out["bounds"] += [
            (one["source"], None) for end in ends if end is not None and phase in seen
        ]


def expected(clips: list[dict[str, Any]], in_dataset: int) -> dict[str, Any]:
    """The clips of one part or slice, with and without a result of the engine."""
    out: dict[str, Any] = {
        k: [] for k in ("labels", "rejected", "accepted", "errors", "missed", "extra", "bounds")
    }
    kicking = dict.fromkeys(("labels", "correct", "wrong", "unknown", "given_by_user"), 0)
    sample = {
        g: {k: set() for k in ("labelled", "predicted", "eligible")}
        for g in ("angles", "phases", "kicking_side")
    }
    for one in clips:
        said, source = one["said"], one["source"]
        has = {
            "angles": bool(said["angles"]),
            "phases": said["phases"] is not None,
            "kicking_side": said["kicking_side"] is not None,
        }
        for group in (g for g in has if has[g]):
            sample[group]["labelled"].add(source)
            if one["motion"] is not None:
                sample[group]["predicted"].add(source)
        if one["motion"] is None:
            continue
        before = len(out["rejected"])
        _angles(one, out)
        if len(out["rejected"]) > before:
            sample["angles"]["eligible"].add(source)
        _phase(one, out)
        if has["phases"]:  # a phase label always judges at least one phase
            sample["phases"]["eligible"].add(source)
        if has["kicking_side"]:
            side = one["motion"].motion.kicking_side
            kicking["labels"] += 1
            if side.source == "user_dominant_foot":
                kicking["given_by_user"] += 1
                continue
            sample["kicking_side"]["eligible"].add(source)
            answer = (
                "unknown"
                if side.source is None
                else "correct"
                if side.side == said["kicking_side"]
                else "wrong"
            )
            kicking[answer] += 1
    return {
        "angle_labels": {
            "total": len(out["labels"]),
            **{
                k: out["labels"].count(k)
                for k in ("measured", "unknown", "without_frame", "ambiguous_frame")
            },
        },
        "false_acceptance": _rate(out["accepted"]),
        "false_rejection": _rate(out["rejected"]),
        "phases_missed": _rate(out["missed"]),
        "phases_that_should_not_exist": _rate(out["extra"]),
        "angle_error_degrees": (len(out["errors"]), len({s for s, _ in out["errors"]})),
        "angle_error_degrees_per_clip": (
            len({n for _, n in out["errors"]}),
            len({s for s, _ in out["errors"]}),
        ),
        "phase_boundary_error_ms": (len(out["bounds"]), len({s for s, _ in out["bounds"]})),
        "kicking_side": kicking,
        "samples": {
            group: {"sources_in_dataset": in_dataset}
            | {f"sources_{k}": len(v) for k, v in found.items()}
            for group, found in sample.items()
        },
    }


def compare(where: tuple[Any, ...], got: dict[str, Any], want: dict[str, Any]) -> None:
    assert got["angle_labels"] == want["angle_labels"], (where, "angle_labels")
    for name in (
        "false_acceptance",
        "false_rejection",
        "phases_missed",
        "phases_that_should_not_exist",
    ):
        numerator, denominator, sources = want[name]
        found = got[name]
        # without any phase label: "not judged" instead of a ratio of nothing
        if (
            name == "phases_that_should_not_exist"
            and not want["samples"]["phases"]["sources_eligible"]
        ):
            assert found == "not judged", (where, name, found)
            continue
        assert (found["numerator"], found["denominator"], found["rate"]) == (
            numerator,
            denominator,
            round(numerator / denominator, 4) if denominator else None,
        ), (where, name, found, want[name])
        assert (found["sources"], found["few_sources"]) == (sources, sources < 20), (
            where,
            name,
            found,
            sources,
        )
        assert bool(found.get("reason")) == (not denominator), (where, name, found)
    for name in ("angle_error_degrees", "angle_error_degrees_per_clip", "phase_boundary_error_ms"):
        count, sources = want[name]
        found = got[name]
        assert (found["count"], found["sources"], found["few_sources"]) == (
            count,
            sources,
            sources < 20,
        ), (
            where,
            name,
            found,
            want[name],
        )
    assert {k: got["kicking_side"][k] for k in want["kicking_side"]} == want["kicking_side"], (
        where,
        "kicking",
    )
    for group, sample in want["samples"].items():
        assert got["samples"][group] == sample, (
            where,
            "samples",
            group,
            got["samples"][group],
            sample,
        )


def _spans(rng: random.Random, times: list[int]) -> dict[str, tuple[int, int]]:
    """What the engine saw: some of the four phases, one after another, on frames of the clip."""
    names = [p for p in PHASES if rng.random() < 0.55]
    if len(times) < 2 * len(names):
        return {}
    ends = sorted(rng.sample(times, 2 * len(names)))
    return {p: (ends[2 * i], ends[2 * i + 1]) for i, p in enumerate(names)}


def _labelled_phases(rng: random.Random, last: int) -> Any:
    partial = rng.random() < 0.5
    looked = [p for p in PHASES if not partial or rng.random() < 0.5] or ["swing"]
    names = [p for p in looked if rng.random() < 0.6]
    if last + 1 < 2 * len(names):
        names = []
    ends = sorted(rng.sample(range(last + 1), 2 * len(names)))
    spans = {}
    for i, name in enumerate(names):
        start, end = ends[2 * i], ends[2 * i + 1]
        spans[name] = rng.choice(((start, end), (start, end), (start, None), (None, end)))
    return _phases("partial" if partial else "complete", looked if partial else None, **spans)


def _one(rng: random.Random, name: str, sha: str) -> dict[str, Any]:
    times = [0]
    for _ in range(rng.randint(2, 9)):
        times.append(times[-1] + rng.choice((1, 2, 3, 3, 17, 33)))
    series = {m: [rng.choice(values) for _ in times] for m, (_, values) in METRIC.items()}
    foot = rng.choice((None, None, "left", "right"))
    side = rng.choice((None, "left", "right"))
    spans = _spans(rng, times)
    found = _clip(times, series, spans, side=side, foot=foot)

    angles = []
    for metric, (truth, _) in METRIC.items():
        if rng.random() < 0.5:
            moments = {
                min(times[-1], max(0, t + rng.choice((0, 0, 0, 1, -1, 5))))
                for t in rng.sample(times, rng.randint(1, len(times)))
            }
            angles += [
                _angle(
                    t, truth, metric, uncertainty_degrees=rng.choice((0.0, 1.0, 10.0, 15.0, 30.0))
                )
                for t in sorted(moments)
            ]
    phases = _labelled_phases(rng, times[-1]) if rng.random() < 0.5 else None
    kicked = rng.choice((None, "left", "right"))
    looked_at_swing = phases and "swing" in (phases["labelled_phase_ids"] or PHASES)
    if looked_at_swing and all(i["phase_id"] != "swing" for i in phases["intervals"]):
        kicked = None  # the label contract: no swing, so no kicking leg
    if not angles and phases is None and kicked is None:
        angles = [_angle(0, 90.0)]
    said = _reference(angles=angles, phases=phases, kicking_side=kicked)

    composed = rng.random() < 0.3
    group = rng.choice([f"g{i}" for i in range(7)])
    others = [g for g in (*(f"g{i}" for i in range(7)), "x", "y") if g != group]
    made_from = rng.sample(others, rng.choice((0, 1, 2))) if composed else []
    item = _video(
        name,
        sha,
        duration_ms=times[-1],
        shot_group=group,
        annotation={"reference": said}
        | ({"status": "synthetic", "method": "generator_formula"} if composed else {}),
    )
    item |= {
        "made_from": made_from,
        "conditions": rng.sample(("good_light", "low_light", "occlusion"), rng.randint(0, 2)),
    }
    if composed:
        item["source"] = item["source"] | {"type": "composed_footage"}
    return {
        "item": item,
        "said": said,
        "times": times,
        "spans": spans,
        "name": name,
        "part": "composed" if composed else "human",
        "motion": found,
    }


def compare_random(seed: int, rounds: int) -> dict[str, int]:
    rng = random.Random(seed)  # noqa: S311 - a seeded test, not a secret
    keys = (
        "datasets",
        "clips",
        "angle_labels",
        "ambiguous",
        "unpredicted",
        "slices",
        "accepted_wrong",
        "phases_extra",
        "phases_missed",
        "user_side",
        "joined",
        "only_all",
    )
    tried = dict.fromkeys(keys, 0)
    for round_ in range(rounds):
        clips = [
            _one(rng, f"clip-{i}", f"{round_ * 8 + i + 1:064x}") for i in range(rng.randint(1, 6))
        ]
        roots = check.sources(
            [
                check.Clip(
                    "-", c["item"]["shot_group"], tuple(c["item"]["made_from"]), True, (), ()
                )
                for c in clips
            ]
        )
        split = {root: rng.choice(("tuning", "holdout")) for root in set(roots.values())}
        for one in clips:
            one["source"] = roots[one["item"]["shot_group"]]
            one["item"]["split"] = rng.choice((split[one["source"]], "unassigned"))
        given = {}
        for one in clips:
            if rng.random() < 0.2:
                one["motion"] = None
                tried["unpredicted"] += 1
            else:
                given[one["name"]] = Prediction(one["item"]["sha256"], one["motion"])
        report = evaluate(_dataset(*(c["item"] for c in clips)), given)
        in_dataset = len({c["source"] for c in clips})
        tried["joined"] += len({c["item"]["shot_group"] for c in clips}) - in_dataset
        for part in ("composed", "human"):
            mine = [c for c in clips if c["part"] == part]
            found = report[part]
            if not mine:
                assert "all" not in found, (seed, round_, part)
                continue
            want = expected(mine, in_dataset)
            compare((seed, round_, part), found["all"], want)
            tried["angle_labels"] += want["angle_labels"]["total"]
            tried["ambiguous"] += want["angle_labels"]["ambiguous_frame"]
            tried["accepted_wrong"] += want["false_acceptance"][0]
            tried["phases_extra"] += want["phases_that_should_not_exist"][0]
            tried["phases_missed"] += want["phases_missed"][0]
            tried["user_side"] += want["kicking_side"]["given_by_user"]
            if found["status"] == "NOT EVALUATED":  # the page: such a part has "all" only
                tried["only_all"] += 1
                continue
            splits = {c["item"]["split"] for c in mine}
            conditions = {x for c in mine for x in c["item"]["conditions"]}
            for by, names, of in (
                ("by_split", splits, lambda c: {c["item"]["split"]}),
                ("by_condition", conditions, lambda c: set(c["item"]["conditions"])),
            ):
                assert set(found.get(by, {})) == names, (
                    seed,
                    round_,
                    part,
                    by,
                    set(found.get(by, {})),
                    names,
                )
                for name in names:
                    inside = [c for c in mine if name in of(c)]
                    compare(
                        (seed, round_, part, by, name),
                        found[by][name],
                        expected(inside, in_dataset),
                    )
                    tried["slices"] += 1
        tried["datasets"] += 1
        tried["clips"] += len(clips)
    return tried


def test_the_groups_count_like_a_counter_written_from_the_page() -> None:
    tried = compare_random(seed=1602, rounds=120)
    assert tried["datasets"] == 120 and min(v for k, v in tried.items() if k != "only_all") > 20, (
        tried
    )
