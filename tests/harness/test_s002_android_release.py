"""tests/e2e/s002_android_release.py: the release check fails when it should (W6) and only ever
removes files its own run created (W7). No emulator, adb or aapt2: a fake stands in for them.

  uv run --no-project python -m unittest discover -s tests/harness
"""

import argparse
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/e2e"))
import s002_android_release as release  # noqa: E402  # pyright: ignore[reportMissingImports]

LISTING = (
    "package: app.arty.arty\n"
    "uses-permission: name='android.permission.ACCESS_NETWORK_STATE'\n"
    "permission: app.arty.arty.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION\n"
    "uses-permission: name='app.arty.arty.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION'\n"
)
WITH_INTERNET = LISTING + "uses-permission: name='android.permission.INTERNET'\n"
UI = (
    b'<?xml version="1.0"?><hierarchy>'
    b'<node content-desc="Analyze" bounds="[0,0][10,10]"/></hierarchy>'
)


class FakeAdb:
    """Stands in for subprocess.run: a small emulator file system and a log of every command."""

    def __init__(self, **options):
        self.qemu = options.get("qemu", "1")
        self.installed = options.get("installed", False)
        self.files = set(options.get("files", ()))
        self.dirs = {"/sdcard", "/sdcard/Movies", "/data/local/tmp", *options.get("dirs", ())}
        self.pid = options.get("pid", "1234")
        self.second_pid = options.get("second_pid")
        self.groups = options.get("groups", "9997 20237 50237")
        self.proc_error = options.get("proc_error", False)
        self.listing = options.get("listing", LISTING)
        self.aapt2_fails = options.get("aapt2_fails", False)
        self.fails = options.get("fails", ())  # predicates on the adb arguments
        self.partial_push = options.get("partial_push", False)
        self.commands: list[list[str]] = []
        self.pidof_calls = 0

    def __call__(self, cmd, **kwargs):
        if Path(cmd[0]).name.startswith("aapt2"):
            if self.aapt2_fails:
                raise subprocess.CalledProcessError(1, cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=self.listing, stderr="")
        args = list(cmd[3:])
        self.commands.append(args)
        if any(fails(args) for fails in self.fails):
            raise subprocess.CalledProcessError(1, cmd, stderr=b"device failure")
        return subprocess.CompletedProcess(cmd, 0, stdout=self.answer(args), stderr=b"")

    def error(self, text):
        raise subprocess.CalledProcessError(1, "adb", stderr=text.encode())

    def answer(self, args) -> bytes:
        if args[0] == "install":
            self.installed = True
            return b"Success"
        if args[0] == "uninstall":
            self.installed = False
            return b"Success"
        if args[0] == "push":
            self.files.add(args[2])
            if self.partial_push:
                self.error("push interrupted")
            return b""
        if args[0] == "exec-out":
            return b"\x89PNG"
        command = " ".join(args[1:])
        if args[1:3] == ["getprop", "ro.kernel.qemu"]:
            return self.qemu.encode()
        if args[1] == "getprop":
            return b""
        if args[1:4] == ["pm", "list", "packages"]:
            return b"package:app.arty.arty\n" if self.installed else b""
        if command.startswith("test -e "):
            path = args[1].split()[2]
            return b"yes" if path in self.files or path in self.dirs else b"no"
        if args[1] == "mkdir":
            path = args[-1]
            if "-p" not in args and path in self.dirs:
                self.error(f"mkdir: {path}: File exists")
            self.dirs.add(path)
            return b""
        if args[1] == "rmdir":
            path = args[2]
            if any(p.startswith(path + "/") for p in self.files | self.dirs):
                self.error(f"rmdir: {path}: Directory not empty")
            self.dirs.discard(path)
            return b""
        if args[1] == "rm":
            self.files.discard(args[-1])
            return b""
        if command.startswith("ls -A "):
            path = args[1].split()[2]
            inside = [p for p in self.files | self.dirs if p.startswith(path + "/")]
            return "\n".join(inside).encode()
        if args[1:3] == ["uiautomator", "dump"]:
            self.files.add(args[3])
            return b""
        if command.startswith("cat ") and "arty-e2e-" in command:
            return UI
        if command.startswith("pidof "):
            self.pidof_calls += 1
            if self.pidof_calls > 1 and self.second_pid is not None:
                return self.second_pid.encode()
            return self.pid.encode()
        if args[1] == "cat" and args[2].startswith("/proc/"):
            if self.proc_error:
                self.error("cat: /proc: Permission denied")
            return f"Name:\tarty\nGroups:\t{self.groups}\n".encode()
        if args[1] in ("content", "am") or command.startswith("content call"):
            return b""
        raise AssertionError(f"unexpected adb command {args}")

    def removals(self) -> list[list[str]]:
        return [c for c in self.commands if c[:2] in (["shell", "rm"], ["shell", "rmdir"])]

    def did(self, verb: str) -> bool:
        return any(c[0] == verb for c in self.commands)


