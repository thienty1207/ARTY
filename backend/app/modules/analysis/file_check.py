"""The file that will be analysed against what the manifest says about it (W8).

The manifest records the picked file. Its size in bytes is exact; the container, codec, frame size
and rotation are read by Android's probe and by FFmpeg from the same boxes. Durations differ by
rounding: Android writes the video track's length rounded up to a millisecond, a player the
container's. Android's track length also counts an initial empty edit (a first frame shown late),
which FFmpeg leaves out, so the start plus the length is accepted too. Measured on an emulator
(API 37), Android and FFmpeg differ by under 1 ms; 100 ms (about three frames at 30 fps) is kept
for other devices and frame reordering. The 60 second limit is checked on its own, without this
allowance. Facts cannot prove identity beyond this: v1 carries no content digest.
"""

from app.modules.analysis.manifest_input import ManifestClip
from app.modules.pose.ports import FileFacts, InputError

DURATION_TOLERANCE_MS = 100
# Codec names that Android's probe and FFmpeg share. Others (e.g. Android may call a Dolby Vision
# track "dolby-vision" where FFmpeg reads HEVC) are not compared.
_COMPARED_CODECS = frozenset({"h264", "hevc", "vp9", "vp8", "av1", "mpeg4"})


def file_problem(clip: ManifestClip, facts: FileFacts) -> str | None:
    """The first fact that does not match, or None."""
    meta = clip.metadata
    if meta.size_bytes != facts.size_bytes:
        return "size"
    if None not in (meta.container, facts.container) and meta.container != facts.container:
        return "container"
    if meta.video_codec in _COMPARED_CODECS and meta.video_codec != facts.video_codec:
        return "video codec"
    start, track = facts.track_start_ms, facts.track_duration_ms
    with_start = start + track if start is not None and track is not None and start > 0 else None
    stated = (track, with_start, facts.container_duration_ms)
    durations = [d for d in stated if d is not None]
    if durations and (
        meta.duration_ms is None
        or all(abs(meta.duration_ms - d) > DURATION_TOLERANCE_MS for d in durations)
    ):
        return "duration"
    coded = (facts.coded_width, facts.coded_height)
    shown = (facts.display_width, facts.display_height)
    if meta.rotation_degrees is None:  # a player reports the shown picture, not the stored one
        if (meta.width, meta.height) not in (coded, shown):
            return "frame size"
    elif (meta.width, meta.height) != coded or meta.rotation_degrees != facts.rotation_degrees:
        return "frame size or rotation"
    return None


def check_file(clip: ManifestClip, facts: FileFacts | None) -> None:
    """Refuse (``file_mismatch``) a file the manifest does not describe. Fails closed."""
    problem = "no file facts" if facts is None else file_problem(clip, facts)
    if problem is not None:
        raise InputError("file_mismatch", f"{clip.role}: {problem}")
