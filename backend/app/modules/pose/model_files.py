"""The pose model files ARTY may load and how a file on disk is checked before use.

Standard library only, so ``scripts/prepare_pose_models.py`` can share it without the worker
extra. A file is only handed to MediaPipe after its size and SHA-256 match the registry.
"""

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).with_name("model_registry.json")
MODEL_DIR_ENV = "ARTY_POSE_MODEL_DIR"


class ModelError(Exception):
    """A model cannot be used. ``code`` is stable; the message never contains a user path."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True, slots=True)
class ModelSpec:
    model_id: str
    variant: str
    version: str
    file_name: str
    size_bytes: int
    sha256: str
    url: str


def load_registry(path: Path = REGISTRY_PATH) -> dict[str, ModelSpec]:
    """The registered models keyed by variant (``lite``, ``full``)."""
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    models: list[dict[str, Any]] = data["models"]
    return {
        str(entry["variant"]): ModelSpec(
            model_id=str(entry["model_id"]),
            variant=str(entry["variant"]),
            version=str(entry["version"]),
            file_name=str(entry["file_name"]),
            size_bytes=int(entry["size_bytes"]),
            sha256=str(entry["sha256"]),
            url=str(entry["url"]),
        )
        for entry in models
    }


def default_model_dir() -> Path:
    """``ARTY_POSE_MODEL_DIR``, otherwise ``models/pose`` at the repository root."""
    configured = os.environ.get(MODEL_DIR_ENV)
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[4] / "models" / "pose"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def check_model_file(path: Path, spec: ModelSpec) -> None:
    """Raise ``ModelError`` unless ``path`` is exactly the registered file."""
    if not path.is_file():
        raise ModelError("model_missing", f"{spec.file_name} is not prepared")
    try:
        size = path.stat().st_size
        if size == 0:
            raise ModelError("model_empty", f"{spec.file_name} is empty")
        if size != spec.size_bytes:
            raise ModelError(
                "model_size_mismatch", f"{spec.file_name} is {size} bytes, not {spec.size_bytes}"
            )
        digest = sha256_of(path)
    except OSError as error:
        raise ModelError("model_unreadable", f"{spec.file_name} cannot be read") from error
    if digest != spec.sha256:
        raise ModelError("model_checksum_mismatch", f"{spec.file_name} has an unexpected SHA-256")


def resolve_model(variant: str, directory: Path | None = None) -> tuple[ModelSpec, Path]:
    """A verified model file for ``variant``; never a path chosen by a user."""
    registry = load_registry()
    spec = registry.get(variant)
    if spec is None:
        raise ModelError("model_unknown", f"no registered variant {variant!r}")
    path = (directory or default_model_dir()) / spec.file_name
    check_model_file(path, spec)
    return spec, path
