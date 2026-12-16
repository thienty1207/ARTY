// Private launcher for Crystal DBA "Postgres MCP Pro" (Docker, stdio), one registration per project.
//
//   node launch.mjs --project-root <absolute project root> <server-name> [extra postgres-mcp args...]
//
// Isolation:
//  * Identity   - the project id is a hash of the canonical project root. The launcher refuses to run
//                 unless Claude Code's working directory is inside that root.
//  * Credential - the connection URI lives only in a DPAPI-encrypted file under
//                 %LOCALAPPDATA%\ClaudeMcpSecrets\<project-id>\<server-name>.dpapi (current Windows
//                 account). There is NO fallback to any other project's or any older flat file.
//                 It reaches the container through `-e DATABASE_URI` (by name), never a command line.
//  * Lifecycle  - every launcher gets a unique session id and container name. On exit it removes only
//                 its own container. At start it removes only containers of the same project AND
//                 server whose launcher process is provably gone (or whose pid was reused). Anything
//                 uncertain is left alone and reported on stderr.
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
import {
  LABELS, describeUri, dpapiUnprotect, isInside, metaFile, ownStartStamp, projectId, reapOrphans,
  runDocker, secretFile, validateServerName, windowsLauncherStart,
} from "./lib.mjs";

const log = (m) => process.stderr.write(`postgres-mcp launcher: ${m}\n`);
const fail = (m) => { log(m); process.exit(2); };

const argv = process.argv.slice(2);
if (argv[0] !== "--project-root" || !argv[1]) {
  fail("missing --project-root; this registration predates project isolation, run register.ps1 again");
}
const root = argv[1];
const name = argv[2];
const extra = argv.slice(3);

const nameError = validateServerName(name);
if (nameError) fail(nameError);

let id;
try {
  if (!isInside(process.cwd(), root)) fail("working directory is outside the registered project root");
  id = projectId(root);
} catch (e) { fail(`invalid project root (${e.message})`); }

// ---- credential: this project's own file only, and it must describe the same server and project
const secretPath = secretFile(id, name);
const metaPath = metaFile(id, name);
if (!existsSync(secretPath) || !existsSync(metaPath)) fail(`no private connection stored for ${name} in this project`);
let meta;
try { meta = JSON.parse(readFileSync(metaPath, "utf8")); } catch { fail("connection metadata is unreadable"); }
if (meta.projectId !== id || meta.name !== name) fail("connection metadata belongs to another project or server");

let uri;
try { uri = dpapiUnprotect(readFileSync(secretPath, "utf8")); } catch { fail("could not decrypt the stored connection for this Windows account"); }
let endpoint;
try { endpoint = describeUri(uri); } catch (e) { fail(`stored value is not a PostgreSQL URI (${e.message})`); }
if (endpoint.port !== meta.endpoint?.port || endpoint.database !== meta.endpoint?.database) {
  fail("stored connection no longer matches the verified endpoint; run register.ps1 again");
}

// ---- lifecycle
const sessionId = randomUUID();
const startStamp = ownStartStamp();
if (startStamp === undefined) log("could not read this launcher's start time; its container will not be auto-reaped by others");

const pidAlive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === "EPERM"; } };
const launcherStartFor = (pids) => {
  const maybeAlive = pids.filter(pidAlive);
  const table = maybeAlive.length ? windowsLauncherStart(maybeAlive) : () => undefined;
  return (pid) => (maybeAlive.includes(pid) ? table(pid) : null);
};
try {
  const r = reapOrphans({ docker: runDocker, launcherStartFor, project: id, server: name, selfPid: process.pid, log });
  for (const item of r.removed ?? []) log(`removed orphaned container ${item.id} (${item.reason})`);
} catch (e) { log(`orphan check failed safely: ${e.message}`); }

const cname = `pgmcp-${id.slice(0, 8)}-${name}-${sessionId.slice(0, 8)}`;
const image = process.env.CLAUDE_PGMCP_IMAGE || "crystaldba/postgres-mcp"; // overridable only for the isolated launcher tests
const args = ["run", "-i", "--rm", "--name", cname,
  "--label", `${LABELS.server}=${name}`, "--label", `${LABELS.project}=${id}`, "--label", `${LABELS.session}=${sessionId}`,
  "--label", `${LABELS.pid}=${process.pid}`, "--label", `${LABELS.start}=${startStamp ?? "unknown"}`, "-e", "DATABASE_URI"];
if (process.env.CLAUDE_PGMCP_ENTRYPOINT) args.push("--entrypoint", process.env.CLAUDE_PGMCP_ENTRYPOINT);
args.push(image);
if (!extra.some((a) => a.startsWith("--access-mode"))) args.push("--access-mode=unrestricted");
args.push(...extra);

const child = spawn("docker", args, { stdio: ["pipe", "inherit", "inherit"], env: { ...process.env, DATABASE_URI: uri }, windowsHide: true });
let cleaned = false;
const cleanup = () => {
  if (cleaned) return; cleaned = true;
  const r = runDocker(["rm", "-f", cname], { timeout: 15000 });
  if (r.status !== 0 && !/No such container/i.test(r.stderr)) log(`could not remove own container ${cname}`);
};
process.stdin.pipe(child.stdin);
child.stdin.on("error", () => {});
process.stdin.on("end", () => { cleanup(); process.exit(0); });
process.stdin.on("close", () => { cleanup(); process.exit(0); });
for (const sig of ["SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"]) process.on(sig, () => { cleanup(); process.exit(0); });
process.on("exit", cleanup);
child.on("exit", (code, sig) => { cleanup(); process.exit(code ?? (sig ? 1 : 0)); });
child.on("error", (e) => fail(`docker could not start: ${e.code ?? e.message}`));
