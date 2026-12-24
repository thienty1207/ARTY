#!/usr/bin/env python3
"""Documentation consistency gate (PROMPT-05 B7). Standard library only.

Run from anywhere:  uv run --no-project python scripts/check_docs_consistency.py
Exit code 0 = every check passed, 1 = at least one failed. Prints one line per check.

It reads only tracked documentation; it never writes. Heads-up on scope: historical rows in
docs/STATUS.md and the local hand-off snapshot ARTY_CODEX_CLAUDE_HANDOFF.md keep their
original numbers on purpose (they describe what was true on their date).
"""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SPECS = DOCS / "specs"
EXPECTED_SPECS = 28
BASELINE_F, BASELINE_B, EXTENSION_F = 50, 6, 4

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def spec_files() -> dict[str, Path]:
    out: dict[str, Path] = {}
    for p in sorted(SPECS.glob("SPEC-*.md")):
        m = re.match(r"SPEC-(\d{3})-", p.name)
        if m:
            out[f"S{m.group(1)}"] = p
    return out


def spec_id(token: str) -> str:
    return "S" + token[-3:]


def parse_index() -> dict[str, dict]:
    rows: dict[str, dict] = {}
    for line in read(SPECS / "INDEX.md").splitlines():
        m = re.match(
            r"\|\s*(S\d{3})\s*\|\s*(\d)\s*\|\s*\[([^\]]+)\]\(([^)]+)\)\s*\|([^|]*)\|([^|]*)\|", line
        )
        if m:
            deps = [] if m.group(6).strip() in ("—", "-", "") else re.findall(r"S\d{3}", m.group(6))
            rows[m.group(1)] = {
                "phase": int(m.group(2)),
                "name": m.group(3),
                "file": m.group(4),
                "scope": m.group(5).strip(),
                "deps": deps,
                "order": len(rows),
            }
    return rows


def parse_status() -> dict[str, dict]:
    rows: dict[str, dict] = {}
    text = read(DOCS / "STATUS.md")
    for line in text.splitlines():
        m = re.match(
            r'\|\s*(S\d{3})\s*\|\s*(\d)\s*\|\s*(?:<a name="[^"]+"></a>)?\[([^\]]+)\]\(([^)]+)\)\s*\|\s*([A-Z_]+)\s*\|',  # noqa: E501
            line,
        )
        if m:
            rows[m.group(1)] = {
                "phase": int(m.group(2)),
                "name": m.group(3),
                "file": m.group(4),
                "state": m.group(5),
            }
    return rows


def parse_prd_codes() -> dict[str, tuple[int, str]]:
    codes: dict[str, tuple[int, str]] = {}
    dup: list[str] = []
    for line in read(DOCS / "PRD.md").splitlines():
        m = re.match(r"\|\s*([FB]\d{2})\s*\|[^|]*\|\s*(\d)\s*\|\s*\[S(\d{3})\]", line)
        if m:
            if m.group(1) in codes:
                dup.append(m.group(1))
            codes[m.group(1)] = (int(m.group(2)), "S" + m.group(3))
    codes["__dup__"] = (len(dup), ",".join(dup))
    return codes


def spec_header(path: Path) -> dict:
    text = read(path)
    trace = re.search(r"^\*\*Traceability:\*\*\s*(.*?)(?:<br>)?$", text, re.M)
    dep = re.search(r"^\*\*Phụ thuộc:\*\*\s*(.*?)(?:<br>)?$", text, re.M)
    phase = re.search(r"^\*\*Phase (\d):", text, re.M)
    t = trace.group(1) if trace else ""
    codes = re.findall(r"\b([FB]\d{2})\b", t.split("(")[0] if "Enabler" in t else t)
    deps = sorted(set(re.findall(r"SPEC-(\d{3})-", dep.group(1)))) if dep else []
    return {
        "codes": codes,
        "deps": ["S" + d for d in deps],
        "phase": int(phase.group(1)) if phase else None,
        "enabler": "Enabler" in t,
    }


def has_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        state[n] = 1
        stack.append(n)
        for d in graph.get(n, []):
            if state.get(d) == 1:
                return [*stack[stack.index(d) :], d]
            if state.get(d) is None:
                found = visit(d)
                if found:
                    return found
        stack.pop()
        state[n] = 2
        return None

    for node in graph:
        if state.get(node) is None:
            found = visit(node)
            if found:
                return found
    return None


