"""Functional checks of the video stack, on synthetic data only.

Each check performs a real operation on a library, because importing proves very little: MediaPipe
imports even when its native ``libmediapipe.so`` cannot load ``libEGL.so.1``. No model is
downloaded, no network or GPU is used and no real video is read. Libraries are loaded through
``importlib`` so this module type-checks on a host that does not have the ``worker`` extra.

Not covered here, on purpose: pose inference (needs a model, S003), DTW business logic (S004),
camera capture, HDR rendering and performance. Those are separate, later work.
"""

import importlib
import importlib.metadata as metadata
import io
import math
import os
import shutil
from fractions import Fraction
from itertools import pairwise
from types import ModuleType
from typing import Any

from app.tools.check_python_version import expected_version, verify_interpreter
from app.tools.runtime_check import Check

# Timestamps in milliseconds. Uneven spacing makes the clip variable frame rate on purpose.
TICKS_MS = [0, 33, 84, 124, 170]
VFR_TICKS_MS = [0, 40, 120, 160, 400]
FRAME_LEVEL_STEP = 40  # frame N is a flat grey of N * FRAME_LEVEL_STEP, so order survives codecs
FRAME_SIZE = (96, 64)  # width, height of the synthetic clips
CODEC_BY_ENCODER = {"libx264": "h264", "libx265": "hevc"}
# PyAV reports one demuxer name for MP4 and MOV ("mov,mp4,m4a,3gp,3g2,mj2"), so the container
# is told apart by its major_brand. These are the brands of the synthetic fixtures ARTY writes,
# not a rule for files in the wild: other MP4 brands (mp42, M4V ...) are valid. Brands are
# stored padded to four characters ("qt  ").

BRAND_BY_CONTAINER = {"mp4": "isom", "mov": "qt"}
CV2_PROVIDER = "opencv-python-headless"
VERSION_DISTRIBUTIONS = {
    "mediapipe": "mediapipe",
    "opencv": CV2_PROVIDER,
    "av": "av",
    "numpy": "numpy",
    "scipy": "scipy",
    "dtaidistance": "dtaidistance",
}


def _load(name: str) -> ModuleType:
    return importlib.import_module(name)


def cv2_providers() -> list[str]:
    names = {
        str(dist.metadata["Name"])
        for dist in metadata.distributions()
        if any(str(path).startswith("cv2/") for path in (dist.files or []))
    }
    return sorted(names)


def library_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for label, distribution in VERSION_DISTRIBUTIONS.items():
        try:
            versions[label] = metadata.version(distribution)
        except metadata.PackageNotFoundError:
            versions[label] = ""
    return versions


def python_version() -> str:
    import platform

    problem = verify_interpreter(expected=expected_version(None), actual=platform.python_version())
    if problem is not None:
        raise RuntimeError(problem)
    return platform.python_version()


def current_uid() -> int | None:
    """The numeric user id of this process, or None on platforms without one (Windows hosts)."""
    getuid = getattr(os, "getuid", None)
    return int(getuid()) if getuid is not None else None


def runtime_uid() -> dict[str, object]:
    """Compare the running user with the uid the image declares in ``ARTY_EXPECTED_UID``.

    The worker image declares 10001 (the ``arty`` user). The dev image runs as root on purpose and
    declares nothing, so there the uid is reported but not asserted.
    """
    declared = os.environ.get("ARTY_EXPECTED_UID")
    uid = current_uid()
    if declared is None:
        return {"uid": uid, "expected": None, "asserted": False}
    if not declared.isdecimal():
        raise RuntimeError(f"ARTY_EXPECTED_UID is {declared!r}, not a number")
    if uid != int(declared):
        raise RuntimeError(f"running as uid {uid}, the image declares uid {declared}")
    return {"uid": uid, "expected": int(declared), "asserted": True}


def mediapipe_image() -> list[str]:
    """Create an ``mp.Image``: this loads the native library, which an import does not."""
    mp = _load("mediapipe")
    np = _load("numpy")
    vision = _load("mediapipe.tasks.python.vision")
    if not hasattr(vision, "PoseLandmarker"):
        raise AssertionError("mediapipe.tasks.python.vision has no PoseLandmarker")
    data = np.arange(64 * 64 * 3, dtype=np.uint8).reshape(64, 64, 3)
    frame = mp.Image(image_format=mp.ImageFormat.SRGB, data=data)
    if (frame.width, frame.height) != (64, 64):
        raise AssertionError(f"unexpected size {frame.width}x{frame.height}")
    if not np.array_equal(frame.numpy_view(), data):
        raise AssertionError("mp.Image did not return the pixels it was given")
    return [str(mp.__version__), "PoseLandmarker present", "image round trip only, no inference"]


