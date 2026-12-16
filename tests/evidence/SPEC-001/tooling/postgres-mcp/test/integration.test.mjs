// Real Docker + real `claude mcp` in throw-away projects. Synthetic credentials only.
// Never touches the registered ARTY server, its credential, its container or its volume.
//   node --test test/integration.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, existsSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { dpapiProtect, dpapiUnprotect, describeUri, metaFile, projectId, runCommand, runDocker, secretDir, secretFile, LABELS } from "../lib.mjs";
import { register } from "../register.mjs";

const HERE = fileURLToPath(new URL("..", import.meta.url));
const LAUNCH = join(HERE, "launch.mjs");
const dockerOk = runDocker(["version", "--format", "{{.Server.Version}}"]).status === 0;
const T = { skip: !dockerOk && "docker is not available" };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitFor(fn, ms = 20000, step = 400) {
  const end = Date.now() + ms;
  for (;;) { const v = await fn(); if (v) return v; if (Date.now() > end) return v; await sleep(step); }
}

const work = realpathSync.native(mkdtempSync(join(tmpdir(), "pgmcp-it-")));
const secrets = join(work, "secrets");
const env = { ...process.env, CLAUDE_MCP_SECRETS_DIR: secrets };
const roots = { a: join(work, "alpha", "app"), b: join(work, "beta", "app"), c: join(work, "gamma", "app") }; // a and b share a folder name
for (const r of Object.values(roots)) mkdirSync(r, { recursive: true });
const NAME = "postgres-app-dev"; // the SAME server name in two projects
const DB = {
  a: { port: 25441, user: "ua", db: "dba", pass: "synthetic-a", container: "pgmcp-it-a", project: "pgmcpita" },
  b: { port: 25442, user: "ub", db: "dbb", pass: "synthetic-b", container: "pgmcp-it-b", project: "pgmcpitb" },
};
const uriOf = (k, pass = DB[k].pass) => `postgresql://${DB[k].user}:${pass}@127.0.0.1:${DB[k].port}/${DB[k].db}`;
const sha = (path) => createHash("sha256").update(readFileSync(path)).digest("hex");
const projectKeys = () => Object.entries(JSON.parse(readFileSync(join(process.env.USERPROFILE, ".claude.json"), "utf8")).projects)
  .filter(([k]) => k.toLowerCase().startsWith(work.replaceAll("\\", "/").toLowerCase()) || k.toLowerCase().startsWith(work.toLowerCase()));
const registeredIn = (root) => projectKeys().filter(([k, p]) => realpathSync.native(k) === realpathSync.native(root) && p.mcpServers?.[NAME]).length;
const regOpts = (k, extra = {}) => ({ name: NAME, projectRoot: roots[k], uriEnv: "IT_URI", composeProject: DB[k]?.project ?? "none", service: "db", ...extra });
const withUri = (uri) => ({ ...env, IT_URI: uri });

const arty = { id: null };
const spawned = [];
test.before(async () => {
  if (!dockerOk) return;
  arty.id = runDocker(["inspect", "arty-db-1", "--format", "{{.Id}}"]).stdout.trim();
  for (const k of ["a", "b"]) {
    const d = DB[k];
    runDocker(["rm", "-f", d.container]);
    const r = runDocker(["run", "-d", "--name", d.container, "--label", `com.docker.compose.project=${d.project}`,
      "--label", "com.docker.compose.service=db", "--label", `com.docker.compose.project.working_dir=${roots[k]}`,
      "-e", `POSTGRES_USER=${d.user}`, "-e", `POSTGRES_PASSWORD=${d.pass}`, "-e", `POSTGRES_DB=${d.db}`,
      "-p", `127.0.0.1:${d.port}:5432`, "postgres:18-alpine"]);
    assert.equal(r.status, 0, r.stderr);
  }
  for (const k of ["a", "b"]) {
    const ready = await waitFor(() => runDocker(["exec", DB[k].container, "pg_isready", "-h", "127.0.0.1", "-U", DB[k].user, "-d", DB[k].db]).status === 0, 60000, 800);
    assert.ok(ready, `synthetic database ${k} did not start`);
  }
});
test.after(async () => {
  for (const c of spawned) { try { c.kill(); } catch { /* already gone */ } }
  for (const k of ["a", "b", "c"]) { for (const n of runDocker(["ps", "-a", "--filter", `label=${LABELS.project}=${projectId(roots[k])}`, "--format", "{{.Names}}"]).stdout.split(/\r?\n/).filter(Boolean)) runDocker(["rm", "-f", n]); }
  await sleep(1500);
  for (const k of ["a", "b"]) runDocker(["rm", "-f", DB[k].container]);
  for (const r of Object.values(roots)) { try { runCommand("claude", ["mcp", "remove", "--scope", "local", NAME], { cwd: r }); } catch { /* none */ } }
  rmSync(work, { recursive: true, force: true });
});

