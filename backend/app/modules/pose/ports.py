"""What pose extraction needs from a decoder and a pose model, and the errors it reports."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from app.modules.pose.domain import DecoderInfo, ModelRef


class InputError(Exception):
    """A clip or a request cannot be analysed. ``code`` is stable and free of user data."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class AnalysisCancelled(Exception):
    """The caller withdrew consent, left, or replaced the clip; partial results are discarded."""


@dataclass(frozen=True, slots=True)
class DecodedFrame:
    source_pts_ms: int | None
    image: Any
    """RGB uint8 array, already upright (display orientation)."""


@dataclass(frozen=True, slots=True)
class RawLandmark:
    x: float
    y: float
    z: float
    visibility: float
    presence: float


class FrameSource(Protocol):
    @property
    def decoder(self) -> DecoderInfo: ...

    @property
    def display_size(self) -> tuple[int, int]: ...

    @property
    def preprocess_ms(self) -> float:
        """Time spent turning decoded frames into upright RGB, so far."""
        ...

    def frames(self) -> Iterator[DecodedFrame]:
        """Frames in presentation order, one at a time."""
        ...

    def close(self) -> None: ...


class PoseEstimator(Protocol):
    """One model instance for one clip: tracking state never crosses clips."""

    @property
    def model(self) -> ModelRef: ...

    @property
    def num_poses(self) -> int: ...

    def detect(self, image: Any, timestamp_ms: int) -> list[list[RawLandmark]]:
        """One list of 33 landmarks per detected person; timestamps strictly increase."""
        ...

    def close(self) -> None: ...
