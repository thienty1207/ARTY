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

// ---------------------------------------------------------------- process start stamps (PID reuse guard)
const START_SCRIPT =
  "$ids = $env:PGMCP_PIDS -split ',' | ForEach-Object { [int]$_ }; " +
  "foreach ($i in $ids) { $p = Get-Process -Id $i -ErrorAction SilentlyContinue; " +
  "if ($null -eq $p) { \"$i gone\" } else { try { \"$i \" + $p.StartTime.ToFileTimeUtc() } catch { \"$i unknown\" } } }";

/** Returns a function pid -> null | string | undefined, backed by one PowerShell call for all requested pids. */
export function windowsLauncherStart(pids, run = runCommand) {
  const r = run("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", START_SCRIPT],
    { env: { ...process.env, PGMCP_PIDS: pids.join(",") } });
  const table = new Map();
  if (!r.error && r.status === 0) {
    for (const line of r.stdout.split(/\r?\n/)) {
      const m = /^(\d+) (gone|unknown|\d+)$/.exec(line.trim());
      if (m) table.set(Number(m[1]), m[2] === "gone" ? null : m[2] === "unknown" ? undefined : m[2]);
    }
  }
  return (pid) => (table.has(pid) ? table.get(pid) : undefined);
}

export function ownStartStamp(run = runCommand) {
  return windowsLauncherStart([process.pid], run)(process.pid);
}

// ---------------------------------------------------------------- DPAPI (current Windows account only)
/** The plain text travels in an environment variable of the child process, never on a command line. */
export function dpapiProtect(plain, run = runCommand) {
  const r = run("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command",
    "ConvertTo-SecureString $env:PGMCP_PLAIN -AsPlainText -Force | ConvertFrom-SecureString"],
  { env: { ...process.env, PGMCP_PLAIN: plain } });
  if (r.error || r.status !== 0 || !r.stdout.trim()) throw new Error("DPAPI protect failed");
  return r.stdout.trim();
}
export function dpapiUnprotect(blob, run = runCommand) {
  const r = run("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command",
    "[System.Net.NetworkCredential]::new('', (ConvertTo-SecureString $env:PGMCP_BLOB.Trim())).Password"],
  { env: { ...process.env, PGMCP_BLOB: blob } });
  if (r.error || r.status !== 0 || !r.stdout.trim()) throw new Error("DPAPI unprotect failed");
  return r.stdout.trim();
}

/** Non-secret parts of a PostgreSQL URI. The password is not returned. */
export function describeUri(uri) {
  let u;
  try { u = new URL(uri); } catch { throw new Error("not a valid URI"); }
  if (!/^postgres(ql)?:$/.test(u.protocol)) throw new Error("not a PostgreSQL URI");
  return { host: u.hostname.replace(/^\[|\]$/g, ""), port: Number(u.port || 5432), database: decodeURIComponent(u.pathname.replace(/^\//, "")), user: decodeURIComponent(u.username) };
}
