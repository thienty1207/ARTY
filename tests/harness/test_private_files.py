"""Files about real people must not reach Git through one wrong folder (Prompt 15C, P15-11) or under
another name (Prompt 16)."""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ITEM = re.compile(
    rb'"redistribution"\s*:\s*"not_allowed"|"type"\s*:\s*"owner_recording"'
)


class PrivateFilesTest(unittest.TestCase):
    def ignored(self, path: str) -> bool:
        ran = subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", path], check=False
        )
        return ran.returncode == 0

    def test_labels_videos_and_answers_are_ignored_wherever_they_land(self):
        for folder in ("", "backend/", "tests/fixtures/football/", "scripts/"):
            for name in (
                ".annotations/pilot.json",
                ".annotations/pilot-01/annotator-a/draft.json",
                "pilot-01.annotator-a.v1.annotation.json",
                "pilot-01.annotator-a.v1.dataset.json",
                "pilot-01.comparison.json",
                "predictions/pilot-01.json",
                "arty-private/pilot.json",
                "arty-private/labels/pilot-01/clip/frames/000001.jpg",
                "arty-annotate-1/clip.mp4",
                "arty-predict-1/kept/pilot-01.json",
                "one.mp4",
                "IMG_0001.MOV",
                "clip.m4v",
                "clip.3gp",
                "clip.WEBM",
            ):
                with self.subTest(folder + name):
                    self.assertTrue(self.ignored(folder + name))

    def test_no_tracked_document_is_about_a_private_clip(self):
        """A renamed export or dataset matches no pattern above, but says itself what it is."""
        listed = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "*.json", "*.jsonl", "*.txt"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        names = [name for name in listed.split("\0") if name]
        self.assertIn("tests/fixtures/football/dataset.json", names)
        found = [name for name in names if PRIVATE_ITEM.search((ROOT / name).read_bytes())]
        self.assertEqual(found, [])
        for text in (b'{"redistribution":"not_allowed"}', b'{"type": "owner_recording"}'):
            self.assertTrue(PRIVATE_ITEM.search(text))

    def test_no_tracked_file_is_hidden(self):
        listed = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-ci", "--exclude-standard"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(listed.stdout, "")
        self.assertFalse(self.ignored("tests/fixtures/football/dataset.json"))


if __name__ == "__main__":
    unittest.main()
