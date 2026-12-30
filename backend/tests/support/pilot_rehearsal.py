"""Rehearses the pilot guide (tests/fixtures/football/PILOT-GUIDE.md, steps 4-17, withdrawal and
interruptions) with videos this repository draws, through the real commands and the real HTTP
endpoints of the labelling page. One line per step: PASS, FAIL or NOT RUN with the reason.

    uv run --offline python -m tests.support.pilot_rehearsal      (from backend/)

Needs Docker with arty-p3-dev:local and the lite pose model. Everything it makes lies in one
temporary folder, the TEMP of its subprocesses included, which it removes at the end. The agent
variables of the calling session are kept: nothing here opens a protected folder to read it.
"""

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
DRAWN = ROOT / "tests" / "fixtures" / "video" / "generated"
VIDEO = {
    "pilot-01": DRAWN / "h264_landscape_10s.mov",
    "pilot-02": DRAWN / "hevc_landscape_8s.mp4",
    "pilot-03": DRAWN / "vfr_h264_8s.mp4",
}
LIMITS = ("--max-mark-ms", "80", "--max-angle-degrees", "10", "--min-performer-overlap", "0.5")
AGENT_REFUSAL = "AI agent's session"

Json = dict[str, Any]


class Failed(Exception):
    pass


class NotRun(Exception):
    pass


def need(truth: object, what: str) -> None:
    if not truth:
        raise Failed(what)


def said(ran: subprocess.CompletedProcess[str]) -> str:
    return " ".join((ran.stdout + " " + ran.stderr).split())[-300:]


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


class Rehearsal:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.tag = root.name  # in the mounts of every container that this run starts
        self.work = root / "pilot"  # stands for arty-private: everything about the clips
        self.aside = root / "aside"  # probes that are not part of the pilot's own folder
        self.tmp = root / "t"
        for folder in (self.work, self.aside, self.tmp):
            folder.mkdir()
        self.env = {k: v for k, v in os.environ.items() if k.upper() != "VIRTUAL_ENV"}
        self.env |= {"TEMP": str(self.tmp), "TMP": str(self.tmp), "TMPDIR": str(self.tmp)}
        self.env |= {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        self.processes: list[subprocess.Popen[str]] = []
        self.exports: dict[tuple[str, str], Json] = {}  # (clip, annotator) -> the page's answer
        self.seen: dict[str, Json] = {}
        self.results: list[tuple[str, str]] = []

    # -- commands -----------------------------------------------------------------------------
    def script(self, name: str, *arguments: str | Path) -> list[str]:
        head = ["uv", "run", "--offline", "--no-project", "python", f"scripts/{name}.py"]
        return head + [str(a) for a in arguments]

    def run(self, command: Sequence[str], cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - the guide's commands
            command,
            cwd=cwd,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=900,
            check=False,
        )

    def tool(self, module: str, *arguments: str | Path) -> subprocess.CompletedProcess[str]:
        head = ["uv", "run", "--offline", "python", "-m", f"app.tools.{module}"]
        return self.run(head + [str(a) for a in arguments], BACKEND)

    def start(self, command: Sequence[str]) -> subprocess.Popen[str]:
        process = subprocess.Popen(  # noqa: S603
            command,
            cwd=ROOT,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            start_new_session=os.name != "nt",
        )
        self.processes.append(process)
        return process

    def kill(self, process: subprocess.Popen[str]) -> None:
        """A hard stop of the whole tree of a process that this run started."""
        if process.poll() is None:
            if sys.platform == "win32":
                self.run(["taskkill", "/T", "/F", "/PID", str(process.pid)])
            else:
                import signal

                os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=30)

    def containers(self) -> list[tuple[str, str]]:
        """(name, mounts) of the running containers that mount something of this run."""
        names = self.run(["docker", "ps", "--filter", "name=arty-local-", "--format", "{{.Names}}"])
        mine: list[tuple[str, str]] = []
        for name in names.stdout.split():
            mounts = self.run(["docker", "inspect", "--format", "{{json .Mounts}}", name]).stdout
            if self.tag in mounts:
                mine.append((name, mounts))
        return mine

    def remove_containers(self) -> int:
        mine = self.containers()
        for name, _ in mine:
            self.run(["docker", "rm", "-f", name])
        return len(mine)

    def kill_when(
        self, process: subprocess.Popen[str], reached: Callable[[], bool], what: str
    ) -> None:
        end = time.monotonic() + 600
        while not reached():
            if process.poll() is not None:
                output = process.stdout.read() if process.stdout else ""
                raise NotRun(f"it ended before {what}: {output[-200:]}")
            need(time.monotonic() < end, f"never reached: {what}")
            time.sleep(0.005)
        self.kill(process)

    # -- the labelling page -------------------------------------------------------------------
    def prepare_command(self, fixture: str, annotator: str, *more: str) -> list[str]:
        return self.script(
            "prepare_annotation",
            VIDEO[fixture],
            *("--annotator", annotator, "--i-have-rights", "--fixture-id", fixture),
            *("--sport", "football", "--skill", "shooting_basic"),
            *("--work-dir", self.work / "labels", *more),
        )

    @contextlib.contextmanager
    def page(self, fixture: str, annotator: str, *more: str):
        process = self.start(self.prepare_command(fixture, annotator, *more))
        watchdog = threading.Timer(900, self.kill, [process])
        watchdog.start()
        before: list[str] = []
        try:
            assert process.stdout is not None
            for line in process.stdout:
                if line.startswith("http://127.0.0.1:"):
                    watchdog.cancel()
                    yield Page(line.strip(), process)
                    return
                before.append(line.strip())
            raise Failed(f"no address, exit {process.wait()}: {' '.join(before)[-300:]}")
        finally:
            watchdog.cancel()
            self.kill(process)

    def export_files(self, fixture: str, annotator: str, version: int = 1) -> tuple[Path, Path]:
        folder = self.work / "labels" / fixture / annotator / "exports"
        stem = f"{fixture}.{annotator}.v{version}"
        return folder / f"{stem}.annotation.json", folder / f"{stem}.dataset.json"

    def compare(self, fixture: str, a: tuple[str, int], b: tuple[str, int], out: Path):
        one, two = self.export_files(fixture, *a)[0], self.export_files(fixture, *b)[0]
        return self.tool("annotation.compare", one, two, *LIMITS, "--out", out)

    # -- the runner ---------------------------------------------------------------------------
    def step(self, name: str, body: Callable[[], str]) -> None:
        started = time.monotonic()
        try:
            verdict, detail = "PASS", body()
        except NotRun as error:
            verdict, detail = "NOT RUN", str(error)
        except Failed as error:
            verdict, detail = "FAIL", str(error)
        except Exception as error:  # a step that breaks is a result too
            verdict, detail = "FAIL", f"{type(error).__name__}: {error}"[:300]
        self.results.append((verdict, name))
        print(f"{verdict:7} {name} [{time.monotonic() - started:.0f}s] {detail}", flush=True)