def passing_matrix(device, shot, rows):
    rows.extend(["PASS  step"] * release.NAVIGATION_CHECKS)


def failing_matrix(device, shot, rows):
    passing_matrix(device, shot, rows)
    rows[3] = "FAIL  step"


class Harness(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.apk = self.folder / "app-release.apk"
        self.apk.write_bytes(b"apk")

    def device(self, fake, serial="emulator-5554") -> release.Device:
        return release.Device(serial, adb_path="adb", run=fake)

    def check(
        self,
        fake,
        *,
        matrix=passing_matrix,
        ready=lambda device: None,
        apk=None,
        aapt2: Path | None = Path("aapt2"),
        serial="emulator-5554",
        replace_installed=False,
    ):
        args = argparse.Namespace(evidence=None, replace_installed=replace_installed)
        with contextlib.redirect_stdout(io.StringIO()):
            code = release.run_checks(
                args,
                self.device(fake, serial),
                apk=apk or self.apk,
                aapt2=aapt2,
                run=fake,
                ready=ready,
                matrix=matrix,
                logs=self.folder / "logs",
                shots=self.folder / "shots",
            )
        self.navigation = (self.folder / "logs/run-android-release-back.txt").read_text("utf-8")
        self.permissions = (self.folder / "logs/run-release-permissions.txt").read_text("utf-8")
        self.facts = json.loads(
            (self.folder / "logs/run-release-permissions.json").read_text("utf-8")
        )
        return code

    def left_behind(self, fake) -> set[str]:
        return {p for p in fake.files | fake.dirs if "arty" in p}


class PermissionMatrix(Harness):
    def test_01_no_internet_and_navigation_pass_is_pass(self):
        fake = FakeAdb()
        self.assertEqual(self.check(fake), 0)
        self.assertIn("Overall: PASS", self.navigation)
        self.assertIn(
            "android.permission.INTERNET in the merged release manifest: no", self.permissions
        )
        self.assertEqual(
            {
                k: self.facts[k]
                for k in (
                    "package_name",
                    "internet_permission_present",
                    "process_running",
                    "inet_group_present",
                    "manifest_read_success",
                    "permission_check_status",
                )
            },
            {
                "package_name": "app.arty.arty",
                "internet_permission_present": False,
                "process_running": True,
                "inet_group_present": False,
                "manifest_read_success": True,
                "permission_check_status": "PASS",
            },
        )

    def test_02_internet_fails_even_when_navigation_passes(self):
        self.assertEqual(self.check(FakeAdb(listing=WITH_INTERNET)), 1)
        self.assertIn("Manifest permission: FAIL", self.navigation)
        self.assertIn("Navigation: PASS", self.navigation)
        self.assertIn("manifest: YES", self.permissions)
        self.assertIs(self.facts["internet_permission_present"], True)
        self.assertEqual(self.facts["permission_check_status"], "FAIL")

    def test_03_internet_and_navigation_failure_fail(self):
        self.assertEqual(self.check(FakeAdb(listing=WITH_INTERNET), matrix=failing_matrix), 1)

    def test_04_navigation_failure_is_not_hidden_by_a_passing_permission(self):
        self.assertEqual(self.check(FakeAdb(), matrix=failing_matrix), 1)
        self.assertIn("Manifest permission: PASS", self.navigation)
        self.assertIn("Navigation: FAIL (17 PASS, 1 FAIL)", self.navigation)

    def test_05_aapt2_exit_error_is_blocked(self):
        fake = FakeAdb(aapt2_fails=True)
        self.assertEqual(self.check(fake), 2)
        self.assertFalse(fake.did("install"))
        self.assertIsNone(self.facts["internet_permission_present"])
        self.assertIs(self.facts["manifest_read_success"], False)

    def test_06_aapt2_not_found_is_blocked(self):
        with mock.patch.object(release, "find_aapt2", return_value=None):
            self.assertEqual(self.check(FakeAdb(), aapt2=None), 2)
        self.assertIn("aapt2 not found", self.navigation)

    def test_07_no_apk_is_blocked(self):
        fake = FakeAdb()
        self.assertEqual(self.check(fake, apk=self.folder / "missing.apk"), 2)
        self.assertFalse(fake.did("install"))

    def test_08_another_package_fails_and_is_not_installed(self):
        fake = FakeAdb(listing=LISTING.replace("package: app.arty.arty", "package: com.other"))
        self.assertEqual(self.check(fake), 1)
        self.assertFalse(fake.did("install"))

    def test_09_unreadable_output_is_blocked(self):
        self.assertEqual(self.check(FakeAdb(listing="ERROR: dump failed")), 2)

    def test_10_no_process_id_is_limited(self):
        self.assertEqual(self.check(FakeAdb(pid="")), 3)
        self.assertIn("Runtime, supplementary: LIMITED", self.navigation)

    def test_11_a_process_that_exits_while_read_is_limited(self):
        self.assertEqual(self.check(FakeAdb(second_pid="")), 3)

    def test_12_unreadable_proc_is_limited(self):
        self.assertEqual(self.check(FakeAdb(proc_error=True)), 3)

    def test_13_an_empty_navigation_matrix_fails(self):
        self.assertEqual(self.check(FakeAdb(), matrix=lambda d, s, rows: None), 1)
        self.assertIn("18 checks expected, 0 ran", self.navigation)

    def test_14_an_unreadable_permission_line_is_blocked(self):
        self.assertEqual(self.check(FakeAdb(listing=LISTING + "uses-permission: garbage\n")), 2)

    def test_15_an_unavailable_emulator_is_blocked(self):
        fake = FakeAdb(fails=(lambda a: a[:2] == ["shell", "getprop"],))
        self.assertEqual(self.check(fake), 2)
        self.assertFalse(fake.did("install"))

    def test_the_inet_group_without_the_permission_fails(self):
        self.assertEqual(self.check(FakeAdb(groups="3003 9997")), 1)
        self.assertIn("Group 3003 (inet): PRESENT", self.permissions)

    def test_a_truncated_matrix_fails(self):
        self.assertEqual(self.check(FakeAdb(), matrix=lambda d, s, rows: rows.append("PASS  x")), 1)

    def test_aapt2_is_chosen_by_version_number(self):
        for version in ("9.0.0", "36.0.0"):
            (self.folder / "build-tools" / version).mkdir(parents=True)
            (self.folder / "build-tools" / version / "aapt2.exe").write_bytes(b"")
        self.assertEqual(release.find_aapt2(self.folder).parent.name, "36.0.0")


class CleanupOwnership(Harness):
    ROOT_DIR = release.SHARED_ROOT
    OTHER = f"{release.SHARED_ROOT}/run-{'f' * 16}"

    def test_a_clean_run_leaves_nothing(self):
        fake = FakeAdb()
        self.assertEqual(self.check(fake), 0)
        self.assertEqual(self.left_behind(fake), set())
        self.assertFalse(fake.installed, "the app this run installed is removed")

    def test_files_and_folders_that_existed_before_are_kept(self):
        foreign = {
            f"{self.ROOT_DIR}/keep.mp4",
            f"{self.OTHER}/personal_h264_portrait_12s.mp4",
            "/sdcard/Movies/holiday.mp4",
            "/sdcard/arty-ui.xml",
        }
        fake = FakeAdb(files=foreign, dirs={self.ROOT_DIR, self.OTHER})
        self.assertEqual(self.check(fake), 0)
        self.assertTrue(foreign <= fake.files)
        self.assertIn(self.ROOT_DIR, fake.dirs)
        self.assertIn(self.OTHER, fake.dirs)
        for command in fake.removals():
            self.assertNotIn(command[-1], foreign | {self.ROOT_DIR, self.OTHER, "/sdcard/Movies"})

    def test_an_existing_file_is_never_overwritten_or_removed(self):
        fake = FakeAdb()
        workspace = release.Workspace(self.device(fake), run_id="0" * 16)
        workspace.create()
        target = f"{workspace.run_dir}/clip.mp4"
        fake.files.add(target)
        with self.assertRaisesRegex(release.DeviceError, "not overwriting"):
            workspace.push(Path("clip.mp4"), "clip.mp4")
        self.assertFalse(fake.did("push"))
        workspace.cleanup()
        self.assertIn(target, fake.files)

    def test_an_existing_run_folder_is_refused(self):
        folder = f"{release.SHARED_ROOT}/run-{'1' * 16}"
        fake = FakeAdb(dirs={release.SHARED_ROOT, folder})
        workspace = release.Workspace(self.device(fake), run_id="1" * 16)
        with self.assertRaises(release.DeviceError):
            workspace.create()
        self.assertEqual(workspace.cleanup(), [])
        self.assertEqual(fake.removals(), [])

    def test_a_partial_copy_is_removed(self):
        fake = FakeAdb(partial_push=True)
        self.assertEqual(self.check(fake), 2)
        self.assertEqual(self.left_behind(fake), set())

    def test_a_picker_failure_still_cleans_up(self):
        def picker(device):
            raise release.ScreenError("not on screen: ^Choose video$")

        fake = FakeAdb()
        self.assertEqual(self.check(fake, ready=picker), 1)
        self.assertEqual(self.left_behind(fake), set())
        self.assertIn("Choose video", self.navigation)
        self.assertFalse(fake.installed)

    def test_an_unexpected_exception_still_cleans_up_and_is_reported(self):
        def crash(device, shot, rows):
            raise ValueError("bad node")

        fake = FakeAdb()
        self.assertEqual(self.check(fake, matrix=crash), 2)
        self.assertEqual(self.left_behind(fake), set())
        self.assertIn("ValueError: bad node", self.navigation)

    def test_an_interrupted_run_still_cleans_up(self):
        def interrupted(device):
            raise KeyboardInterrupt

        fake = FakeAdb()
        with self.assertRaises(KeyboardInterrupt):
            self.check(fake, ready=interrupted)
        self.assertEqual(self.left_behind(fake), set())

    def test_cleanup_with_nothing_created_removes_nothing(self):
        fake = FakeAdb()
        self.assertEqual(release.Workspace(self.device(fake)).cleanup(), [])
        self.assertEqual(fake.commands, [])

    def test_cleanup_twice_is_safe(self):
        fake = FakeAdb()
        workspace = release.Workspace(self.device(fake))
        workspace.create()
        workspace.push(Path("a.mp4"), "a.mp4")
        self.assertEqual(workspace.cleanup(), [])
        sent = len(fake.commands)
        self.assertEqual(workspace.cleanup(), [])
        self.assertEqual(len(fake.commands), sent)

    def test_two_runs_keep_each_others_files(self):
        fake = FakeAdb()
        first = release.Workspace(self.device(fake), run_id="a" * 16)
        second = release.Workspace(self.device(fake), run_id="b" * 16)
        first.create()
        second.create()
        first.push(Path("a.mp4"), "a.mp4")
        second.push(Path("a.mp4"), "a.mp4")
        self.assertEqual(first.cleanup(), [])
        self.assertIn(f"{second.run_dir}/a.mp4", fake.files)
        self.assertIn(release.SHARED_ROOT, fake.dirs)

    def test_unsafe_names_and_paths_are_refused(self):
        fake = FakeAdb()
        workspace = release.Workspace(self.device(fake))
        workspace.create()
        for name in ("", "..", "../a.mp4", "a b.mp4", "*", "a;rm", "-rf"):
            with self.subTest(name), self.assertRaises(ValueError):
                workspace.push(Path("x"), name)
        for path in (
            "",
            "*",
            "/",
            "/sdcard/Movies",
            release.SHARED_ROOT,
            "/sdcard/Movies/arty_e2e/run-0000000000000000/../x",
        ):
            workspace.files.append(path)
        left = workspace.cleanup()
        self.assertEqual(len([p for p in left if "not a path this run may own" in p]), 6)
        for command in fake.removals():
            self.assertNotIn(command[-1], ("", "*", "/", "/sdcard/Movies"))
        with self.assertRaises(ValueError):
            release.Workspace(self.device(fake), run_id="../../etc")

    def test_a_real_device_is_refused_before_anything_is_touched(self):
        for serial, qemu in (("R58M123ABC", "1"), ("emulator-5554", "0")):
            with self.subTest(serial=serial, qemu=qemu):
                fake = FakeAdb(qemu=qemu)
                self.assertEqual(self.check(fake, serial=serial), 2)
                self.assertFalse(fake.did("install") or fake.did("push"))
                self.assertEqual(fake.removals(), [])

    def test_no_recursive_or_wildcard_removal(self):
        fake = FakeAdb(files={f"{self.ROOT_DIR}/keep.mp4"}, dirs={self.ROOT_DIR})
        self.check(fake)
        for command in fake.removals():
            line = " ".join(command)
            self.assertIsNone(re.search(r"\s-\w*r|\*|\?", line), line)

    def test_an_installed_app_is_replaced_only_on_request_and_never_removed(self):
        refused = FakeAdb(installed=True)
        self.assertEqual(self.check(refused), 2)
        self.assertFalse(refused.did("install") or refused.did("uninstall") or refused.did("push"))
        self.assertIn("--replace-installed", self.navigation)
        allowed = FakeAdb(installed=True)
        self.assertEqual(self.check(allowed, replace_installed=True), 0)
        self.assertTrue(allowed.installed)
        self.assertFalse(allowed.did("uninstall"))

    def test_an_incomplete_cleanup_is_reported_without_hiding_the_failure(self):
        fails = (lambda a: a[:3] == ["shell", "rm", "-f"] and a[-1].endswith(".mp4"),)
        fake = FakeAdb(fails=fails)
        self.assertEqual(self.check(fake), 3)
        self.assertIn("left on the device", self.navigation)
        fake = FakeAdb(fails=fails)
        self.assertEqual(self.check(fake, matrix=failing_matrix), 1)
        self.assertIn("left on the device", self.navigation)


if __name__ == "__main__":
    unittest.main()