// ------------------------------------------------------------------ registration isolation
test("A and B register the SAME server name without sharing or overwriting credentials", T, () => {
  const ra = register(regOpts("a"), withUri(uriOf("a")));
  const rb = register(regOpts("b"), withUri(uriOf("b")));
  assert.equal(ra.registration, "added");
  assert.equal(rb.registration, "added");
  assert.notEqual(ra.projectId, rb.projectId);
  const readUri = (k) => describeUri(dpapiUnprotect(readFileSync(secretFile(projectId(roots[k]), NAME, secrets), "ascii")));
  assert.equal(readUri("a").database, DB.a.db);
  assert.equal(readUri("b").database, DB.b.db);
  assert.equal(readUri("a").port, DB.a.port);
  assert.equal(readUri("b").port, DB.b.port);
  assert.equal(registeredIn(roots.a), 1);
  assert.equal(registeredIn(roots.b), 1);
});
test("registering B again did not touch A's credential file (hash unchanged)", T, () => {
  const fa = secretFile(projectId(roots.a), NAME, secrets);
  const before = sha(fa);
  register(regOpts("b"), withUri(uriOf("b")));
  assert.equal(sha(fa), before);
});
test("re-registering the same project is idempotent: unchanged, one entry, no duplicate", T, () => {
  const again = register(regOpts("a"), withUri(uriOf("a")));
  assert.equal(again.registration, "unchanged");
  assert.equal(registeredIn(roots.a), 1);
});
test("a refused registration keeps the previous credential and registration", T, () => {
  const fa = secretFile(projectId(roots.a), NAME, secrets);
  const before = sha(fa);
  assert.throws(() => register(regOpts("a"), withUri(uriOf("a", "wrong-password"))), /does not open the database/);
  assert.equal(sha(fa), before);
  assert.equal(registeredIn(roots.a), 1);
  assert.deepEqual(readdirSync(secretDir(projectId(roots.a), secrets)).filter((f) => f.includes(".tmp-")), [], "no staged leftovers");
});
test("project A cannot register B's database (container belongs to another folder)", T, () => {
  assert.throws(() => register({ ...regOpts("a"), composeProject: DB.b.project }, withUri(uriOf("b"))), /different project folder/);
});
test("a project without a database is refused and nothing is created", T, () => {
  assert.throws(() => register({ ...regOpts("a"), projectRoot: roots.c, composeProject: "nothingrunning" }, withUri(uriOf("a"))), /exactly one running/);
  assert.equal(existsSync(secretDir(projectId(roots.c), secrets)), false);
  assert.equal(registeredIn(roots.c), 0);
});
test("an endpoint that is not verifiable (no compose identity) is refused", T, () => {
  assert.throws(() => register({ ...regOpts("c"), composeProject: undefined, service: undefined }, withUri(uriOf("a"))), /cannot verify the endpoint/);
});
test("a non-local host and a production-looking name are refused", T, () => {
  assert.throws(() => register(regOpts("a"), withUri("postgresql://ua:x@db.example.com:5432/dba")), /not a local development endpoint/);
  assert.throws(() => register({ ...regOpts("a"), name: "postgres-app-prod" }, withUri(uriOf("a"))), /production|must match/);
});
test("the registration is persistent: read back from ~/.claude.json and checked again", T, () => {
  const again = register(regOpts("a", { check: true }), withUri(uriOf("a")));
  assert.equal(again.registration, "same");
  assert.equal(again.proof.database, DB.a.db);
});
test("--check never writes", T, () => {
  const fa = secretFile(projectId(roots.b), NAME, secrets);
  const before = sha(fa);
  register(regOpts("b", { check: true }), withUri(uriOf("b")));
  assert.equal(sha(fa), before);
});

// ------------------------------------------------------------------ launcher lifecycle with real containers
function launcher(rootKey, name = NAME) {
  const child = spawn(process.execPath, [LAUNCH, "--project-root", roots[rootKey], name, "-c", "sleep 600", "--access-mode=test"], {
    cwd: roots[rootKey], stdio: ["pipe", "ignore", "pipe"],
    env: { ...env, CLAUDE_PGMCP_IMAGE: "postgres:18-alpine", CLAUDE_PGMCP_ENTRYPOINT: "sh" },
  });
  spawned.push(child);
  let err = "";
  child.stderr.on("data", (d) => { err += d; });
  return { child, err: () => err };
}
const names = (key) => runDocker(["ps", "--filter", `label=${LABELS.project}=${projectId(roots[key])}`, "--format", "{{.Names}}"]).stdout.split(/\r?\n/).filter(Boolean);
const closeOf = (l) => new Promise((r) => (l.child.exitCode !== null ? r() : l.child.once("exit", r)));

