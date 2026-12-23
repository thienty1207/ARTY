"""W8: the manifest must describe the files that are analysed, checked before any inference.

Real MP4 files (black frames) with the real decoder; a fake pose model that counts what it saw.
"""

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("av")
pytest.importorskip("numpy")

from app.modules.analysis.manifest_input import parse_manifest
from app.modules.analysis.session import Adapters, analyze_session
from app.modules.pose.ports import InputError

from tests.support.analysis import Recorder
from tests.support.media import PERSONAL, REFERENCE, facts, manifest_for, video

# The repository contracts live outside backend/; the test stack mounts them and sets the variable.
CONTRACT_DIR = Path(
    os.environ.get(
        "ARTY_OPENAPI_CONTRACT",
        str(Path(__file__).resolve().parents[3] / "tests" / "contract" / "openapi.json"),
    )
).parent
NOBODY = "c1f1f4a0-0000-4000-8000-000000000009"


@pytest.fixture(scope="module")
def clips(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Two different, valid 10 s videos (64x64 and 96x64)."""
    folder = tmp_path_factory.mktemp("clips")
    return (
        video(folder / "personal.mp4", 10_000),
        video(folder / "reference.mp4", 10_000, size=(96, 64)),
    )


def _files(personal: Path, reference: Path) -> dict[str, Path]:
    return {PERSONAL: personal, REFERENCE: reference}


def _run(data: dict[str, Any], files: dict[str, Path], recorder: Recorder) -> Any:
    return analyze_session(parse_manifest(json.dumps(data)), files, recorder.adapters())


def _refused(data: dict[str, Any], files: dict[str, Path], code: str) -> None:
    recorder = Recorder()
    with pytest.raises(InputError) as caught:
        _run(data, files, recorder)
    assert caught.value.code == code, str(caught.value)
    assert recorder.estimators == [], "no model may be loaded for a refused session"
    assert recorder.all_closed()


def test_a_manifest_that_describes_the_files_is_analysed(clips: tuple[Path, Path]) -> None:
    personal, reference = clips
    recorder = Recorder()
    result, _ = _run(manifest_for(personal, reference), _files(personal, reference), recorder)
    assert [c.pose.coverage.frames_decoded for c in result.clips] == [100, 100]
    assert len(recorder.estimators) == 2


@pytest.mark.parametrize("length_ms", [59_000, 60_400])
def test_the_example_manifest_does_not_fit_another_video(tmp_path: Path, length_ms: int) -> None:
    """The reproduction of W8: 28 428 bytes, 12 s, 360x640 written, 64x64 and longer given."""
    example = json.loads((CONTRACT_DIR / "video_manifest.v1.example.json").read_text("utf-8"))
    other = video(tmp_path / "other.mp4", length_ms)
    recorder = Recorder()
    with pytest.raises(InputError):
        _run(example, _files(other, other), recorder)
    assert recorder.estimators == []


def _edit(*changes: tuple[str, Any]) -> Callable[[dict[str, Any]], None]:
    """Set values by dotted path (a callable gets the old value)."""

    def apply(data: dict[str, Any]) -> None:
        for path, value in changes:
            node = data
            *parents, leaf = path.split(".")
            for key in parents:
                node = node[key]
            node[leaf] = value(node[leaf]) if callable(value) else value

    return apply


# Each change keeps the document consistent with itself, so only the file check can refuse it.
@pytest.mark.parametrize(
    "change",
    [
        _edit(("personal_video.metadata.size_bytes", lambda v: v + 1)),
        _edit(("personal_video.metadata.duration_ms", 20_000)),
        _edit(
            ("personal_video.metadata.width", 640),
            ("personal_video.metadata.display_width", 640),
        ),
        _edit(("personal_video.metadata.rotation_degrees", 90)),  # 64x64 is its own swap
        _edit(("personal_video.metadata.container", "mov")),
        _edit(("personal_video.metadata.video_codec", "hevc")),
        _edit(("reference_video.metadata.size_bytes", lambda v: v - 1)),
    ],
    ids=["size", "duration", "width", "rotation", "container", "codec", "second_clip"],
)
def test_facts_that_do_not_match_the_file_are_refused_before_inference(
    clips: tuple[Path, Path], change: Callable[[dict[str, Any]], None]
) -> None:
    personal, reference = clips
    data = manifest_for(personal, reference)
    change(data)
    _refused(data, _files(personal, reference), "file_mismatch")


def test_swapped_files_are_refused(clips: tuple[Path, Path]) -> None:
    personal, reference = clips
    data = manifest_for(personal, reference)
    _refused(data, _files(reference, personal), "file_mismatch")


def test_one_file_for_two_different_clips_is_a_mapping_error(clips: tuple[Path, Path]) -> None:
    personal, reference = clips
    data = manifest_for(personal, reference)
    _refused(data, _files(personal, personal), "clip_file_mapping")


def test_the_same_video_chosen_twice_is_allowed(clips: tuple[Path, Path]) -> None:
    """Only a technical mapping error is refused: choosing one video twice is the user's choice."""
    personal, _ = clips
    result, _ = _run(manifest_for(personal, personal), _files(personal, personal), Recorder())
    assert len(result.clips) == 2


def test_an_extra_file_is_refused(clips: tuple[Path, Path]) -> None:
    personal, reference = clips
    files = _files(personal, reference) | {NOBODY: personal}
    _refused(manifest_for(personal, reference), files, "clip_file_unexpected")


@pytest.mark.parametrize(
    ("difference", "accepted"), [(100, True), (101, False), (-100, True), (-101, False)]
)
def test_the_duration_may_differ_only_by_rounding(
    clips: tuple[Path, Path], difference: int, accepted: bool
) -> None:
    personal, reference = clips
    data = manifest_for(personal, reference)
    data["personal_video"]["metadata"]["duration_ms"] = 10_000 + difference
    if difference < 0:  # under 10 s the flag for a short clip belongs to the facts
        data["personal_video"]["quality_flags"] = [
            {"code": "shorter_than_recommended", "severity": "info", "source": "measured"}
        ]
    if accepted:
        _run(data, _files(personal, reference), Recorder())
    else:
        _refused(data, _files(personal, reference), "file_mismatch")


def test_the_duration_of_the_container_is_accepted_too(tmp_path: Path) -> None:
    """A player reports the container, which a longer sound track can stretch."""
    sound = video(tmp_path / "sound.mp4", 10_000, audio_ms=11_000)
    data = manifest_for(sound, sound)
    for clip in ("personal_video", "reference_video"):
        data[clip]["metadata"]["duration_ms"] = 11_100
        data[clip]["metadata"]["has_audio_track"] = True
    _run(data, _files(sound, sound), Recorder())


@pytest.mark.parametrize(
    ("offset_ms", "stated_ms", "accepted"),
    [(5_000, 15_000, True), (5_000, 15_101, False), (0, 15_000, False)],
)
def test_a_probe_that_counts_a_late_first_frame_still_matches(
    tmp_path: Path, offset_ms: int, stated_ms: int, accepted: bool
) -> None:
    """Android's track length includes an initial empty edit (measured on a +5 000 ms file);
    FFmpeg's does not."""
    late = video(tmp_path / "late.mp4", 10_000, offset_ms=offset_ms)
    data = manifest_for(late, late)
    for clip in ("personal_video", "reference_video"):
        data[clip]["metadata"]["duration_ms"] = stated_ms
    if accepted:
        _run(data, _files(late, late), Recorder())
    else:
        _refused(data, _files(late, late), "file_mismatch")


def test_a_player_probe_without_rotation_matches_the_displayed_size(tmp_path: Path) -> None:
    turned = video(tmp_path / "turned.mp4", 10_000, size=(96, 64), rotation=-90)
    assert facts(turned)["rotation_degrees"] == 90
    data = manifest_for(turned, turned)
    for clip in ("personal_video", "reference_video"):
        data[clip]["metadata"].update(
            rotation_degrees=None,
            width=64,
            height=96,
            display_width=64,
            display_height=96,
            container=None,
            video_codec=None,
            metadata_source="video_player",
        )
    _run(data, _files(turned, turned), Recorder())


def test_a_file_replaced_after_the_check_is_refused(
    clips: tuple[Path, Path], tmp_path: Path
) -> None:
    personal, reference = clips
    replacement = video(tmp_path / "replacement.mp4", 12_000)
    recorder = Recorder()
    opens: list[Path] = []

    def open_source(path: Path) -> Any:
        opens.append(path)
        # the personal file is replaced after its first (checking) open
        replaced = path == personal and opens.count(personal) > 1
        return recorder.open_source(replacement if replaced else path)

    adapters = Adapters(
        open_source=open_source, create_estimator=recorder.create_estimator, source_kind="fake"
    )
    with pytest.raises(InputError, match="file_mismatch"):
        analyze_session(
            parse_manifest(json.dumps(manifest_for(personal, reference))),
            _files(personal, reference),
            adapters,
        )
    assert recorder.inferred_frames == 0


def test_a_contact_mark_for_a_clip_that_does_not_exist_is_refused(clips: tuple[Path, Path]) -> None:
    personal, reference = clips
    recorder = Recorder()
    with pytest.raises(InputError) as caught:
        analyze_session(
            parse_manifest(json.dumps(manifest_for(personal, reference))),
            _files(personal, reference),
            recorder.adapters(),
            contacts={NOBODY: 100},
        )
    assert caught.value.code == "contact_unknown_clip"
    assert recorder.estimators == []
