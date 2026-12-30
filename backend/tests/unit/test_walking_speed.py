"""The walking speeds name the file that they come from, so another file is refused."""

import zipfile
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from tests.support import walking_speed


def _zip(path: Path, size: int) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("P01/HighKnees.trc", b"0" * size)
    return path


def test_another_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not the published file"):
        walking_speed.check(_zip(tmp_path / "02_markerbased_data.zip", 10))


def test_an_entry_that_is_too_large_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(walking_speed, "LARGEST_FILE", 9)
    with pytest.raises(ValueError, match="too large"):
        walking_speed.measure(_zip(tmp_path / "x.zip", 10))