def opencv_operations() -> dict[str, object]:
    cv2 = _load("cv2")
    np = _load("numpy")
    rgb = np.arange(32 * 64 * 3, dtype=np.uint8).reshape(32, 64, 3)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    if not np.array_equal(bgr, rgb[:, :, ::-1]):
        raise AssertionError("RGB to BGR conversion changed more than the channel order")
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if gray.shape != (32, 64) or gray.dtype != np.uint8:
        raise AssertionError(f"grayscale has shape {gray.shape}, dtype {gray.dtype}")
    if cv2.resize(gray, (8, 4)).shape != (4, 8):
        raise AssertionError("resize returned the wrong shape")
    ok, png = cv2.imencode(".png", rgb)
    if not ok or not np.array_equal(cv2.imdecode(png, cv2.IMREAD_COLOR), rgb):
        raise AssertionError("PNG encode/decode is not lossless")
    ok, jpeg = cv2.imencode(".jpg", rgb)
    decoded = cv2.imdecode(jpeg, cv2.IMREAD_COLOR) if ok else None
    if decoded is None or decoded.shape != rgb.shape:
        raise AssertionError("JPEG encode/decode failed")
    return {"cv2": str(cv2.__version__), "png_bytes": len(png), "jpeg_bytes": len(jpeg)}


def opencv_single_provider() -> list[str]:
    providers = cv2_providers()
    if providers != [CV2_PROVIDER]:
        raise AssertionError(f"cv2 is provided by {providers}, expected only [{CV2_PROVIDER!r}]")
    return providers


def pyav_frame_roundtrip() -> dict[str, object]:
    av = _load("av")
    np = _load("numpy")
    data = np.arange(32 * 64 * 3, dtype=np.uint8).reshape(32, 64, 3)
    frame = av.VideoFrame.from_ndarray(data, format="rgb24")
    if not np.array_equal(frame.to_ndarray(format="rgb24"), data):
        raise AssertionError("VideoFrame RGB round trip changed the pixels")
    versions = getattr(av, "library_versions", {})
    return {
        "av": str(av.__version__),
        "ffmpeg_libraries": {k: list(v) for k, v in versions.items()},
    }


def _encode(
    container: str,
    encoder: str,
    *,
    ticks: list[int],
    pix_fmt: str = "yuv420p",
    rotation: int | None = None,
) -> bytes:
    """Encode flat-colour frames (frame ``i`` has value ``i * 40``) with exact millisecond pts."""
    av = _load("av")
    np = _load("numpy")
    target = io.BytesIO()
    with av.open(target, mode="w", format=container) as output:
        stream = output.add_stream(encoder, rate=25)
        codec = stream.codec_context
        codec.width, codec.height = FRAME_SIZE
        codec.pix_fmt = pix_fmt
        codec.time_base = Fraction(1, 1000)
        codec.thread_count = 1
        options = {"preset": "ultrafast"}
        if encoder == "libx265":
            options["x265-params"] = "log-level=error:pools=none:frame-threads=1"
        codec.options = options
        if rotation is not None:
            stream.set_display_rotation(rotation)
        for index, tick in enumerate(ticks):
            array = np.full((FRAME_SIZE[1], FRAME_SIZE[0], 3), index * FRAME_LEVEL_STEP, np.uint8)
            frame = av.VideoFrame.from_ndarray(array, format="rgb24")
            frame.pts, frame.time_base = tick, Fraction(1, 1000)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    return target.getvalue()


def _decode(data: bytes) -> dict[str, Any]:
    av = _load("av")
    with av.open(io.BytesIO(data), "r") as media:
        frames = list(media.decode(video=0))
        times = [round(frame.pts * frame.time_base * 1000) for frame in frames]
        means = [float(frame.to_ndarray(format="rgb24").mean()) for frame in frames]
        return {
            "times": times,
            "means": means,
            "rotation": frames[0].rotation if frames else None,
            "pix_fmt": frames[0].format.name if frames else None,
            "codec": media.streams.video[0].codec_context.name,
            "size": (
                media.streams.video[0].codec_context.width,
                media.streams.video[0].codec_context.height,
            ),
            "video_streams": len(media.streams.video),
            "container": media.format.name,
            "brand": media.metadata.get("major_brand"),
        }


