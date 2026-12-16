// Endpoint identity at launch, and registration as one transaction. Fake docker and fake claude: no Docker,
// no real credential, no PostgreSQL. Synthetic values only.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, realpathSync, rmSync, renameSync, copyFileSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { EndpointError, describeUri, metadataProblem, passwordOf, projectId, secretFile, metaFile, verifyEndpoint } from "../lib.mjs";
import { register } from "../register.mjs";

const work = realpathSync.native(mkdtempSync(join(tmpdir(), "pgmcp-ei-")));
test.after(() => rmSync(work, { recursive: true, force: true }));
const ROOT = join(work, "proj");
mkdirSync(ROOT, { recursive: true });
const PASSWORD = "p@ss/w:rd#1 %41 &?=";
const URI = `postgresql://dev:${encodeURIComponent(PASSWORD)}@127.0.0.1:25999/appdb`;
const endpoint = describeUri(URI);

/** A docker that behaves like one running compose container, and records what it was asked. */
function fakeDocker(overrides = {}) {
  const calls = [];
  const state = { rows: [["abc123def4567890", "running", "Up 2 minutes (healthy)", ROOT]], ports: "127.0.0.1:25999", psql: "appdb|dev|18.7", ...overrides };
  const docker = (args, options = {}) => {
    calls.push({ args, env: options.env });
    const sub = args[0];
    if (state.down) return { status: 1, stdout: "", stderr: "daemon not running" };
    if (sub === "ps") return { status: 0, stdout: state.rows.map((r) => r.join("\t")).join("\n"), stderr: "" };
    if (sub === "port") return { status: state.ports ? 0 : 1, stdout: state.ports ?? "", stderr: "" };
    if (sub === "exec") return state.psql ? { status: 0, stdout: state.psql, stderr: "" } : { status: 1, stdout: "", stderr: "password authentication failed" };
    return { status: 0, stdout: "", stderr: "" };
  };
  return { docker, calls };
}
const verify = (docker, extra = {}) => verifyEndpoint({ endpoint, password: passwordOf(URI), composeProject: "app", service: "db", nativeRoot: ROOT, docker, ...extra });
const code = (fn) => { try { fn(); } catch (e) { assert.ok(e instanceof EndpointError, String(e)); return e.code; } return "no error"; };

// ------------------------------------------------------------------ identity at launch
test("the right database passes, and is found by compose labels, not by a fixed container id", () => {
  const { docker, calls } = fakeDocker();
  const proof = verify(docker);
  assert.equal(proof.database, "appdb");
  assert.equal(proof.user, "dev");
  const ps = calls.find((c) => c.args[0] === "ps").args.join(" ");
  assert.match(ps, /label=com\.docker\.compose\.project=app/);
  assert.match(ps, /label=com\.docker\.compose\.service=db/);
});

test("a recreated service (new container id, same labels and folder) still passes", () => {
  const { docker } = fakeDocker({ rows: [["ffff00001111222233334444", "running", "Up 3 seconds (healthy)", ROOT]] });
  assert.equal(verify(docker).containerId, "ffff00001111");
});

test("the password reaches psql decoded (the URI holds it percent-encoded) and never on a command line", () => {
  const { docker, calls } = fakeDocker();
  verify(docker);
  const exec = calls.find((c) => c.args[0] === "exec");
  assert.equal(exec.env.PGPASSWORD, PASSWORD);
  assert.ok(!exec.args.join(" ").includes("p@ss"));
  assert.ok(!exec.args.join(" ").includes(encodeURIComponent(PASSWORD)));
});

