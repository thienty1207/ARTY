"""Sequential decoding of a local MP4/MOV with PyAV (FFmpeg).

The file extension decides nothing: the demuxer must be the MP4/MOV one and a video track must
exist. FFmpeg may only read the local file (``protocol_whitelist=file``). Frames come in
presentation order with their own PTS and are rotated upright as the display matrix says, which is
clockwise ``(-frame.rotation) % 360`` degrees (Android reports the same angle).

The 60 second limit (ADR-023) is inclusive and has no slack. The video track's declared length
decides first (the container's only when the track states none, since a longer sound track
stretches it); every decoded frame must then end within it, counted from the first frame.

A file whose media data is cut off is refused before decoding (see ``is_cut_off``).
"""

import importlib
import importlib.metadata as metadata
import time
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

from app.modules.pose.domain import DecoderInfo, Rotation
from app.modules.pose.ports import DecodedFrame, FileFacts, InputError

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


MEDIA_BOXES = frozenset({b"moov", b"mdat", b"moof"})


def is_cut_off(path: Path, size: int) -> bool:
    """A media box that declares more bytes than the file holds: a partial copy or download.

    FFmpeg may decode such a file partway without any error, which would pass a shorter clip off
    as the whole one. Other boxes, and bytes that are not a box, are left to the demuxer.
    """
    with path.open("rb") as handle:
        offset = 0
        while size - offset >= 8:
            handle.seek(offset)
            header = handle.read(16)
            length, minimum = int.from_bytes(header[:4], "big"), 8
            if length == 1:  # a 64-bit size follows the type
                if len(header) < 16:
                    return header[4:8] in MEDIA_BOXES
                length, minimum = int.from_bytes(header[8:16], "big"), 16
            elif length == 0:  # runs to the end of the file
                return False
            if length < minimum:
                return False
            if length > size - offset:
                return header[4:8] in MEDIA_BOXES
            offset += length
    return False


def declared_duration_ms(stream: Any, container: Any) -> Fraction | None:
    """The video track's declared length, or the container's when the track states none."""
    if stream.duration is not None and stream.duration > 0 and stream.time_base is not None:
        return Fraction(stream.duration) * Fraction(stream.time_base) * 1000
    if container.duration is not None and container.duration > 0:  # microseconds
        return Fraction(container.duration, 1000)
    return None


def frame_length_ms(frame: Any) -> Fraction | None:
    """How long one decoded frame is shown, when the file says."""
    if not frame.duration or frame.time_base is None:
        return None
    return Fraction(frame.duration) * Fraction(frame.time_base) * 1000


def refused_colours(told: Any) -> bool:
    """Whether a codec context or frame states HDR (PQ or HLG) or BT.2020 (ISO/IEC 23091-2 numbers).

    The conversion to 8-bit RGB has no tone mapping, so their colours would silently be wrong; the
    Android pipeline refuses them too. Unstated colours (2) are read as FFmpeg reads them.
    """
    return (
        int(told.color_trc) in (16, 18)
        or int(told.color_primaries) == 9
        or int(told.colorspace) in (9, 10)
    )


def file_container(head: bytes) -> Literal["mp4", "mov"] | None:
    """The name a probe writes for these first 12 bytes; None for a brandless old movie."""
    if head[4:8] != b"ftyp":
        return None
    return "mov" if head[8:12] == b"qt  " else "mp4"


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