class Page:
    def __init__(self, url: str, process: subprocess.Popen[str]) -> None:
        self.url, self.process = url, process
        self.origin = url.rsplit("/", 2)[0]

    def request(self, what: str, body: Json | None = None) -> tuple[int, bytes]:
        data = None if body is None else json.dumps(body).encode()
        headers = {} if body is None else {"Origin": self.origin}
        headers |= {} if body is None else {"Content-Type": "application/json"}
        url = self.url + what  # http://127.0.0.1 only: page() takes no other address
        asked = urllib.request.Request(url, data=data, headers=headers)  # noqa: S310
        try:
            with urllib.request.urlopen(asked, timeout=30) as answer:  # noqa: S310
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def state(self) -> Json:
        status, content = self.request("state")
        need(status == 200, f"state: HTTP {status}")
        return json.loads(content)

    def post(self, what: str, body: Json | None = None) -> Json:
        status, content = self.request(what, body or {})
        need(status == 200, f"{what} {body}: HTTP {status} {content[:120]!r}")
        return json.loads(content)

    def edit(self, type_: str, **fields: Any) -> Json:
        return self.post("edit", {"type": type_} | fields)


def label(
    page: Page, *, late: int = 0, shift: int = 0, side: str = "right", performer: bool = True
) -> Json:
    """Labels a clip as the page would. ``late`` moves the contact and the phase marks that share
    its frame; ``shift`` moves the drawn box and the clicked points by that many pixels."""
    state = page.state()
    clip = state["clip"]
    width, height = clip["width"], clip["height"]
    timed = [f["index"] for f in clip["frames"] if f["pts_ms"] is not None]
    start, gather, deep, touch, done = (
        timed[int(len(timed) * share)] for share in (0.1, 0.25, 0.4, 0.55, 0.75)
    )
    touch = timed[timed.index(touch) + late]
    view = {"x": 0, "y": 0, "width": width, "height": height}
    page.edit("set_action", value="one_kick")
    page.edit("set_kicking_side", value=side)
    for phase, ends in {
        "approach": (start, gather),
        "preparation": (gather, deep),
        "swing": (deep, touch),
        "follow_through": (touch, done),
    }.items():
        for boundary, frame in zip(("start", "end"), ends, strict=True):
            page.edit("set_boundary", phase=phase, boundary=boundary, frame=frame)
    page.edit("set_contact", state="marked", frame=touch)
    page.edit("set_deepest_knee_bend", frame=deep)
    for joint, x, y in (("hip", 0.45, 0.4), ("knee", 0.55, 0.6), ("ankle", 0.45, 0.8)):
        click = {"x": x * width + shift, "y": y * height, "width": width, "height": height}
        page.edit(
            "click",
            frame=deep,
            landmark=f"right_{joint}",
            uncertainty_px=3,
            stage=click,
            view=view,
        )
    boxed: list[int] = state["suggested_frames"] if performer else []
    for frame in boxed:
        page.edit(
            "drag_performer",
            frame=frame,
            handle="new",
            uncertainty_px=2,
            view=view,
            stage={"width": width, "height": height},
            **{"from": {"x": 0.3 * width + shift, "y": 0.2 * height}},
            to={"x": 0.6 * width + shift, "y": 0.9 * height},
        )
        for question in ("occluded", "truncated", "overlapped"):
            page.edit("answer_performer", frame=frame, question=question, value=False)
    after = page.state()
    need(not after["problems"], f"the page lists problems: {after['problems'][:3]}")
    need(any(a["degrees"] is not None for a in after["angles"]), "three points gave no angle")
    return page.post("export")["exported"]


