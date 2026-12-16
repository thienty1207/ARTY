// Read-only discovery of a project's own development PostgreSQL from its Docker Compose file.
//
//   node detect.mjs [--project-root DIR] [--service NAME]          summary as JSON (never the password)
//   node detect.mjs [--project-root DIR] [--service NAME] --uri    only the URI, for capture into a variable:
//       $env:P2_DB_URI = node detect.mjs --project-root $root --uri
//
// It asks `docker compose config --format json` (interpolated, so `${VAR}` and .env are resolved) and
// starts nothing. It never touches another project's compose file. It does not read secrets files:
// a password that lives in POSTGRES_PASSWORD_FILE is reported as unsupported.
import { realpathSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { runCommand, runDocker } from "./lib.mjs";

export class DetectError extends Error {
  /** code: no-compose | tty | no-postgres | ambiguous | unknown-service | no-port | no-password */
  constructor(code, message) { super(message); this.name = "DetectError"; this.code = code; }
}

const POSTGRES_IMAGE = /(^|\/)(postgres|postgis\/postgis|pgvector\/pgvector|timescale\/timescaledb(-ha)?|bitnami\/postgresql)(:|@|$)/i;

function envOf(service) {
  const e = service.environment ?? {};
  if (!Array.isArray(e)) return Object.fromEntries(Object.entries(e).map(([k, v]) => [k, v == null ? "" : String(v)]));
  return Object.fromEntries(e.map((item) => { const i = item.indexOf("="); return i < 0 ? [item, ""] : [item.slice(0, i), item.slice(i + 1)]; }));
}
const isPostgres = (s) => POSTGRES_IMAGE.test(String(s.image ?? ""));

/** Parsed `docker compose config --format json` -> the one PostgreSQL service (no password in the result). */
export function detectPostgres(config, { service } = {}) {
  const services = config?.services ?? {};
  const candidates = Object.entries(services).filter(([, s]) => isPostgres(s)).map(([name]) => name);
  if (candidates.length === 0) throw new DetectError("no-postgres", "this Compose project has no PostgreSQL service");
  let chosen = service;
  if (chosen) {
    if (!services[chosen]) throw new DetectError("unknown-service", `no service named ${chosen}; PostgreSQL services: ${candidates.join(", ")}`);
  } else if (candidates.length > 1) {
    throw new DetectError("ambiguous", `several PostgreSQL services (${candidates.join(", ")}); say which one is the development database`);
  } else chosen = candidates[0];

  const s = services[chosen];
  const env = envOf(s);
  const published = (s.ports ?? []).find((p) => Number(p.target) === 5432 && p.published && Number(p.published) > 0);
  if (!published) throw new DetectError("no-port", `service ${chosen} does not publish 5432 on the host, so the MCP cannot reach it`);
  const user = env.POSTGRES_USER || "postgres";
  return {
    composeProject: config.name,
    service: chosen,
    image: s.image,
    host: "localhost", // the MCP container rewrites it to the Docker host; its own 127.0.0.1 is itself
    port: Number(published.published),
    database: env.POSTGRES_DB || user,
    user,
    passwordPresent: Boolean(env.POSTGRES_PASSWORD),
    passwordFile: Boolean(env.POSTGRES_PASSWORD_FILE),
    otherPostgresServices: candidates.filter((c) => c !== chosen),
  };
}

/** The connection URI, percent-encoded. Only for capture into an environment variable; never print it. */
export function uriFor(found, config) {
  const env = envOf(config.services[found.service]);
  if (!env.POSTGRES_PASSWORD) {
    throw new DetectError("no-password", env.POSTGRES_PASSWORD_FILE
      ? "the password is in POSTGRES_PASSWORD_FILE, which this helper does not read; supply the URI another way"
      : "the Compose file sets no POSTGRES_PASSWORD for that service");
  }
  return `postgresql://${encodeURIComponent(found.user)}:${encodeURIComponent(env.POSTGRES_PASSWORD)}@${found.host}:${found.port}/${encodeURIComponent(found.database)}`;
}

/** Is the service running right now? A question for Docker; changes nothing. */
export function isRunning(found, docker = runDocker) {
  const r = docker(["ps", "--filter", `label=com.docker.compose.project=${found.composeProject}`,
    "--filter", `label=com.docker.compose.service=${found.service}`, "--format", "{{.State}}"]);
  return r.status === 0 && r.stdout.split(/\r?\n/).filter(Boolean).length === 1 && /^running$/m.test(r.stdout);
}

/** A URI holds the password: it may be captured into a variable or a pipe, never shown on a terminal. */
export function mayPrintUri(stream) { return !stream.isTTY; }

export function readCompose(projectRoot, run = runCommand) {
  const r = run("docker", ["compose", "config", "--format", "json"], { cwd: projectRoot });
  if (r.error || r.status !== 0) throw new DetectError("no-compose", "no usable Docker Compose configuration in this folder (docker compose config failed)");
  try { return JSON.parse(r.stdout); } catch { throw new DetectError("no-compose", "docker compose config did not return JSON"); }
}

if (process.argv[1] && fileURLToPath(import.meta.url) === realpathSync(process.argv[1])) {
  const args = process.argv.slice(2);
  const opt = (name) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : undefined; };
  try {
    const root = opt("--project-root") ?? process.cwd();
    const config = readCompose(root);
    const found = detectPostgres(config, { service: opt("--service") });
    if (args.includes("--uri")) {
      if (!mayPrintUri(process.stdout)) throw new DetectError("tty", "--uri would print the password to a terminal; capture it: $env:P2_DB_URI = node detect.mjs --uri ...");
      process.stdout.write(uriFor(found, config));
    }
    else process.stdout.write(JSON.stringify({ ...found, running: isRunning(found) }, null, 2) + "\n");
  } catch (e) {
    process.stderr.write(`detect: ${e instanceof DetectError ? `${e.code}: ${e.message}` : `unexpected failure (${e.message})`}\n`);
    process.exit(e instanceof DetectError ? 3 : 4);
  }
}
