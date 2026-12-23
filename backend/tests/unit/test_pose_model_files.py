"""Model bundles: provenance in the registry, and only the listed bytes may load (no network)."""

import hashlib
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app.modules.pose import model_files
from app.modules.pose.adapters import mediapipe_pose
from app.modules.pose.model_files import ModelError, ModelSpec, check_model_file, load_registry


def test_the_registry_lists_lite_and_full_from_official_sources() -> None:
    registry = load_registry()
    assert set(registry) == {"lite", "full"}
    for spec in registry.values():
        assert spec.url.startswith(
            "https://huggingface.co/litert-community/MediaPipe-PoseLandmarker"
        )
        assert len(spec.sha256) == 64
        assert spec.size_bytes > 1_000_000


def _spec(data: bytes) -> ModelSpec:
    return ModelSpec(
        model_id="m",
        variant="v",
        version="1",
        file_name="m.task",
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        url="https://example.invalid/m.task",
    )


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (None, "model_missing"),
        (b"", "model_empty"),
        (b"x" * 10, "model_size_mismatch"),  # truncated
        (b"y" * 64, "model_checksum_mismatch"),  # same size, other bytes
    ],
)
def test_a_bundle_that_is_not_the_listed_one_is_refused(
    tmp_path: Path, content: bytes | None, code: str
) -> None:
    spec = _spec(b"x" * 64)
    path = tmp_path / spec.file_name
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(ModelError) as caught:
        check_model_file(path, spec)
    assert caught.value.code == code


def test_the_exact_bundle_is_accepted(tmp_path: Path) -> None:
    spec = _spec(b"x" * 64)
    path = tmp_path / spec.file_name
    path.write_bytes(b"x" * 64)
    check_model_file(path, spec)


def test_an_unknown_variant_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ModelError) as caught:
        model_files.resolve_model("heavy", tmp_path)
    assert caught.value.code == "model_unknown"


class _Landmarker:
    closed = False

    def close(self) -> None:
        self.closed = True


def test_a_model_that_loads_too_slowly_times_out_and_is_closed_when_it_arrives(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    late = _Landmarker()

    def slow(_path: Path, _num_poses: int) -> Any:
        time.sleep(0.2)
        return late

    monkeypatch.setattr(mediapipe_pose, "_create_landmarker", slow)
    with pytest.raises(ModelError) as caught:
        mediapipe_pose.create_with_timeout(tmp_path / "m.task", 2, 0.01)
    assert caught.value.code == "model_init_timeout"
    for _ in range(100):
        if late.closed:
            break
        time.sleep(0.01)
    assert late.closed


def test_a_load_error_is_reported_with_its_type(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def broken(_path: Path, _num_poses: int) -> Any:
        raise ModelError("model_load_failed", "RuntimeError")

    monkeypatch.setattr(mediapipe_pose, "_create_landmarker", broken)
    with pytest.raises(ModelError, match="model_load_failed"):
        mediapipe_pose.create_with_timeout(tmp_path / "m.task", 2, 1.0)


def test_the_estimator_checks_the_file_before_loading_it(tmp_path: Path) -> None:
    spec = _spec(b"x" * 64)
    path = tmp_path / spec.file_name
    path.write_bytes(b"not the model")
    with pytest.raises(ModelError) as caught:
        mediapipe_pose.MediaPipePoseEstimator(spec, path)
    assert caught.value.code == "model_size_mismatch"


def test_a_failing_inference_gets_a_stable_code() -> None:
    def fail(_frame: Any, _timestamp_ms: int) -> Any:
        raise RuntimeError("graph error")

    estimator = mediapipe_pose.MediaPipePoseEstimator.__new__(mediapipe_pose.MediaPipePoseEstimator)
    stub = SimpleNamespace(Image=lambda **_: None, ImageFormat=SimpleNamespace(SRGB=1))
    setattr(estimator, "_mediapipe", stub)  # noqa: B010
    setattr(estimator, "_landmarker", SimpleNamespace(detect_for_video=fail))  # noqa: B010
    with pytest.raises(ModelError) as caught:
        estimator.detect(object(), 0)
    assert caught.value.code == "inference_failed"
