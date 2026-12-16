// register(): the MCP entry, the credential and the metadata change together or are put back, and
// a rollback that did not actually restore the old state is never reported as one.
// Fake docker, fake `claude` editing a temporary ~/.claude.json, synthetic credentials. Every test has its
// own project folder and credential store, so the tests do not depend on each other or on their order.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, realpathSync, rmSync, renameSync, copyFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { metaFile, projectId, secretFile } from "../lib.mjs";
import { register } from "../register.mjs";

const NAME = "postgres-rb-dev";
const PASSWORD = "p@ss/w:rd#1 %41 &?=";
const LEAK = "SYNTHETIC-CLI-OUTPUT-SECRET-7f3a"; // what a misbehaving CLI might print; must never reach an error
const URI = (password) => `postgresql://dev:${encodeURIComponent(password)}@localhost:25998/rbdb`;
const protectFake = (v) => `blob:${Buffer.from(v).toString("base64")}`;
const unprotectFake = (b) => Buffer.from(String(b).replace(/^blob:/, ""), "base64").toString("utf8");
const OLD_ENTRY = { type: "stdio", command: "node", args: ["old-launcher.mjs", "--project-root", "X", NAME] };

const roots = [];
test.after(() => { for (const r of roots) rmSync(r, { recursive: true, force: true }); });

function fixture() {
  const work = realpathSync.native(mkdtempSync(join(tmpdir(), "pgmcp-rb-")));
  roots.push(work);
  const root = join(work, "proj");
  mkdirSync(root, { recursive: true });
  const base = join(work, "secrets");
  const claudeJson = join(work, ".claude.json");
  const key = root.replaceAll("\\", "/");
  const read = () => (existsSync(claudeJson) ? JSON.parse(readFileSync(claudeJson, "utf8")) : { projects: {} });
  const write = (o) => writeFileSync(claudeJson, JSON.stringify(o));
  const entry = () => read().projects[key]?.mcpServers?.[NAME];
  const setEntry = (e) => { const o = read(); o.projects[key] ??= { mcpServers: {} }; (o.projects[key].mcpServers ??= {}); if (e) o.projects[key].mcpServers[NAME] = e; else delete o.projects[key].mcpServers[NAME]; write(o); };
  setEntry(undefined);
  const id = projectId(root);
  const docker = (args) => {
    if (args[0] === "ps") return { status: 0, stdout: ["abc123def4567890", "running", "Up 1 minute (healthy)", root].join("\t"), stderr: "" };
    if (args[0] === "port") return { status: 0, stdout: "127.0.0.1:25998", stderr: "" };
    if (args[0] === "exec") return { status: 0, stdout: "rbdb|dev|18.7", stderr: "" };
    return { status: 0, stdout: "", stderr: "" };
  };
  /** The real `claude mcp` verbs on the temporary file. */
  const realClaude = (args) => {
    if (args[1] === "remove") { setEntry(undefined); return { ok: true, out: "" }; }
    if (args[1] === "add") { setEntry({ type: "stdio", command: args[6], args: args.slice(7) }); return { ok: true, out: "" }; }
    if (args[1] === "add-json") { setEntry(JSON.parse(args[5])); return { ok: true, out: "" }; }
    return { ok: false, out: "unknown" };
  };
  /** `faults(verb, call#)` -> undefined (behave) | "fail" (ok:false, did nothing) | "throw" | "lie" (ok:true, did nothing). */
  const claudeWith = (faults = () => undefined) => {
    const seen = {};
    const fn = (args) => {
      const verb = args[1];
      seen[verb] = (seen[verb] ?? 0) + 1;
      const fault = faults(verb, seen[verb]);
      if (fault === "fail") return { ok: false, out: LEAK };
      if (fault === "throw") throw new Error(LEAK);
      if (fault === "lie") return { ok: true, out: "" };
      return realClaude(args);
    };
    fn.seen = seen;
    return fn;
  };
  const env = (uri) => ({ ...process.env, CLAUDE_MCP_SECRETS_DIR: base, USERPROFILE: work, RB_URI: uri });
  const opts = { name: NAME, projectRoot: root, uriEnv: "RB_URI", composeProject: "rb", service: "db" };
  const files = { secret: secretFile(id, NAME, base), meta: metaFile(id, NAME, base) };
  const deps = (extra = {}) => ({ docker, dpapiProtect: protectFake, dpapiUnprotect: unprotectFake, ...extra });
  /** A first, clean registration, then an older launcher entry so that the next one REPLACES it. */
  const seed = () => {
    register(opts, env(URI("first-synthetic")), deps({ claude: claudeWith() }));
    setEntry(OLD_ENTRY);
    return { secret: readFileSync(files.secret, "ascii"), meta: readFileSync(files.meta, "utf8") };
  };
  const state = () => ({ entry: entry(), secret: existsSync(files.secret) ? readFileSync(files.secret, "ascii") : null, meta: existsSync(files.meta) ? readFileSync(files.meta, "utf8") : null });
  return { root, id, env, opts, deps, claudeWith, seed, state, entry, setEntry, files, realClaude };
}
const rejects = (fn) => { try { fn(); } catch (e) { return e; } assert.fail("expected a refusal"); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// ---------------------------------------------------------------- 1, 2: the normal paths
test("1. a successful registration writes entry, credential and metadata", () => {
  const f = fixture();
  const r = register(f.opts, f.env(URI("first-synthetic")), f.deps({ claude: f.claudeWith() }));
  assert.equal(r.registration, "added");
  assert.ok(f.entry() && existsSync(f.files.secret) && existsSync(f.files.meta));
});

test("2. a refusal before anything is written leaves an existing registration untouched", () => {
  const f = fixture();
  const before = f.seed();
  const claude = f.claudeWith();
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude, docker: () => ({ status: 0, stdout: "", stderr: "" }) })));
  assert.match(e.message, /exactly one running/);
  assert.ok(same(f.entry(), OLD_ENTRY));
  assert.equal(readFileSync(f.files.secret, "ascii"), before.secret);
  assert.deepEqual(claude.seen, {});
});

