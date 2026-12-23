"""Deterministic stand-ins for the decoder and the model: no video, no model, no network.

Tests use them to exercise the rules around a pose (gaps, timestamps, people, cancellation).
Their output is synthetic and is never evidence of what a model can see.
"""

from collections.abc import Callable, Iterator, Sequence
from typing import Any

from app.modules.pose.domain import DecoderInfo, ModelRef, Rotation
from app.modules.pose.ports import DecodedFrame, FileFacts, RawLandmark

FAKE_MODEL = ModelRef(
    model_id="fake",
    variant="fake",
    version="0",
    sha256="0" * 64,
    runtime="fake",
    runtime_version="0",
)


class FakeFrameSource:
    """One frame per timestamp; the image is its position, so an estimator can tell them apart."""

    def __init__(
        self,
        pts_ms: Sequence[int | None],
        *,
        width: int = 720,
        height: int = 1280,
        rotation: Rotation = 0,
        facts: FileFacts | None = None,
    ) -> None:
        self._facts = facts
        self._pts = list(pts_ms)
        self._size = (width, height)
        coded = (height, width) if rotation in (90, 270) else (width, height)
        self._info = DecoderInfo(
            name="fake",
            version="0",
            codec=None,
            rotation_degrees=rotation,
            coded_width=coded[0],
            coded_height=coded[1],
        )
        self.closed = False

    @property
    def decoder(self) -> DecoderInfo:
        return self._info

    @property
    def facts(self) -> FileFacts | None:
        return self._facts

    @property
    def display_size(self) -> tuple[int, int]:
        return self._size

    @property
    def preprocess_ms(self) -> float:
        return 0.0

    def frames(self) -> Iterator[DecodedFrame]:
        for position, pts in enumerate(self._pts):
            yield DecodedFrame(source_pts_ms=pts, image=position)

    def close(self) -> None:
        self.closed = True


class FakeEstimator:
    """``poses(position)`` gives the people of each frame."""

    def __init__(
        self, poses: Callable[[int], list[list[RawLandmark]]], *, num_poses: int = 2
    ) -> None:
        self._poses = poses
        self._num_poses = num_poses
        self.timestamps: list[int] = []
        self.closed = False

    @property
    def model(self) -> ModelRef:
        return FAKE_MODEL

    @property
    def num_poses(self) -> int:
        return self._num_poses

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        self.timestamps.append(timestamp_ms)
        return self._poses(int(image))

    def close(self) -> None:
        self.closed = True