def walk(value: Any, key: str = "") -> list[tuple[str, Any]]:
    """Every (key, value) of a JSON document that is not itself a container."""
    if isinstance(value, dict):
        return [pair for k, v in cast(Json, value).items() for pair in walk(v, k)]
    if isinstance(value, list):
        return [pair for v in cast(list[Any], value) for pair in walk(v, key)]
    return [(key, value)]


def mentions(folder: Path, words: Sequence[str]) -> list[str]:
    """Files under ``folder`` whose name or content holds one of the words."""
    found: list[str] = []
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        content = path.read_bytes() if path.is_file() else b""
        if any(w in name or w.encode() in content for w in words):
            found.append(name)
    return found


def combine_check_evaluate(r: Rehearsal, parts: list[Path], clips: list[str]) -> tuple[Json, Json]:
    """Steps 15 and 16 of the guide into the pilot's folder: (inventory, report)."""
    pilot, report = r.work / "pilot.json", r.work / "report.json"
    ran = r.tool("dataset", "combine", *parts, "--out", pilot)
    need(ran.returncode == 0, f"combine: {said(ran)}")
    check = r.tool("dataset", "check", pilot)
    need(check.returncode == 0, f"check: {said(check)}")
    given = [a for c in clips for a in ("--clip", f"{c}={VIDEO[c]}")]
    out = r.work / "predictions"
    ran = r.run(r.script("predict_clips", pilot, *given, "--out", out, "--i-have-rights"))
    need(ran.returncode == 0, f"predict: {said(ran)}")
    ran = r.tool("dataset", "evaluate", pilot, "--predictions", out, "--out", report)
    need(ran.returncode == 0, f"evaluate: {said(ran)}")
    return json.loads(check.stdout), read(report)


# -- the steps ------------------------------------------------------------------------------------
def step_1(r: Rehearsal) -> str:
    with r.page("pilot-01", "annotator-a") as page:
        state = page.state()
        clip = state["clip"]
        status, picture = page.request("frames/0")
        need(status == 200 and picture[:2] == b"\xff\xd8", "frames/0 is no JPEG")
        need(state["item"]["fixture_id"] == "pilot-01", "another item")
        need(state["draft"]["performer"] == {} and state["draft"]["note"] == "", "not a new draft")
        r.seen["pilot-01"] = state
    return (
        f"{len(clip['frames'])} frames {clip['width']}x{clip['height']}, "
        f"{len(state['suggested_frames'])} suggested; consent prompt not asked (drawn clip)"
    )


def step_2(r: Rehearsal) -> str:
    for clip in ("pilot-01", "pilot-02"):
        with r.page(clip, "annotator-a") as page:
            status, content = page.request("export", {})
            need(status == 422, f"an empty draft was exported: HTTP {status} {content[:80]!r}")
            r.exports[clip, "annotator-a"] = label(page)
        record, manifest = r.export_files(clip, "annotator-a")
        need(record.is_file() and manifest.is_file(), f"export files of {clip} are not where said")
    with r.page("pilot-01", "annotator-a", "--resume") as page:
        page.edit("set_note", text="A-ONLY-MARKER")
        again = page.post("export")["exported"]
        need(again["version"] == 2 and again["new"], f"a change did not make v2: {again}")
        same = page.post("export")["exported"]
        need(same["version"] == 2 and not same["new"], f"no change made another version: {same}")
    need(r.export_files("pilot-01", "annotator-a")[1].is_file(), "v1 was not kept")
    return "empty export 422; two clips exported at the guide's paths; v2 on change, v1 kept"


