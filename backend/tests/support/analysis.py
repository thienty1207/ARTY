"""Adapters for the analysis tests: the real PyAV decoder and a fake pose model.

``Recorder`` counts every model instance and every frame it saw, and which sources were closed,
so a test can prove that a refusal happened before inference and that nothing stayed open.
"""

from pathlib import Path

from app.modules.analysis.session import Adapters
from app.modules.pose.adapters.fake import FakeEstimator
from app.modules.pose.adapters.pyav_source import PyAVFrameSource
from app.modules.pose.ports import RawLandmark

from tests.support import pose_synthetic as synthetic


class _AnyImageEstimator(FakeEstimator):
    """A synthetic body for every frame, whatever the real decoded image holds."""

    def __init__(self) -> None:
        super().__init__(lambda _position: [])

    def detect(self, image: object, timestamp_ms: int) -> list[list[RawLandmark]]:
        del image  # the body does not depend on the pixels
        self.timestamps.append(timestamp_ms)
        position = len(self.timestamps) - 1
        return [synthetic.landmarks(synthetic.kick(1.4 + position * 0.04), 1280, 720)]


class _WatchedSource(PyAVFrameSource):
    def __init__(self, path: Path, closed: list[Path]) -> None:
        self._path = path
        self._closed = closed
        super().__init__(path)

    def close(self) -> None:
        super().close()
        self._closed.append(self._path)


class Recorder:
    def __init__(self) -> None:
        self.opened: list[tuple[Path, PyAVFrameSource]] = []
        self.closed: list[Path] = []
        self.estimators: list[FakeEstimator] = []

    @property
    def inferred_frames(self) -> int:
        return sum(len(estimator.timestamps) for estimator in self.estimators)

    def open_source(self, path: Path) -> PyAVFrameSource:
        source = _WatchedSource(path, self.closed)
        self.opened.append((path, source))
        return source

    def create_estimator(self) -> FakeEstimator:
        estimator = _AnyImageEstimator()
        self.estimators.append(estimator)
        return estimator

    def adapters(self) -> Adapters:
        return Adapters(
            open_source=self.open_source,
            create_estimator=self.create_estimator,
            source_kind="fake",
        )

    def all_closed(self) -> bool:
        """Every decoder and model instance that was created has been released."""
        return all(estimator.closed for estimator in self.estimators) and len(self.closed) == len(
            self.opened
        )
