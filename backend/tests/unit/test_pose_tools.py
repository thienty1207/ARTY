"""The spike's command line tools report what they name (P13-02, P13-03)."""

import json
from pathlib import Path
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


def _dumps(folder: Path, clips: Path) -> None:
    av = pytest.importorskip("av")
    numpy = pytest.importorskip("numpy")
    from tests.support.media import video

    source = video(clips / "moving.mp4", 500, size=(64, 48))
    with av.open(str(source)) as container:
        frame = next(iter(container.decode(video=0)))
    planes = frame.to_ndarray(format="yuv420p")
    (folder / "moving_0.i420").write_bytes(planes.tobytes())
    facts = {"width": 64, "height": 48, "rotation": 0, "frame": 0, "matrix": "BT601_LIMITED"}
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
    arguments = ["--dumps", str(folder), "--clips", str(tmp_path)]
    assert main(arguments) == 3  # measured, but nothing to check completeness against
    assert main([*arguments, "--expect", "moving_0"]) == 0
    assert main([*arguments, "--expect", "moving_0,moving_48"]) == 1
