"""Write the OpenAPI document used as the Flutter contract fixture.

Run from backend/:  python -m app.tools.export_openapi ../tests/contract/openapi.json
"""

import json
import sys
from pathlib import Path

from app.core.config import Settings
from app.main import create_app


def build_schema() -> dict[str, object]:
    app = create_app(Settings(), readiness_checks={})
    return app.openapi()


def main() -> None:
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(build_schema(), indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
