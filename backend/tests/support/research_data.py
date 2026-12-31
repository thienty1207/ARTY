"""The one door to openly licensed research recordings of people.

The rules are docs/agents/data-privacy.md, "Bộ dữ liệu nghiên cứu công khai". A tool that opens such
a dataset calls :func:`allow` before it reads anything, and gives out numbers about people only
through :func:`over_people`. The register is tests/evidence/SPEC-003/accuracy/sources.json: a
dataset that is not there with ``"use": "allowed"`` is refused, whoever runs the tool.

It keeps a mistake from happening. It is no lock against intent.
"""

import json
import math
import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from statistics import fmean, median
from typing import Any

from app.tools.private_data import refuse_agent

EVIDENCE = Path(
    os.environ.get("ARTY_EVIDENCE", Path(__file__).resolve().parents[3] / "tests/evidence/SPEC-003")
)
"""Where the test containers mount it, or the checkout's own."""
REGISTER = EVIDENCE / "accuracy/sources.json"
LEAST_PEOPLE = 5


class ResearchDataError(ValueError):
    """One sentence for the person at the console, without a path."""


def in_a_checkout(path: Path) -> bool:
    """As written or where it leads: one ``git add`` there would publish it."""
    seen = (path.absolute(), path.resolve())
    return any((folder / ".git").exists() for p in seen for folder in (p, *p.parents))


def source(name: str, register: Path | None = None) -> dict[str, Any]:
    """What the register says about the dataset ``name``, if it may be used."""
    listed = json.loads((register or REGISTER).read_text(encoding="utf-8"))["sources"]
    found = next((one for one in listed if one["id"] == name), None)
    if found is None:
        raise ResearchDataError(f"the dataset {name} is not registered in sources.json")
    if found.get("use") != "allowed":
        raise ResearchDataError(f"the dataset {name} may not be used: {found['status']}")
    return found


def allow(name: str, paths: Iterable[Path | None], register: Path | None = None) -> dict[str, Any]:
    """The registered dataset, or a refusal. ``paths`` is everything about single people that the
    tool reads or writes: the dataset, working folders, rows by person. The file with numbers over
    the group is not among them, because it belongs in Git."""
    given = [path for path in paths if path is not None]
    refuse_agent(given)
    found = source(name, register)
    if any(in_a_checkout(path) for path in given):
        raise ResearchDataError(
            "data about single people must lie outside every Git checkout: the dataset, the "
            "working folder and rows by person"
        )
    return found


def over_people(values: Sequence[float | None], digits: int = 3) -> dict[str, Any]:
    """The group's number, from one value a person. People without a value are counted and left out.
    Below ``LEAST_PEOPLE`` there is nothing but the count, and never a smallest or largest one."""
    known = [value for value in values if value is not None and math.isfinite(value)]
    row: dict[str, Any] = {"people": len(known), "without_a_value": len(values) - len(known)}
    if len(known) < LEAST_PEOPLE:
        return row | {"mean": None, "median": None}
    return row | {"mean": round(fmean(known), digits), "median": round(median(known), digits)}