def step_3(r: Rehearsal) -> str:
    suggested = r.seen["pilot-01"]["suggested_frames"]
    for clip, late in (("pilot-01", 0), ("pilot-02", 10)):
        with r.page(clip, "annotator-b") as page:
            state = page.state()
            text = json.dumps(state)
            need("A-ONLY-MARKER" not in text and "annotator-a" not in text, "A's work in B's state")
            draft = state["draft"]
            need(draft["annotator"] == "annotator-b" and not draft["performer"], "not B's own")
            need(not draft["points"] and draft["action"] == "not_stated", "not empty")
            if clip == "pilot-01":
                need(state["suggested_frames"] == suggested, "other suggested frames for B")
            r.exports[clip, "annotator-b"] = label(page, late=late, shift=2)
    ran = r.run(r.prepare_command("pilot-01", "annotator-a", "--prepare-only"))
    need(ran.returncode == 0, f"second prepare: {said(ran)}")
    return (
        "B's state holds nothing of A's, same suggested frames; both exported. The guide's B "
        "command shares A's folder: B could still browse it (rule by procedure only)"
    )


def step_4(r: Rehearsal) -> str:
    out = r.work / "compare"
    a1, b1 = ("annotator-a", 2), ("annotator-b", 1)
    agreed = r.compare("pilot-01", a1, b1, out)
    need(agreed.returncode == 0, f"pilot-01: exit {agreed.returncode} {said(agreed)}")
    need(not list(out.glob("*.disputed.*")), "an agreeing clip made disputed files")
    kept = sorted(p.name for p in out.glob("pilot-01.*.agreed.dataset.json"))
    need(
        kept
        == [
            "pilot-01.annotator-a.v2.agreed.dataset.json",
            "pilot-01.annotator-b.v1.agreed.dataset.json",
        ],
        f"agreed files: {kept}",
    )
    other = r.compare("pilot-02", ("annotator-a", 1), b1, out)
    need(other.returncode == 1, f"pilot-02: exit {other.returncode} {said(other)}")
    files = sorted(p.name for p in out.glob("pilot-02.*.disputed.dataset.json"))
    need(len(files) == 2, f"disputed files: {files}")
    need(not list(out.glob("pilot-02.*.agreed.*")), "a disputed clip made agreed files")
    old = r.compare("pilot-01", ("annotator-a", 1), b1, r.aside / "old")
    need(old.returncode == 2 and "newer_export_exists" in old.stderr, f"v1: {said(old)}")
    return "exit 0 with two agreed files / exit 1 with two disputed / old version exit 2"


def step_4b(r: Rehearsal) -> str:
    """Guide step 14: exit 1 also means insufficient_data, and step 15 needs a file for it."""
    with r.page("pilot-01", "annotator-c") as page:
        label(page, performer=False)
    out = r.aside / "insufficient"
    ran = r.compare("pilot-01", ("annotator-a", 2), ("annotator-c", 1), out)
    need(ran.returncode == 1 and "insufficient_data" in ran.stdout, f"{said(ran)}")
    found = sorted(path.name for path in out.glob("*.disputed.dataset.json"))
    need(
        found
        == [
            "pilot-01.annotator-a.v2.disputed.dataset.json",
            "pilot-01.annotator-c.v1.disputed.dataset.json",
        ],
        f"not both as disputed: {found}",
    )
    items = [read(out / name)["items"] for name in found]
    need(all(i["annotation"]["status"] == "disputed" for one in items for i in one), "status")
    return "exit 1 and both labels written as disputed: not compared is not agreed"


