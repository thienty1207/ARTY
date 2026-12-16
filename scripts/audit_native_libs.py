"""Find shared libraries that the ELF files of an image's virtual environment cannot resolve.

Usage:
    python scripts/audit_native_libs.py IMAGE [--venv /opt/venv] [--allow LIB ...]
                                              [--output FILE.json] [--fail-on-missing]
                                              [--expect-uid N]

Runs ``ldd`` over every ELF file under the venv inside a throwaway container (no network, no
mounts, read-only root) as the image's own user, and lists each missing library with the files
that need it. It is a static check: ``ldd`` cannot see libraries a package loads later with
``dlopen`` or ``ctypes`` (PortAudio via sounddevice is one), and a lib that resolves says nothing
about whether the code using it works. Pair it with ``python -m app.tools.check_video_libs``,
which performs real operations.

Exit 1 with ``--fail-on-missing`` when any missing library is not listed in ``--allow``.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

LDD_MODULE = Path(__file__).resolve().parents[1] / "backend" / "app" / "tools" / "ldd_report.py"

# Runs inside the image with its Python. Reads magic bytes, so file names do not decide what is ELF.
INSIDE_IMAGE = r"""
import json, os, platform, subprocess, sys
root = sys.argv[1]
elf, static, missing, problems = 0, 0, {}, []
for directory, _, names in os.walk(root):
    for name in names:
        path = os.path.join(directory, name)
        if os.path.islink(path) or not os.path.isfile(path):
            continue
        relative = os.path.relpath(path, root)
        try:
            with open(path, "rb") as handle:
                if handle.read(4) != b"\x7fELF":
                    continue
        except OSError:
            problems.append({"file": relative, "problem": "could not be read"})
            continue
        elf += 1
        try:
            run = subprocess.run(["ldd", path], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as error:
            problems.append({"file": relative, "problem": type(error).__name__})
            continue
        result = interpret_ldd(run.returncode, run.stdout, run.stderr)
        static += 1 if result["static"] else 0
        if result["problem"]:
            problems.append({"file": relative, "problem": result["problem"]})
        for library in result["missing"]:
            missing.setdefault(library, []).append(relative)
print(json.dumps({
    "python": platform.python_version(),
    "machine": platform.machine(),
    "uid": os.getuid(),
    "elf_files": elf,
    "static_elf": static,
    "problem_count": len(problems),
    "problems": problems[:20],
    "missing": {k: sorted(v) for k, v in sorted(missing.items())},
}))
"""


def docker(*arguments: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *arguments], input=stdin, capture_output=True, text=True, check=False
    )


def audit(image: str, venv: str) -> dict[str, object]:
    inspected = docker("image", "inspect", image, "--format", "{{.Id}}|{{.Size}}")
    if inspected.returncode != 0:
        raise SystemExit(f"image {image!r} not found: {inspected.stderr.strip()}")
    image_id, size = inspected.stdout.strip().split("|")
    completed = docker(
        *("run", "--rm", "-i", "--pull", "never", "--network", "none", "--read-only"),
        *("--tmpfs", "/tmp:rw,size=64m", "--memory", "1g", "--cpus", "2"),  # noqa: S108 (container path)
        *("--entrypoint", "python", image, "-B", "-", venv),
        stdin=LDD_MODULE.read_text(encoding="utf-8") + "\n" + INSIDE_IMAGE,
    )
    if completed.returncode != 0:
        raise SystemExit(f"audit failed inside {image!r}:\n{completed.stderr.strip()[-600:]}")
    report: dict[str, object] = json.loads(completed.stdout.strip().splitlines()[-1])
    return {"image": image, "image_id": image_id[:19], "image_bytes": int(size), **report}


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("image")
    parser.add_argument("--venv", default="/opt/venv")
    parser.add_argument("--allow", nargs="*", default=[], help="missing libraries to accept")
    parser.add_argument("--output")
    parser.add_argument("--fail-on-missing", action="store_true")
    parser.add_argument(
        "--expect-uid",
        type=int,
        help="fail unless the image runs as this uid (api and worker: 10001)",
    )
    options = parser.parse_args()

    report = audit(options.image, options.venv)
    missing: dict[str, list[str]] = report["missing"]  # type: ignore[assignment]
    unexpected = sorted(set(missing) - set(options.allow))
    report["allowed"] = sorted(options.allow)
    report["unexpected_missing"] = unexpected
    text = json.dumps(report, indent=2)
    if options.output:
        with open(options.output, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
    print(text)
    if report["problem_count"]:  # a failed ldd is a failed audit, with or without --fail-on-missing
        print(f"{report['problem_count']} ELF files could not be audited", file=sys.stderr)
        return 1
    if options.expect_uid is not None and report["uid"] != options.expect_uid:
        print(f"image runs as uid {report['uid']}, expected {options.expect_uid}", file=sys.stderr)
        return 1
    if report["elf_files"] == 0:  # a scan that found nothing proves nothing
        print(f"no ELF files found under {options.venv}: nothing was audited", file=sys.stderr)
        return 1
    return 1 if options.fail_on_missing and unexpected else 0


if __name__ == "__main__":
    sys.exit(main())
