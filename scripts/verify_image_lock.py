"""Check that the packages installed in a Docker image are exactly what ``backend/uv.lock`` says.

Usage:
    python scripts/verify_image_lock.py IMAGE --group api|worker|dev [--output FILE.json]

An image can drift from the lockfile: a stale layer keeps a package the lock no longer has (this
happened with httpx/httpcore in ``arty-api`` and ``arty-worker``), or the build used other
versions. This exports the locked set for the image's dependency group with ``uv export --locked``
(api: no extras, no dev; worker: the ``worker`` extra; dev: worker extra plus the dev group),
keeps the entries whose environment markers apply to the image's platform, then compares it with
the distributions installed in the image's virtual environment. It reports:

* ``missing``     locked packages that are not installed,
* ``wrong``       installed with a different version,
* ``unexpected``  installed but not locked, which for the api group includes any video library.

Exit 1 on any difference. Markers are evaluated by a small strict evaluator (``==`` and ``!=`` on
simple variables, ``and``/``or``); an unknown marker form stops the run instead of being guessed.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUP_ARGUMENTS = {
    "api": ["--no-dev"],
    "worker": ["--no-dev", "--extra", "worker"],
    "dev": ["--extra", "worker"],
}

# Runs inside the image with its Python; reads only the virtual environment's own site-packages.
INSIDE_IMAGE = r"""
import importlib.metadata as metadata, json, os, platform, sys, sysconfig
paths = sorted({sysconfig.get_paths()["purelib"], sysconfig.get_paths()["platlib"]})
installed = {}
for dist in metadata.distributions(path=paths):
    installed[dist.metadata["Name"]] = dist.version
print(json.dumps({
    "python": platform.python_version(),
    "environment": {
        "sys_platform": sys.platform,
        "platform_system": platform.system(),
        "platform_machine": platform.machine(),
        "os_name": os.name,
        "implementation_name": sys.implementation.name,
        "platform_python_implementation": platform.python_implementation(),
        "python_version": ".".join(platform.python_version_tuple()[:2]),
        "python_full_version": platform.python_version(),
    },
    "installed": installed,
}))
"""

REQUIREMENT = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)(?:\s*;\s*(.+))?$")
CLAUSE = re.compile(r"^\s*(\w+)\s*(==|!=)\s*'([^']*)'\s*$")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def marker_applies(marker: str | None, environment: dict[str, str]) -> bool:
    if marker is None:
        return True
    if "(" in marker or ")" in marker:
        raise SystemExit(f"unsupported marker (parentheses): {marker!r}")
    for alternative in marker.split(" or "):
        results: list[bool] = []
        for clause in alternative.split(" and "):
            parsed = CLAUSE.match(clause)
            if parsed is None or parsed.group(1) not in environment:
                raise SystemExit(f"unsupported marker clause {clause!r} in {marker!r}")
            variable, operator, value = parsed.groups()
            equal = environment[variable] == value
            results.append(equal if operator == "==" else not equal)
        if all(results):
            return True
    return False


def locked(group: str, environment: dict[str, str]) -> dict[str, str]:
    exported = subprocess.run(
        ["uv", "export", "--locked", "--no-hashes", "--no-emit-project", *GROUP_ARGUMENTS[group]],
        cwd=ROOT / "backend",
        capture_output=True,
        text=True,
        check=False,
    )
    if exported.returncode != 0:
        raise SystemExit(f"uv export failed:\n{exported.stderr.strip()[-600:]}")
    packages: dict[str, str] = {}
    for line in exported.stdout.splitlines():
        if not line.strip() or line.startswith(("#", " ", "-")):
            continue
        parsed = REQUIREMENT.match(line.strip())
        if parsed is None:
            raise SystemExit(f"cannot parse uv export line: {line!r}")
        name, version, marker = parsed.groups()
        if marker_applies(marker, environment):
            packages[normalize(name)] = version
    return packages


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("image")
    parser.add_argument("--group", required=True, choices=sorted(GROUP_ARGUMENTS))
    parser.add_argument("--output")
    options = parser.parse_args()

    inspected = subprocess.run(
        ["docker", "image", "inspect", options.image, "--format", "{{.Id}}|{{.Size}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if inspected.returncode != 0:
        raise SystemExit(
            f"docker failure: image {options.image!r} could not be inspected: "
            f"{inspected.stderr.strip()}"
        )
    image_id, size = inspected.stdout.strip().split("|")
    ran = subprocess.run(
        [
            *("docker", "run", "--rm", "-i", "--pull", "never", "--network", "none"),
            *("--read-only", "--entrypoint", "python", options.image, "-B", "-"),
        ],
        input=INSIDE_IMAGE,
        capture_output=True,
        text=True,
        check=False,
    )
    if ran.returncode != 0:
        raise SystemExit(
            f"docker failure: could not list packages in the image:\n{ran.stderr.strip()[-600:]}"
        )
    facts = json.loads(ran.stdout.strip().splitlines()[-1])
    installed = {normalize(name): version for name, version in facts["installed"].items()}
    expected = locked(options.group, facts["environment"])

    missing = sorted(f"{n}=={v}" for n, v in expected.items() if n not in installed)
    wrong = sorted(
        f"{n}: installed {installed[n]}, locked {v}"
        for n, v in expected.items()
        if n in installed and installed[n] != v
    )
    unexpected = sorted(f"{n}=={v}" for n, v in installed.items() if n not in expected)
    report = {
        "image": options.image,
        "image_id": image_id[:19],
        "image_bytes": int(size),
        "group": options.group,
        "python": facts["python"],
        "locked_packages": len(expected),
        "installed_packages": len(installed),
        "missing": missing,
        "wrong": wrong,
        "unexpected": unexpected,
        "ok": not (missing or wrong or unexpected),
    }
    text = json.dumps(report, indent=2)
    if options.output:
        Path(options.output).write_text(text + "\n", encoding="utf-8")
    print(text)
    if not report["ok"]:
        print(
            f"dependency mismatch: the image does not match uv.lock for group {options.group} "
            f"(missing {len(missing)}, wrong {len(wrong)}, unexpected {len(unexpected)})",
            file=sys.stderr,
        )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