def step_5(r: Rehearsal) -> str:
    out = r.work / "compare"
    a = out / "pilot-01.annotator-a.v2.agreed.dataset.json"
    b = out / "pilot-02.annotator-a.v1.disputed.dataset.json"
    pilot = r.work / "pilot.json"
    ran = r.tool("dataset", "combine", a, b, "--out", pilot)
    need(ran.returncode == 0, f"combine: {said(ran)}")
    check = r.tool("dataset", "check", pilot)
    need(check.returncode == 0, f"check: {said(check)}")
    found = json.loads(check.stdout)
    r.seen["check"] = found
    need(found["items"] == 2, f"items {found['items']}")
    need(found["by_status"] == {"disputed": 1, "human": 1}, f"by_status {found['by_status']}")
    before = pilot.read_bytes()
    again = r.tool("dataset", "combine", a, "--out", pilot)
    need(again.returncode == 2 and pilot.read_bytes() == before, "combine replaced a file")
    two = out / "pilot-01.annotator-b.v1.agreed.dataset.json"
    both = r.tool("dataset", "combine", a, two, "--out", r.aside / "both.json")
    need(both.returncode == 2, "two labels of one clip were combined")
    v1 = r.export_files("pilot-01", "annotator-a", 1)[1]
    old = r.tool("dataset", "combine", v1, "--out", r.aside / "v1.json")
    need(old.returncode == 2 and "newer_export_exists" in old.stderr, "an old version combined")
    return "items 2, by_status disputed 1 human 1; replace, double clip and old version refused"


def step_5b(r: Rehearsal) -> str:
    """Guide step 14: comparing again takes the disputed files of the last time away."""
    out = r.aside / "stale"
    with r.page("pilot-01", "annotator-d") as page:
        label(page, side="left")
    a = ("annotator-a", 2)
    first = r.compare("pilot-01", a, ("annotator-d", 1), out)
    need(first.returncode == 1, f"no dispute: {said(first)}")
    need(len(list(out.glob("*.disputed.dataset.json"))) == 2, "no disputed files to replace")
    with r.page("pilot-01", "annotator-d", "--resume") as page:
        page.edit("set_kicking_side", value="right")
        need(page.post("export")["exported"]["version"] == 2, "no v2")
    second = r.compare("pilot-01", a, ("annotator-d", 2), out)
    need(second.returncode == 0, f"v2 still disputed: {said(second)}")
    left = [path.name for path in out.glob("*.disputed.dataset.json")]
    need(not left, f"the two agree now, but step 15 still finds {left}")
    kept = sorted(path.name for path in out.glob("*.agreed.dataset.json"))
    need(len(kept) == 2, f"agreed files: {kept}")
    return "after the two agree, no disputed file of the earlier comparison is left"


def step_6(r: Rehearsal) -> str:
    out = r.work / "predictions"
    given = [a for c in ("pilot-01", "pilot-02") for a in ("--clip", f"{c}={VIDEO[c]}")]
    ran = r.run(
        r.script("predict_clips", r.work / "pilot.json", *given, "--out", out, "--i-have-rights")
    )
    need(ran.returncode == 0, f"predict: {said(ran)}")
    listed = read(out / "predictions.json")["entries"]
    need(sorted(e["fixture_id"] for e in listed) == ["pilot-01", "pilot-02"], f"list: {listed}")
    pairs = [p for e in listed for p in walk(read(out / e["result_file"]))]
    contact = sorted({f"{k}={v}" for k, v in pairs if "contact" in k.lower()})
    ends = sorted({str(v) for k, v in pairs if k == "end_event"})
    need(not any(v == "user_contact_mark" for _, v in pairs), "a user's mark reached the engine")
    labelled = read(r.work / "pilot.json")["items"]
    need(all(i["annotation"]["reference"]["contact_ms"] for i in labelled), "no contact in labels")
    return (
        f"2 answers, offline container; end_event in results {ends} (no person in a drawn clip, so "
        f"peak_ankle_speed is NOT observable here: phases.py:414 and test_motion_phases.py:54); "
        f"contact fields {contact or 'none'}; predict_clips.py:157-159 passes no --contact"
    )


def step_7(r: Rehearsal) -> str:
    report = r.work / "report.json"
    ran = r.tool(
        "dataset",
        "evaluate",
        r.work / "pilot.json",
        "--predictions",
        r.work / "predictions",
        "--out",
        report,
    )
    need(ran.returncode == 0, f"evaluate: {said(ran)}")
    found = read(report)
    r.seen["report"] = found
    practice = found["practice"]
    alone = [r_ for r_ in found["review"] if r_["code"] == "not_confirmed_by_a_second_person"]
    need(not alone, f"the scored labels are those of one person: {alone}")
    need(practice["labelled_items"] == 1, f"practice items {practice['labelled_items']}")
    need(found["excluded"] == [{"fixture_id": "pilot-02", "reason": "disputed"}], "excluded")
    for part in ("human", "coach", "synthetic", "composed"):
        need(found[part]["labelled_items"] == 0 and "all" not in found[part], f"{part} not empty")
        need(found[part]["status"] == "NOT EVALUATED", f"{part} evaluated")
    every = practice["all"]
    need(every["samples"]["subject"]["sources_in_dataset"] == 2, "the disputed clip is not counted")
    need(every["samples"]["subject"]["sources_labelled"] == 1, "the disputed clip is scored")
    need("fewer than 20" in (every["note"] or ""), f"note {every['note']}")
    need(every["angle_error_degrees"]["few_sources"] is True, "no few_sources")
    need("coverage" in every["subject"], "no coverage")
    subject = every["subject"]
    return (
        f"practice {practice['status']}, subject {subject['status']} {subject['outcomes']}, "
        "disputed counted in sources_in_dataset and excluded; other parts empty"
    )


