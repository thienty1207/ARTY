"""Download the licensed SPEC-003 videos, check them, and cut the test clips.

    python scripts/prepare_pose_fixtures.py [--image arty-test-check:local] [--only FILE]

Sources and licences are listed in tests/fixtures/pose/sources.json. Output goes to
tests/fixtures/pose/generated/ (git-ignored), each clip with <name>.facts.json: what a decoder reads
back (frames, lengths, size, SHA-256). A looped clip longer than asked is an error. Cutting runs in
the test image with no network. Standard library only on the host.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "pose"
ALLOWED_HOSTS = {"upload.wikimedia.org"}
USER_AGENT = "arty-fixture-prep/1"


def fetch(source: dict[str, object], folder: Path) -> Path:
    url = str(source["url"])
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise SystemExit(f"refusing to download from {url}")
    path = folder / f"{source['id']}{Path(parts.path).suffix}"
    size = int(str(source["size_bytes"]))
    if not path.is_file():
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            data = response.read(size + 1)
        partial = path.with_suffix(".part")
        partial.write_bytes(data)
        partial.replace(path)
    content = path.read_bytes()
    if len(content) != size or hashlib.sha256(content).hexdigest() != source["sha256"]:
        raise SystemExit(f"{path.name} does not match the listed size and SHA-256; delete it")
    print(f"verified {path.name} ({source['license']})")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--image", default="arty-test-check:local")
    parser.add_argument("--only", help="cut just this clip")
    options = parser.parse_args()
    listing = json.loads((FIXTURES / "sources.json").read_text(encoding="utf-8"))
    generated = FIXTURES / "generated"
    (generated / "sources").mkdir(parents=True, exist_ok=True)
    wanted = [c for c in listing["clips"] if options.only in (None, c["file"])]
    if not wanted:
        raise SystemExit("no such clip")
    sources = {s["id"]: s for s in listing["sources"]}
    paths = {i: fetch(sources[i], generated / "sources") for i in {c["source"] for c in wanted}}
    for clip in wanted:
        command = [
            "docker", "run", "--rm", "--network", "none",
            "-v", f"{ROOT / 'backend'}:/src:ro", "-v", f"{generated}:/out", "-w", "/src",
            options.image, "python", "-W", "ignore", "-m", "app.tools.cut_clip",
            f"/out/sources/{paths[clip['source']].name}", f"/out/{clip['file']}",
            "--start", str(clip["start_s"]), "--end", str(clip["end_s"]),
        ]  # fmt: skip
        for key, flag in (
            ("repeat_to_s", "--repeat-to"),
            ("drop_every", "--drop-every"),
            ("rotate_metadata", "--rotate-metadata"),
        ):
            if key in clip:
                command += [flag, str(clip[key])]
        if clip.get("hevc_8bit"):
            command.append("--hevc-8bit")
        if clip.get("hevc_10bit"):
            command.append("--hevc-10bit")
        output = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True).stdout
        facts = json.loads(output.strip().splitlines()[-1])
        record = generated / f"{Path(clip['file']).stem}.facts.json"
        record.write_text(json.dumps(facts, indent=1) + "\n", encoding="utf-8")
        frames, end, digest = facts["frames"], facts["end_ms"], facts["sha256"][:12]
        print(f"{clip['file']}: {frames} frames, {end} ms, {digest}")
        limit = clip.get("repeat_to_s")
        if limit is not None and max(facts["end_ms"], facts["track_ms"]) > float(limit) * 1000:
            raise SystemExit(f"{clip['file']} is longer than the {limit} s asked for")
    return 0


if __name__ == "__main__":
    sys.exit(main())