test("not running: clear code, nothing else is tried", () => {
  const { docker, calls } = fakeDocker({ rows: [] });
  assert.equal(code(() => verify(docker)), "not-running");
  assert.ok(!calls.some((c) => c.args[0] === "exec"));
});
test("docker not answering is told apart from the database not running", () => {
  assert.equal(code(() => verify(fakeDocker({ down: true }).docker)), "docker");
});
test("two matching containers are ambiguous, not a coin flip", () => {
  const row = ["aaaa", "running", "Up (healthy)", ROOT];
  assert.equal(code(() => verify(fakeDocker({ rows: [row, ["bbbb", "running", "Up (healthy)", ROOT]] }).docker)), "ambiguous");
});
test("a container that is starting or unhealthy is not accepted", () => {
  assert.equal(code(() => verify(fakeDocker({ rows: [["a", "running", "Up 1 second (health: starting)", ROOT]] }).docker)), "unhealthy");
  assert.equal(code(() => verify(fakeDocker({ rows: [["a", "running", "Up 1 minute (unhealthy)", ROOT]] }).docker)), "unhealthy");
});
test("an endpoint that no longer belongs to the registered project folder is refused", () => {
  const other = join(work, "other");
  mkdirSync(other, { recursive: true });
  assert.equal(code(() => verify(fakeDocker({ rows: [["a", "running", "Up (healthy)", other]] }).docker)), "other-project");
});
test("wrong port", () => {
  assert.equal(code(() => verify(fakeDocker({ ports: "127.0.0.1:25000" }).docker)), "port");
});
test("wrong password", () => {
  assert.equal(code(() => verify(fakeDocker({ psql: null }).docker)), "credential");
});
test("wrong database, wrong user", () => {
  assert.equal(code(() => verify(fakeDocker({ psql: "other|dev|18.7" }).docker)), "identity");
  assert.equal(code(() => verify(fakeDocker({ psql: "appdb|root|18.7" }).docker)), "identity");
});
test("a non-local host is refused before docker is asked anything", () => {
  const { docker, calls } = fakeDocker();
  const remote = describeUri("postgresql://dev:x@db.example.com:5432/appdb");
  assert.equal(code(() => verifyEndpoint({ endpoint: remote, password: "x", composeProject: "app", service: "db", nativeRoot: ROOT, docker })), "host");
  assert.equal(calls.length, 0);
});
test("the Windows PostgreSQL port 5432 is never a fallback: a URI for 5432 is refused when the container does not publish it", () => {
  const win = describeUri("postgresql://dev:x@localhost:5432/appdb");
  const { docker } = fakeDocker({ ports: "127.0.0.1:25999" });
  assert.equal(code(() => verifyEndpoint({ endpoint: win, password: "x", composeProject: "app", service: "db", nativeRoot: ROOT, docker })), "port");
});
test("a missing compose identity is refused before docker is asked anything", () => {
  const { docker, calls } = fakeDocker();
  assert.equal(code(() => verifyEndpoint({ endpoint, password: "x", composeProject: undefined, service: "db", nativeRoot: ROOT, docker })), "metadata");
  assert.equal(calls.length, 0);
});

// ------------------------------------------------------------------ metadata
const meta = (over = {}) => ({ launcher: 2, projectId: "p1", name: "postgres-app-dev", endpoint: { ...endpoint }, compose: { project: "app", service: "db" }, ...over });
const check = (m) => metadataProblem(m, { id: "p1", name: "postgres-app-dev", endpoint });
test("consistent metadata has no problem", () => assert.equal(check(meta()), null));
test("metadata of another project, name, port, database, user or host is a problem", () => {
  assert.match(check(meta({ projectId: "p2" })), /another project/);
  assert.match(check(meta({ name: "postgres-x-dev" })), /another project or server/);
  for (const k of ["port", "database", "user", "host"]) {
    assert.match(check(meta({ endpoint: { ...endpoint, [k]: k === "port" ? 1 : "zzz" } })), new RegExp(`no longer matches.*${k}`));
  }
});
test("missing metadata, missing endpoint or missing compose identity", () => {
  assert.match(check(undefined), /unreadable/);
  assert.match(check(meta({ endpoint: undefined })), /no longer matches/);
  assert.match(check(meta({ compose: undefined })), /Compose project and service/);
});

