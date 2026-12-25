"""The spike's command line tools report what they name (P13-02, P13-03)."""

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from app.modules.analysis.result import ClipAnalysis
from app.modules.pose.extract import StageTimes

from tests.support.pose_synthetic import clip, kick


def _row(each: list[float]) -> dict[str, Any]:
    pytest.importorskip("numpy")  # the engine needs it; the host CI job has none
    from app.modules.analysis.session import ClipTimes
    from app.modules.motion.analyze import analyze_clip
    from app.tools.pose_spike import _timing_row  # pyright: ignore[reportPrivateUsage]

    sequence = clip(kick, seconds=0.5)
    analysis = ClipAnalysis(pose=sequence, motion=analyze_clip(sequence, dominant_foot="right"))
    stages = StageTimes(inference_each_ms=each)
    times = ClipTimes(1, 1, stages, 1, 1, 1, 1)
    return _timing_row(times, analysis)


def test_the_warm_median_of_an_even_count_is_between_the_middle_two() -> None:
    row = _row([99.0, 20.0, 30.0, 40.0, 50.0])
    assert row["warm_inference_median_ms"] == 35.0


def test_the_warm_95th_percentile_interpolates() -> None:
    row = _row([99.0, *[float(v) for v in range(1, 21)]])
    assert row["warm_inference_p95_ms"] == pytest.approx(19.05)


BUILD = hashlib.sha256(b"this build").hexdigest()


def _dumps(folder: Path, clips: Path) -> None:
    av = pytest.importorskip("av")
    numpy = pytest.importorskip("numpy")
    from tests.support.media import video

    source = video(clips / "moving.mp4", 500, size=(64, 48))
    with av.open(str(source)) as container:
        frame = next(iter(container.decode(video=0)))
    planes = frame.to_ndarray(format="yuv420p")
    (folder / "moving_0.i420").write_bytes(planes.tobytes())
    facts = {
        "width": 64, "height": 48, "rotation": 0, "frame": 0, "matrix": "BT601_LIMITED",
        "build": BUILD,
    }  # fmt: skip
    (folder / "moving_0.json").write_text(json.dumps(facts), encoding="utf-8")
    rgb = frame.to_ndarray(format="rgb24")
    argb = numpy.concatenate([numpy.full((48, 64, 1), 255, numpy.uint8), rgb], axis=-1)
    for name in ("kotlin", "libyuv"):
        (folder / f"moving_0.{name}.argb").write_bytes(argb.tobytes())


def test_frame_parity_cannot_pass_without_knowing_which_frames_to_expect(tmp_path: Path) -> None:
    from app.tools.frame_parity import main

    folder = tmp_path / "dumps"
    folder.mkdir()
    _dumps(folder, tmp_path)
    apk = tmp_path / "test.apk"
    apk.write_bytes(b"this build")
    arguments = ["--dumps", str(folder), "--clips", str(tmp_path), "--apk", str(apk)]
    assert main(arguments) == 3  # measured, but nothing to check completeness against
    assert main([*arguments, "--expect", "moving_0"]) == 0
    assert main([*arguments, "--expect", "moving_0,moving_48"]) == 1


def test_frame_parity_verifies_only_the_dumps_of_the_build_it_is_given(tmp_path: Path) -> None:
    """P14-13: the dumps of an earlier run passed for the next build."""
    from app.tools.frame_parity import main

    folder = tmp_path / "dumps"
    folder.mkdir()
    _dumps(folder, tmp_path)
    arguments = ["--dumps", str(folder), "--clips", str(tmp_path), "--expect", "moving_0"]
    apk = tmp_path / "test.apk"
    apk.write_bytes(b"the next build")
    assert main([*arguments, "--apk", str(apk)]) == 1
    assert main(arguments) == 3  # nothing states which build should have written them
    facts = json.loads((folder / "moving_0.json").read_text(encoding="utf-8"))
    del facts["build"]
    (folder / "moving_0.json").write_text(json.dumps(facts), encoding="utf-8")
    apk.write_bytes(b"this build")
    assert main([*arguments, "--apk", str(apk)]) == 1  # written before builds were named


def test_frame_parity_refuses_a_dump_named_after_another_frame(tmp_path: Path) -> None:
    """P14-13: a dump that held frame 0 passed for --expect clip_48."""
    from app.tools.frame_parity import main

    folder = tmp_path / "dumps"
    folder.mkdir()
    _dumps(folder, tmp_path)
    for file in list(folder.iterdir()):
        file.rename(folder / file.name.replace("moving_0", "moving_4"))
    apk = tmp_path / "test.apk"
    apk.write_bytes(b"this build")
    arguments = ["--dumps", str(folder), "--clips", str(tmp_path), "--apk", str(apk)]
    assert main([*arguments, "--expect", "moving_4"]) == 1


