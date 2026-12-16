// Registers a per-project PostgreSQL MCP in Claude Code LOCAL scope, after proving the endpoint.
//
//   node register.mjs --name postgres-<project>-dev|test --project-root <root> --uri-env VAR
//        --compose-project <docker compose project> --service <compose service>
//        [--from-legacy] [--check]
//
// Nothing is written until every check passes. Order: validate -> prove the endpoint belongs to this
// project -> stage the encrypted credential -> register (with rollback) -> verify the registration
// -> commit the credential. A failure at any step leaves the previous configuration untouched.
import { copyFileSync, existsSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  canonicalProjectRoot, describeUri, dpapiProtect, dpapiUnprotect, metaFile, projectId, runCommand,
  runDocker, secretDir, secretFile, validateServerName,
} from "./lib.mjs";

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1", "host.docker.internal"]);
const HERE = dirname(fileURLToPath(import.meta.url));

// ------------------------------------------------------------------ pure helpers (unit-tested)
export function desiredRegistration(nativeRoot, name, launchPath = join(HERE, "launch.mjs")) {
  return { type: "stdio", command: "node", args: [launchPath, "--project-root", nativeRoot, name, "--access-mode=unrestricted"] };
}
const norm = (s) => String(s).replaceAll("\\", "/").toLowerCase();
export function sameRegistration(entry, desired) {
  return Boolean(entry) && (entry.type ?? "stdio") === "stdio" && entry.command === desired.command &&
    Array.isArray(entry.args) && entry.args.length === desired.args.length &&
    entry.args.every((a, i) => norm(a) === norm(desired.args[i]));
}
/** Every ~/.claude.json project key that is the same folder as `root`, with its entry for `name` (if any). */
export function findRegistrations(claudeJson, root, name, canon = (p) => canonicalProjectRoot(p)) {
  const target = canon(root);
  const found = [];
  for (const [key, project] of Object.entries(claudeJson.projects ?? {})) {
    let same = false;
    try { same = canon(key) === target; } catch { /* a stale key for a deleted folder */ }
    if (same) found.push({ key, entry: project.mcpServers?.[name] });
  }
  return found;
}
/** The endpoint must be loopback/Docker-host and name a database. Returns an error or null. */
export function endpointProblem(endpoint) {
  if (!LOOPBACK_HOSTS.has(endpoint.host)) return `host ${endpoint.host} is not a local development endpoint`;
  if (!endpoint.database) return "the URI names no database";
  if (!endpoint.user) return "the URI names no user";
  return null;
}

// ------------------------------------------------------------------ steps
class Refusal extends Error {}
const refuse = (m) => { throw new Refusal(m); };

function proveEndpoint({ endpoint, password, composeProject, service, nativeRoot }) {
  if (!composeProject || !service) refuse("cannot verify the endpoint: --compose-project and --service are required");
  const problem = endpointProblem(endpoint);
  if (problem) refuse(problem);
  const fmt = '{{.ID}}\t{{.State}}\t{{.Status}}\t{{.Label "com.docker.compose.project.working_dir"}}';
  const ls = runDocker(["ps", "--filter", `label=com.docker.compose.project=${composeProject}`,
    "--filter", `label=com.docker.compose.service=${service}`, "--format", fmt]);
  if (ls.error || ls.status !== 0) refuse("docker is not answering; the endpoint cannot be verified");
  const rows = ls.stdout.split(/\r?\n/).filter(Boolean).map((l) => l.split("\t"));
  if (rows.length !== 1) refuse(`expected exactly one running ${composeProject}/${service} container, found ${rows.length}`);
  const [id, state, status, workingDir] = rows[0];
  if (state !== "running" || /unhealthy|starting/.test(status)) refuse(`container is ${state} (${status})`);
  let sameProject = false;
  try { sameProject = canonicalProjectRoot(workingDir) === canonicalProjectRoot(nativeRoot); } catch { /* not a local folder */ }
  if (!sameProject) refuse("the container belongs to a different project folder than --project-root");
  const ports = runDocker(["port", id, "5432/tcp"]);
  const published = ports.stdout.split(/\r?\n/).map((l) => /:(\d+)$/.exec(l.trim())?.[1]).filter(Boolean).map(Number);
  if (ports.status !== 0 || !published.includes(endpoint.port)) refuse(`the container does not publish port ${endpoint.port}`);
  // Connect through the container's own non-loopback address: the stock image trusts 127.0.0.1, which
  // would accept any password, whereas other addresses require the real one.
  const q = runDocker(["exec", "-e", "PGPASSWORD", id, "sh", "-c", 'exec psql -h "$(hostname -i)" -U "$0" -d "$1" -tAc "$2"',
    endpoint.user, endpoint.database, "select current_database() || '|' || current_user || '|' || current_setting('server_version')"],
  { env: { ...process.env, PGPASSWORD: password } });
  if (q.status !== 0) refuse("the credential does not open the database inside that container");
  const [database, user, version] = q.stdout.trim().split("|");
  if (database !== endpoint.database || user !== endpoint.user) refuse("the server reports a different database or user than the URI");
  return { containerId: id.slice(0, 12), database, user, version, workingDirMatches: true };
}

function icaclsRestrict(dir) {
  const who = runCommand("whoami", []).stdout.trim();
  if (!who) refuse("could not determine the current Windows account");
  const r = runCommand("icacls", [dir, "/inheritance:r", "/grant:r", `${who}:(OI)(CI)F`]);
  if (r.status !== 0) refuse("could not restrict the credential folder to this Windows account");
}

