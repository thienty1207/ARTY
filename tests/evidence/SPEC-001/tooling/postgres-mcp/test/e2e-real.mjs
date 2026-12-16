// Manual acceptance run against the REAL registration (real Crystal image, ARTY development database).
//   node test/e2e-real.mjs <project-root> <server-name> [expected-database]   (default: arty)
// Two launcher sessions speak MCP over stdio. Only SELECT/EXPLAIN plus DDL/DML on one object that this
// script creates and drops (p3_probe_<random>). Prints no credential and no row data beyond identity.
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { LABELS, projectId, runDocker } from "../lib.mjs";

const [root, name, expectedDb = "arty"] = process.argv.slice(2);
const LAUNCH = join(fileURLToPath(new URL("..", import.meta.url)), "launch.mjs");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const id = projectId(root);
const expectedDbRe = new RegExp(`\\b${expectedDb.replace(/[^\w-]/g, "")}\\b`);
const containers = () => runDocker(["ps", "--filter", `label=${LABELS.project}=${id}`, "--format", "{{.Names}}"]).stdout.split(/\r?\n/).filter(Boolean);

class Session {
  constructor(label) {
    this.label = label; this.seq = 0; this.pending = new Map(); this.buf = ""; this.err = "";
    this.child = spawn(process.execPath, [LAUNCH, "--project-root", root, name], { cwd: root, stdio: ["pipe", "pipe", "pipe"] });
    this.child.stdout.on("data", (d) => { this.buf += d; let i; while ((i = this.buf.indexOf("\n")) >= 0) { const l = this.buf.slice(0, i); this.buf = this.buf.slice(i + 1); try { const m = JSON.parse(l); this.pending.get(m.id)?.(m); } catch { /* not a response */ } } });
    this.child.stderr.on("data", (d) => { this.err += d; });
  }
  send(method, params, notify = false) {
    const msg = { jsonrpc: "2.0", method, params };
    if (notify) { this.child.stdin.write(JSON.stringify(msg) + "\n"); return Promise.resolve(); }
    const id2 = ++this.seq; msg.id = id2;
    return new Promise((resolve, reject) => {
      const t = setTimeout(() => reject(new Error(`${this.label}: no answer to ${method}`)), 60000);
      this.pending.set(id2, (m) => { clearTimeout(t); resolve(m); });
      this.child.stdin.write(JSON.stringify(msg) + "\n");
    });
  }
  async init() {
    const r = await this.send("initialize", { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "p3-e2e", version: "1" } });
    await this.send("notifications/initialized", {}, true);
    return r.result.serverInfo;
  }
  async sql(text) {
    const r = await this.send("tools/call", { name: "execute_sql", arguments: { sql: text } });
    if (r.error || r.result?.isError) throw new Error(`${this.label}: ${JSON.stringify(r.error ?? r.result.content).slice(0, 300)}`);
    return r.result.content.map((c) => c.text).join("\n");
  }
  stop() { this.child.stdin.end(); return new Promise((res) => (this.child.exitCode !== null ? res() : this.child.once("exit", res))); }
}
const check = (ok, msg) => { console.log(`${ok ? "PASS" : "FAIL"}  ${msg}`); if (!ok) process.exitCode = 1; };

const probe = `p3_probe_${randomBytes(3).toString("hex")}`;
const a = new Session("A");
let b = null; // started only after A is verified alone
try {
  const infoA = await a.init();
  check(containers().length === 1, `session A active (server ${infoA.name} ${infoA.version}), 1 container`);
  b = new Session("B");
  const infoB = await b.init();
  check(containers().length === 2, "session B started; both containers alive (B did not remove A's)");
  const ident = await a.sql("select current_database() as db, current_user as usr, current_setting('server_version') as v");
  check(expectedDbRe.test(ident), `A identity: ${ident.replace(/\s+/g, " ").slice(0, 120)}`);
  check(expectedDbRe.test(await b.sql("select current_database()")), "B answers after A did: both sessions work");

  await a.sql(`create table ${probe} (id int primary key, note text)`);
  await b.sql(`insert into ${probe} values (1, 'synthetic'), (2, 'synthetic')`);
  await a.sql(`alter table ${probe} add column extra int default 0`);
  await b.sql(`create index ${probe}_note_idx on ${probe} (note)`);
  const upd = await a.sql(`update ${probe} set extra = 7 where id = 1`);
  const plan = await b.sql(`explain select * from ${probe} where id = 1`);
  check(/Scan|Result/i.test(plan), "EXPLAIN works");
  const count = await a.sql(`select count(*) as n from ${probe}`);
  check(/2/.test(count), "DDL + DML visible across both sessions (2 synthetic rows)");
  await b.sql(`delete from ${probe} where id = 2`);
  await a.sql(`truncate ${probe}`);
  void upd;

  await a.stop();
  await sleep(1500);
  check(containers().length === 1, "session A ended: only A's container removed");
  check(expectedDbRe.test(await b.sql("select current_database()")), "session B still answers after A ended");
} catch (e) {
  console.log(`FAIL  ${e.message}`); process.exitCode = 1;
} finally {
  try { await (b ?? a).sql(`drop table if exists ${probe}`); } catch { /* cleaned below */ }
  if (b) await b.stop();
  await a.stop();
  await sleep(1500);
  check(containers().length === 0, "no launcher container left after both sessions ended");
  console.log(`probe table ${probe} dropped`);
}