test("two sessions of one project and one session of another run side by side; exits clean up only their own", T, async () => {
  const a1 = launcher("a");
  assert.ok(await waitFor(() => names("a").length === 1), `A1 did not start: ${a1.err()}`);
  const a2 = launcher("a");
  assert.ok(await waitFor(() => names("a").length === 2), `A2 did not start (and must not remove A1): ${a2.err()}`);
  const b1 = launcher("b");
  assert.ok(await waitFor(() => names("b").length === 1), `B1 did not start: ${b1.err()}`);
  assert.equal(names("a").length, 2, "B starting must not touch A");

  // session A1 ends normally: only its container disappears
  const a1Name = names("a").find((n) => !n.endsWith(names("a").find(Boolean)?.slice(-8) ?? "x")) ?? names("a")[0];
  a1.child.stdin.end();
  await closeOf(a1);
  assert.ok(await waitFor(() => names("a").length === 1), "A1's container was not removed");
  assert.equal(names("b").length, 1, "B untouched by A1 leaving");
  assert.ok(a2.child.exitCode === null, "A2 must still be running");
  void a1Name;

  // session A2 is killed hard (no cleanup runs): its container stays until the next start of the same project
  a2.child.kill();
  await closeOf(a2);
  assert.equal(names("a").length, 1, "a hard-killed launcher leaves its container behind");
  const orphan = names("a")[0];

  // B's container is of another project and must not be reaped by A's next start
  const a3 = launcher("a");
  assert.ok(await waitFor(() => { const n = names("a"); return n.length === 1 && n[0] !== orphan; }), `A3 should replace A2's orphan: ${a3.err()}`);
  assert.equal(names("b").length, 1, "B untouched by A reaping its own orphan");
  assert.match(a3.err(), /removed orphaned container \w+ \(launcher process is gone\)/);

  for (const l of [a3, b1]) { l.child.stdin.end(); await closeOf(l); }
  assert.ok(await waitFor(() => names("a").length === 0 && names("b").length === 0), "containers left behind after every session ended");
});
test("a launcher for a project that never registered this name refuses, with no fallback credential", T, async () => {
  const c = launcher("c");
  await closeOf(c);
  assert.equal(c.child.exitCode, 2);
  assert.match(c.err(), /no private connection stored/);
  assert.equal(names("c").length, 0);
});
test("a launcher started from outside its project root refuses", T, async () => {
  const child = spawn(process.execPath, [LAUNCH, "--project-root", roots.a, NAME], { cwd: roots.b, env, stdio: ["pipe", "ignore", "pipe"] });
  let err = "";
  child.stderr.on("data", (d) => { err += d; });
  await new Promise((r) => child.once("exit", r));
  assert.equal(child.exitCode, 2);
  assert.match(err, /outside the registered project root/);
});
test("the old flat-file registration form is refused instead of guessed at", T, async () => {
  const child = spawn(process.execPath, [LAUNCH, NAME, "--access-mode=unrestricted"], { cwd: roots.a, env, stdio: ["pipe", "ignore", "pipe"] });
  let err = "";
  child.stderr.on("data", (d) => { err += d; });
  await new Promise((r) => child.once("exit", r));
  assert.equal(child.exitCode, 2);
  assert.match(err, /predates project isolation/);
});
// ------------------------------------------------------------------ endpoint identity at launch (real containers)
function startDb(k, { publish = DB[k].port, workingDir = roots[k] } = {}) {
  const d = DB[k];
  runDocker(["rm", "-f", d.container]);
  const r = runDocker(["run", "-d", "--name", d.container, "--label", `com.docker.compose.project=${d.project}`,
    "--label", "com.docker.compose.service=db", "--label", `com.docker.compose.project.working_dir=${workingDir}`,
    "-e", `POSTGRES_USER=${d.user}`, "-e", `POSTGRES_PASSWORD=${d.pass}`, "-e", `POSTGRES_DB=${d.db}`,
    "-p", `127.0.0.1:${publish}:5432`, "postgres:18-alpine"]);
  assert.equal(r.status, 0, r.stderr);
}
const dbReady = (k) => waitFor(() => runDocker(["exec", DB[k].container, "pg_isready", "-h", "127.0.0.1", "-U", DB[k].user, "-d", DB[k].db]).status === 0, 60000, 800);
async function refusal(k, pattern, why) {
  const l = launcher(k);
  await closeOf(l);
  assert.equal(l.child.exitCode, 2, `${why}: expected refusal, got ${l.child.exitCode}: ${l.err()}`);
  assert.match(l.err(), pattern, why);
  assert.equal(names(k).length, 0, `${why}: no container may be started`);
  assert.ok(!l.err().includes(DB[k].pass) && !l.err().includes("postgresql://"), `${why}: no secret in the message`);
}
async function startsAndStops(k, why) {
  const l = launcher(k);
  assert.ok(await waitFor(() => names(k).length === 1), `${why}: launcher did not start: ${l.err()}`);
  l.child.stdin.end();
  await closeOf(l);
  assert.ok(await waitFor(() => names(k).length === 0), `${why}: container left behind`);
}