def verify_decoded(
    decoded: dict[str, Any],
    *,
    container: str,
    encoder: str,
    ticks: list[int],
    pix_fmt: str,
) -> dict[str, object]:
    """Compare what a decode reported with how the fixture was written; raise AssertionError."""
    expected_codec = CODEC_BY_ENCODER[encoder]
    expected_brand = BRAND_BY_CONTAINER[container]
    brand = decoded.get("brand")
    actual_brand = brand.strip() if isinstance(brand, str) else None
    identity: list[str] = []
    if decoded["codec"] != expected_codec:
        identity.append(f"codec {decoded['codec']} != expected {expected_codec} ({encoder})")
    if actual_brand is None:
        identity.append(f"container reports no major_brand, expected {expected_brand!r}")
    elif actual_brand != expected_brand:
        identity.append(
            f"major_brand {actual_brand!r} != expected {expected_brand!r} ({container})"
        )
    if identity:
        raise AssertionError("; ".join(identity))
    if decoded["times"] != ticks:
        raise AssertionError(f"timestamps {decoded['times']} != {ticks}")
    if decoded["pix_fmt"] != pix_fmt:
        raise AssertionError(f"pixel format {decoded['pix_fmt']} != {pix_fmt}")
    for index, mean in enumerate(decoded["means"]):
        expected = index * FRAME_LEVEL_STEP
        if abs(mean - expected) > 5:
            raise AssertionError(f"frame {index} mean {mean:.1f}, expected about {expected}")
    if decoded["video_streams"] != 1 or decoded["size"] != FRAME_SIZE:
        raise AssertionError(
            f"container has {decoded['video_streams']} video streams of size {decoded['size']}, "
            f"expected 1 of {FRAME_SIZE}"
        )
    return {
        "codec": {"expected": expected_codec, "actual": decoded["codec"]},
        "container": {
            "expected": container,
            "demuxer": decoded["container"],
            "major_brand": actual_brand,
        },
        "size": list(decoded["size"]),
        "timestamps_ms": decoded["times"],
        "pix_fmt": decoded["pix_fmt"],
    }


def _codec_roundtrip(
    container: str, encoder: str, *, ticks: list[int] = TICKS_MS, pix_fmt: str = "yuv420p"
) -> dict[str, object]:
    decoded = _decode(_encode(container, encoder, ticks=ticks, pix_fmt=pix_fmt))
    return verify_decoded(
        decoded, container=container, encoder=encoder, ticks=ticks, pix_fmt=pix_fmt
    )


def pyav_mov_hevc() -> dict[str, object]:
    return _codec_roundtrip("mov", "libx265")


def pyav_variable_frame_rate() -> dict[str, object]:
    result = _codec_roundtrip("mp4", "libx264", ticks=VFR_TICKS_MS)
    gaps = {b - a for a, b in pairwise(VFR_TICKS_MS)}
    if len(gaps) < 2:
        raise AssertionError("the clip is not variable frame rate")
    return {**result, "frame_gaps_ms": sorted(gaps)}


def pyav_rotation_metadata() -> dict[str, object]:
    # 90 is what an iPhone portrait clip carries; 0 must come back as 0, not as "unknown".
    seen: dict[int, int | None] = {}
    for rotation in (90, 0):
        decoded = _decode(_encode("mov", "libx264", ticks=TICKS_MS, rotation=rotation))
        seen[rotation] = decoded["rotation"]
        if decoded["rotation"] != rotation:
            raise AssertionError(f"wrote rotation {rotation}, read {decoded['rotation']}")
    return {"written_to_read": seen}


def pyav_rejects_invalid_input() -> dict[str, str]:
    av = _load("av")
    rejected: dict[str, str] = {}
    for label, payload in (("text", b"ARTY synthetic invalid video"), ("empty", b"")):
        try:
            av.open(io.BytesIO(payload))
        except av.error.FFmpegError as error:
            rejected[label] = type(error).__name__
        else:
            raise AssertionError(f"{label} input was accepted as a video")
    return rejected


def numpy_operations() -> str:
    np = _load("numpy")
    if not math.isclose(float(np.linalg.norm(np.array([3.0, 4.0]))), 5.0):
        raise AssertionError("norm([3, 4]) is not 5")
    product = np.array([[1, 2], [3, 4]]) @ np.array([[0, 1], [1, 0]])
    if product.tolist() != [[2, 1], [4, 3]]:
        raise AssertionError(f"matrix product {product.tolist()}")
    return str(np.__version__)


def scipy_operations() -> str:
    np = _load("numpy")
    distance = _load("scipy.spatial.distance")
    signal = _load("scipy.signal")
    if distance.euclidean([0, 0], [3, 4]) != 5:
        raise AssertionError("euclidean([0, 0], [3, 4]) is not 5")
    # A quadratic smoothing filter leaves a straight line unchanged.
    line = np.arange(7.0)
    if not np.allclose(signal.savgol_filter(line, 5, 2), line):
        raise AssertionError("savgol_filter changed a straight line")
    return metadata.version("scipy")


