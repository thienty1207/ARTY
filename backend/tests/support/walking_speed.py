"""How fast an ankle moves against its hip, from markers: the evidence for ``max_walking_speed``.

    uv run --offline --with "numpy==2.5.5" python -m tests.support.walking_speed ZIP [OUT]

``ZIP`` is ``02_markerbased_data.zip`` of Zenodo 19720803 (CC BY 4.0): marker positions of adults on
a treadmill at 2, 5 and 8 km/h and in four exercises, one TRC file each, at 120 Hz. No video, no
names; the participants' list of the dataset is not opened. The unit is the engine's (torso lengths
a second, median of three steps) in a view from the side at 30 and 60 pictures a second, except that
the hip stands 5 cm below the middle of its two pelvis markers. A person's value is the median of
the largest speeds of all 5 s windows, which one lost marker cannot move; the P95 of the windows and
their largest are reported as well.
"""

import hashlib
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from app.tools.private_data import refuse_agent

MD5 = "6438a2afd60c71f6ec6b07fd0a0f60e2"
ARCHIVE = f"02_markerbased_data.zip, MD5 {MD5} as published by Zenodo"
LARGEST_FILE = 64 * 1024 * 1024
NEEDED = ("LASI", "RASI", "LPSI", "RPSI", "LSHO", "RSHO", "LANK", "RANK")
WINDOW_S = 5
HIP_BELOW_MARKERS_M = 0.05


def read_trc(text: str) -> tuple[float, dict[str, Any]]:
    lines = text.splitlines()
    rate = float(lines[2].split("\t")[0])
    names = [name for name in lines[3].split("\t") if name.strip()][2:]
    rows = [line.split("\t") for line in lines[5:]]
    rows = [row for row in rows if row[0].strip().isdigit()]
    values = np.full((len(rows), 2 + 3 * len(names)), np.nan)
    for row, cells in zip(values, rows, strict=True):
        for i, cell in enumerate(cells[: len(row)]):
            if cell.strip():
                row[i] = float(cell)
    markers = {name: values[:, 2 + 3 * i : 5 + 3 * i] for i, name in enumerate(names)}
    for points in markers.values():
        points[(points == 0).all(axis=1)] = np.nan
    return rate, markers


def window_peaks(rate: float, markers: dict[str, Any], fps: int) -> list[float]:
    height = markers["LSHO"] - markers["LANK"]
    up = np.eye(3)[int(np.nanmedian(height[:, 2]) > np.nanmedian(height[:, 1])) + 1]
    front = np.nanmedian(
        markers["LASI"] + markers["RASI"] - markers["LPSI"] - markers["RPSI"], axis=0
    )
    front = front - (front @ up) * up
    side_view = np.stack([front / np.linalg.norm(front), up], axis=1)
    step = round(rate / fps)
    length = round(WINDOW_S * rate / step)
    peaks = []
    for side in "LR":
        hip = (markers[f"{side}ASI"] + markers[f"{side}PSI"]) / 2 - HIP_BELOW_MARKERS_M * up
        torso = np.nanmedian(np.linalg.norm((markers[f"{side}SHO"] - hip) @ side_view, axis=1))
        ankle = ((markers[f"{side}ANK"] - hip) @ side_view)[::step]
        speed = np.linalg.norm(np.diff(ankle, axis=0), axis=1) * rate / step / torso
        smooth = np.median(np.stack([speed[:-2], speed[1:-1], speed[2:]]), axis=0)
        for at in range(0, len(smooth) - length // 2, length):
            seen = smooth[at : at + length]
            if np.isfinite(seen).any():
                peaks.append(float(np.nanmax(seen)))
    return peaks


def check(archive: Path) -> None:
    """The result names a file, so it has to be that one."""
    with archive.open("rb") as file:
        found = hashlib.file_digest(file, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
    if found != MD5:
        raise ValueError(f"{archive.name} is not the published file: its MD5 is {found}")


def measure(archive: Path) -> dict[str, Any]:
    people: dict[tuple[str, int], list[list[float]]] = defaultdict(list)
    with zipfile.ZipFile(archive) as data:
        for name in sorted(data.namelist()):
            if not name.endswith(".trc"):
                continue
            if data.getinfo(name).file_size > LARGEST_FILE:
                raise ValueError(f"{name}: too large")
            rate, markers = read_trc(data.read(name).decode("utf-8"))
            if any(marker not in markers for marker in NEEDED):
                raise ValueError(f"{name}: a marker is missing")
            for fps in (30, 60):
                people[Path(name).stem, fps].append(window_peaks(rate, markers, fps))
    out: dict[str, Any] = {}
    for (movement, fps), windows in sorted(people.items()):
        medians = [float(np.median(one)) for one in windows]
        out.setdefault(movement, {})[f"{fps}_fps"] = {
            "people": len(windows),
            "median_person": round(float(np.median(medians)), 2),
            "highest_person": round(max(medians), 2),
            "highest_person_p95": round(max(float(np.percentile(w, 95)) for w in windows), 2),
            "largest_window": round(max(max(w) for w in windows), 2),
            "people_above_6": sum(m > 6 for m in medians),
            "people_above_10": sum(m > 10 for m in medians),
        }
    return out


if __name__ == "__main__":
    refuse_agent([Path(name) for name in sys.argv[1:]])
    check(Path(sys.argv[1]))
    result = {
        "schema": "arty.walking_speed/1",
        "source": "https://zenodo.org/records/19720803 (CC BY 4.0)",
        "file": ARCHIVE,
        "unit": "torso lengths a second, ankle against hip of the same leg, side view",
        "movements": measure(Path(sys.argv[1])),
    }
    text = json.dumps(result, indent=1) + "\n"
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8", newline="\n")
    print(text)
