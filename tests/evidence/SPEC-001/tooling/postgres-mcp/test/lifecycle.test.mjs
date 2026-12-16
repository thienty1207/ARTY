// node --test test/   (no dependencies; Docker and the process table are faked)
import test from "node:test";
import assert from "node:assert/strict";
import {
  LABELS, canonicalProjectRoot, containerListFormat, decideOrphans, isInside, parseContainerList,
  projectId, reapOrphans, secretFile, validateServerName,
} from "../lib.mjs";

const PROJECT_A = "aaaaaaaaaaaaaaaa";
const PROJECT_B = "bbbbbbbbbbbbbbbb";
const SERVER = "postgres-demo-dev";
const line = (id, { project = PROJECT_A, server = SERVER, pid = "4242", start = "133800000000000000" } = {}) =>
  [id, `pgmcp-${id}`, project, server, pid, start].join("\t");
const ID1 = "1".repeat(12);
const ID2 = "2".repeat(12);

/** A fake Docker that, like the real CLI, drops --format when --quiet/-q is present. */
function fakeDocker(listing, { psStatus = 0, rmStatus = 0 } = {}) {
  const calls = [];
  const docker = (args) => {
    calls.push(args);
    if (args[0] === "ps") {
      const quiet = args.includes("-q") || args.includes("--quiet");
      const out = quiet ? listing.split("\n").map((l) => l.split("\t")[0]).join("\n") : listing;
      return { status: psStatus, stdout: out, stderr: quiet ? "WARNING: Ignoring custom format" : "" };
    }
    return { status: rmStatus, stdout: "", stderr: "" };
  };
  return { docker, calls, removed: () => calls.filter((c) => c[0] === "rm").map((c) => c[2]) };
}
const reap = (listing, probe, options = {}) => {
  const f = fakeDocker(listing, options);
  const result = reapOrphans({ docker: f.docker, launcherStart: probe, project: PROJECT_A, server: SERVER, selfPid: 1, log: () => {} });
  return { ...f, result };
};

// ---------------------------------------------------------------- lifecycle (cases 1-16)
test("1 a live launcher's container is never removed", () => {
  const r = reap(line(ID1), () => "133800000000000000");
  assert.deepEqual(r.removed(), []);
});
test("2 a container whose launcher process ended is removed", () => {
  assert.deepEqual(reap(line(ID1), () => null).removed(), [ID1]);
});
test("3 a pid that does not exist is the same as an ended launcher", () => {
  assert.deepEqual(reap(line(ID1, { pid: "999999" }), () => null).removed(), [ID1]);
});
test("4 a missing pid label is not evidence of an orphan", () => {
  assert.deepEqual(reap(line(ID1, { pid: "" }), () => null).removed(), []);
});
test("5 a non-numeric pid label is not evidence of an orphan", () => {
  assert.deepEqual(reap(line(ID1, { pid: "abc" }), () => null).removed(), []);
  assert.deepEqual(reap(line(ID1, { pid: "-5" }), () => null).removed(), []);
  assert.deepEqual(reap(line(ID1, { pid: "0" }), () => null).removed(), []);
});
test("6 empty docker output removes nothing", () => {
  const r = reap("", () => null);
  assert.deepEqual(r.removed(), []);
  assert.equal(r.result.removed.length, 0);
});
test("7 a failing docker ps removes nothing, even if it printed rows", () => {
  const r = reap(line(ID1), () => null, { psStatus: 1 });
  assert.deepEqual(r.removed(), []);
  assert.equal(r.result.skipped, "docker ps failed");
});
test("8 malformed output is ignored, never guessed at", () => {
  const junk = ["just-an-id", `${ID1}\tonly\ttwo`, `${ID1}\tn\tnot-a-project\t${SERVER}\t1\t2`, `${ID1}\tn\t${PROJECT_A}\tpostgres-x-prod\t1\t2`].join("\n");
  const r = reap(junk, () => null);
  assert.deepEqual(r.removed(), []);
  assert.equal(r.result.malformed.length, 4);
});
test("9 a container of another server is kept", () => {
  assert.deepEqual(reap(line(ID1, { server: "postgres-other-dev" }), () => null).removed(), []);
});
test("10 another project's container with the same server name is kept", () => {
  assert.deepEqual(reap(line(ID1, { project: PROJECT_B }), () => null).removed(), []);
});
test("11 two launchers of one project at the same time keep each other alive", () => {
  const listing = [line(ID1, { pid: "100", start: "111" }), line(ID2, { pid: "200", start: "222" })].join("\n");
  const probe = (pid) => ({ 100: "111", 200: "222" })[pid];
  assert.deepEqual(reap(listing, probe).removed(), []);
});
test("12 launchers of two different projects never touch each other", () => {
  const listing = [line(ID1, { project: PROJECT_A }), line(ID2, { project: PROJECT_B })].join("\n");
  assert.deepEqual(reap(listing, () => null).removed(), [ID1]); // only A's own orphan, never B's
});
test("13 when one launcher has exited only its container is removed", () => {
  const listing = [line(ID1, { pid: "100", start: "111" }), line(ID2, { pid: "200", start: "222" })].join("\n");
  const probe = (pid) => (pid === 100 ? null : "222");
  assert.deepEqual(reap(listing, probe).removed(), [ID1]);
});
test("14 an unknown launcher state keeps the container", () => {
  assert.deepEqual(reap(line(ID1), () => undefined).removed(), []);
  assert.deepEqual(reap(line(ID1), () => { throw new Error("access denied"); }).removed(), []);
});
test("15 a reused pid (different start stamp) is an orphan; an identical stamp is alive", () => {
  assert.deepEqual(reap(line(ID1, { start: "111" }), () => "999").removed(), [ID1]);
  assert.deepEqual(reap(line(ID1, { start: "111" }), () => "111").removed(), []);
});
test("16 a docker rm failure is reported as kept, not as removed", () => {
  const r = reap(line(ID1), () => null, { rmStatus: 1 });
  assert.equal(r.result.removed.length, 0);
  assert.ok(r.result.kept.some((k) => k.id === ID1 && k.reason === "docker rm failed"));
});

