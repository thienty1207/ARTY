"""The parts of scripts/check_android_apk.py that decide, without an APK (ADR-010, ADR-033)."""

import importlib.util
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_android_apk", ROOT / "scripts" / "check_android_apk.py"
)
assert SPEC and SPEC.loader  # noqa: S101 - of this test file
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)

ANDROID = "http://schemas.android.com/apk/res/android:"
# As `aapt2 dump xmltree` prints it.
TREE = f"""N: android=http://schemas.android.com/apk/res/android (line=2)
  E: manifest (line=2)
    A: package="app.arty.arty" (Raw: "app.arty.arty")
      E: uses-permission (line=11)
        A: {ANDROID}name(0x01010003)="android.permission.WAKE_LOCK" (Raw: "android.permission.WAKE_LOCK")
      E: application (line=20)
        A: {ANDROID}name(0x01010003)="android.app.Application" (Raw: "android.app.Application")
        A: {ANDROID}debuggable(0x0101000f)=true
          E: service (line=30)
            A: {ANDROID}name(0x01010003)="com.google.Discovery" (Raw: "com.google.Discovery")
"""  # noqa: E501 - as printed
BACKEND = f"""              E: meta-data (line=33)
                A: {ANDROID}name(0x01010003)="backend:com.example.New" (Raw: "backend:com.example.New")
                A: {ANDROID}value(0x01010024)="cct" (Raw: "cct")
"""  # noqa: E501 - as printed
PLAIN = ["classes.dex", "lib/x86_64/libflutter.so"]
ENGINE = [*PLAIN, "lib/x86_64/libmediapipe_tasks_jni.so", "assets/pose_landmarker_full.task"]


def problems(tree: str = TREE, files: list[str] = PLAIN, **wanted: object) -> list[str]:
    return check.problems(check.read_tree(tree), files, **wanted)


class ManifestTest(unittest.TestCase):
    def test_what_is_read(self) -> None:
        facts = check.read_tree(TREE)
        self.assertEqual(facts.permissions, ["android.permission.WAKE_LOCK"])
        self.assertEqual(facts.backends, [])
        self.assertTrue(facts.debuggable)

    def test_a_clean_app_has_no_problem(self) -> None:
        self.assertEqual(problems(engine="absent"), [])

    def test_any_backend_is_refused_whatever_its_name(self) -> None:
        self.assertEqual(
            problems(TREE + BACKEND), ["usage reports can be sent: backend:com.example.New"]
        )

    def test_the_engine_is_where_it_is_wanted_only(self) -> None:
        self.assertEqual(problems(files=ENGINE, engine="present"), [])
        self.assertEqual(len(problems(files=ENGINE, engine="absent")), 1)
        self.assertEqual(len(problems(engine="present")), 1)

    def test_a_release_is_not_debuggable_and_has_no_engine(self) -> None:
        self.assertEqual(problems(release=True), ["a release must not be debuggable"])
        kept = TREE.replace("debuggable(0x0101000f)=true", "debuggable(0x0101000f)=false")
        self.assertEqual(problems(kept, release=True), [])
        self.assertEqual(len(problems(kept, ENGINE, release=True)), 1)

    def test_a_release_may_not_ask_for_the_network(self) -> None:
        kept = TREE.replace("debuggable(0x0101000f)=true", "debuggable(0x0101000f)=false")
        asks = kept.replace("WAKE_LOCK", "INTERNET")
        self.assertEqual(problems(asks, release=True), ["a release asks for INTERNET"])

    def test_a_tree_that_is_no_manifest_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            check.read_tree("error: failed to open APK")


class SourceTest(unittest.TestCase):
    """Runs in CI, which builds no APK: whatever contains the engine drops the backend."""

    def test_the_engine_module_removes_the_backend(self) -> None:
        manifest = ROOT / "frontend/android/pose_engine/src/main/AndroidManifest.xml"
        name = f"{{{ANDROID[:-1]}}}name"
        node = "{http://schemas.android.com/tools}node"
        removed = [
            data.get(name)
            for data in ET.parse(manifest).iter("meta-data")  # noqa: S314 - our own file
            if data.get(node) == "remove"
        ]
        self.assertEqual(
            removed, ["backend:com.google.android.datatransport.cct.CctBackendFactory"]
        )

    def test_the_app_takes_the_engine_for_debug_and_profile_only(self) -> None:
        gradle = (ROOT / "frontend/android/app/build.gradle.kts").read_text(encoding="utf-8")
        uses = [line.strip() for line in gradle.splitlines() if '":pose_engine"' in line]
        self.assertEqual(
            uses,
            [
                'debugImplementation(project(":pose_engine"))',
                'add("profileImplementation", project(":pose_engine"))',
            ],
        )


if __name__ == "__main__":
    unittest.main()
