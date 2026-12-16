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
  EndpointError, canonicalProjectRoot, describeUri, dpapiProtect, dpapiUnprotect, endpointProblem, metaFile, metadataProblem,
  passwordOf, projectId, runCommand, verifyEndpoint,
  runDocker, secretDir, secretFile, validateServerName,
} from "./lib.mjs";

export { endpointProblem };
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
// ------------------------------------------------------------------ steps
class Refusal extends Error {}
const refuse = (m) => { throw new Refusal(m); };

function proveEndpoint(input) {
  try { return verifyEndpoint(input); } catch (e) { if (e instanceof EndpointError) refuse(e.message); throw e; }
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
/**
 * Registers one server for one project. Credential, metadata and the MCP entry change together or not at
 * all: every step that succeeded is undone if a later one fails (a failed rename, an unverifiable
 * registration, a credential that does not match its metadata). `deps` lets tests inject faults.
 */
export function register(options, env = process.env, deps = {}) {
  const { name, projectRoot, uriEnv, composeProject, service, fromLegacy, check } = options;
  const docker = deps.docker ?? runDocker;
  const run = deps.claude ?? claude;
  const protect = deps.dpapiProtect ?? dpapiProtect;
  const unprotect = deps.dpapiUnprotect ?? dpapiUnprotect;
  const fsx = { renameSync, copyFileSync, rmSync, ...deps.fs };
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
    uri = unprotect(readFileSync(legacy, "utf8"));
  } else {
    uri = env[uriEnv ?? "P2_DB_URI"];
  }
  if (!uri || !/^postgres(ql)?:\/\//.test(uri)) refuse("no PostgreSQL URI was supplied");
  const endpoint = describeUri(uri);
  const proof = proveEndpoint({ endpoint, password: passwordOf(uri), composeProject, service, nativeRoot, docker });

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

  const undo = [];
  /** Runs every undo step, even after one fails; returns how many failed. */
  const rollback = () => { let failed = 0; for (const step of undo.reverse()) { try { step(); } catch { failed += 1; } } return failed; };

  // 1. stage the credential next to its final location (not yet visible to the launcher)
  const dir = secretDir(id, base);
  mkdirSync(dir, { recursive: true });
  icaclsRestrict(dir);
  const suffix = randomBytes(4).toString("hex");
  const finalSecret = secretFile(id, name, base);
  const finalMeta = metaFile(id, name, base);
  const stagedSecret = `${finalSecret}.tmp-${suffix}`;
  const stagedMeta = `${finalMeta}.tmp-${suffix}`;
  const discard = () => { fsx.rmSync(stagedSecret, { force: true }); fsx.rmSync(stagedMeta, { force: true }); };
  try {
    writeFileSync(stagedSecret, protect(uri), "ascii");
    writeFileSync(stagedMeta, JSON.stringify({
      launcher: 2, projectId: id, name, environment: summary.environment, endpoint: summary.endpoint,
      compose: { project: composeProject, service }, verifiedAt: new Date().toISOString(),
    }, null, 2));

    // 2. register in local scope (idempotent)
    let action = "unchanged";
    const cwd = registered[0]?.key ?? registrations[0]?.key ?? nativeRoot;
    if (state !== "same") {
      const previous = registered[0]?.entry;
      if (registered.length > 1) refuse("the server is registered under more than one project key; resolve that by hand");
      if (previous) {
        const rm = run(["mcp", "remove", "--scope", "local", name], cwd);
        if (!rm.ok) refuse(`could not replace the old registration: ${rm.out}`);
      }
      const add = run(["mcp", "add", "--scope", "local", name, "--", desired.command, ...desired.args], cwd);
      if (!add.ok) {
        if (previous) run(["mcp", "add-json", "--scope", "local", name, JSON.stringify(previous)], cwd);
        refuse(`claude mcp add failed${previous ? " (the previous registration was restored)" : ""}: ${add.out}`);
      }
      undo.push(() => {
        run(["mcp", "remove", "--scope", "local", name], cwd);
        if (previous) run(["mcp", "add-json", "--scope", "local", name, JSON.stringify(previous)], cwd);
      });
      action = previous ? "replaced" : "added";
    }

    // 3. verify the registration as written
    const after = findRegistrations(JSON.parse(readFileSync(claudeJsonPath, "utf8")), nativeRoot, name).filter((r) => r.entry);
    if (after.length !== 1 || !sameRegistration(after[0].entry, desired)) refuse("the registration could not be verified after writing");

    // 4. commit credential and metadata as a pair, keeping the previous pair for rollback and as a backup
    for (const file of [finalSecret, finalMeta]) {
      const had = existsSync(file);
      if (had) fsx.copyFileSync(file, `${file}.prev`);
      undo.push(() => { if (had) fsx.copyFileSync(`${file}.prev`, file); else fsx.rmSync(file, { force: true }); });
    }
    fsx.renameSync(stagedSecret, finalSecret);
    fsx.renameSync(stagedMeta, finalMeta);

    // 5. what the launcher will read must agree with itself: decrypt it and compare with the metadata
    const stored = describeUri(unprotect(readFileSync(finalSecret, "ascii")));
    let storedMeta;
    try { storedMeta = JSON.parse(readFileSync(finalMeta, "utf8")); } catch { /* reported below */ }
    const disagreement = metadataProblem(storedMeta, { id, name, endpoint: stored });
    if (disagreement) refuse(`the stored credential and metadata do not agree after writing (${disagreement})`);
    return { ...summary, mode: "register", registration: action, registrationKeys: after.map((r) => r.key) };
  } catch (e) {
    const failed = rollback();
    if (failed > 0) {
      throw new Refusal(`registration failed (${e instanceof Refusal ? e.message : e.code ?? e.name}) and the rollback is INCOMPLETE (${failed} step(s) could not be undone); run register.ps1 -Check and compare before trusting this registration`);
    }
    if (e instanceof Refusal) throw e;
    throw new Refusal(`registration failed and was rolled back (${e.code ?? e.name})`);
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