def dtaidistance_native() -> dict[str, object]:
    np = _load("numpy")
    dtw = _load("dtaidistance.dtw")
    if not dtw.try_import_c(verbose=False):
        raise AssertionError("the dtaidistance C extension is not available (Python fallback)")
    a = np.array([0.0, 1.0, 2.0, 3.0])
    if dtw.distance_fast(a, a) != 0:
        raise AssertionError("distance of a series to itself is not 0")
    if dtw.distance_fast(a, np.array([0.0, 1.0, 2.0, 4.0])) != 1:
        raise AssertionError("distance between [0,1,2,3] and [0,1,2,4] is not 1")
    return {"native": True}


def dtaidistance_alignment_path() -> list[list[int]]:
    """S004 needs the alignment map for playback, so the path matters, not only the distance."""
    np = _load("numpy")
    dtw = _load("dtaidistance.dtw")
    a = np.array([0.0, 1.0, 2.0, 3.0])
    b = np.array([0.0, 1.0, 1.0, 2.0, 3.0])
    path = [list(pair) for pair in dtw.warping_path_fast(a, b, window=2)]
    expected = [[0, 0], [1, 1], [1, 2], [2, 3], [3, 4]]
    if path != expected:
        raise AssertionError(f"warping path {path} != {expected}")
    return path


def dtaidistance_multidimensional() -> dict[str, float]:
    np = _load("numpy")
    dtw_ndim = _load("dtaidistance.dtw_ndim")
    a = np.array([0.0, 1.0, 2.0, 3.0])
    b = np.array([0.0, 1.0, 2.0, 4.0])
    same = float(dtw_ndim.distance_fast(np.stack([a, a], 1), np.stack([a, a], 1)))
    apart = float(dtw_ndim.distance_fast(np.stack([a, a], 1), np.stack([b, b], 1)))
    # Two dimensions each off by 1 at one step: sqrt(1 + 1).
    if same != 0 or not math.isclose(apart, math.sqrt(2), rel_tol=1e-9):
        raise AssertionError(f"same={same}, apart={apart}, expected 0 and {math.sqrt(2)}")
    return {"identical": same, "one_step_apart": apart}


def ffmpeg_executables() -> dict[str, str]:
    """Optional. PyAV bundles the FFmpeg libraries; the command-line tools are not installed."""
    found = {name: shutil.which(name) or "" for name in ("ffmpeg", "ffprobe")}
    missing = [name for name, path in found.items() if not path]
    if missing:
        raise FileNotFoundError(
            f"{', '.join(missing)} not installed; PyAV's bundled FFmpeg libraries are used"
        )
    return found


def audio_portaudio() -> str:
    """Optional. Nothing in ARTY's worker records or plays sound yet."""
    sounddevice = _load("sounddevice")
    return str(sounddevice.get_portaudio_version())


def video_checks() -> list[Check]:
    return [
        Check("python_version", python_version),
        Check("runtime_uid", runtime_uid),
        Check("mediapipe_image", mediapipe_image),
        Check("opencv_operations", opencv_operations),
        Check("opencv_single_provider", opencv_single_provider),
        Check("pyav_frame_roundtrip", pyav_frame_roundtrip),
        Check("pyav_mp4_h264", lambda: _codec_roundtrip("mp4", "libx264")),
        Check("pyav_mp4_hevc", lambda: _codec_roundtrip("mp4", "libx265")),
        Check("pyav_mov_h264", lambda: _codec_roundtrip("mov", "libx264")),
        Check("pyav_mov_hevc", pyav_mov_hevc),
        Check(
            "pyav_mov_hevc_10bit",
            lambda: _codec_roundtrip("mov", "libx265", pix_fmt="yuv420p10le"),
        ),
        Check("pyav_variable_frame_rate", pyav_variable_frame_rate),
        Check("pyav_rotation_metadata", pyav_rotation_metadata),
        Check("pyav_rejects_invalid_input", pyav_rejects_invalid_input),
        Check("numpy_operations", numpy_operations),
        Check("scipy_operations", scipy_operations),
        Check("dtaidistance_native", dtaidistance_native),
        Check("dtaidistance_alignment_path", dtaidistance_alignment_path),
        Check("dtaidistance_multidimensional", dtaidistance_multidimensional),
        Check("ffmpeg_executables", ffmpeg_executables, required=False),
        Check("audio_portaudio", audio_portaudio, required=False),
    ]