function claude(args, cwd) {
  const r = runCommand("claude", args, { cwd, timeout: 120000 });
  return { ok: r.status === 0, out: (r.stdout + r.stderr).trim().slice(0, 300) };
}

// ------------------------------------------------------------------ main
export function register(options, env = process.env) {
  const { name, projectRoot, uriEnv, composeProject, service, fromLegacy, check } = options;
  const nameError = validateServerName(name);
  if (nameError) refuse(nameError);
  if (!projectRoot) refuse("--project-root is required");
  const nativeRoot = realpathSync.native(projectRoot);
  const id = projectId(nativeRoot);
  const base = env.CLAUDE_MCP_SECRETS_DIR || undefined;

  let uri;
  if (fromLegacy) {
    const legacy = join(base ?? join(env.LOCALAPPDATA ?? "", "ClaudeMcpSecrets"), `${name}.dpapi`);
    if (!existsSync(legacy)) refuse("no legacy credential file for this server name");
    uri = dpapiUnprotect(readFileSync(legacy, "utf8"));
  } else {
    uri = env[uriEnv ?? "P2_DB_URI"];
  }
  if (!uri || !/^postgres(ql)?:\/\//.test(uri)) refuse("no PostgreSQL URI was supplied");
  const endpoint = describeUri(uri);
  const password = new URL(uri).password;
  const proof = proveEndpoint({ endpoint, password, composeProject, service, nativeRoot });

  const claudeJsonPath = join(env.USERPROFILE ?? "", ".claude.json");
  const claudeJson = JSON.parse(readFileSync(claudeJsonPath, "utf8"));
  const desired = desiredRegistration(nativeRoot, name);
  const registrations = findRegistrations(claudeJson, nativeRoot, name);
  const registered = registrations.filter((r) => r.entry);
  const summary = {
    name, projectId: id, environment: name.endsWith("-test") ? "test" : "dev",
    endpoint: { host: endpoint.host, port: endpoint.port, database: endpoint.database, user: endpoint.user },
    proof, accessMode: "unrestricted", registrationKeys: registered.map((r) => r.key),
  };
  const state = registered.length === 0 ? "absent" : registered.length === 1 && sameRegistration(registered[0].entry, desired) ? "same" : "different";
  if (check) return { ...summary, mode: "check", registration: state };

  // 1. stage the credential next to its final location (not yet visible to the launcher)
  const dir = secretDir(id, base);
  mkdirSync(dir, { recursive: true });
  icaclsRestrict(dir);
  const suffix = randomBytes(4).toString("hex");
  const stagedSecret = `${secretFile(id, name, base)}.tmp-${suffix}`;
  const stagedMeta = `${metaFile(id, name, base)}.tmp-${suffix}`;
  const discard = () => { rmSync(stagedSecret, { force: true }); rmSync(stagedMeta, { force: true }); };
  try {
    writeFileSync(stagedSecret, dpapiProtect(uri), "ascii");
    writeFileSync(stagedMeta, JSON.stringify({
      launcher: 2, projectId: id, name, environment: summary.environment, endpoint: summary.endpoint,
      compose: { project: composeProject, service }, verifiedAt: new Date().toISOString(),
    }, null, 2));

    // 2. register in local scope (idempotent; rollback on failure)
    let action = "unchanged";
    const cwd = registered[0]?.key ?? registrations[0]?.key ?? nativeRoot;
    if (state !== "same") {
      const previous = registered[0]?.entry;
      if (registered.length > 1) refuse("the server is registered under more than one project key; resolve that by hand");
      if (previous) {
        const rm = claude(["mcp", "remove", "--scope", "local", name], cwd);
        if (!rm.ok) refuse(`could not replace the old registration: ${rm.out}`);
      }
      const add = claude(["mcp", "add", "--scope", "local", name, "--", desired.command, ...desired.args], cwd);
      if (!add.ok) {
        if (previous) claude(["mcp", "add-json", "--scope", "local", name, JSON.stringify(previous)], cwd);
        refuse(`claude mcp add failed${previous ? " (the previous registration was restored)" : ""}: ${add.out}`);
      }
      action = previous ? "replaced" : "added";
    }

    // 3. verify the registration as written, then commit the credential
    const after = findRegistrations(JSON.parse(readFileSync(claudeJsonPath, "utf8")), nativeRoot, name).filter((r) => r.entry);
    if (after.length !== 1 || !sameRegistration(after[0].entry, desired)) refuse("the registration could not be verified after writing");
    const finalSecret = secretFile(id, name, base);
    if (existsSync(finalSecret)) copyFileSync(finalSecret, `${finalSecret}.prev`);
    renameSync(stagedSecret, finalSecret);
    renameSync(stagedMeta, metaFile(id, name, base));
    return { ...summary, mode: "register", registration: action, registrationKeys: after.map((r) => r.key) };
  } finally {
    discard();
  }
}

function parse(argv) {
  const o = { uriEnv: "P2_DB_URI" };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--from-legacy") o.fromLegacy = true;
    else if (a === "--check") o.check = true;
    else if (a.startsWith("--") && argv[i + 1] !== undefined) o[a.slice(2).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = argv[++i];
    else refuse(`unknown argument ${a}`);
  }
  return o;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === realpathSync(process.argv[1])) {
  try {
    process.stdout.write(JSON.stringify(register(parse(process.argv.slice(2))), null, 2) + "\n");
  } catch (e) {
    process.stderr.write(`register refused: ${e instanceof Refusal ? e.message : `unexpected failure (${e.message})`}\n`);
    process.exit(e instanceof Refusal ? 3 : 4);
  }
}