def step_8(r: Rehearsal) -> str:
    check, report = r.seen["check"], r.seen["report"]
    subject = "practice.all.subject."
    wanted = {
        "check": [
            "licensed_or_owned_video",
            "video_shot_groups",
            "independent_sources",
            "video_labelled_by_people",
            "items_with_performer_marks.real",
            "video_coach_reviewed",
            "by_status.disputed",
        ],
        "report": [
            "evaluation_method",
            "practice.predicted_by",
            *(
                f"practice.all.samples.{g}.sources_eligible"
                for g in ("angles", "phases", "kicking_side", "subject")
            ),
            *(
                f"practice.all.angle_error_degrees.{k}"
                for k in ("mae", "median", "p90", "p95", "max", "count")
            ),
            *(
                f"practice.all.{k}"
                for k in [
                    "false_acceptance",
                    "false_rejection",
                    "phase_boundary_error_ms.mae",
                    "phases_missed",
                    "kicking_side.wrong",
                    "kicking_side.unknown",
                    "kicking_side.given_by_user",
                    "phase_boundaries_from_user_mark",
                    "observations_unknown",
                    "pose_coverage",
                ]
            ),
            *(
                f"{subject}coverage.{k}"
                for k in [
                    "end_to_end_subject_coverage",
                    "frame_match_coverage",
                    "judgement_coverage",
                    "missing_prediction",
                    "conditional_subject_coverage",
                ]
            ),
            *(
                f"{subject}frames.{k}"
                for k in [
                    "correct_subject_tracking",
                    "wrong_subject_tracking",
                    "wrong_subject_accepted",
                    "correct_subject_rejected",
                    "lost_tracking",
                    "abstention",
                    "undecided",
                ]
            ),
            f"{subject}clips.clips_any_wrong",
            f"{subject}clips.subject_switches",
            f"{subject}sources.sources_any_wrong",
            "practice.by_fps",
            "practice.by_orientation",
            "practice.by_condition",
        ],
    }
    missing: list[str] = []
    for source, names in wanted.items():
        for name in names:
            held: Any = check if source == "check" else report
            for part in name.split("."):
                if not isinstance(held, dict) or part not in held:
                    missing.append(f"{source}:{name}")
                    break
                held = cast(Json, held)[part]
    rows = [p for f in (r.work / "compare").glob("*.comparison.json") for p in walk(read(f))]
    need(any(k == "difference" for k, _ in rows), "no 'difference' in *.comparison.json")
    need(not missing, f"missing: {missing}")
    return f"{sum(map(len, wanted.values()))} fields and 'difference' exist (read in practice part)"


def step_9(r: Rehearsal) -> str:
    gone = ("pilot-02", hashlib.sha256(VIDEO["pilot-02"].read_bytes()).hexdigest())
    before = mentions(r.work, gone)
    places = ("labels/pilot-02", "compare/pilot-02", "pilot.json", "predictions/", "report.json")
    need(all(any(m.startswith(p) for m in before) for p in places), f"check is blind: {before}")
    shutil.copyfile(r.work / "pilot.json", r.aside / "two-clips.json")
    shutil.rmtree(r.work / "labels" / "pilot-02")  # guide item 2
    for path in (r.work / "compare").glob("*pilot-02*"):  # item 3
        path.unlink()
    (r.work / "pilot.json").unlink()  # item 4
    shutil.rmtree(r.work / "predictions")
    (r.work / "report.json").unlink()
    left = mentions(r.work, gone)
    need(not left, f"after the guide's list, still mentioned in {left}")
    part = r.work / "compare" / "pilot-01.annotator-a.v2.agreed.dataset.json"
    check, report = combine_check_evaluate(r, [part], ["pilot-01"])
    need(check["items"] == 1 and report["practice"]["labelled_items"] == 1, "rest not evaluated")
    left = mentions(r.work, gone)
    need(not left, f"mentioned again after step 15: {left}")
    return (
        f"{len(before)} paths mentioned it before, 0 after items 2-4 and after evaluating again. "
        "Items 1,5-8 (original, TEMP, cloud, thumbnails, recycle bin) NOT RUN"
    )