// ------------------------------------------------------------------ registration as one transaction
const NAME = "postgres-ei-dev";
const base = join(work, "secrets");
const envFor = () => ({ ...process.env, CLAUDE_MCP_SECRETS_DIR: base, USERPROFILE: work, EI_URI: URI });
const opts = { name: NAME, projectRoot: ROOT, uriEnv: "EI_URI", composeProject: "app", service: "db" };
const id = projectId(ROOT);
const finalSecret = () => secretFile(id, NAME, base);
const finalMeta = () => metaFile(id, NAME, base);
const protectFake = (v) => `blob:${Buffer.from(v).toString("base64")}`;
const unprotectFake = (b) => Buffer.from(String(b).replace(/^blob:/, ""), "base64").toString("utf8");

/** A fake `claude`, and a ~/.claude.json it edits the way `claude mcp add/remove` would. */
function fakeClaude() {
  const file = join(work, ".claude.json");
  const read = () => (existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : { projects: {} });
  const write = (o) => writeFileSync(file, JSON.stringify(o));
  const key = ROOT.replaceAll("\\", "/");
  if (!existsSync(file)) write({ projects: {} });
  const calls = [];
  const claude = (args) => {
    calls.push(args.slice(0, 3).join(" "));
    const o = read();
    o.projects[key] ??= { mcpServers: {} };
    const servers = (o.projects[key].mcpServers ??= {});
    if (args[1] === "remove") { delete servers[args[4]]; write(o); return { ok: true, out: "" }; }
    if (args[1] === "add") { servers[args[4]] = { type: "stdio", command: args[6], args: args.slice(7) }; write(o); return { ok: true, out: "" }; }
    if (args[1] === "add-json") { servers[args[4]] = JSON.parse(args[5]); write(o); return { ok: true, out: "" }; }
    return { ok: false, out: "unknown" };
  };
  return { claude, read, key, calls };
}
const deps = (extra = {}) => ({ docker: fakeDocker().docker, dpapiProtect: protectFake, dpapiUnprotect: unprotectFake, ...extra });
const registeredNow = (fc) => fc.read().projects[fc.key]?.mcpServers?.[NAME];
const leftovers = () => (existsSync(join(base, id)) ? readdirSync(join(base, id)).filter((f) => f.includes(".tmp-")) : []);

test("a first registration writes credential, metadata and the MCP entry together", () => {
  const fc = fakeClaude();
  const r = register(opts, envFor(), deps({ claude: fc.claude }));
  assert.equal(r.registration, "added");
  assert.ok(existsSync(finalSecret()) && existsSync(finalMeta()) && registeredNow(fc));
  assert.equal(unprotectFake(readFileSync(finalSecret(), "ascii")), URI);
  assert.deepEqual(leftovers(), []);
});

test("a failure while writing the LAST file restores the old credential, metadata and registration", () => {
  const fc = fakeClaude();
  const before = { secret: readFileSync(finalSecret(), "ascii"), meta: readFileSync(finalMeta(), "utf8"), entry: JSON.stringify(registeredNow(fc)) };
  // change the credential so there is something to lose: new password, same endpoint
  const newUri = URI.replace(encodeURIComponent(PASSWORD), "another-synthetic");
  let renames = 0;
  const failingSecondRename = (from, to) => { renames += 1; if (renames === 2) throw Object.assign(new Error("disk full"), { code: "ENOSPC" }); return renameSync(from, to); };
  const fakeDocker2 = fakeDocker({}).docker;
  assert.throws(() => register({ ...opts, projectRoot: ROOT }, { ...envFor(), EI_URI: newUri },
    deps({ claude: fc.claude, docker: fakeDocker2, fs: { renameSync: failingSecondRename } })), /rolled back/);
  assert.equal(readFileSync(finalSecret(), "ascii"), before.secret, "credential restored");
  assert.equal(readFileSync(finalMeta(), "utf8"), before.meta, "metadata restored");
  assert.equal(JSON.stringify(registeredNow(fc)), before.entry, "registration unchanged");
  assert.deepEqual(leftovers(), []);
});