test("regression: docker ps is never called with --quiet, which makes Docker ignore --format", () => {
  const r = reap(line(ID1), () => "133800000000000000");
  const ps = r.calls.find((c) => c[0] === "ps");
  assert.ok(!ps.includes("-q") && !ps.includes("--quiet"));
  assert.ok(ps.includes(containerListFormat()));
  assert.equal(r.result.kept.length, 1);
});
test("regression: the pre-fix behaviour would have removed a live container", () => {
  // What the old launcher did: -q plus --format, so the line is only an id and pid is undefined.
  const f = fakeDocker(line(ID1), {});
  const out = f.docker(["ps", "-q", "--format", containerListFormat()]).stdout;
  const [id, pid] = out.split(" ");
  const oldSaysOrphan = id && !(Number(pid) > 0);
  assert.equal(oldSaysOrphan, true, "the old rule treats a live container as an orphan");
  assert.equal(parseContainerList(out).rows.length, 0, "the strict parser refuses that output");
});
test("decideOrphans never removes the launcher's own container", () => {
  const { rows } = parseContainerList(line(ID1, { pid: "77" }));
  const d = decideOrphans({ rows, project: PROJECT_A, server: SERVER, selfPid: 77, launcherStart: () => null });
  assert.deepEqual(d.remove, []);
});
test("labels are the documented names", () => {
  assert.equal(LABELS.project, "claude-mcp-project");
});

// ---------------------------------------------------------------- project identity
const win = { platform: "win32", realpath: (p) => p };
test("same project in different spellings has one id", () => {
  const spellings = ["D:/Working/ARTY", "d:\\Working\\ARTY", "D:\\Working\\ARTY\\", "d:/working/arty/"];
  assert.equal(new Set(spellings.map((s) => projectId(s, win))).size, 1);
});
test("two projects with the same folder name in different places have different ids", () => {
  assert.notEqual(projectId("D:/Work/app", win), projectId("E:/Other/app", win));
});
test("a junction resolves to its target before hashing", () => {
  const realpath = (p) => (p.toLowerCase().includes("link") ? "D:\\Real\\proj" : p);
  assert.equal(projectId("D:/link/proj", { platform: "win32", realpath }), projectId("D:/Real/proj", { platform: "win32", realpath }));
});
test("a relative root is refused", () => {
  assert.throws(() => canonicalProjectRoot("some/relative", win), /absolute/);
});
test("isInside accepts the root and subfolders, rejects siblings and look-alike prefixes", () => {
  assert.ok(isInside("D:/Working/ARTY", "d:/working/arty", win));
  assert.ok(isInside("D:/Working/ARTY/backend/app", "D:/Working/ARTY", win));
  assert.ok(!isInside("D:/Working/ARTY2", "D:/Working/ARTY", win));
  assert.ok(!isInside("D:/Working", "D:/Working/ARTY", win));
});
test("credential files of two projects registering the same server name never share a path", () => {
  const base = "C:/secrets";
  assert.notEqual(secretFile(PROJECT_A, SERVER, base), secretFile(PROJECT_B, SERVER, base));
  assert.throws(() => secretFile("../../evil", SERVER, base), /invalid project id/);
});
test("server names: development/test only, production words refused", () => {
  assert.equal(validateServerName("postgres-arty-dev"), null);
  assert.equal(validateServerName("postgres-arty-test"), null);
  for (const bad of ["postgres-arty-prod", "postgres-live-dev", "postgres-staging-dev", "arty-dev", "", undefined]) {
    assert.notEqual(validateServerName(bad), null, String(bad));
  }
});
