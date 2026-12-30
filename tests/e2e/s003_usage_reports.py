"""Does an Android build that may use the network report MediaPipe usage to Google? (ADR-010, 2)

The emulator is started here with a DNS server on this computer that answers every name with this
computer, where the connections end: port 80 answers 204, which makes Android call the network good,
and port 443 notes the name asked for and closes. So a report to Google's named servers ends here; a
connection to a bare address would not, but Android's own count of the package's bytes shows it. What
a report contains is not seen.

    python tests/e2e/s003_usage_reports.py --kept A.apk --removed B.apk [--release C.apk]
        --avd NAME --out FILE.json

``A`` (control) keeps MediaPipe's upload backend and ``B`` is the spike as it is built by default,
without it; both may use the network (-Party.spikeInternet=true). ``C`` is B's release variant. The
control has to be seen reporting, else a quiet B proves nothing. Every APK packs real_punt.mp4.

Steps: control on a clean install; B installed over a control that stored its events offline; B and
C on a clean install. After each extraction with Lite and Full every pending upload job of the
package is forced to run. Counted: events in the library's database (debug builds), what the library
logs, bytes that Android books to the package's uid, names asked for.
"""

import argparse
import contextlib
import json
import os
import re
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

PACKAGE = "app.arty.posespike.test"
RUNNER = f"{PACKAGE}/androidx.test.runner.AndroidJUnitRunner"
TEST = "app.arty.posespike.PoseSpikeTest#extractsEveryVideoWithBothModels"
DATABASE = "com.google.android.datatransport.events"
REPORTS_TO = "firebaselogging.googleapis.com"
HOST_SEEN_FROM_EMULATOR = "10.0.2.2"


# ---- where every connection of the emulator ends -------------------------------------------------