def test_the_overlay_draws_a_landmark_with_a_missing_value_as_not_usable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row with a null and no flag is read (W17), and usable_landmarks keeps it away."""
    from types import SimpleNamespace

    np = pytest.importorskip("numpy")
    from app.modules.analysis.result import ClipAnalysis
    from app.modules.motion.analyze import analyze_clip
    from app.modules.pose.domain import PoseSequence
    from app.modules.pose.landmarks import INDEX
    from app.tools import pose_overlay

    from tests.support.pose_synthetic import clip, kick

    data = clip(kick, pts_ms=[0]).model_dump()
    knee = INDEX["right_knee"]
    data["frames"][0]["landmarks"][knee][4] = None
    pose = PoseSequence.model_validate(data)
    circles: list[tuple[int, ...]] = []
    lines: list[tuple[Any, Any]] = []
    cv2 = SimpleNamespace(
        circle=lambda _image, _at, _radius, colour, _fill: circles.append(colour),
        line=lambda _image, a, b, *_rest: lines.append((a, b)),
        putText=lambda *_: None,
        imwrite=lambda *_: None,
        FONT_HERSHEY_SIMPLEX=0,
        IMWRITE_JPEG_QUALITY=1,
    )
    monkeypatch.setitem(sys.modules, "cv2", cv2)
    monkeypatch.setattr(pose_overlay, "redact_head", lambda *_: None)
    frame = SimpleNamespace(image=np.zeros((720, 1280, 3), dtype=np.uint8))
    source = SimpleNamespace(frames=lambda: iter([frame]), close=lambda: None)
    monkeypatch.setattr(pose_overlay, "PyAVFrameSource", lambda _path: source)
    analysis = ClipAnalysis(pose=pose, motion=analyze_clip(pose, dominant_foot=None))

    pose_overlay.draw(analysis, tmp_path / "clip.mp4", tmp_path, label="t", count=1)

    usable, unusable = pose_overlay._USABLE[::-1], pose_overlay._UNUSABLE[::-1]
    flagged = sum(len(ids) for ids in data["frames"][0]["unusable"].values())
    assert (circles.count(unusable), circles.count(usable)) == (flagged + 1, 33 - flagged - 1)
    row = data["frames"][0]["landmarks"][knee]
    at = (int(row[0] * 1280), int(row[1] * 720))
    assert lines and all(at not in line for line in lines)


def _spike(
    monkeypatch: pytest.MonkeyPatch, folder: Path, out: str, *extra: str, seconds: float = 0.5
) -> int:
    """The command without PyAV and without a model: a made-up analysis of ``input.mp4``."""
    pytest.importorskip("numpy")
    from app.modules.analysis.session import ClipTimes
    from app.modules.motion.analyze import analyze_clip
    from app.tools import pose_spike

    def analysed(**asked: Any) -> tuple[ClipAnalysis, ClipTimes]:
        pose = clip(kick, seconds=seconds).model_copy(
            update={"clip_id": asked["clip_id"], "source": "python_reference"}
        )
        analysis = ClipAnalysis(pose=pose, motion=analyze_clip(pose, dominant_foot=None))
        return analysis, ClipTimes(1, 1, StageTimes(inference_each_ms=[1.0]), 1, 1, 1, 1)

    spec = SimpleNamespace(variant="lite", sha256="0" * 64)
    monkeypatch.setattr(pose_spike, "network_reachable", lambda: False)
    monkeypatch.setattr(pose_spike, "resolve_model", lambda *_: (spec, folder / "none.task"))
    monkeypatch.setattr(pose_spike, "analyze_single_clip", analysed)
    argv = ["--single", str(folder / "input.mp4"), "--i-have-rights", "--variant", "lite"]
    return pose_spike.main([*argv, "--out", str(folder / "predictions" / out), *extra])


def test_the_spike_lists_its_result_as_the_prediction_of_a_fixture(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.tools.dataset import load_predictions

    video, folder = tmp_path / "input.mp4", tmp_path / "predictions"
    video.write_bytes(b"one video")
    assert _spike(monkeypatch, tmp_path, "one.json", "--prediction", "single=lic-one") == 0
    video.write_bytes(b"another video")
    assert _spike(monkeypatch, tmp_path, "two.json", "--prediction", "single=lic-two") == 0
    found = load_predictions(folder)
    assert {k: p.input_sha256 for k, p in found.items()} == {
        "lic-one": hashlib.sha256(b"one video").hexdigest(),
        "lic-two": hashlib.sha256(b"another video").hexdigest(),
    }
    # A second run into the same file replaces what the list said about it.
    argv = ("two.json", "--prediction", "single=lic-two")
    assert _spike(monkeypatch, tmp_path, *argv, seconds=1.0) == 0
    durations = {k: p.clip.pose.duration_ms for k, p in load_predictions(folder).items()}
    assert durations == {"lic-one": 467, "lic-two": 967}


def test_the_spike_refuses_a_prediction_it_cannot_list_and_keeps_the_earlier_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "input.mp4").write_bytes(b"one video")
    folder = tmp_path / "predictions"
    assert _spike(monkeypatch, tmp_path, "one.json", "--prediction", "single=lic-one") == 0
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    for out, answer, said in (
        ("two.json", "single=lic-one", "prediction_duplicate"),
        ("two.json", "personal=lic-two", "not analysed"),
        ("my result.json", "single=lic-two", "result_file"),
        ("predictions.json", "single=lic-two", "result_file"),
    ):
        assert _spike(monkeypatch, tmp_path, out, "--prediction", answer) == 2
        assert said in capsys.readouterr().err
        assert {p.name: p.read_bytes() for p in folder.iterdir()} == before


def test_the_spike_without_a_fixture_writes_no_list(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "input.mp4").write_bytes(b"one video")
    assert _spike(monkeypatch, tmp_path, "one.json") == 0
    assert [p.name for p in (tmp_path / "predictions").iterdir()] == ["one.json"]
