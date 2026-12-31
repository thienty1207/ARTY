"""``accuracy_run`` on the host: which videos, which share of them, and what a container may see."""

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from app.tools.private_data import PRIVATE, PrivateDataError

from tests.support import accuracy_run, research_data


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "comfi"
    for name in (
        "videos1/1012/Squatting/camera_0.mp4",
        "videos1/1012/Squatting/camera_2.mp4",
        "videos2/0990/Jumping/camera_4.mp4",
        "videos2/0990/Cooking/camera_4.mp4",
        "videos2/0990/Jumping/camera_4_timestamps.csv",
        "mocap/aligned/1012/Squatting/joint_center_positions.csv",
        "cam_params/1012/intrinsics/camera_0_intrinsics.yaml",
    ):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("x", encoding="utf-8")
    return folder


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    seen: list[list[str]] = []

    def run(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, 7)

    monkeypatch.setattr(accuracy_run.subprocess, "run", run)
    return seen


@pytest.fixture(autouse=True)
def registered(monkeypatch: pytest.MonkeyPatch) -> None:
    """As if the dataset were allowed; that it is not is in test_research_data."""
    monkeypatch.setattr(research_data, "source", lambda *_: {})


def start(data: Path, tmp_path: Path, *more: str) -> int:
    models = tmp_path / "models"
    models.mkdir(exist_ok=True)
    folders = ["--data", str(data), "--work", str(tmp_path / "work"), "--models", str(models)]
    return accuracy_run.main([*folders, *more])


def test_a_video_is_named_by_person_movement_and_camera(data: Path) -> None:
    found = accuracy_run.videos(data)
    assert list(found) == ["0990_Jumping_4", "1012_Squatting_0", "1012_Squatting_2"]
    assert found["1012_Squatting_2"] == data / "videos1/1012/Squatting/camera_2.mp4"


def test_the_parts_share_every_video_once(
    data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("numpy")
    from app.modules.pose import model_files
    from app.tools import pose_spike

    def extract(video: Path, *_: Any) -> dict[str, Any]:
        return {"pose": None, "error": video.parent.parent.name}

    monkeypatch.setattr(pose_spike, "network_reachable", lambda: False)
    monkeypatch.setattr(model_files, "resolve_model", lambda kind, _: (kind, tmp_path))
    monkeypatch.setattr(accuracy_run, "extract", extract)
    names: list[list[str]] = []
    for part in ((1, 2), (2, 2)):
        out = tmp_path / f"pose{part[0]}"
        assert accuracy_run.run(data, tmp_path, out, ["lite"], part) == 0
        names.append(sorted(path.name for path in (out / "lite").iterdir()))
    assert names == [
        ["0990_Jumping_4.json.gz", "1012_Squatting_2.json.gz"],
        ["1012_Squatting_0.json.gz"],
    ]


def test_the_container_sees_the_videos_and_not_the_markers(
    data: Path, tmp_path: Path, commands: list[list[str]]
) -> None:
    assert start(data, tmp_path, "--part", "2/3") == 7  # what docker returned
    (command,) = commands
    mounts = [command[i + 1] for i, word in enumerate(command) if word == "-v"]
    inside = [mount.replace("\\", "/").split(":/")[-1] for mount in mounts]
    assert inside == ["data/videos1:ro", "data/videos2:ro", "src:ro", "models:ro", "pose"]
    assert not any("mocap" in word or "cam_params" in word for word in command)
    assert command[command.index("--network") + 1] == "none"
    assert command[command.index("--cap-drop") + 1] == "ALL"
    assert command[command.index("--security-opt") + 1] == "no-new-privileges"
    assert "--read-only" in command
    assert not command[command.index("--user") + 1].startswith("0:")
    code = tmp_path / "work" / "code-2-3"
    assert (code / "app" / "modules" / "pose" / "extract.py").is_file()
    assert [path.name for path in (code / "tests").rglob("*.py")] == ["accuracy_run.py"]


@pytest.mark.parametrize(
    "wrong", [["--part", "0/3"], ["--part", "4/3"], ["--part", "x"], ["--kinds", "lite,heavy"]]
)
def test_a_wrong_share_or_model_starts_nothing(
    data: Path, tmp_path: Path, commands: list[list[str]], wrong: list[str]
) -> None:
    with pytest.raises(SystemExit):
        start(data, tmp_path, *wrong)
    assert commands == []


def test_a_private_folder_is_not_for_an_agent(
    data: Path, tmp_path: Path, commands: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    private = tmp_path / PRIVATE / "data"
    shutil.copytree(data, private)
    with pytest.raises(PrivateDataError):
        start(private, tmp_path)
    assert commands == []


def test_a_folder_without_videos_starts_nothing(tmp_path: Path, commands: list[list[str]]) -> None:
    with pytest.raises(SystemExit):
        start(tmp_path, tmp_path)
    assert commands == []