// ---------------------------------------------------------------- 3 to 5: `mcp add` fails after the old entry was removed
test("3. add fails and the old entry is restored and VERIFIED: say so, and the old entry is really back", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add" ? "fail" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude })));
  assert.match(e.message, /previous registration was restored/);
  assert.doesNotMatch(e.message, /INCOMPLETE/);
  assert.ok(same(f.entry(), OLD_ENTRY), "the old entry really is back");
});

test("4. add fails and the restore (add-json) returns ok=false: INCOMPLETE, never 'restored'", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add" || verb === "add-json" ? "fail" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.doesNotMatch(e.message, /was restored/);
  assert.equal(f.entry(), undefined, "the entry really is gone, which is what the message must admit");
});

test("5. add fails and the restore throws: INCOMPLETE", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add" ? "fail" : verb === "add-json" ? "throw" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.doesNotMatch(e.message, /was restored/);
});

// ---------------------------------------------------------------- 6 to 10: a later step fails and the undo of the entry fails too
const renameFailing = (nth) => { let n = 0; return (from, to) => { n += 1; if (n === nth) throw Object.assign(new Error("synthetic EIO"), { code: "EIO" }); return renameSync(from, to); }; };

test("6. a later step fails and the rollback's `remove` returns ok=false: INCOMPLETE", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "remove" && f.state().entry?.args?.some((a) => /launch\.mjs$/.test(a)) ? "fail" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude, fs: { renameSync: renameFailing(1) } })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.ok(!same(f.entry(), OLD_ENTRY), "the old entry is not back, and the message says so");
});

test("7. a later step fails and the rollback's `add-json` returns ok=false: INCOMPLETE (the old entry is gone)", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add-json" ? "fail" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude, fs: { renameSync: renameFailing(1) } })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.doesNotMatch(e.message, /rolled back \(/);
  assert.equal(f.entry(), undefined);
});

test("8. the credential rename fails and the entry rollback fails: INCOMPLETE", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add-json" ? "fail" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude, fs: { renameSync: renameFailing(1) } }))); // 1st rename = credential
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.match(e.message, /EIO/);
});

