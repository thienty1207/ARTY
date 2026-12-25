"""Source drift between an image and the working tree is detected; an empty scan is no pass."""

from pathlib import Path

import pytest
from app.tools.image_source import TARGETS, compare, is_runtime_file, snapshot

BACKEND = Path(__file__).resolve().parents[2]


def tree(root: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


BASE = {
    "app/main.py": b"print('x')\n",
    "app/tools/check.py": b"A = 1\n",
    "migrations/env.py": b"# env\n",
    "alembic.ini": b"[alembic]\n",
    "tests/test_x.py": b"def test(): ...\n",
}


def pair(tmp_path: Path, image_files: dict[str, bytes], target: str = "api") -> dict[str, object]:
    tree(tmp_path / "tree", BASE)
    tree(tmp_path / "image", image_files)
    return compare(snapshot(tmp_path / "tree", target), snapshot(tmp_path / "image", target))


def test_identical_sources_pass(tmp_path: Path) -> None:
    report = pair(tmp_path, BASE)
    assert report["ok"] is True
    assert (
        report["expected_files"] == 4
    )  # api: app/ (2), migrations/ (1), alembic.ini; tests/ is not copied


def test_a_stale_file_is_reported_as_changed(tmp_path: Path) -> None:
    report = pair(tmp_path, {**BASE, "app/tools/check.py": b"A = 0\n"})
    assert report["ok"] is False
    assert report["changed"] == ["app/tools/check.py"]


def test_a_file_the_image_lacks_is_reported_missing(tmp_path: Path) -> None:
    report = pair(tmp_path, {k: v for k, v in BASE.items() if k != "app/main.py"})
    assert report["ok"] is False
    assert report["missing"] == ["app/main.py"]


def test_a_file_that_should_not_be_there_is_reported_unexpected(tmp_path: Path) -> None:
    report = pair(tmp_path, {**BASE, "app/old_module.py": b"# deleted from the tree\n"})
    assert report["ok"] is False
    assert report["unexpected"] == ["app/old_module.py"]


def test_an_empty_image_is_not_a_pass(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    tree(tmp_path / "tree", BASE)
    report = compare(snapshot(tmp_path / "tree", "api"), snapshot(tmp_path / "empty", "api"))
    assert report["ok"] is False
    assert report["image_files"] == 0


def test_an_empty_expectation_is_not_a_pass(tmp_path: Path) -> None:
    tree(tmp_path / "image", BASE)
    (tmp_path / "tree").mkdir()
    assert (
        compare(snapshot(tmp_path / "tree", "api"), snapshot(tmp_path / "image", "api"))["ok"]
        is False
    )


def test_caches_and_local_files_are_ignored_on_both_sides(tmp_path: Path) -> None:
    noise = {
        "app/__pycache__/main.cpython-314.pyc": b"\x00bytecode",
        "app/main.pyc": b"\x00",
        "app/.env": b"SECRET=1\n",
        "app/.pytest_cache/x": b"cache",
    }
    tree(tmp_path / "tree", {**BASE, **noise})
    tree(tmp_path / "image", BASE)
    assert (
        compare(snapshot(tmp_path / "tree", "api"), snapshot(tmp_path / "image", "api"))["ok"]
        is True
    )


def test_crlf_versus_lf_is_equal_but_listed(tmp_path: Path) -> None:
    report = pair(tmp_path, {**BASE, "app/main.py": b"print('x')\r\n"})
    assert report["ok"] is True
    assert report["eol_only"] == ["app/main.py"]


def test_binary_files_are_compared_byte_for_byte(tmp_path: Path) -> None:
    tree(tmp_path / "tree", {"app/blob.bin": b"\x00a\r\nb"})
    tree(tmp_path / "image", {"app/blob.bin": b"\x00a\nb"})
    assert (
        compare(snapshot(tmp_path / "tree", "worker"), snapshot(tmp_path / "image", "worker"))["ok"]
        is False
    )


def test_each_target_copies_what_the_dockerfile_copies(tmp_path: Path) -> None:
    tree(tmp_path, BASE)
    assert set(snapshot(tmp_path, "worker")) == {"app/main.py", "app/tools/check.py"}
    assert set(snapshot(tmp_path, "api")) == {
        "app/main.py",
        "app/tools/check.py",
        "migrations/env.py",
        "alembic.ini",
    }
    assert "tests/test_x.py" in snapshot(tmp_path, "dev")


@pytest.mark.parametrize("target", sorted(TARGETS))
def test_targets_match_the_dockerfile(target: str) -> None:
    """The mapping in image_source.py must not drift from the COPY lines it describes."""
    dockerfile = (BACKEND / "Dockerfile").read_text("utf-8")
    stage = dockerfile.split(f" AS {target}\n", 1)[1].split("\nFROM ", 1)[0]
    copies = {
        line.split()[-2].removeprefix("./")
        for line in stage.splitlines()
        if line.startswith("COPY ") and "--from" not in line
    }
    expected = {"api": {"alembic.ini", "app", "migrations"}, "worker": {"app"}, "dev": {"."}}[
        target
    ]
    assert copies == expected


def test_runtime_file_filter() -> None:
    assert is_runtime_file(Path("app/main.py"))
    assert not is_runtime_file(Path("app/__pycache__/x.py"))
    assert not is_runtime_file(Path(".venv/lib/x.py"))
    assert not is_runtime_file(Path(".env.local"))


@pytest.mark.parametrize(
    "folder",
    [".env.d", ".env", "x.pyc", "server.log", "coverage.xml", ".coverage.d", "coverage.json"],
)
def test_a_folder_with_an_excluded_name_takes_its_files_with_it(
    folder: str, tmp_path: Path
) -> None:
    """P14-15: ``**/.env.*`` in backend/.dockerignore matches a folder too, at every depth."""
    for place in (f"app/{folder}/a.py", f"app/core/{folder}/deep/a.py"):
        assert not is_runtime_file(Path(place)), place
    tree(tmp_path, {**BASE, f"app/{folder}/a.py": b"A = 1\n"})
    assert f"app/{folder}/a.py" not in snapshot(tmp_path, "api")


@pytest.mark.parametrize("path", ["app/env/a.py", "app/coverage/a.py", "app/log/a.py"])
def test_a_folder_with_a_name_close_to_it_stays(path: str) -> None:
    assert is_runtime_file(Path(path))
