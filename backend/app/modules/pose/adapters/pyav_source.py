"""Sequential decoding of a local MP4/MOV with PyAV (FFmpeg).

The file extension decides nothing: the demuxer must be the MP4/MOV one and a video track must
exist. FFmpeg may only read the local file (``protocol_whitelist=file``). Frames come in
presentation order with their own PTS and are rotated upright as the display matrix says, which is
clockwise ``(-frame.rotation) % 360`` degrees (Android reports the same angle).
"""

import importlib
import importlib.metadata as metadata
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from app.modules.pose.domain import DecoderInfo, Rotation
from app.modules.pose.ports import DecodedFrame, InputError

MAX_SIZE_BYTES = 100_000_000  # ADR-023
MAX_DURATION_MS = 60_000
# As the Android probe of S002: FFmpeg reads 3GP and other ISO files with the same demuxer.
MP4_BRANDS = frozenset(
    {"isom", "iso2", "iso3", "iso4", "iso5", "iso6", "mp41", "mp42", "avc1", "mmp4", "m4v ",
     "dash", "f4v "}
)  # fmt: skip
QUICKTIME_FIRST_BOXES = frozenset({b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot"})


def is_mp4_or_mov(head: bytes) -> bool:
    """From the first 12 bytes: an MP4 or QuickTime ``ftyp`` brand, or an old brandless movie."""
    box = head[4:8]
    if box == b"ftyp":
        brand = head[8:12].decode("latin-1")
        return brand == "qt  " or brand.lower() in MP4_BRANDS
    return box in QUICKTIME_FIRST_BOXES


def clockwise_rotation(reported: int | None) -> Rotation:
    """FFmpeg reports the display matrix counter-clockwise; turn it into the clockwise angle."""
    angle = (-(reported or 0)) % 360
    if angle == 0:
        return 0
    if angle == 90:
        return 90
    if angle == 180:
        return 180
    if angle == 270:
        return 270
    raise InputError("unsupported_rotation", "rotation is not a quarter turn")


class PyAVFrameSource:
    def __init__(
        self,
        path: Path,
        *,
        max_size_bytes: int = MAX_SIZE_BYTES,
        max_duration_ms: int = MAX_DURATION_MS,
    ) -> None:
        try:
            self._av: Any = importlib.import_module("av")
            self._numpy: Any = importlib.import_module("numpy")
        except ImportError as error:
            raise InputError("decoder_unavailable", "install the worker extra") from error
        if not path.is_file():
            raise InputError("file_missing")
        size = path.stat().st_size
        if size == 0:
            raise InputError("file_empty")
        if size > max_size_bytes:
            raise InputError("file_too_large", f"over {max_size_bytes} bytes")
        try:
            self._container: Any = self._av.open(str(path), options={"protocol_whitelist": "file"})
        except (self._av.error.FFmpegError, ValueError) as error:
            raise InputError("not_a_video", "the file cannot be opened as media") from error
        try:
            with path.open("rb") as handle:
                self._head = handle.read(12)
            self._open_video(max_duration_ms)
        except BaseException:
            self._container.close()
            raise

    def _open_video(self, max_duration_ms: int) -> None:
        if "mp4" not in str(self._container.format.name).split(","):
            raise InputError("unsupported_container", "only MP4 and MOV")
        if not self._container.streams:  # e.g. a file cut before its index
            raise InputError("not_a_video", "no readable stream")
        if not is_mp4_or_mov(self._head):
            raise InputError("unsupported_container", "only MP4 and MOV")
        if not self._container.streams.video:
            raise InputError("no_video_track")
        stream = self._container.streams.video[0]
        duration = self._container.duration
        if duration is not None and duration / 1000 > max_duration_ms + 500:
            raise InputError("clip_too_long", "over 60 seconds")
        self._stream = stream
        self._iterator: Iterator[Any] = self._decode()
        first = next(self._iterator, None)
        if first is None:
            raise InputError("no_frames", "the video track has no decodable frame")
        sar = stream.codec_context.sample_aspect_ratio  # 0/1 or None means unstated
        if sar and sar.numerator != sar.denominator:
            raise InputError("unsupported_pixel_aspect", "non-square pixels")
        self._first: Any = first
        self._preprocess_ms = 0.0
        self._rotation = clockwise_rotation(first.rotation)
        width, height = int(first.width), int(first.height)
        self._info = DecoderInfo(
            name="pyav",
            version=metadata.version("av"),
            codec=str(stream.codec_context.name),
            rotation_degrees=self._rotation,
            coded_width=width,
            coded_height=height,
        )
        self._size = (height, width) if self._rotation in (90, 270) else (width, height)

    def _decode(self) -> Iterator[Any]:
        try:
            yield from self._container.decode(self._stream)
        except self._av.error.FFmpegError as error:
            raise InputError("decode_failed", "the video cannot be decoded") from error

    @property
    def decoder(self) -> DecoderInfo:
        return self._info

    @property
    def display_size(self) -> tuple[int, int]:
        return self._size

    @property
    def preprocess_ms(self) -> float:
        return self._preprocess_ms

    def _decoded(self, frame: Any) -> DecodedFrame:
        pts = None
        if frame.pts is not None and frame.time_base is not None:
            pts = round(float(frame.pts * frame.time_base) * 1000)
        started = time.perf_counter()
        image = frame.to_ndarray(format="rgb24")
        if self._rotation:
            # rot90 turns counter-clockwise; a negative count turns clockwise.
            image = self._numpy.ascontiguousarray(
                self._numpy.rot90(image, k=-(self._rotation // 90))
            )
        self._preprocess_ms += (time.perf_counter() - started) * 1000
        return DecodedFrame(source_pts_ms=pts, image=image)

    def frames(self) -> Iterator[DecodedFrame]:
        first, self._first = self._first, None
        if first is None:
            raise InputError("source_consumed", "a source is read once")
        yield self._decoded(first)
        for frame in self._iterator:
            yield self._decoded(frame)

    def close(self) -> None:
        self._container.close()
