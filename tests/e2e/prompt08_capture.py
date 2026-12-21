"""Fill prompt08_capture.js with the app's own strings: one script per part, in the folder given.

Usage (from the repository root): uv run --no-project python tests/e2e/prompt08_capture.py OUT_DIR
Standard library only.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("journey", "replace", "errors", "warnings", "vi", "sizes", "themes")


def strings(language: str) -> dict[str, str]:
    path = ROOT / "frontend" / "lib" / "l10n" / f"app_{language}.arb"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        key: value
        for key, value in data.items()
        if key.startswith(("vi", "home")) and isinstance(value, str)
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    template = (ROOT / "tests" / "e2e" / "prompt08_capture.js").read_text(encoding="utf-8")
    arb = json.dumps({lang: strings(lang) for lang in ("en", "vi")}, ensure_ascii=False)
    for part in PARTS:
        filled = template.replace("@@ARB@@", arb).replace("@@PART@@", part)
        (out / f"prompt08_capture_{part}.js").write_text(filled, encoding="utf-8")
    print(f"wrote {len(PARTS)} scripts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
