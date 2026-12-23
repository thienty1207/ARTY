"""Fill prompt09_capture.js with the app's own strings: one script per part, in the folder given.

Usage (from the repository root):
  uv run --no-project python tests/e2e/prompt09_capture.py OUT_DIR [--evidence NAME]

Screenshots go to the ignored frontend/build/e2e-shots/ unless --evidence names a folder under
tests/evidence/SPEC-002/ui/ (for example prompt-10), so a rerun cannot overwrite older evidence.
Standard library only.
"""

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("history", "flows", "tabs_release", "tabs_debug", "sizes", "video")


def strings(language: str) -> dict[str, str]:
    path = ROOT / "frontend" / "lib" / "l10n" / f"app_{language}.arb"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("@") and isinstance(v, str)}


def destination(evidence: str | None) -> tuple[str, str]:
    """The screenshot folder (relative to the repository root) and the file name prefix."""
    if evidence is None:
        return "frontend/build/e2e-shots/", "run"
    match = re.fullmatch(r"prompt-(\d{2})", evidence)
    if not match:
        raise SystemExit("--evidence must look like prompt-10")
    return f"tests/evidence/SPEC-002/ui/{evidence}/", f"p{match.group(1)}"


def write_scripts(out: Path, evidence: str | None) -> None:
    """One filled script per part, in ``out``."""
    shots, prefix = destination(evidence)
    out.mkdir(parents=True, exist_ok=True)
    template = (ROOT / "tests" / "e2e" / "prompt09_capture.js").read_text(encoding="utf-8")
    arb = json.dumps({lang: strings(lang) for lang in ("en", "vi")}, ensure_ascii=False)
    for part in PARTS:
        filled = template.replace("@@ARB@@", arb).replace("@@PART@@", part)
        filled = filled.replace("@@OUT@@", shots).replace("@@PREFIX@@", prefix)
        (out / f"prompt09_capture_{part}.js").write_text(filled, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--evidence")
    args = parser.parse_args()
    write_scripts(args.out_dir, args.evidence)
    print(f"wrote {len(PARTS)} scripts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