class _Length:
    """Where the decoded frames end, counted from the first timed one.

    ``estimate`` (no declared length) takes the gap before a frame that states no length.
    """

    def __init__(self, limit_ms: int, *, estimate: bool) -> None:
        self._estimate = estimate
        self._limit = Fraction(limit_ms)
        self._first: Fraction | None = None
        self._previous: Fraction | None = None
        self.end_ms = Fraction(0)

    def add(self, frame: Any) -> None:
        if frame.pts is None or frame.time_base is None:
            return
        at = Fraction(frame.pts) * Fraction(frame.time_base) * 1000
        if self._first is None:
            self._first = at
        start = at - self._first
        length = frame_length_ms(frame)
        if length is None:  # unstated: the gap to the frame before is the best evidence
            gap = start - self._previous if self._previous is not None else 0
            length = max(Fraction(gap), Fraction(0)) if self._estimate else Fraction(0)
        self._previous = start
        self.end_ms = max(self.end_ms, start + length)
        if self.end_ms > self._limit:
            raise InputError("clip_too_long", "frames beyond the 60 second limit")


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
        self._max_duration_ms = max_duration_ms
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
            self._open_video(path, size)
        except BaseException:
            self._container.close()
            raise

    def _open_video(self, path: Path, size: int) -> None:
        if "mp4" not in str(self._container.format.name).split(","):
            raise InputError("unsupported_container", "only MP4 and MOV")
        if not self._container.streams:  # e.g. a file cut before its index
            raise InputError("not_a_video", "no readable stream")
        if not is_mp4_or_mov(self._head):
            raise InputError("unsupported_container", "only MP4 and MOV")
        if not self._container.streams.video:
            raise InputError("no_video_track")
        if is_cut_off(path, size):
            raise InputError("decode_failed", "the file is cut off")
        stream = self._container.streams.video[0]
        self._declared_ms = declared_duration_ms(stream, self._container)
        if self._declared_ms is not None and self._declared_ms > self._max_duration_ms:
            raise InputError("clip_too_long", "over 60 seconds")
        self._stream = stream
        # The container's colours: decoding replaces them with the stream's; either may be right.
        refused_by_container = refused_colours(stream.codec_context)
        self._iterator: Iterator[Any] = self._decode()
        first = next(self._iterator, None)
        if first is None:
            raise InputError("no_frames", "the video track has no decodable frame")
        self._refuse_non_square_pixels()
        if refused_by_container or refused_colours(first):
            raise InputError("unsupported_pixel_format", "HDR or BT.2020 colours")
        self._first: Any = first
        self._preprocess_ms = 0.0
        self._rotation = clockwise_rotation(first.rotation)
        width, height = int(first.width), int(first.height)
        self._coded_size = (width, height)
        self._info = DecoderInfo(
            name="pyav",
            version=metadata.version("av"),
            codec=str(stream.codec_context.name),
            rotation_degrees=self._rotation,
            coded_width=width,
            coded_height=height,
        )
        self._size = (height, width) if self._rotation in (90, 270) else (width, height)
        codec = stream.codec_context.codec
        track = stream.duration
        total = self._container.duration
        self._facts = FileFacts(
            size_bytes=size,
            container=file_container(self._head),
            video_codec=str(getattr(codec, "canonical_name", None) or codec.name),
            track_duration_ms=None
            if track is None or stream.time_base is None
            else float(track * stream.time_base * 1000),
            track_start_ms=None
            if stream.start_time is None or stream.time_base is None
            else float(stream.start_time * stream.time_base * 1000),
            container_duration_ms=None if total is None else total / 1000,
            coded_width=width,
            coded_height=height,
            rotation_degrees=self._rotation,
            display_width=self._size[0],
            display_height=self._size[1],
        )

    def _refuse_non_square_pixels(self) -> None:
        """Declared by the container (the MP4 ``pasp`` box) or by the stream (H.264 VUI), which may
        change it part way: either one makes the pixels non-square. 0/1 or None means unstated."""
        stream = self._stream
        for sar in (stream.sample_aspect_ratio, stream.codec_context.sample_aspect_ratio):
            if sar and sar.numerator != sar.denominator:
                raise InputError("unsupported_pixel_aspect", "non-square pixels")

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
    def facts(self) -> FileFacts:
        return self._facts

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
        length = _Length(self._max_duration_ms, estimate=self._declared_ms is None)
        length.add(first)
        yield self._decoded(first)
        for frame in self._iterator:
            # Landmarks are normalised to one picture size; frames of another cannot join them.
            if (frame.width, frame.height) != self._coded_size:
                raise InputError("unsupported_size_change", "the picture size changes")
            self._refuse_non_square_pixels()
            length.add(frame)
            yield self._decoded(frame)
        if self._declared_ms is None and length.end_ms <= 0:
            raise InputError("duration_invalid", "the video states no length")

    def close(self) -> None:
        self._container.close()
