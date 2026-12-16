// Shared, side-effect-light logic for the private PostgreSQL MCP launcher and registrar.
// Everything that touches Docker or the process table receives its dependency as a parameter,
// so the lifecycle rules can be tested without Docker (see test/lifecycle.test.mjs).
import { createHash } from "node:crypto";
import { realpathSync } from "node:fs";
import { isAbsolute, join, resolve } from "node:path";
import { spawnSync } from "node:child_process";

export const LABELS = Object.freeze({
  server: "claude-mcp-server",
  project: "claude-mcp-project",
  session: "claude-mcp-session",
  pid: "claude-mcp-launcher-pid",
  start: "claude-mcp-launcher-start",
});

export const NAME_PATTERN = /^postgres-[a-z0-9]+(-[a-z0-9]+)*-(dev|test)$/;

/** Returns an error message, or null when the name is acceptable. */
export function validateServerName(name) {
  if (!name || !NAME_PATTERN.test(name)) {
    return "server name must match postgres-<project>-(dev|test); production names are refused";
  }
  if (/prod|live|staging/.test(name)) return "production/staging names are refused";
  return null;
}

// ---------------------------------------------------------------- project identity
/** Canonical form of a project root: real path, forward slashes, no trailing slash, lower-case on Windows. */
export function canonicalProjectRoot(root, { realpath = realpathSync.native, platform = process.platform } = {}) {
  if (typeof root !== "string" || !isAbsolute(root)) throw new Error("project root must be an absolute path");
  let path = realpath(resolve(root)).replaceAll("\\", "/");
  while (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
  return platform === "win32" ? path.toLowerCase() : path;
}

/** 16 hex characters derived from the canonical root. The path itself is never stored in labels or file names. */
export function projectId(root, options) {
  return createHash("sha256").update(canonicalProjectRoot(root, options)).digest("hex").slice(0, 16);
}

/** True when `child` is the root or below it (both canonicalised). */
export function isInside(child, root, options) {
  const c = canonicalProjectRoot(child, options);
  const r = canonicalProjectRoot(root, options);
  return c === r || c.startsWith(r + "/");
}

// ---------------------------------------------------------------- credential locations
// CLAUDE_MCP_SECRETS_DIR exists so the isolated tests never touch the real credential folder.
export function secretDir(id, base = process.env.CLAUDE_MCP_SECRETS_DIR || join(process.env.LOCALAPPDATA ?? "", "ClaudeMcpSecrets")) {
  if (!/^[0-9a-f]{16}$/.test(id)) throw new Error("invalid project id");
  return join(base, id);
}
export const secretFile = (id, name, base) => join(secretDir(id, base), `${name}.dpapi`);
export const metaFile = (id, name, base) => join(secretDir(id, base), `${name}.meta.json`);

// ---------------------------------------------------------------- Docker helpers
export function runCommand(file, args, options = {}) {
  const r = spawnSync(file, args, { encoding: "utf8", windowsHide: true, timeout: 30000, ...options });
  return { status: r.status, stdout: r.stdout ?? "", stderr: r.stderr ?? "", error: r.error };
}
export const runDocker = (args, options) => runCommand("docker", args, options);

/** Tab-separated, no --quiet: --quiet makes Docker ignore --format and print IDs only. */
export function containerListFormat() {
  const l = (key) => `{{.Label "${LABELS[key]}"}}`;
  return ["{{.ID}}", "{{.Names}}", l("project"), l("server"), l("pid"), l("start")].join("\t");
}

/** Strict parser: a line that is not exactly six well-formed fields is reported, never guessed at. */
export function parseContainerList(text) {
  const rows = [];
  const malformed = [];
  for (const line of String(text ?? "").split(/\r?\n/)) {
    if (!line.trim()) continue;
    const f = line.split("\t");
    const ok =
      f.length === 6 && /^[0-9a-f]{12,64}$/.test(f[0]) && /^[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(f[1]) &&
      /^[0-9a-f]{16}$/.test(f[2]) && NAME_PATTERN.test(f[3]) && /^[1-9]\d{0,9}$/.test(f[4]) && /^[1-9]\d{0,19}$/.test(f[5]);
    if (!ok) { malformed.push(line.slice(0, 80)); continue; }
    rows.push({ id: f[0], name: f[1], project: f[2], server: f[3], pid: Number(f[4]), start: f[5] });
  }
  return { rows, malformed };
}

/**
 * Decide which listed containers are provably orphaned.
 * `launcherStart(pid)` returns: null  -> no such process
 *                               string -> the process start stamp (compared with the label)
 *                               undefined / throws -> could not be determined
 * Only a container of the same project and server whose launcher is gone, or whose pid now belongs to a
 * different process (pid reuse), is removable. Everything else is kept, with the reason.
 */
export function decideOrphans({ rows, project, server, selfPid, launcherStart }) {
  const remove = [];
  const keep = [];
  for (const row of rows) {
    if (row.project !== project || row.server !== server) { keep.push({ id: row.id, reason: "other project or server" }); continue; }
    if (row.pid === selfPid) { keep.push({ id: row.id, reason: "this launcher" }); continue; }
    let start;
    try { start = launcherStart(row.pid); } catch { start = undefined; }
    if (start === undefined) keep.push({ id: row.id, reason: "launcher state unknown" });
    else if (start === null) remove.push({ id: row.id, reason: "launcher process is gone" });
    else if (String(start) === row.start) keep.push({ id: row.id, reason: "launcher is alive" });
    else remove.push({ id: row.id, reason: "launcher pid was reused by another process" });
  }
  return { remove, keep };
}

/** Lists this project's containers for this server and removes only the provably orphaned ones. */
export function reapOrphans({ docker, launcherStart, launcherStartFor, project, server, selfPid, log = () => {} }) {
  const ls = docker(["ps", "--filter", `label=${LABELS.project}=${project}`, "--filter", `label=${LABELS.server}=${server}`,
    "--format", containerListFormat()]);
  if (ls.error || ls.status !== 0) {
    log(`orphan check skipped: docker ps failed (${ls.error?.code ?? ls.status})`);
    return { removed: [], kept: [], skipped: "docker ps failed" };
  }
  const { rows, malformed } = parseContainerList(ls.stdout);
  for (const m of malformed) log(`orphan check ignored a malformed line: ${m}`);
  // launcherStartFor(pids) lets the caller look every pid up in one process-table query.
  const probe = launcherStart ?? launcherStartFor(rows.map((r) => r.pid));
  const { remove, keep } = decideOrphans({ rows, project, server, selfPid, launcherStart: probe });
  const removed = [];
  for (const item of remove) {
    const rm = docker(["rm", "-f", item.id]);
    if (rm.status === 0) removed.push(item); else { keep.push({ id: item.id, reason: "docker rm failed" }); log(`could not remove ${item.id}`); }
  }
  return { removed, kept: keep, malformed };
}

// ---------------------------------------------------------------- Windows PowerShell child processes
/**
 * Environment for a Windows PowerShell child: the inherited one without PSModulePath.
 * A parent started from another PowerShell edition (for example PowerShell 7) hands down module folders
 * Windows PowerShell cannot load; `ConvertTo-SecureString` then fails with "the module could not be
 * loaded". Without the variable Windows PowerShell builds its own default path. Only the child's copy is
 * changed; this process, the user and machine environments and the profiles are not touched.
 */
export function powershellEnv(extra = {}, base = process.env) {
  const env = {};
  for (const [key, value] of Object.entries(base)) {
    if (key.toLowerCase() !== "psmodulepath" && value !== undefined) env[key] = value;
  }
  return Object.assign(env, extra);
}

/** kind: executable | module-load | permission | timeout | dpapi-encrypt | dpapi-decrypt | unknown */
export class PowerShellError extends Error {
  constructor(kind, message) { super(message); this.name = "PowerShellError"; this.kind = kind; }
}

const HINTS = {
  executable: "powershell.exe could not be started",
  "module-load": "Windows PowerShell could not load one of its modules (check the PSModulePath it inherits)",
  permission: "access was denied",
  timeout: "PowerShell did not answer in time",
  "dpapi-encrypt": "the connection could not be protected for this Windows account",
  "dpapi-decrypt": "the stored connection could not be decrypted (protected by another Windows account, or damaged)",
  unknown: "PowerShell failed for an unknown reason",
};

/** operation: "encrypt" | "decrypt" | "query". Reads stderr to classify; it is never copied into a message. */
export function classifyPowerShellFailure(result, operation) {
  if (result.error) return result.error.code === "ETIMEDOUT" ? "timeout" : "executable";
  const text = String(result.stderr ?? "");
  if (/could not be loaded|Import-Module|already present|Microsoft\.PowerShell\.Security/i.test(text)) return "module-load";
  if (/access is denied|UnauthorizedAccess|not authorized/i.test(text)) return "permission";
  if (operation === "decrypt") return "dpapi-decrypt";
  if (operation === "encrypt") return "dpapi-encrypt";
  return "unknown";
}

function powershell(script, extraEnv, run, operation) {
  const r = run("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", script], { env: powershellEnv(extraEnv) });
  if (r.error || r.status !== 0 || !String(r.stdout ?? "").trim()) {
    const kind = classifyPowerShellFailure(r, operation);
    throw new PowerShellError(kind, `${operation} failed (${kind}): ${HINTS[kind]}`);
  }
  return String(r.stdout).trim();
}

// ---------------------------------------------------------------- process start stamps (PID reuse guard)
const START_SCRIPT =
  "$ids = $env:PGMCP_PIDS -split ',' | ForEach-Object { [int]$_ }; " +
  "foreach ($i in $ids) { $p = Get-Process -Id $i -ErrorAction SilentlyContinue; " +
  "if ($null -eq $p) { \"$i gone\" } else { try { \"$i \" + $p.StartTime.ToFileTimeUtc() } catch { \"$i unknown\" } } }";

/** Returns a function pid -> null | string | undefined, backed by one PowerShell call for all requested pids. */
export function windowsLauncherStart(pids, run = runCommand, onError = () => {}) {
  const table = new Map();
  try {
    for (const line of powershell(START_SCRIPT, { PGMCP_PIDS: pids.join(",") }, run, "query").split(/\r?\n/)) {
      const m = /^(\d+) (gone|unknown|\d+)$/.exec(line.trim());
      if (m) table.set(Number(m[1]), m[2] === "gone" ? null : m[2] === "unknown" ? undefined : m[2]);
    }
  } catch (e) { onError(e instanceof PowerShellError ? e.kind : "unknown"); /* unknown stays unknown: callers keep a container they cannot judge */ }
  return (pid) => (table.has(pid) ? table.get(pid) : undefined);
}

export function ownStartStamp(run = runCommand, onError) {
  return windowsLauncherStart([process.pid], run, onError)(process.pid);
}

// ---------------------------------------------------------------- DPAPI (current Windows account only)
/** The plain text travels in an environment variable of the child process, never on a command line. */
export function dpapiProtect(plain, run = runCommand) {
  return powershell("ConvertTo-SecureString $env:PGMCP_PLAIN -AsPlainText -Force | ConvertFrom-SecureString",
    { PGMCP_PLAIN: plain }, run, "encrypt");
}
export function dpapiUnprotect(blob, run = runCommand) {
  return powershell("[System.Net.NetworkCredential]::new('', (ConvertTo-SecureString $env:PGMCP_BLOB.Trim())).Password",
    { PGMCP_BLOB: blob }, run, "decrypt");
}

/** Non-secret parts of a PostgreSQL URI. The password is not returned. */
export function describeUri(uri) {
  let u;
  try { u = new URL(uri); } catch { throw new Error("not a valid URI"); }
  if (!/^postgres(ql)?:$/.test(u.protocol)) throw new Error("not a PostgreSQL URI");
  return { host: u.hostname.replace(/^\[|\]$/g, ""), port: Number(u.port || 5432), database: decodeURIComponent(u.pathname.replace(/^\//, "")), user: decodeURIComponent(u.username) };
}

/** The password of a URI, percent-decoded (a URI holds it encoded). Kept out of describeUri on purpose. */
export function passwordOf(uri) { return decodeURIComponent(new URL(uri).password); }

// ---------------------------------------------------------------- endpoint identity (register and launch)
export const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1", "host.docker.internal"]);

/** The endpoint must be loopback/Docker-host and name a database and user. Returns an error or null. */
export function endpointProblem(endpoint) {
  if (!LOOPBACK_HOSTS.has(endpoint.host)) return `host ${endpoint.host} is not a local development endpoint`;
  if (!endpoint.database) return "the URI names no database";
  if (!endpoint.user) return "the URI names no user";
  return null;
}

/** code: host | metadata | docker | not-running | ambiguous | unhealthy | other-project | port | credential | identity */
export class EndpointError extends Error {
  constructor(code, message) { super(message); this.name = "EndpointError"; this.code = code; }
}

/** Why the stored metadata cannot be trusted for this project, server and endpoint (or null). */
export function metadataProblem(meta, { id, name, endpoint }) {
  if (!meta || typeof meta !== "object") return "connection metadata is unreadable";
  if (meta.projectId !== id || meta.name !== name) return "connection metadata belongs to another project or server";
  for (const key of ["host", "port", "database", "user"]) {
    if (meta.endpoint?.[key] !== endpoint[key]) return `stored connection no longer matches the verified endpoint (${key}); run register.ps1 again`;
  }
  if (!meta.compose?.project || !meta.compose?.service) return "connection metadata has no Compose project and service; run register.ps1 again";
  return null;
}

/**
 * Proves that the URI points at THIS project's development database. The container is found by stable
 * Compose labels (project and service), never by a stored container id, so a rebuilt service still passes.
 * Nothing here falls back to another endpoint, another project or the Windows PostgreSQL port.
 */
export function verifyEndpoint({ endpoint, password, composeProject, service, nativeRoot, docker = runDocker }) {
  const problem = endpointProblem(endpoint);
  if (problem) throw new EndpointError("host", problem);
  if (!composeProject || !service) throw new EndpointError("metadata", "cannot verify the endpoint: the Compose project and service are not known");
  const fmt = '{{.ID}}\t{{.State}}\t{{.Status}}\t{{.Label "com.docker.compose.project.working_dir"}}';
  const ls = docker(["ps", "--filter", `label=com.docker.compose.project=${composeProject}`,
    "--filter", `label=com.docker.compose.service=${service}`, "--format", fmt]);
  if (ls.error || ls.status !== 0) throw new EndpointError("docker", "docker is not answering; the endpoint cannot be verified");
  const rows = ls.stdout.split(/\r?\n/).filter(Boolean).map((l) => l.split("\t"));
  if (rows.length === 0) throw new EndpointError("not-running", `expected exactly one running ${composeProject}/${service} container, found 0 (is the development database started?)`);
  if (rows.length > 1) throw new EndpointError("ambiguous", `expected exactly one running ${composeProject}/${service} container, found ${rows.length}`);
  const [id, state, status, workingDir] = rows[0];
  if (state !== "running" || /unhealthy|starting/.test(status)) throw new EndpointError("unhealthy", `container is ${state} (${status})`);
  let sameProject = false;
  try { sameProject = canonicalProjectRoot(workingDir) === canonicalProjectRoot(nativeRoot); } catch { /* not a local folder */ }
  if (!sameProject) throw new EndpointError("other-project", "the container belongs to a different project folder than --project-root");
  const ports = docker(["port", id, "5432/tcp"]);
  const published = String(ports.stdout ?? "").split(/\r?\n/).map((l) => /:(\d+)$/.exec(l.trim())?.[1]).filter(Boolean).map(Number);
  if (ports.status !== 0 || !published.includes(endpoint.port)) throw new EndpointError("port", `the container does not publish port ${endpoint.port}`);
  // Connect through the container's own non-loopback address: the stock image trusts 127.0.0.1, which
  // would accept any password, whereas other addresses require the real one.
  const q = docker(["exec", "-e", "PGPASSWORD", id, "sh", "-c", 'exec psql -h "$(hostname -i)" -U "$0" -d "$1" -tAc "$2"',
    endpoint.user, endpoint.database, "select current_database() || '|' || current_user || '|' || current_setting('server_version')"],
  { env: { ...process.env, PGPASSWORD: password } });
  if (q.status !== 0) throw new EndpointError("credential", "the credential does not open the database inside that container");
  const [database, user, version] = String(q.stdout).trim().split("|");
  if (database !== endpoint.database || user !== endpoint.user) throw new EndpointError("identity", "the server reports a different database or user than the URI");
  return { containerId: id.slice(0, 12), database, user, version };
}
