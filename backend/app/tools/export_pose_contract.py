"""Write the JSON Schema of the ``arty.pose_motion`` result document, version 2.

    python -m app.tools.export_pose_contract ../tests/contract/pose_motion.v2.schema.json

The schema also describes what the reader accepts of version 1. That version has its own file,
``pose_motion.v1.schema.json``, which stays as it was and is not written any more.

Standard library and pydantic only, so it runs without the ``worker`` extra.
"""

import json
import sys
from pathlib import Path
from typing import Any

from app.modules.analysis.result import PoseMotionResult


def build_schema() -> dict[str, Any]:
    return PoseMotionResult.model_json_schema(mode="serialization")


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    text = json.dumps(build_schema(), indent=2, sort_keys=True) + "\n"
    Path(arguments[0]).write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
