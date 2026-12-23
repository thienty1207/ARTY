"""MediaPipe Tasks Pose Landmarker in VIDEO mode, one instance per clip.

``num_poses`` is 2 so that a second person is noticed. MediaPipe smooths landmarks only when
``num_poses`` is 1, so these values are raw per frame.

Privacy: the MediaPipe Tasks runtime (Python and Android) contains a usage-metrics logger that
sends to Google (https://developers.google.com/edge/mediapipe/solutions/privacy) and has no
opt-out. Run this adapter only where the network is closed (``docker run --network none``) until
ADR-010 decides how the product handles it.
"""

import concurrent.futures
import importlib
import importlib.metadata as metadata
from pathlib import Path
from typing import Any

from app.modules.pose.domain import ModelRef
from app.modules.pose.model_files import ModelError, ModelSpec, check_model_file
from app.modules.pose.ports import RawLandmark

NUM_POSES = 2
INIT_TIMEOUT_S = 60.0


def _create_landmarker(path: Path, num_poses: int) -> Any:
    try:
        tasks: Any = importlib.import_module("mediapipe.tasks.python")
        vision: Any = importlib.import_module("mediapipe.tasks.python.vision")
    except ImportError as error:
        raise ModelError("runtime_missing", "install the worker extra") from error
    options = vision.PoseLandmarkerOptions(
        base_options=tasks.BaseOptions(model_asset_path=str(path)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=num_poses,
        output_segmentation_masks=False,
    )
    try:
        return vision.PoseLandmarker.create_from_options(options)
    except Exception as error:  # MediaPipe raises several types for a bad or incompatible model
        raise ModelError("model_load_failed", type(error).__name__) from error


def _close_late(future: concurrent.futures.Future[Any]) -> None:
    if future.exception() is None:
        future.result().close()


def create_with_timeout(path: Path, num_poses: int, timeout_s: float) -> Any:
    """Create the landmarker on a helper thread; one that arrives too late is closed."""
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future = executor.submit(_create_landmarker, path, num_poses)
    try:
        return future.result(timeout=timeout_s)
    except concurrent.futures.TimeoutError as error:
        future.add_done_callback(_close_late)
        raise ModelError("model_init_timeout", f"no model after {timeout_s:.0f} s") from error
    finally:
        executor.shutdown(wait=False)


class MediaPipePoseEstimator:
    def __init__(
        self,
        spec: ModelSpec,
        path: Path,
        *,
        num_poses: int = NUM_POSES,
        init_timeout_s: float = INIT_TIMEOUT_S,
    ) -> None:
        check_model_file(path, spec)  # checked again immediately before it is loaded
        self._landmarker: Any = create_with_timeout(path, num_poses, init_timeout_s)
        self._mediapipe: Any = importlib.import_module("mediapipe")
        self._num_poses = num_poses
        self._model = ModelRef(
            model_id=spec.model_id,
            variant=spec.variant,
            version=spec.version,
            sha256=spec.sha256,
            runtime="mediapipe-tasks-python",
            runtime_version=metadata.version("mediapipe"),
        )

    @property
    def model(self) -> ModelRef:
        return self._model

    @property
    def num_poses(self) -> int:
        return self._num_poses

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        mp = self._mediapipe
        try:
            frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=image)
            result = self._landmarker.detect_for_video(frame, timestamp_ms)
        except (RuntimeError, ValueError) as error:
            raise ModelError("inference_failed", type(error).__name__) from error
        return [
            [
                RawLandmark(
                    x=float(point.x),
                    y=float(point.y),
                    z=float(point.z),
                    visibility=float(point.visibility or 0.0),
                    presence=float(point.presence or 0.0),
                )
                for point in pose
            ]
            for pose in result.pose_landmarks
        ]

    def close(self) -> None:
        self._landmarker.close()