def step_10a(r: Rehearsal) -> str:
    acked: list[int] = []
    with r.page("pilot-01", "annotator-k") as page:

        def write() -> None:
            with contextlib.suppress(Exception):  # until the server is gone
                for n in range(100_000):
                    page.edit("set_note", text=str(n))
                    acked.append(n)

        writer = threading.Thread(target=write, daemon=True)
        writer.start()
        end = time.monotonic() + 60
        while len(acked) < 25:
            need(time.monotonic() < end and writer.is_alive(), f"only {len(acked)} edits")
            time.sleep(0.001)
        r.kill(page.process)
        writer.join(60)
    folder = r.work / "labels" / "pilot-01" / "annotator-k"
    note = int(read(folder / "draft.json")["note"])
    need(note >= acked[-1], f"acknowledged edit {acked[-1]} lost, draft holds {note}")
    refused = r.run(r.prepare_command("pilot-01", "annotator-k"))
    need(refused.returncode != 0 and "--resume" in said(refused), f"no --resume: {said(refused)}")
    with r.page("pilot-01", "annotator-k", "--resume") as page:
        need(page.state()["draft"]["note"] == str(note), "resume shows another draft")
    others = sorted(p.name for p in folder.iterdir() if p.name != "draft.json")
    return (
        f"killed during edits: last acked edit {acked[-1]}, draft holds {note}; "
        f"refused without --resume, resumed; other files beside draft: {others or 'none'}"
    )


def step_10b(r: Rehearsal) -> str:
    command = r.prepare_command("pilot-03", "annotator-a", "--prepare-only")
    clip = r.work / "labels" / "pilot-03" / "clip"
    partial = clip.with_name("clip.partial")

    def copies() -> int:  # names only: the folders themselves are not opened
        return sum(n.startswith("arty-") for n in os.listdir(r.tmp))

    had = copies()
    r.kill_when(r.start(command), lambda: bool(r.containers()), "the decoding container ran")
    running = r.remove_containers()
    need(not clip.exists(), "a clip folder exists after a kill during decoding")
    first = copies() - had
    how = "during decoding"
    try:
        r.kill_when(r.start(command), partial.exists, "clip.partial appeared")
        r.remove_containers()
        need(not clip.exists() or (clip / "item.json").is_file(), "half a clip was accepted")
        how += " and while taking the clip over" if partial.exists() else " (second kill too late)"
    except NotRun:
        how += " (the second window was missed)"
    shutil.rmtree(clip, ignore_errors=True)
    ran = r.run(command)
    need(ran.returncode == 0, f"the next run fails: {said(ran)}")
    need(clip.is_dir() and not partial.exists(), "no clip, or a partial stayed")
    facts = read(clip / "facts.json")
    need(len(list((clip / "frames").iterdir())) == len(facts["frames"]), "frames are missing")
    need(copies() > had, "no work copy was left behind, the guide says one is")
    return (
        f"killed {how}: no half clip, next run made {len(facts['frames'])} frames. The kill left "
        f"{first} work copy of the video in TEMP ({running} container still running); the next run "
        f"did not remove it: {copies() - had} left (prepare_annotation.py:292-299: agent session "
        "never removes; a person's run only those older than 24 h)"
    )


def step_10c(r: Rehearsal) -> str:
    out = r.aside / "killed-predictions"
    given = [a for c in ("pilot-01", "pilot-02") for a in ("--clip", f"{c}={VIDEO[c]}")]
    manifest = r.aside / "two-clips.json"
    command = r.script("predict_clips", manifest, *given, "--out", out, "--i-have-rights")
    r.kill_when(
        r.start(command),
        lambda: any("out-pilot-02" in mounts for _, mounts in r.containers()),
        "the second clip was being analysed",
    )
    running = r.remove_containers()
    need(not out.exists(), "--out exists after a kill during the second clip")
    broken = r.aside / "half-list"
    shutil.copytree(r.work / "predictions", broken)
    (broken / "pilot-01.json").unlink()
    ran = r.tool("dataset", "evaluate", r.work / "pilot.json", "--predictions", broken)
    need(ran.returncode == 2 and "prediction_files" in ran.stderr, f"half list: {said(ran)}")
    return (
        f"killed during clip 2: no --out ({running} container outlived the script); a list whose "
        "result file is missing is refused. A kill inside the final copytree was not timed"
    )


