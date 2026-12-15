"""The committed OpenAPI file is the contract for Flutter; changing it must be deliberate."""

import json
import os
from pathlib import Path

from app.tools.export_openapi import build_schema

# The repo-level fixture lives outside backend/. Compose mounts it and sets the variable.
FIXTURE = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
)


def test_openapi_matches_committed_contract() -> None:
    committed = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert build_schema() == committed, (
        "OpenAPI changed. Regenerate with: python -m app.tools.export_openapi "
        "../tests/contract/openapi.json (and review the diff)."
    )


def test_only_infrastructure_paths_exist_in_s001() -> None:
    paths = set(build_schema()["paths"])  # pyright: ignore[reportArgumentType]
    assert paths == {"/healthz", "/readyz"}