class Sink:
    """DNS on 53, HTTP on 80, TLS names on 443; all on the loopback address only."""

    def __init__(self) -> None:
        self.names: list[tuple[float, str, str]] = []
        self._open: list[socket.socket] = []

    def start(self) -> None:
        dns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        dns.bind(("127.0.0.1", 53))
        self._open.append(dns)
        threading.Thread(target=self._dns, args=(dns,), daemon=True).start()
        for port, answer in ((80, self._http), (443, self._tls)):
            server = socket.create_server(("127.0.0.1", port))
            self._open.append(server)
            threading.Thread(target=self._serve, args=(server, answer), daemon=True).start()

    def stop(self) -> None:
        for one in self._open:
            one.close()

    def since(self, start: float, kind: str) -> list[str]:
        return sorted({name for at, what, name in self.names if at >= start and what == kind})

    def _dns(self, server: socket.socket) -> None:
        while True:
            try:
                query, sender = server.recvfrom(4096)
            except ConnectionResetError:
                continue
            except OSError:
                return
            labels, at = [], 12
            while query[at]:
                labels.append(query[at + 1 : at + 1 + query[at]].decode("latin-1"))
                at += 1 + query[at]
            question = query[12 : at + 5]
            wants_address = question[-4:-2] == b"\x00\x01"
            self.names.append((time.time(), "dns", ".".join(labels)))
            head = query[:2] + b"\x81\x80\x00\x01" + struct.pack(">H", wants_address)
            answer = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04"
            answer += socket.inet_aton(HOST_SEEN_FROM_EMULATOR)
            reply = head + b"\x00\x00\x00\x00" + question + (answer if wants_address else b"")
            server.sendto(reply, sender)

    def _serve(self, server: socket.socket, answer: Any) -> None:
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(connection, answer), daemon=True).start()

    def _one(self, connection: socket.socket, answer: Any) -> None:
        with connection:
            connection.settimeout(10)
            with contextlib.suppress(OSError):
                answer(connection, connection.recv(8192))

    def _http(self, connection: socket.socket, request: bytes) -> None:
        host = re.search(rb"(?im)^host:\s*(\S+)", request)
        self.names.append((time.time(), "http", host[1].decode("latin-1") if host else "?"))
        connection.sendall(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")

    def _tls(self, _: socket.socket, hello: bytes) -> None:
        self.names.append((time.time(), "tls", server_name(hello)))


def server_name(hello: bytes) -> str:
    """The name in a TLS ClientHello (RFC 6066), or ``?``."""
    try:
        at = 5 + 4 + 2 + 32
        at += 1 + hello[at]
        at += 2 + int.from_bytes(hello[at : at + 2], "big")
        at += 1 + hello[at]
        end = at + 2 + int.from_bytes(hello[at : at + 2], "big")
        at += 2
        while at < end:
            kind, length = struct.unpack(">HH", hello[at : at + 4])
            if kind == 0:
                size = int.from_bytes(hello[at + 7 : at + 9], "big")
                return hello[at + 9 : at + 9 + size].decode("latin-1")
            at += 4 + length
    except IndexError, struct.error:
        pass
    return "?"


# ---- the device ----------------------------------------------------------------------------------


class Device:
    def __init__(self, adb: Path, serial: str) -> None:
        self.adb, self.serial = str(adb), serial

    def run(self, *arguments: str, check: bool = True, timeout: int = 300) -> str:
        done = subprocess.run(  # noqa: S603 - fixed program and arguments of this file
            [self.adb, "-s", self.serial, *arguments], capture_output=True, timeout=timeout
        )
        text = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
        if check and done.returncode:
            raise RuntimeError(f"adb {arguments[0]} failed: {text[-400:]}")
        return text

    def shell(self, command: str, check: bool = True, timeout: int = 300) -> str:
        return self.run("shell", command, check=check, timeout=timeout)

    def network(self, on: bool) -> None:
        self.shell(f"svc wifi {'enable' if on else 'disable'}")
        self.shell(f"svc data {'enable' if on else 'disable'}")
        for _ in range(60):
            state = self.shell("dumpsys connectivity | grep -m1 'Active default network'")
            if ("none" not in state) == on:
                time.sleep(3)
                return
            time.sleep(1)
        raise RuntimeError("the network did not change")

    def uid(self) -> str:
        found = re.search(r"uid:(\d+)", self.shell(f"pm list packages -U {PACKAGE}"))
        if not found:
            raise RuntimeError("the package is not installed")
        return found[1]

    def booked_bytes(self, uid: str) -> int:
        """All bytes, both ways, that Android has booked to this uid since it was given out."""
        self.shell("dumpsys netstats --poll > /dev/null", check=False)
        total, mine = 0, False
        text = self.shell("dumpsys netstats detail --full")
        if "UID stats:" not in text:
            raise RuntimeError("Android lists its bytes by uid in another way than expected")
        text = text.split("UID stats:", 1)[1].split("UID tag stats:")[0]
        for line in text.splitlines():
            if "uid=" in line:
                mine = re.search(rf"\buid={uid}\b", line) is not None
            elif mine and " rb=" in line:
                found = {k: int(v) for k, v in re.findall(r"\b(rb|tb)=(\d+)", line)}
                total += sum(found.values())
        return total

    def events(self) -> int | None:
        """Events that the library holds; None when the build does not let one look."""
        with tempfile.TemporaryDirectory() as folder:
            for suffix in ("", "-wal", "-shm", "-journal"):
                copy = subprocess.run(  # noqa: S603 - as above
                    [self.adb, "-s", self.serial, "exec-out", "run-as", PACKAGE, "cat",
                     f"databases/{DATABASE}{suffix}"], capture_output=True, timeout=60,
                )  # fmt: skip
                if copy.stdout.startswith(b"run-as:"):
                    return None
                if copy.returncode == 0 and copy.stdout and not copy.stdout.startswith(b"cat:"):
                    (Path(folder) / f"events{suffix}").write_bytes(copy.stdout)
            file = Path(folder) / "events"
            if not file.is_file():
                return 0
            database = sqlite3.connect(file)
            try:
                return int(database.execute("select count(*) from events").fetchone()[0])
            finally:
                database.close()

    def jobs(self) -> list[str]:
        """Ids of the package's waiting jobs; the library's are often negative."""
        text = self.shell(f"dumpsys jobscheduler {PACKAGE}", check=False)
        return sorted(set(re.findall(rf"JOB #\w+/(-?\d+): \w+ {re.escape(PACKAGE)}/", text)))


def step(device: Device, sink: Sink, name: str, apk: Path, *, clean: bool, offline: bool = False
         ) -> dict[str, Any]:  # fmt: skip
    if clean:
        device.run("uninstall", PACKAGE, check=False)
    device.run("install", "-r", "-t", str(apk))
    device.shell("setprop log.tag.TransportRuntime.CctTransportBackend VERBOSE", check=False)
    device.network(on=not offline)
    uid = device.uid()
    before, waiting = device.booked_bytes(uid), device.events()
    device.run("logcat", "-c")
    start = time.time()
    said = device.shell(f"am instrument -w -e class {TEST} {RUNNER}", timeout=900)
    if "OK (1 test)" not in said:
        raise RuntimeError(f"{name}: the extraction failed: {said[-600:]}")
    stored, forced = device.events(), []
    if not offline:
        for _ in range(3):
            for job in device.jobs():
                device.shell(f"cmd jobscheduler run -f {PACKAGE} {job}", check=False)
                forced.append(job)
            time.sleep(15)
    log = device.run("logcat", "-d")
    mine = [line for line in log.splitlines() if "TRuntime" in line or "TransportRuntime" in line]

    def said_times(what: str) -> int:
        return sum(what in line for line in mine)

    package = device.shell(f"dumpsys package {PACKAGE}")
    return {
        "step": name,
        "network": "off" if offline else "on",
        "may_use_the_network": "android.permission.INTERNET: granted=true" in package,
        "events_before": waiting,
        "events_after_extraction": stored,
        "events_at_the_end": device.events(),
        "upload_jobs_forced": len(forced),
        "library_log": {
            "stored": said_times("Storing event"),
            "refused": said_times("is not registered"),
            "requests": said_times("Making request to"),
            "deleted_unsent": said_times("Unknown backend"),
        },
        "bytes_of_the_package": device.booked_bytes(uid) - before,
        "report_host_asked_for_by_anyone": REPORTS_TO in sink.since(start, "dns"),
        "report_host_connections_by_anyone": sum(
            at >= start and kind == "tls" and host == REPORTS_TO for at, kind, host in sink.names
        ),
    }


def verdict(steps: list[dict[str, Any]]) -> list[str]:
    """What is wrong; empty when the default build is quiet and the control was seen reporting."""
    wrong = []
    for one in steps:
        quiet = one["bytes_of_the_package"] == 0 and one["library_log"]["requests"] == 0
        if one["step"] == "control" and quiet:
            wrong.append("the control did not try to report, so silence proves nothing")
        if one["step"].startswith("removed") and not quiet:
            wrong.append(f"{one['step']}: the package used the network")
        if one["step"].startswith("removed") and one["events_at_the_end"]:
            wrong.append(f"{one['step']}: events are still waiting")
        if one["network"] == "on" and not one["may_use_the_network"]:
            wrong.append(f"{one['step']}: this build may not use the network")
    return wrong


def wait_for_boot(device: Device) -> None:
    device.run("wait-for-device", timeout=300)
    for _ in range(150):
        if device.shell("getprop sys.boot_completed", check=False).strip() == "1":
            time.sleep(30)  # shared storage and the package manager are ready a little later
            return
        time.sleep(2)
    raise RuntimeError("the emulator did not start")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kept", type=Path, required=True)
    parser.add_argument("--removed", type=Path, required=True)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--avd", required=True)
    parser.add_argument("--port", type=int, default=5580)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sdk = Path(os.environ.get("ANDROID_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk")
    suffix = ".exe" if os.name == "nt" else ""
    device = Device(sdk / f"platform-tools/adb{suffix}", f"emulator-{args.port}")
    sink = Sink()
    sink.start()
    emulator = subprocess.Popen(  # noqa: S603 - fixed program and arguments of this file
        [str(sdk / f"emulator/emulator{suffix}"), "-avd", args.avd, "-port", str(args.port),
         "-no-window", "-no-audio", "-no-boot-anim", "-no-snapshot-save", "-no-snapshot-load",
         "-dns-server", "127.0.0.1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    steps = []
    try:
        wait_for_boot(device)
        device.shell("settings put global private_dns_mode off")
        steps.append(step(device, sink, "control", args.kept, clean=True))
        steps.append(step(device, sink, "control, offline", args.kept, clean=True, offline=True))
        steps.append(step(device, sink, "removed, over a control", args.removed, clean=False))
        steps.append(step(device, sink, "removed, clean", args.removed, clean=True))
        if args.release:
            steps.append(step(device, sink, "removed, release", args.release, clean=True))
        build = device.shell("getprop ro.build.fingerprint").strip()
    finally:
        # Also after a failure: a control left behind would report at the next normal start.
        device.run("uninstall", PACKAGE, check=False)
        device.run("emu", "kill", check=False)
        emulator.wait(timeout=120)
        sink.stop()
    wrong = verdict(steps)
    result = {
        "schema": "arty.usage_reports/1", "device": build, "holds": not wrong, "because": wrong,
        "steps": steps, "names_asked_for": sink.since(0, "dns"),
    }  # fmt: skip
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
