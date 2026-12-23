"""W8: Python reads VideoManifest v1 as strictly as Flutter does (shared cases).

The same cases are read by ``frontend/test/video_input/manifest_cross_language_test.dart``.
"""

import copy
import json
import os
from pathlib import Path
from typing import Any

import pytest
from app.modules.analysis.manifest_input import parse_manifest, require_ready
from app.modules.pose.ports import InputError

# The repository contracts live outside backend/; the test stack mounts them and sets the variable.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
SHARED = json.loads((CONTRACT_DIR / "video_manifest.v1.cases.json").read_text("utf-8"))
BASE = json.loads((CONTRACT_DIR / SHARED["base"]).read_text("utf-8"))


def _edited(case: dict[str, Any]) -> dict[str, Any]:
    data = copy.deepcopy(BASE)

    def parent(path: str) -> tuple[dict[str, Any], str]:
        node = data
        *parents, leaf = path.split(".")
        for key in parents:
            node = node[key]
        return node, leaf

    for path, value in case.get("set", {}).items():
        node, leaf = parent(path)
        node[leaf] = copy.deepcopy(value)
    for path in case.get("remove", []):
        node, leaf = parent(path)
        del node[leaf]
    return data


def _verdict(text: str) -> str:
    try:
        require_ready(parse_manifest(text))
    except InputError:
        return "refuse"
    return "accept"


@pytest.mark.parametrize("case", SHARED["cases"], ids=lambda case: case["name"])
def test_the_shared_cases(case: dict[str, Any]) -> None:
    assert _verdict(json.dumps(_edited(case))) == case["verdict"]


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_numbers_that_json_cannot_hold_are_refused(constant: str) -> None:
    text = json.dumps(BASE).replace('"frame_rate_fps": 25.0', f'"frame_rate_fps": {constant}', 1)
    assert constant in text
    with pytest.raises(InputError) as caught:
        parse_manifest(text)
    assert caught.value.code == "manifest_invalid"


def test_a_document_that_is_not_an_object_is_refused() -> None:
    for text in ("[]", "null", '"ready"', "{}"):
        with pytest.raises(InputError) as caught:
            parse_manifest(text)
        assert caught.value.code == "manifest_invalid", text


def test_the_refusal_names_no_value_from_the_document() -> None:
    data = _edited({"set": {"personal_video.clip_id": "/home/someone/video.mp4"}})
    with pytest.raises(InputError) as caught:
        require_ready(parse_manifest(json.dumps(data)))
    assert "someone" not in str(caught.value)