test("9. the metadata rename fails and the entry rollback fails: INCOMPLETE; credential and metadata themselves are restored", () => {
  const f = fixture();
  const before = f.seed();
  const claude = f.claudeWith((verb) => (verb === "add-json" ? "fail" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude, fs: { renameSync: renameFailing(2) } }))); // 2nd rename = metadata
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.match(e.message, /1 step\(s\)/, "only the entry could not be restored");
  assert.equal(readFileSync(f.files.secret, "ascii"), before.secret);
  assert.equal(readFileSync(f.files.meta, "utf8"), before.meta);
});

test("10. several rollback steps fail: every independent step is still tried and all failures are counted", () => {
  const f = fixture();
  const before = f.seed();
  const claude = f.claudeWith((verb) => (verb === "add-json" ? "fail" : undefined));
  let copies = 0;
  const copyFailingOnRestore = (from, to) => { copies += 1; if (copies > 2) throw Object.assign(new Error("synthetic EBUSY"), { code: "EBUSY" }); return copyFileSync(from, to); };
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude, fs: { renameSync: renameFailing(2), copyFileSync: copyFailingOnRestore } })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.match(e.message, /3 step\(s\)/, "metadata restore, credential restore and entry restore all failed");
  assert.ok(claude.seen["add-json"] >= 1, "the entry restore was still attempted after the file restores failed");
  void before;
});

// ---------------------------------------------------------------- 11: success is judged by the resulting state, not by an exit status
test("11. a CLI that says ok but did not restore the old entry is caught by reading the registration back", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add" ? "fail" : verb === "add-json" ? "lie" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.doesNotMatch(e.message, /was restored/);
  assert.equal(f.entry(), undefined);
});

test("11b. no previous entry, and a CLI that says ok to the rollback's remove but leaves the new entry in place, is caught too", () => {
  const f = fixture();
  const claude = f.claudeWith((verb) => (verb === "remove" ? "lie" : undefined));
  const e = rejects(() => register(f.opts, f.env(URI("first-synthetic")), f.deps({ claude, fs: { renameSync: renameFailing(1) } })));
  assert.match(e.message, /rollback is INCOMPLETE/);
  assert.ok(f.entry(), "the new entry really is still there, which is what the message must admit");
});

// ---------------------------------------------------------------- 12: nothing sensitive in what is reported
test("12. neither the credential nor the CLI's own output reaches an error message", () => {
  const f = fixture();
  f.seed();
  const claude = f.claudeWith((verb) => (verb === "add" || verb === "add-json" ? "fail" : verb === "remove" ? "fail" : undefined));
  const messages = [];
  for (const faults of [claude, f.claudeWith((v) => (v === "add" ? "throw" : v === "add-json" ? "throw" : undefined))]) {
    f.setEntry(OLD_ENTRY);
    messages.push(rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude: faults }))).message);
  }
  f.setEntry(OLD_ENTRY);
  messages.push(rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude: f.claudeWith((v) => (v === "add-json" ? "fail" : undefined)), fs: { renameSync: renameFailing(2) } }))).message);
  for (const m of messages) {
    for (const secret of [LEAK, PASSWORD, encodeURIComponent(PASSWORD), "second-synthetic", "postgresql://"]) {
      assert.ok(!m.includes(secret), `message leaks ${secret.slice(0, 6)}...: ${m}`);
    }
  }
});

test("a rollback that really worked still reports 'rolled back', and the old entry, credential and metadata are all back", () => {
  const f = fixture();
  const before = f.seed();
  const e = rejects(() => register(f.opts, f.env(URI("second-synthetic")), f.deps({ claude: f.claudeWith(), fs: { renameSync: renameFailing(2) } })));
  assert.match(e.message, /rolled back/);
  assert.doesNotMatch(e.message, /INCOMPLETE/);
  assert.ok(same(f.entry(), OLD_ENTRY));
  assert.deepEqual(f.state(), { entry: OLD_ENTRY, ...before });
});