def slug(heading: str) -> str:
    h = re.sub(r"<[^>]+>", "", heading).strip().lower()
    h = re.sub(r"[`*\[\]()]", "", h)  # GitHub keeps "_" in anchors
    out = []
    for ch in h:
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        elif ch == " ":
            out.append("-")
        elif unicodedata.category(ch).startswith(("L", "N", "M")):
            out.append(ch)
    return "".join(out)


def anchors_of(path: Path) -> set[str]:
    text = read(path)
    found: set[str] = set(re.findall(r'<a name="([^"]+)"', text))
    seen: dict[str, int] = {}
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        if in_code:
            continue
        m = re.match(r"#{1,6}\s+(.*)", line)
        if m:
            base = slug(m.group(1))
            n = seen.get(base, 0)
            seen[base] = n + 1
            found.add(base if n == 0 else f"{base}-{n}")
    return found


def markdown_files() -> list[Path]:
    """Project docs only: not dependencies, build output, evidence logs or hidden folders."""
    skip = {
        "node_modules",
        "build",
        "third_party",
        "evidence",
        "site-packages",
        "venv",
        "Pods",
        "ephemeral",
    }
    out = []
    for p in ROOT.rglob("*.md"):
        parts = p.relative_to(ROOT).parts
        if any(part in skip or part.startswith(".") for part in parts):
            continue
        if p.name == "ARTY_CODEX_CLAUDE_HANDOFF.md":  # local snapshot, keeps its historical numbers
            continue
        out.append(p)
    return sorted(out)


def check_links() -> None:
    bad: list[str] = []
    cache: dict[Path, set[str]] = {}
    for md in markdown_files():
        text = re.sub(r"```.*?```", "", read(md), flags=re.S)
        for m in re.finditer(r"(?<!\!)\[[^\]]*\]\(([^)\s]+)\)", text):
            target = m.group(1)
            if re.match(r"[a-z]+:", target):
                continue
            path_part, _, frag = target.partition("#")
            if path_part == "":
                dest = md
            else:
                dest = (md.parent / path_part).resolve()
                if not dest.exists():
                    bad.append(f"{md.relative_to(ROOT)} -> {target} (missing file)")
                    continue
            if frag and dest.suffix == ".md":
                if dest not in cache:
                    cache[dest] = anchors_of(dest)
                if frag.lower() not in {a.lower() for a in cache[dest]}:
                    bad.append(f"{md.relative_to(ROOT)} -> {target} (missing anchor)")
    check(
        "12 every relative Markdown link and anchor resolves",
        not bad,
        "; ".join(bad[:12]) + (f" (+{len(bad) - 12} more)" if len(bad) > 12 else ""),
    )


