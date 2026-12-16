"""An image must be what it claims to be, whatever its files hash to.

A superset image (dev, or a worker with extra files) can pass a source check for a smaller target,
because only the directories of the requested target are read. The target label closes that gap.
`docker` is replaced by a fake, so no Docker daemon is needed; the real images are checked in CI.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from app.tools.image_source import TARGET_LABEL, TARGETS, check_target, snapshot

BACKEND = Path(__file__).resolve().parents[2]
SCRIPT = BACKEND.parent / "scripts" / "verify_image_source.py"
DOCKERFILE = BACKEND / "Dockerfile"

TREE = {
    "app/main.py": b"print('x')\n",
    "alembic.ini": b"[alembic]\n",
    "migrations/env.py": b"# env\n",
    "tests/test_x.py": b"def test(): ...\n",
}


def write(root: Path, files: dict[str, bytes]) -> None:
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


# ---------------------------------------------------------------- the pure decision
def test_the_matching_label_passes() -> None:
    assert check_target("api", {TARGET_LABEL: "api"}) == {
        "ok": True,
        "failure": None,
        "expected": "api",
        "actual": "api",
    }


@pytest.mark.parametrize(
    ("expected", "actual"),
    [(e, a) for e in sorted(TARGETS) for a in sorted(TARGETS) if e != a],
)
def test_every_other_label_is_a_mismatch(expected: str, actual: str) -> None:
    verdict = check_target(expected, {TARGET_LABEL: actual})
    assert verdict["ok"] is False
    assert verdict["failure"] == "target-mismatch"
    assert verdict["actual"] == actual


@pytest.mark.parametrize("labels", [None, {}, {"other": "x"}, {TARGET_LABEL: ""}])
def test_a_missing_label_is_not_a_pass_and_is_not_a_mismatch(labels: dict[str, str] | None) -> None:
    verdict = check_target("api", labels)
    assert verdict["ok"] is False
    assert verdict["failure"] == "target-missing"


def test_an_unknown_target_name_is_a_mismatch_not_a_pass() -> None:
    assert check_target("api", {TARGET_LABEL: "bogus"})["failure"] == "target-mismatch"


# ---------------------------------------------------------------- the Dockerfile really sets it
@pytest.mark.parametrize("target", sorted(TARGETS))
def test_the_final_stage_of_each_target_sets_its_own_label(target: str) -> None:
    dockerfile = DOCKERFILE.read_text("utf-8")
    stage = dockerfile.split(f" AS {target}\n", 1)[1].split("\nFROM ", 1)[0]
    labels = [line for line in stage.splitlines() if line.startswith("LABEL ")]
    assert labels == [f'LABEL {TARGET_LABEL}="{target}"'], "the stage must set exactly its own"


def test_no_other_stage_sets_the_target_label() -> None:
    """A parent stage that set it would leak into children whose own LABEL was forgotten."""
    dockerfile = DOCKERFILE.read_text("utf-8")
    owners = {
        stage.split(" AS ", 1)[1].split("\n", 1)[0].strip()
        for stage in dockerfile.split("\nFROM ")[1:]
        if TARGET_LABEL in stage
    }
    assert owners == set(TARGETS)


# ---------------------------------------------------------------- the script, with a fake docker
@pytest.fixture
def script() -> ModuleType:
    if not SCRIPT.exists():
        pytest.skip("scripts/ is not part of this image; the host and CI run this test")
    spec = importlib.util.spec_from_file_location("verify_image_source_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fake_docker(image_root: Path, label: str | None, *, daemon_down: bool = False) -> Any:
    labels = json.dumps({TARGET_LABEL: label} if label is not None else None)

    def run(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        if daemon_down:
            return subprocess.CompletedProcess(args, 1, "", "Cannot connect to the Docker daemon")
        if args[:2] == ["image", "inspect"]:
            return subprocess.CompletedProcess(args, 0, f"sha256:{'a' * 64}|1234|{labels}\n", "")
        target = args[args.index("-") + 1]
        return subprocess.CompletedProcess(args, 0, json.dumps(snapshot(image_root, target)), "")

    return run


def verify(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    expected: str,
    image_target: str,
    label: str | None,
    drift: bool = False,
    daemon_down: bool = False,
) -> tuple[int, dict[str, Any], str]:
    """An image that holds what `image_target` copies, labelled `label`, checked as `expected`."""
    source, image = tmp_path / "source", tmp_path / "image"
    write(source, TREE)
    write(image, {name: TREE[name] for name in snapshot(source, image_target)})
    if drift:
        (image / "app/main.py").write_bytes(b"print('stale')\n")
    monkeypatch.setattr(script, "docker", fake_docker(image, label, daemon_down=daemon_down))
    code = script.main(["IMAGE", "--target", expected, "--source", str(source)])
    captured = capsys.readouterr()
    report: dict[str, Any] = json.loads(captured.out) if captured.out.strip() else {}
    return code, report, captured.err


@pytest.mark.parametrize(
    ("expected", "image_target", "label"),
    [
        ("api", "api", "api"),
        ("worker", "worker", "worker"),
        ("dev", "dev", "dev"),
    ],
)
def test_the_right_image_for_the_right_target_passes(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    expected: str,
    image_target: str,
    label: str,
) -> None:
    code, report, _ = verify(
        script,
        tmp_path,
        monkeypatch,
        capsys,
        expected=expected,
        image_target=image_target,
        label=label,
    )
    assert code == 0
    assert report["ok"] is True
    assert report["target_label"] == label


@pytest.mark.parametrize(
    ("expected", "actual"),
    [
        ("worker", "api"),  # the defect: arty-api passed --target worker
        ("api", "worker"),
        ("api", "dev"),  # the defect: arty-test-check passed --target api
        ("worker", "dev"),
        ("dev", "api"),
        ("dev", "worker"),
    ],
)
def test_a_superset_or_subset_image_of_another_target_fails_even_when_its_files_match(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    expected: str,
    actual: str,
) -> None:
    code, report, err = verify(
        script, tmp_path, monkeypatch, capsys, expected=expected, image_target=actual, label=actual
    )
    assert code != 0
    assert report["ok"] is False
    assert "target-mismatch" in report["failures"]
    assert f"target mismatch: the image is labelled '{actual}', expected '{expected}'" in err


def test_the_source_comparison_alone_would_have_accepted_the_wrong_image(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Proves the label is what rejects it: the file comparison reports no difference at all."""
    _, report, _ = verify(
        script, tmp_path, monkeypatch, capsys, expected="worker", image_target="api", label="api"
    )
    assert report["missing"] == report["unexpected"] == report["changed"] == []
    assert report["failures"] == ["target-mismatch"]


