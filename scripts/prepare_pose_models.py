"""Download the registered MediaPipe pose models into models/pose/ and check them (SPEC-003).

Usage, from the repository root:
  uv run --no-project python scripts/prepare_pose_models.py            # download what is missing
  uv run --no-project python scripts/prepare_pose_models.py --verify-only

Only the pinned URLs of backend/app/modules/pose/model_registry.json are fetched; there is no
option to pass another URL. A download is written to a temporary file, checked for size and
SHA-256 and only then renamed into place. The models are git-ignored and never committed.
"""

import argparse
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.modules.pose.model_files import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    ModelError,
    ModelSpec,
    check_model_file,
    default_model_dir,
    load_registry,
)


def download(spec: ModelSpec, folder: Path) -> None:
    if not spec.url.startswith("https://"):
        raise ModelError("model_url_invalid", f"{spec.file_name} has a non-HTTPS URL")
    request = urllib.request.Request(spec.url, headers={"User-Agent": "arty-model-prep/1"})  # noqa: S310
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as partial:
        temporary = Path(partial.name)
    try:
        received = 0
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as out:  # noqa: S310
            while chunk := response.read(1024 * 256):
                received += len(chunk)
                if received > spec.size_bytes:
                    raise ModelError("model_size_mismatch", f"{spec.file_name} is too large")
                out.write(chunk)
        check_model_file(temporary, spec)
        temporary.chmod(0o644)  # temporary files are private; containers run as another user
        temporary.replace(folder / spec.file_name)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="download nothing")
    parser.add_argument("--variant", choices=["lite", "full"], help="only this model")
    parser.add_argument("--dir", type=Path, help="model folder (default models/pose)")
    args = parser.parse_args()
    folder: Path = args.dir or default_model_dir()
    registry = load_registry()
    specs = [registry[args.variant]] if args.variant else list(registry.values())
    failed = False
    for spec in specs:
        target = folder / spec.file_name
        try:
            if not args.verify_only:
                folder.mkdir(parents=True, exist_ok=True)
                try:
                    check_model_file(target, spec)
                except ModelError:
                    print(f"downloading {spec.file_name} ({spec.size_bytes:,} bytes)")
                    download(spec, folder)
            check_model_file(target, spec)
            print(f"OK      {spec.file_name}  sha256 {spec.sha256}")
        except (ModelError, OSError) as error:
            failed = True
            print(f"FAILED  {spec.file_name}: {error}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