test("a registration that cannot be verified after writing is undone, including the MCP entry", () => {
  const fc = fakeClaude();
  const wrongClaude = (args) => { const r = fc.claude(args); if (args[1] === "add") { const o = fc.read(); o.projects[fc.key].mcpServers[NAME].args.push("--tampered"); writeFileSync(join(work, ".claude.json"), JSON.stringify(o)); } return r; };
  // force a DIFFERENT desired registration so the add path runs
  const o = fc.read(); o.projects[fc.key].mcpServers[NAME] = { type: "stdio", command: "node", args: ["old-launcher.mjs"] }; writeFileSync(join(work, ".claude.json"), JSON.stringify(o));
  const beforeEntry = JSON.stringify(registeredNow(fc));
  const beforeSecret = readFileSync(finalSecret(), "ascii");
  assert.throws(() => register(opts, envFor(), deps({ claude: wrongClaude })), /could not be verified after writing/);
  assert.equal(JSON.stringify(registeredNow(fc)), beforeEntry, "the previous MCP entry is back");
  assert.equal(readFileSync(finalSecret(), "ascii"), beforeSecret);
});

test("a refused registration (database not running) changes nothing", () => {
  const fc = fakeClaude();
  const secretBefore = readFileSync(finalSecret(), "ascii");
  assert.throws(() => register(opts, envFor(), deps({ claude: fc.claude, docker: fakeDocker({ rows: [] }).docker })), /exactly one running/);
  assert.equal(readFileSync(finalSecret(), "ascii"), secretBefore);
  assert.deepEqual(fc.calls, []);
});

test("credential and metadata that disagree after writing are rolled back", () => {
  const fc = fakeClaude();
  const secretBefore = readFileSync(finalSecret(), "ascii");
  const metaBefore = readFileSync(finalMeta(), "utf8");
  const writesWrongMeta = (from, to) => { if (String(to).endsWith(".meta.json")) writeFileSync(from, JSON.stringify({ launcher: 2, projectId: id, name: NAME, endpoint: { ...endpoint, database: "elsewhere" }, compose: { project: "app", service: "db" } })); return renameSync(from, to); };
  const newUri = URI.replace(encodeURIComponent(PASSWORD), "third-synthetic");
  assert.throws(() => register(opts, { ...envFor(), EI_URI: newUri }, deps({ claude: fc.claude, fs: { renameSync: writesWrongMeta } })), /do not agree/);
  assert.equal(readFileSync(finalSecret(), "ascii"), secretBefore);
  assert.equal(readFileSync(finalMeta(), "utf8"), metaBefore);
});

test("if undoing a step fails too, the result says the rollback is incomplete instead of claiming success", () => {
  const fc = fakeClaude();
  const newUri = URI.replace(encodeURIComponent(PASSWORD), "fourth-synthetic");
  let renames = 0;
  const failing = (from, to) => { renames += 1; if (renames === 2) throw Object.assign(new Error("disk full"), { code: "ENOSPC" }); return renameSync(from, to); };
  let copies = 0;
  const copyThatFailsOnRestore = (from, to) => { copies += 1; if (copies > 2) throw Object.assign(new Error("locked"), { code: "EBUSY" }); return copyFileSync(from, to); };
  assert.throws(() => register(opts, { ...envFor(), EI_URI: newUri }, deps({ claude: fc.claude, fs: { renameSync: failing, copyFileSync: copyThatFailsOnRestore } })),
    (e) => /rollback is INCOMPLETE/.test(e.message) && !/synthetic/.test(e.message));
});

test("--check writes nothing", () => {
  const fc = fakeClaude();
  const s = readFileSync(finalSecret(), "ascii");
  const r = register({ ...opts, check: true }, envFor(), deps({ claude: fc.claude }));
  assert.equal(r.mode, "check");
  assert.equal(readFileSync(finalSecret(), "ascii"), s);
  assert.deepEqual(fc.calls, []);
});