def test_an_old_image_without_the_label_fails_with_its_own_reason(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, report, err = verify(
        script, tmp_path, monkeypatch, capsys, expected="api", image_target="api", label=None
    )
    assert code != 0
    assert report["failures"] == ["target-missing"]
    assert "missing target metadata" in err
    assert "target mismatch" not in err


def test_the_right_label_does_not_hide_source_drift(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, report, err = verify(
        script,
        tmp_path,
        monkeypatch,
        capsys,
        expected="api",
        image_target="api",
        label="api",
        drift=True,
    )
    assert code != 0
    assert report["failures"] == ["source-mismatch"]
    assert "source mismatch" in err
    assert "target mismatch" not in err


def test_wrong_target_and_drift_are_both_reported(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, report, _ = verify(
        script,
        tmp_path,
        monkeypatch,
        capsys,
        expected="worker",
        image_target="worker",
        label="api",
        drift=True,
    )
    assert report["failures"] == ["target-mismatch", "source-mismatch"]


def test_an_image_with_no_labels_at_all_is_missing_metadata_not_a_docker_failure(
    script: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """Real Docker. `.Config.Labels` is absent (not empty) on an image that sets no label.

    Reading it with a plain template field fails to render, and that used to be reported as a Docker
    failure instead of missing metadata."""
    image = "python:3.14.11-slim"
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("docker is not available here")
    probe = subprocess.run(  # noqa: S603 - fixed arguments
        [docker, "image", "inspect", image, "--format", "{{.Id}}"], capture_output=True, check=False
    )
    if probe.returncode != 0:
        pytest.skip(f"{image} is not available here")
    assert script.main([image, "--target", "api"]) != 0
    err = capsys.readouterr().err
    assert "missing target metadata" in err
    assert "docker failure" not in err


def test_a_docker_failure_is_its_own_diagnostic(
    script: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, _, err = verify(
        script,
        tmp_path,
        monkeypatch,
        capsys,
        expected="api",
        image_target="api",
        label="api",
        daemon_down=True,
    )
    assert code != 0
    assert "docker failure" in err
    assert "target mismatch" not in err
