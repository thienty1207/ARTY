"""Check that a backend image contains exactly the application source of the working tree.

    uv run --no-project python scripts/verify_image_source.py IMAGE \
        --target api|worker|dev [--output FILE] [--source DIR] [--strict-eol]

`verify_image_lock.py` proves an image's dependencies match uv.lock; it cannot see stale application
code. This hashes every file the Dockerfile target copies (see app/tools/image_source.py) inside the
image and in backend/, and fails on any missing, unexpected or changed file, on an empty comparison,
or when Docker cannot answer. It first checks the image's `io.arty.image-target` label against
--target, independent of the hashes: a superset image (dev, or a worker with extra files) hashes
clean for a smaller target, so only the label can tell them apart. A missing label fails too.
Failures are named: target-mismatch, target-missing, source-mismatch (docker failure exits earlier;
dependency mismatches are reported by verify_image_lock.py). The hashing code is sent into the
container on stdin, so it works on an old image that does not contain it. The container has no
network, a read-only filesystem and no mounts, and is removed on exit.
"""

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
MODULE = BACKEND / "app" / "tools" / "image_source.py"


def load_module():
    spec = importlib.util.spec_from_file_location("image_source", MODULE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["image_source"] = module
    spec.loader.exec_module(module)
    return module


def docker(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("image")
    parser.add_argument("--target", required=True, choices=("api", "worker", "dev"))
    parser.add_argument("--output")
    parser.add_argument(
        "--source", type=Path, default=BACKEND, help="tree to compare with (default: backend/)"
    )
    parser.add_argument(
        "--strict-eol",
        action="store_true",
        help="also fail when files differ only in line endings (CI checkouts are LF)",
    )
    options = parser.parse_args(argv)

    module = load_module()
    info = docker(
        [
            "image",
            "inspect",
            options.image,
            "--format",
            '{{.Id}}|{{.Size}}|{{json (index .Config "Labels")}}',
        ]
    )
    if info.returncode != 0:
        print(
            f"docker failure: image {options.image} could not be inspected: "
            f"{info.stderr.strip()[:200]}",
            file=sys.stderr,
        )
        return 1
    image_id, _, rest = info.stdout.strip().partition("|")
    size, _, labels_json = rest.partition("|")
    try:
        labels = json.loads(labels_json or "null")
    except json.JSONDecodeError:
        labels = None
    target = module.check_target(options.target, labels if isinstance(labels, dict) else None)

    run = docker(
        [
            "run",
            "--rm",
            "-i",
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "--entrypoint",
            "python",
            options.image,
            "-B",
            "-",
            options.target,
            "/app",
        ],
        stdin=MODULE.read_text(encoding="utf-8"),
    )
    if run.returncode != 0:
        print(
            f"docker failure: could not read the image source: {run.stderr.strip()[:300]}",
            file=sys.stderr,
        )
        return 1
    try:
        actual = json.loads(run.stdout.strip().splitlines()[-1])
    except IndexError, json.JSONDecodeError:
        print("the image returned no readable file list", file=sys.stderr)
        return 1

    expected = module.snapshot(options.source, options.target)
    compared: dict[str, Any] = module.compare(expected, actual)
    report = {
        "image": options.image,
        "image_id": image_id[:19],
        "image_bytes": int(size) if size.isdigit() else None,
        "target": options.target,
        "target_label": target["actual"],
        **compared,
    }
    source_ok = bool(report["ok"]) and not (options.strict_eol and report["eol_only"])
    failures = [str(target["failure"])] if target["failure"] else []
    if not source_ok:
        failures.append("source-mismatch")
    report["failures"] = failures
    report["ok"] = not failures
    if target["failure"] == "target-mismatch":
        print(
            f"target mismatch: the image is labelled '{target['actual']}', expected "
            f"'{options.target}' (the file comparison alone cannot tell them apart)",
            file=sys.stderr,
        )
    elif target["failure"] == "target-missing":
        print(
            f"missing target metadata: the image has no io.arty.image-target label; it predates "
            f"the label or was built without it. Rebuild it as target '{options.target}'",
            file=sys.stderr,
        )
    if not source_ok:
        counts = ", ".join(
            f"{key} {len(compared[key])}" for key in ("missing", "unexpected", "changed")
        )
        print(
            f"source mismatch: the image files differ from the working tree ({counts})",
            file=sys.stderr,
        )
    text = json.dumps(report, indent=2)
    if options.output:
        Path(options.output).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