def step_10d(r: Rehearsal) -> str:
    pilot, out = r.work / "pilot.json", r.aside / "earlier-report.json"
    good = (pilot, "--predictions", r.work / "predictions", "--out", out)
    refusals: dict[str, tuple[str | Path, ...]] = {
        "half list": (pilot, "--predictions", r.aside / "half-list", "--out", out),
        "no --predictions": (pilot, "--out", out),
        "no manifest there": (r.aside / "none.json", *good[1:]),
        "two manifests": (pilot, *good),
    }
    survived: list[str] = []
    for name, arguments in refusals.items():
        need(r.tool("dataset", "evaluate", *good).returncode == 0, "no earlier report")
        ran = r.tool("dataset", "evaluate", *arguments)
        need(ran.returncode == 2, f"{name}: exit {ran.returncode}")
        if out.exists():
            survived.append(name)
    out.write_text('{"mine": 1}', encoding="utf-8")
    r.tool("dataset", "evaluate", *good)
    need(out.read_text(encoding="utf-8") == '{"mine": 1}', "a file that is no report was replaced")
    need(not survived, f"the earlier report survives a refused run: {survived}")
    return f"gone after {len(refusals)} kinds of refusal; a foreign file at --out stays"


def step_11(r: Rehearsal) -> str:
    nowhere = r.root / "nowhere"
    private, drawn = nowhere / "arty-private", VIDEO["pilot-01"]
    notes = nowhere / ".annotations"
    ask = ("--annotator", "annotator-a")
    mine = (*ask, "--fixture-id", "pilot-01", "--sport", "football", "--prepare-only")
    tried = {
        "check": r.tool("dataset", "check", private / "pilot.json"),
        "combine": r.tool("dataset", "combine", notes / "a.json", "--out", nowhere / "c.json"),
        "compare": r.tool(
            "annotation.compare",
            notes / "a.json",
            notes / "b.json",
            *LIMITS,
            "--out",
            nowhere / "compare",
        ),
        "evaluate": r.tool(
            "dataset",
            "evaluate",
            nowhere / "Arty-Private - Copy" / "p.json",
            "--predictions",
            nowhere / "p",
        ),
        "prepare": r.run(r.script("prepare_annotation", private / "one.mp4", *ask)),
        "work-dir": r.run(
            r.script("prepare_annotation", drawn, *mine, "--work-dir", nowhere / "arty-annotate-x")
        ),
        "no work-dir": r.run(r.script("prepare_annotation", drawn, *mine)),
        "predict": r.run(
            r.script(
                "predict_clips",
                private / "pilot.json",
                "--out",
                nowhere / "arty-predict-x",
                "--i-have-rights",
            )
        ),
    }
    let = [n for n, ran in tried.items() if not ran.returncode or AGENT_REFUSAL not in said(ran)]
    need(not let, f"not refused as an agent: {[(n, said(tried[n])) for n in let]}")
    need(not nowhere.exists(), "a refused command made a folder")
    return f"{len(tried)} commands refused for the agent session, nothing made"


STEPS: list[tuple[str, Callable[[Rehearsal], str]]] = [
    ("1 prepare a clip", step_1),
    ("2 A labels and exports", step_2),
    ("3 B opens, labels, exports", step_3),
    ("4 compare agree / differ", step_4),
    ("4b compare insufficient_data", step_4b),
    ("5 combine and check", step_5),
    ("5b stale disputed file", step_5b),
    ("6 predict offline", step_6),
    ("7 evaluate", step_7),
    ("8 template fields", step_8),
    ("9 withdrawal of one clip", step_9),
    ("10a server killed", step_10a),
    ("10b prepare killed", step_10b),
    ("10c predict killed", step_10c),
    ("10d earlier report", step_10d),
    ("11 agent session refused", step_11),
]


def main() -> int:
    absent = [str(p.name) for p in VIDEO.values() if not p.is_file()]
    if absent or not (ROOT / "models" / "pose" / "pose_landmarker_lite.task").is_file():
        print(f"NOT RUN everything: drawn videos or model missing {absent}")
        return 2
    root = Path(tempfile.mkdtemp(prefix="pr-"))
    r = Rehearsal(root)
    try:
        for name, body in STEPS:
            r.step(name, lambda body=body: body(r))
    finally:
        for process in r.processes:
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                r.kill(process)
        r.remove_containers()
        shutil.rmtree(root, ignore_errors=True)
        print(f"temporary folder removed: {not root.exists()}")
    counts = {v: sum(x == v for x, _ in r.results) for v in ("PASS", "FAIL", "NOT RUN")}
    print(counts)
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
