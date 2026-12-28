"""backend/.dockerignore keeps local noise out of the build context at every depth (Prompt 14, A1).

No Docker needed. Docker reads the file
with github.com/moby/patternmatcher: a pattern starts at the context root (`__pycache__` is
only `./__pycache__`), `**/` stands for any number of folders, a matched folder takes everything
below it, and the last matching line wins (`!` brings a path back). `compile_pattern` follows
`Pattern.compile` of v0.6.0; `ignore_patterns` follows `ignorefile.ReadAll`.
"""

import posixpath
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IGNORE_FILE = "backend/.dockerignore"

# Root, two folders deep, four folders deep.
LEVELS = ("", "app/core/", "app/modules/pose/adapters/")
NOISE = (
    ".env",
    ".env.local",
    "__pycache__/x.cpython-314.pyc",
    "__pycache__/x.nbi",  # not a .pyc: only the folder rule catches it
    "stray.pyc",
    ".pytest_cache/x",
    ".ruff_cache/x",
    ".mypy_cache/x",
    ".hypothesis/x",
    ".pyright/x",
    ".venv/x",
    ".coverage",
    ".coverage.host.1",
    "coverage.xml",
    "coverage.json",
    "coverage.lcov",
    "htmlcov/index.html",
    "debug.log",
)
# Real people's data (AGENTS §9): a mistyped path or a run started in backend/ may put it there.
PRIVATE = (
    ".annotations/pilot-01/clip/frames/000001.jpg",
    "arty-private/pilot.json",
    "arty-annotate-1/clip.mp4",
    "arty-predict-1/kept/pilot-01.json",
    "predictions/pilot-01.json",
    "pilot-01.annotator-a.v1.annotation.json",
    "pilot-01.annotator-a.v1.dataset.json",
    "pilot-01.comparison.json",
    "one.mp4",
    "IMG_0001.MOV",
    "clip.m4v",
    "clip.3gp",
)
# Source names close to the noise names: a rule that is too wide drops one of these.
LOOKALIKES = (
    "app/core/env.py",
    "app/core/logging.py",
    "app/core/log.py",
    "app/core/cache/store.py",
    "app/modules/motion/coverage.py",
    "app/modules/motion/coverage/report.py",
    "app/tools/annotation/session.py",
    "app/tools/private_data.py",
    "app/tools/dataset.py",
)


def ignore_patterns(text: str) -> list[str]:
    patterns = []
    for line in text.removeprefix("\ufeff").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        line = line.strip()
        negate = "!" if line.startswith("!") else ""
        line = posixpath.normpath(line.removeprefix("!").strip())
        patterns.append(negate + (line[1:] if len(line) > 1 and line.startswith("/") else line))
    return patterns


def compile_pattern(pattern: str) -> re.Pattern[str]:
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            i += 2
            if i < len(pattern) and pattern[i] != "/":
                raise ValueError(f"'**' must be a whole path part here: {pattern}")
            i += 1
            out += ".*" if i >= len(pattern) else "(?:.*/)?"
            continue
        char = pattern[i]
        if char == "*":
            out += "[^/]*"
        elif char == "?":
            out += "[^/]"
        elif char == "\\" and i + 1 < len(pattern):
            i += 1
            out += re.escape(pattern[i])
        elif char in "[]":
            out += char
        else:
            out += re.escape(char)
        i += 1
    return re.compile(out)


def excluded(path: str, patterns: list[str]) -> bool:
    parts = path.split("/")
    prefixes = ["/".join(parts[:end]) for end in range(1, len(parts) + 1)]
    result = False
    for pattern in patterns:
        regex = compile_pattern(pattern.removeprefix("!"))
        if any(regex.fullmatch(prefix) for prefix in prefixes):
            result = not pattern.startswith("!")
    return result


def copy_sources(dockerfile: str) -> set[str]:
    """What the COPY lines take from the build context (`--from` copies come from another stage)."""
    sources: set[str] = set()
    for line in dockerfile.splitlines():
        words = line.split()
        if words[:1] != ["COPY"] or any(word.startswith("--from") for word in words):
            continue
        names = [word for word in words[1:] if not word.startswith("--")]
        sources.update(name.removeprefix("./").rstrip("/") or "." for name in names[:-1])
    return sources


def tracked_backend_files() -> list[str]:
    command = ["git", "-C", str(ROOT), "ls-files", "-z", "backend"]
    listing = subprocess.run(command, capture_output=True, check=True)  # noqa: S603
    return [name.removeprefix("backend/") for name in listing.stdout.decode().split("\0") if name]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class DockerignoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.patterns = ignore_patterns(read(IGNORE_FILE))

    def test_matching_follows_docker(self) -> None:
        nested = "app/__pycache__/x.pyc"
        self.assertFalse(excluded(nested, ["__pycache__", "*.pyc"]))
        self.assertTrue(excluded(nested, ["**/__pycache__"]))
        self.assertTrue(excluded("__pycache__/x", ["**/__pycache__"]))
        self.assertFalse(excluded("app/my__pycache__/x", ["**/__pycache__"]))
        self.assertTrue(excluded("app/.env.local", ["**/.env.*"]))
        self.assertFalse(excluded(".env.example", ["**/.env.*", "!.env.example"]))

    def test_noise_stays_out_at_every_depth(self) -> None:
        paths = [level + item for level in LEVELS for item in NOISE + PRIVATE]
        self.assertEqual([path for path in paths if not excluded(path, self.patterns)], [])

    def test_everything_the_images_copy_stays_in(self) -> None:
        targets = set(
            re.findall(r"context: \./backend, target: ([\w-]+)", read("compose.test.yaml"))
        )
        dockerfile = read("backend/Dockerfile")
        stages = set(re.findall(r"^FROM \S+ AS (\S+)$", dockerfile, re.MULTILINE))
        self.assertTrue(targets, "compose.test.yaml no longer builds from ./backend")
        self.assertEqual(targets - stages, set())
        sources = copy_sources(dockerfile)
        # "." is the dev stage (the test image): it takes all of backend/.
        self.assertLessEqual({".", "app", "migrations", "alembic.ini", "uv.lock"}, sources)
        tracked = tracked_backend_files()
        for source in sorted(sources):
            with self.subTest(source=source):
                needed = [
                    name
                    for name in tracked
                    if source == "." or name == source or name.startswith(f"{source}/")
                ]
                self.assertTrue(needed, f"no tracked file for COPY {source}")
                self.assertEqual([n for n in needed if excluded(n, self.patterns)], [])

    def test_source_names_that_look_like_noise_stay_in(self) -> None:
        self.assertEqual([path for path in LOOKALIKES if excluded(path, self.patterns)], [])


if __name__ == "__main__":
    unittest.main()
