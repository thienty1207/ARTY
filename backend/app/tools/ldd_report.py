"""Interpret ``ldd`` output strictly (standard library only, no imports from ``app``).

``scripts/audit_native_libs.py`` sends this file into a container and calls it for every ELF file.
Looking only for the text ``not found`` is not enough: a failed or crashing ``ldd`` prints nothing
of the kind and would count as clean. A non-zero exit, an empty answer or a line in an unknown
format is therefore a *problem* of the audit, reported separately from missing libraries.
"""

import re

_RESOLVED = re.compile(r"^\S+ => (?P<path>\S+) \(0x[0-9a-f]+\)$")
_MISSING = re.compile(r"^(?P<name>\S+) => not found$")
_LOADER = re.compile(r"^/\S+ \(0x[0-9a-f]+\)$")
_VDSO = re.compile(r"^\S+ \(0x[0-9a-f]+\)$")
_NOT_DYNAMIC = "not a dynamic executable"


def interpret_ldd(returncode: int, stdout: str, stderr: str) -> dict[str, object]:
    """Return ``{"missing": [...], "problem": str | None, "static": bool}`` for one ldd run."""
    if _NOT_DYNAMIC in stdout or _NOT_DYNAMIC in stderr:
        return {"missing": [], "problem": None, "static": True}
    if returncode != 0:
        return {
            "missing": [],
            "problem": f"ldd exit {returncode}: {stderr.strip()[:80]}",
            "static": False,
        }
    missing: list[str] = []
    problem: str | None = None
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        return {"missing": [], "problem": "ldd printed nothing", "static": False}
    for line in lines:
        if line == "statically linked" or _RESOLVED.match(line) or _LOADER.match(line):
            continue
        found = _MISSING.match(line)
        if found:
            missing.append(found.group("name"))
        elif not _VDSO.match(line) and problem is None:
            problem = f"unparsed ldd line: {line[:60]}"
    return {"missing": missing, "problem": problem, "static": line_is_static(lines)}


def line_is_static(lines: list[str]) -> bool:
    return lines == ["statically linked"]
