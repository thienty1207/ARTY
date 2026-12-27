#!/usr/bin/env python3
"""What the ARTY agent team used: tokens, context size, compactions and waiting time.

  uv run --no-project python scripts/agent_usage.py            newest session of this checkout
  uv run --no-project python scripts/agent_usage.py --since 2026-12-27T08:50 --json

Standard library only. It reads the transcripts Claude Code keeps on this machine, writes nothing
and sends nothing. The output holds agent names, the short task names given by the orchestrator and
numbers, never message text, so it can go into a report. The transcript format is internal to
Claude Code (checked on 2.1.358): after an upgrade, compare a run with /usage.

Columns, in thousands of tokens unless said otherwise:
  new      input that was not in the prompt cache, the sum of the next five
  start    first request: instructions, tool list, packet
  grow     content added while the cache was warm
  compact  first request after a compaction
  idle     context sent again because the cache had expired while the agent waited
  other    context sent again for another reason (model or tool change, unknown)
  read     input served from the cache
  out      output
  peak     largest context of one request
  cost     relative cost at API prices: input 1, 5-minute write 1.25, 1-hour write 2, read 0.1,
           output 5. Models are not weighted against each other, and how a subscription counts
           tokens is not published: this is neither money nor quota.
  comp.    compactions, a count. The request that writes a summary is not in the transcripts, so
           its tokens are missing here.
  min      minutes from the first request to the last response
  wait     minutes of that in breaks of more than five minutes: long commands, or an idle owner

--since is included, --until is not, so windows that touch add up. Damaged lines are skipped and
counted on stderr.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

KINDS = ("start", "grow", "compact", "idle", "other")


def stamp(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def read(path: Path) -> tuple[list[dict], list[float], int]:
    """Requests by time, times of compactions, number of damaged lines.

    One response is logged on several lines with the same id.
    """
    requests: dict[str, dict] = {}
    compactions: list[float] = []
    damaged = 0
    *lines, tail = path.read_bytes().split(b"\n")
    for number, line in enumerate([*lines, tail]):
        try:
            record = json.loads(line) if line.strip() else {}
            message = record.get("message") or {}
            usage = message.get("usage") if record.get("type") == "assistant" else None
            if record.get("subtype") == "compact_boundary":
                compactions.append(stamp(record["timestamp"]))
            if not usage or message.get("model") == "<synthetic>":
                continue
            at, name = stamp(record["timestamp"]), message["id"]
        except ValueError, KeyError, TypeError, AttributeError:
            damaged += number < len(lines)  # the last line of a running session can be cut off
            continue
        created = usage.get("cache_creation") or {}
        empty = {"at": at, "done": at, "input": 0, "write": 0, "read": 0, "out": 0, "hour": 0}
        request = requests.setdefault(name, empty)
        request["at"], request["done"] = min(request["at"], at), max(request["done"], at)
        for key, value in (
            ("input", usage.get("input_tokens")),
            ("write", usage.get("cache_creation_input_tokens")),
            ("read", usage.get("cache_read_input_tokens")),
            ("out", usage.get("output_tokens")),
            ("hour", created.get("ephemeral_1h_input_tokens")),
        ):
            request[key] = max(request[key], value or 0)
        request["model"] = message.get("model")
        request["effort"] = record.get("effort")
    return sorted(requests.values(), key=lambda request: request["at"]), compactions, damaged


def measure(path: Path, since: float, until: float) -> tuple[dict | None, int]:
    """Totals of one transcript in the window (None without a request there), damaged lines."""
    requests, compactions, damaged = read(path)
    total: Counter[str] = Counter()
    models: Counter[str] = Counter()
    cost = waited = 0.0
    previous = None
    lifetime = 300
    inside = []
    for request in requests:
        new = request["input"] + request["write"]
        context = new + request["read"]
        pause = request["at"] - previous["done"] if previous else 0
        kind = "start"
        if previous:
            if any(previous["done"] <= at <= request["at"] for at in compactions):
                kind = "compact"
            elif request["read"] >= 0.5 * previous["context"]:
                kind = "grow"
            else:
                kind = "idle" if pause > lifetime else "other"
        if request["write"]:
            lifetime = 3600 if request["hour"] else 300
        if since <= request["at"] < until:
            waited += pause if inside and pause > 300 else 0
            inside.append(request)
            total.update({kind: new, "new": new, "requests": 1})
            total.update({"read": request["read"], "out": request["out"]})
            total["idle_reloads"] += kind == "idle"
            total["peak"] = max(total["peak"], context)
            cost += request["input"] + 1.25 * request["write"] + 0.75 * request["hour"]
            cost += 0.1 * request["read"] + 5 * request["out"]
            models[f"{request['model']} {request['effort'] or '?'}"] += 1
        previous = {"context": context, "done": request["done"]}
    if not inside:
        return None, damaged
    minutes = (max(request["done"] for request in inside) - inside[0]["at"]) / 60
    return {
        **{key: total[key] for key in ("requests", "new", *KINDS, "idle_reloads")},
        **{key: total[key] for key in ("read", "out", "peak")},
        "compactions": sum(since <= at < until for at in compactions),
        "minutes": round(minutes, 1),
        "wait": round(waited / 60, 1),
        "cost": round(cost),
        "models": dict(models.most_common()),
    }, damaged


def transcripts(session: Path) -> list[tuple[str, str, Path]]:
    found = [("orchestrator", "main session", session)]
    for path in session.with_suffix("").glob("subagents/*.jsonl"):
        meta = path.with_suffix(".meta.json")
        try:
            about = dict(json.loads(meta.read_bytes()))
        except OSError, ValueError, TypeError:
            about = {}
        agent = str(about.get("agentType", "unknown")).removeprefix("arty-")
        found.append((agent, str(about.get("description", "")), path))
    return found


def report(session: Path, since: float, until: float) -> dict:
    runs = []
    damaged = 0
    for agent, task, path in transcripts(session):
        numbers, skipped = measure(path, since, until)
        damaged += skipped
        if numbers:
            runs.append({"agent": agent, "task": task, **numbers})
    if damaged:
        warning = f"agent_usage: {damaged} damaged line(s) skipped, the numbers may be too low"
        print(warning, file=sys.stderr)
    if not runs:
        return {"runs": [], "total": {}}
    keys = [key for key, value in runs[0].items() if isinstance(value, int)]
    total = {key: (max if key == "peak" else sum)(run[key] for run in runs) for key in keys}
    return {"runs": runs, "total": total}


def table(result: dict) -> str:
    shown = ("new", *KINDS, "read", "out", "peak", "cost")

    def row(name: str, run: dict) -> str:
        thousands = " ".join(f"{run[key] / 1000:>7.0f}" for key in shown)
        counts = f"{run['compactions']:>5} {run.get('minutes', ''):>6} {run.get('wait', ''):>5}"
        return f"{name[:44]:44} {run['requests']:>4} {thousands} {counts}"

    head = " ".join(f"{key:>7}" for key in shown)
    lines = [f"{'agent, task':44} {'req':>4} {head} {'comp.':>5} {'min':>6} {'wait':>5}"]
    lines += [row(f"{run['agent']}: {run['task']}", run) for run in result["runs"]]
    lines += [row("total", result["total"])] if result["total"] else []
    models = sorted(
        {f"{run['agent']} {model}" for run in result["runs"] for model in run["models"]}
    )
    return "\n".join([*lines, "", "models used: " + "; ".join(models)])


def main() -> int:
    options = argparse.ArgumentParser(description="Token use of the ARTY agent team.")
    options.add_argument(
        "session", nargs="?", default="", help="start of a session id; default: newest"
    )
    options.add_argument(
        "--since", type=stamp, default=0.0, help="ISO time, local without an offset"
    )
    options.add_argument("--until", type=stamp, default=float("inf"), help="ISO time, like --since")
    options.add_argument("--folder", type=Path, help="transcripts; default: those of this checkout")
    options.add_argument("--json", action="store_true", help="print JSON")
    chosen = options.parse_args()
    root = Path(__file__).resolve().parent.parent
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    folder = chosen.folder or Path.home() / ".claude" / "projects" / slug
    found = folder.glob(f"{chosen.session}*.jsonl")
    sessions = sorted(found, key=lambda path: path.stat().st_mtime)
    if not sessions:
        print("agent_usage: no transcript found for this checkout", file=sys.stderr)
        return 2
    result = report(sessions[-1], chosen.since, chosen.until)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")  # task names on a console that is not UTF-8
    print(json.dumps(result, indent=1) if chosen.json else table(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