def main() -> int:
    files = spec_files()
    index = parse_index()
    status = parse_status()
    prd = parse_prd_codes()
    dup_n, dup_list = prd.pop("__dup__")

    check(
        "01 exactly 28 SPEC files, S001..S028 without gaps",
        sorted(files) == [f"S{i:03d}" for i in range(1, EXPECTED_SPECS + 1)],
        f"found {len(files)}",
    )
    check(
        "02 INDEX lists the same 28 SPEC once each",
        sorted(index) == sorted(files) and len(index) == EXPECTED_SPECS,
        f"INDEX {len(index)}",
    )
    check(
        "13 STATUS tracker lists the same SPEC, phases and names as INDEX",
        sorted(status) == sorted(index)
        and all(
            status[k]["phase"] == index[k]["phase"]
            and status[k]["name"] == index[k]["name"]
            and status[k]["file"] == "specs/" + index[k]["file"]
            for k in status
            if k in index
        ),
        f"STATUS {len(status)}",
    )

    # codes
    fs = sorted(c for c in prd if c.startswith("F"))
    bs = sorted(c for c in prd if c.startswith("B"))
    want_f = [f"F{i:02d}" for i in range(1, BASELINE_F + EXTENSION_F + 1)]
    want_b = [f"B{i:02d}" for i in range(1, BASELINE_B + 1)]
    check(
        "03 no F/B code lost or duplicated (F01-F54, B01-B06 once each)",
        fs == want_f and bs == want_b and dup_n == 0,
        f"F={len(fs)} B={len(bs)} dup={dup_list}",
    )
    # every baseline code has a real SPEC as owner; the extension codes belong to S027/S028
    baseline_ok = all(
        prd.get(f"F{i:02d}", ("", ""))[1] in files for i in range(1, BASELINE_F + 1)
    ) and all(
        prd.get(f"F{i:02d}", ("", ""))[1] in ("S027", "S028")
        for i in range(BASELINE_F + 1, BASELINE_F + EXTENSION_F + 1)
    )
    check(
        "05 totals match the traceability table: 50 baseline F + 4 extension F + 6 B = 60",
        len([c for c in fs if int(c[1:]) <= BASELINE_F]) == BASELINE_F
        and len([c for c in fs if int(c[1:]) > BASELINE_F]) == EXTENSION_F
        and len(bs) == BASELINE_B
        and baseline_ok,
    )

    # ownership: each SPEC header lists exactly the codes the PRD assigns to it
    mism: list[str] = []
    for sid, path in files.items():
        hdr = spec_header(path)
        owned = sorted(c for c, (_, owner) in prd.items() if owner == sid)
        if hdr["enabler"]:
            if owned:
                mism.append(f"{sid} is an enabler but PRD gives it {owned}")
        elif sorted(hdr["codes"]) != owned:
            mism.append(f"{sid}: header {sorted(hdr['codes'])} vs PRD {owned}")
        if hdr["phase"] is not None and sid in index and hdr["phase"] != index[sid]["phase"]:
            mism.append(f"{sid}: phase header {hdr['phase']} vs INDEX {index[sid]['phase']}")
    check(
        "04 every function has one owner SPEC and each SPEC header agrees with the PRD",
        not mism,
        "; ".join(mism),
    )

    # phases per code vs owner phase
    pm = [
        f"{c}: PRD phase {ph} but {sid} is phase {index[sid]['phase']}"
        for c, (ph, sid) in prd.items()
        if sid in index and ph != index[sid]["phase"]
    ]
    check("04b function phase equals its owner SPEC phase", not pm, "; ".join(pm))

    # dependencies
    graph = {k: v["deps"] for k, v in index.items()}
    missing = [f"{k}->{d}" for k, ds in graph.items() for d in ds if d not in files]
    check("07 no dependency points at a SPEC that does not exist", not missing, ", ".join(missing))
    cyc = has_cycle(graph)
    check("06 dependency graph has no cycle", cyc is None, " -> ".join(cyc or []))
    hdr_mismatch = []
    for sid, path in files.items():
        h = spec_header(path)
        if sorted(h["deps"]) != sorted(index.get(sid, {}).get("deps", [])):
            hdr_mismatch.append(
                f"{sid}: header {h['deps']} vs INDEX {index.get(sid, {}).get('deps')}"
            )
    check(
        "06b dependencies in each SPEC header equal the INDEX row",
        not hdr_mismatch,
        "; ".join(hdr_mismatch),
    )
    # order: a dependency must come earlier in the implementation order (INDEX row order)
    order = {k: v["order"] for k, v in index.items()}
    late = [
        f"{k} needs {d}"
        for k, ds in graph.items()
        for d in ds
        if d in order and order[d] > order[k]
    ]
    check(
        "06c every dependency precedes its dependant in the implementation order",
        not late,
        "; ".join(late),
    )

    # redundant transitive edges (informational: minimal means no edge implied by another)
    def reach(n: str, seen: set[str]) -> set[str]:
        for d in graph.get(n, []):
            if d not in seen:
                seen.add(d)
                reach(d, seen)
        return seen

    redundant = []
    for k, ds in graph.items():
        for d in ds:
            others = [x for x in ds if x != d]
            if any(d in reach(x, set()) for x in others):
                redundant.append(f"{k}->{d}")
    new_only = [r for r in redundant if r.startswith(("S027", "S028"))]
    check(
        "06d (info) S027/S028 edges that are also implied by another listed edge (kept: each is a contract the SPEC reads or calls)",  # noqa: E501
        True,
        ", ".join(new_only) or "none",
    )

    # phase 2 membership and rules for the new SPEC
    check(
        "08 S027 and S028 are Phase 2 and sit between S012 and S013 in the order",
        index.get("S027", {}).get("phase") == 2
        and index.get("S028", {}).get("phase") == 2
        and all(k in order for k in ("S012", "S027", "S028", "S013"))
        and order["S012"] < order["S027"] < order["S028"] < order["S013"],
    )
    forbidden = {"S019", "S020", "S021", "S022"}
    check(
        "08b S027 does not depend on S019-S022; S012 does not depend on S027/S028",
        not (forbidden & set(graph.get("S027", ())))
        and not ({"S027", "S028"} & set(graph.get("S012", ()))),
    )
    s15 = read(files["S015"]) if "S015" in files else ""
    check(
        "09 S015 carries a training acceptance test and depends on S027 and S028",
        "S015-T04" in s15 and {"S027", "S028"} <= set(graph.get("S015", ())),
    )

    # The newest Flutter test result must be the same number everywhere it is stated as current
    # (PROMPT-06 A3: STATUS said 374 while the report said 379). The number is NOT fixed here: the
    # evidence report carries a marker, and STATUS (head paragraph and the S002 row) must repeat it.
    # Older figures stay in dated rows and are phrased as history, so they do not match this form.
    report = read(ROOT / "tests" / "evidence" / "SPEC-002" / "README.md")
    marker = re.search(r"flutter-test-latest: (\d+) PASS, (\d+) SKIP", report)
    status_text = read(DOCS / "STATUS.md")
    head = next((ln for ln in status_text.splitlines() if ln.startswith("**S002 ở trạng thái")), "")
    row = next((ln for ln in status_text.splitlines() if ln.startswith("| S002 |")), "")
    stated = re.compile(r"flutter test (\d+) PASS \+ (\d+) SKIP")
    problems = []
    if not marker:
        problems.append("evidence report has no flutter-test-latest marker")
    else:
        want = (marker.group(1), marker.group(2))
        for label, text in (("STATUS head", head), ("STATUS S002 row", row)):
            found = stated.findall(text)
            if not found:
                problems.append(f"{label} states no current flutter test result")
            elif any(f != want for f in found):
                problems.append(f"{label} says {found}, the report says {want}")
    check(
        "22 the current Flutter test result is the same in STATUS and the S002 report",
        not problems,
        "; ".join(problems),
    )

    # 26 SPEC in current content
    stale: list[str] = []
    for md in markdown_files():
        rel = md.relative_to(ROOT).as_posix()
        for n, line in enumerate(read(md).splitlines(), 1):
            if re.search(
                r"\b26 SPEC\b|\b0/26\b|\b1/26\b|\bS001\s*(?:đến|to|\u2013|-)\s*S026\b.*(?:toàn bộ|all)",  # noqa: E501
                line,
                re.I,
            ):
                if rel == "docs/STATUS.md" and re.match(r"\|\s*\d{2}/\d{2}/\d{4}\s*\|", line):
                    continue  # dated history rows keep the number that was true then
                stale.append(f"{rel}:{n}")
    check(
        "10 no current text still says 26 SPEC (dated history rows excepted)",
        not stale,
        ", ".join(stale),
    )

    status_text = read(DOCS / "STATUS.md")
    check(
        "11 historical numbers kept (dated rows still mention 26 planned SPEC)",
        "26 planned SPEC" in status_text,
    )

    check_links()

    # auth: Firebase only appears as an exclusion
    fire: list[str] = []
    for md in markdown_files():
        for n, line in enumerate(read(md).splitlines(), 1):
            if re.search(r"firebase", line, re.I) and not re.search(
                r"(không|not|no |excluded|exclusion|rejected|loại|superseded|ADR-020|ADR-021|without|never|đã bác|instead)",  # noqa: E501
                line,
                re.I,
            ):
                fire.append(f"{md.relative_to(ROOT).as_posix()}:{n}")
    check(
        "14 auth stays ADR-021 (Firebase appears only as an exclusion)", not fire, ", ".join(fire)
    )

    # no false implementation / approval claims for the new SPEC
    claims: list[str] = []
    for sid in ("S027", "S028"):
        if status.get(sid, {}).get("state") != "PLANNED":
            claims.append(f"{sid} state is {status.get(sid, {}).get('state')}")
        if index[sid]["file"] not in (files[sid].name,):
            claims.append(f"{sid} file name mismatch")
    check("17 S027 and S028 are PLANNED, not marked implemented", not claims, "; ".join(claims))
    adr = read(DOCS / "DECISIONS.md")
    m = re.search(r"\| ADR-024 \|([^|]*)\|", adr)
    check(
        "16 ADR-024 says what is Owner-approved and what is not (no blanket acceptance of proposed ADRs)",  # noqa: E501
        bool(m)
        and "Not approved by this ADR" in adr
        # ADR-010: the Owner chose option C on 24/12/2026 for the architecture only.
        and bool(re.search(r"\| ADR-010 \| Accepted \(architecture: C[^|]*conditions open", adr))
        and all(re.search(rf"\| ADR-0{n} \| Proposed", adr) for n in (12, 13, 14, 15, 16, 18)),
    )

    width = max(len(r[0]) for r in results)
    failed = 0
    for name, ok, detail in sorted(results, key=lambda r: r[0]):
        print(
            f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}" + (f"  [{detail}]" if detail else "")
        )
        failed += 0 if ok else 1
    print(f"\n{len(results) - failed}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