test("launch: the database is not running -> a clear refusal, credential and registration kept, no fallback", T, async () => {
  const fb = secretFile(projectId(roots.b), NAME, secrets);
  const before = sha(fb);
  assert.equal(runDocker(["stop", DB.b.container]).status, 0);
  await refusal("b", /development database not verified \(not-running\).*found 0.*kept/s, "database stopped");
  assert.equal(sha(fb), before, "credential file untouched");
  assert.equal(registeredIn(roots.b), 1, "registration untouched");
  assert.equal(names("a").length, 0, "project A is not used as a fallback");
  assert.equal(runDocker(["start", DB.b.container]).status, 0);
  assert.ok(await dbReady("b"));
  await startsAndStops("b", "after the database is back");
});
test("launch: the service was recreated (new container id, same labels) -> still verified", T, async () => {
  const oldId = runDocker(["inspect", DB.b.container, "--format", "{{.Id}}"]).stdout.trim();
  startDb("b");
  assert.ok(await dbReady("b"));
  assert.notEqual(runDocker(["inspect", DB.b.container, "--format", "{{.Id}}"]).stdout.trim(), oldId);
  await startsAndStops("b", "recreated service");
});
test("launch: the endpoint now belongs to another project folder -> refused", T, async () => {
  startDb("b", { workingDir: roots.a });
  assert.ok(await dbReady("b"));
  await refusal("b", /\(other-project\)/, "container of another folder");
  startDb("b");
  assert.ok(await dbReady("b"));
});
test("launch: the database is published on a different port than the stored one -> refused", T, async () => {
  startDb("b", { publish: 25499 });
  assert.ok(await dbReady("b"));
  await refusal("b", /\(port\).*25442/, "wrong port");
  startDb("b");
  assert.ok(await dbReady("b"));
});
test("launch: wrong user, wrong database, wrong compose service in the metadata -> refused, nothing started", T, async () => {
  const mf = metaFile(projectId(roots.b), NAME, secrets);
  const original = readFileSync(mf, "utf8");
  const edit = (fn) => { const m = JSON.parse(original); fn(m); writeFileSync(mf, JSON.stringify(m)); };
  try {
    edit((m) => { m.endpoint.user = "somebody"; });
    await refusal("b", /no longer matches the verified endpoint \(user\)/, "wrong user");
    edit((m) => { m.endpoint.database = "elsewhere"; });
    await refusal("b", /no longer matches the verified endpoint \(database\)/, "wrong database");
    edit((m) => { m.compose.service = "cache"; });
    await refusal("b", /\(not-running\)/, "wrong compose service");
    edit((m) => { delete m.compose; });
    await refusal("b", /no Compose project and service/, "missing compose identity");
    edit((m) => { m.projectId = "0000000000000000"; });
    await refusal("b", /belongs to another project or server/, "metadata of another project");
  } finally { writeFileSync(mf, original); }
  await startsAndStops("b", "metadata restored");
});
test("launch: metadata missing, or credential and metadata out of sync -> refused", T, async () => {
  const mf = metaFile(projectId(roots.b), NAME, secrets);
  const original = readFileSync(mf, "utf8");
  try {
    rmSync(mf);
    await refusal("b", /no private connection stored/, "metadata missing");
    writeFileSync(mf, "{ not json");
    await refusal("b", /metadata is unreadable/, "metadata damaged");
    // A's metadata under B's name: another endpoint entirely
    writeFileSync(mf, readFileSync(metaFile(projectId(roots.a), NAME, secrets), "utf8"));
    await refusal("b", /belongs to another project or server/, "metadata copied from another project");
  } finally { writeFileSync(mf, original); }
  await startsAndStops("b", "metadata restored");
});
test("launch: a damaged credential is a DPAPI decrypt failure and is not echoed", T, async () => {
  const sf = secretFile(projectId(roots.b), NAME, secrets);
  const original = readFileSync(sf);
  try {
    writeFileSync(sf, "garbage-not-a-dpapi-blob");
    await refusal("b", /could not decrypt the stored connection: decrypt failed \(dpapi-decrypt\)/, "damaged credential");
  } finally { writeFileSync(sf, original); }
  await startsAndStops("b", "credential restored");
});

test("the ARTY development database container was never touched", T, () => {
  assert.equal(runDocker(["inspect", "arty-db-1", "--format", "{{.Id}}"]).stdout.trim(), arty.id);
  assert.equal(runDocker(["ps", "--filter", "name=arty-db-1", "--format", "{{.Status}}"]).stdout.includes("Up"), true);
});
void dpapiProtect; void metaFile;
