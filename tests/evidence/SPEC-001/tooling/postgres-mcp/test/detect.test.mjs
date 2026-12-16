// detect.mjs: which Compose service is this project's PostgreSQL, and what URI does it publish?
// Pure parsing of `docker compose config --format json` output; synthetic values only.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DetectError, detectPostgres, isRunning, mayPrintUri, readCompose, uriFor } from "../detect.mjs";

const pg = (over = {}) => ({
  image: "postgres:18-alpine",
  environment: { POSTGRES_USER: "app", POSTGRES_PASSWORD: "p@ss/w:rd#1 %41", POSTGRES_DB: "appdb" },
  ports: [{ mode: "ingress", host_ip: "127.0.0.1", target: 5432, published: "15432", protocol: "tcp" }],
  ...over,
});
const compose = (services, name = "myproj") => ({ name, services });

test("one PostgreSQL service is found, with project name, port, database and user (no password in the summary)", () => {
  const r = detectPostgres(compose({ db: pg(), cache: { image: "redis:8-alpine" } }));
  assert.equal(r.composeProject, "myproj");
  assert.equal(r.service, "db");
  assert.deepEqual({ host: r.host, port: r.port, database: r.database, user: r.user }, { host: "localhost", port: 15432, database: "appdb", user: "app" });
  assert.equal(r.passwordPresent, true);
  assert.ok(!JSON.stringify(r).includes("p@ss"));
});

test("the URI is percent-encoded and decodes back to the password", () => {
  const uri = uriFor(detectPostgres(compose({ db: pg() })), compose({ db: pg() }));
  assert.match(uri, /^postgresql:\/\/app:[^@/]+@localhost:15432\/appdb$/);
  assert.equal(decodeURIComponent(new URL(uri).password), "p@ss/w:rd#1 %41");
});

test("common PostgreSQL images are recognised, other databases are not", () => {
  for (const image of ["postgres:17", "pgvector/pgvector:pg17", "postgis/postgis:16-3.4", "timescale/timescaledb:latest-pg16", "docker.io/library/postgres:18"]) {
    assert.equal(detectPostgres(compose({ any: pg({ image }) })).service, "any", image);
  }
  assert.throws(() => detectPostgres(compose({ m: { image: "mysql:8", environment: { MYSQL_ROOT_PASSWORD: "x" }, ports: [] } })), (e) => e.code === "no-postgres");
});

test("no PostgreSQL in the project, or no services at all", () => {
  assert.throws(() => detectPostgres(compose({ cache: { image: "redis:8" } })), (e) => e instanceof DetectError && e.code === "no-postgres");
  assert.throws(() => detectPostgres({ name: "x" }), (e) => e.code === "no-postgres");
});

test("two PostgreSQL services are ambiguous unless one is named", () => {
  const c = compose({ db: pg(), analytics: pg({ ports: [{ host_ip: "127.0.0.1", target: 5432, published: "15433" }] }) });
  assert.throws(() => detectPostgres(c), (e) => e.code === "ambiguous" && /db, analytics/.test(e.message));
  assert.equal(detectPostgres(c, { service: "analytics" }).port, 15433);
  assert.throws(() => detectPostgres(c, { service: "nope" }), (e) => e.code === "unknown-service");
});

test("a port that is not published on the host cannot be used", () => {
  assert.throws(() => detectPostgres(compose({ db: pg({ ports: [] }) })), (e) => e.code === "no-port");
  assert.throws(() => detectPostgres(compose({ db: pg({ ports: [{ target: 5432 }] }) })), (e) => e.code === "no-port");
});

test("the host is `localhost`: the MCP runs in a container, whose own 127.0.0.1 is not the Docker host", () => {
  const r = detectPostgres(compose({ db: pg({ ports: [{ host_ip: "0.0.0.0", target: 5432, published: "5433" }] }) }));
  assert.equal(r.host, "localhost");
  assert.equal(r.port, 5433);
});

test("defaults: user is postgres and the database is named after the user", () => {
  const r = detectPostgres(compose({ db: pg({ environment: { POSTGRES_PASSWORD: "x" } }) }));
  assert.equal(r.user, "postgres");
  assert.equal(r.database, "postgres");
});

test("environment given as a list is understood", () => {
  const r = detectPostgres(compose({ db: pg({ environment: ["POSTGRES_USER=u2", "POSTGRES_PASSWORD=pw", "POSTGRES_DB=d2"] }) }));
  assert.deepEqual([r.user, r.database, r.passwordPresent], ["u2", "d2", true]);
});

test("no password in the compose file: stated, never guessed", () => {
  const r = detectPostgres(compose({ db: pg({ environment: { POSTGRES_USER: "a" } }) }));
  assert.equal(r.passwordPresent, false);
  assert.throws(() => uriFor(r, compose({ db: pg({ environment: { POSTGRES_USER: "a" } }) })), (e) => e.code === "no-password");
});

test("a password that lives in a secrets file is not supported and says so", () => {
  const c = compose({ db: pg({ environment: { POSTGRES_USER: "a", POSTGRES_PASSWORD_FILE: "/run/secrets/pw" } }) });
  assert.throws(() => uriFor(detectPostgres(c), c), (e) => e.code === "no-password" && /PASSWORD_FILE/.test(e.message));
});

test("a URI is never printed to a terminal", () => {
  assert.equal(mayPrintUri({ isTTY: true }), false);
  assert.equal(mayPrintUri({ isTTY: false }), true);
  assert.equal(mayPrintUri({}), true);
});

test("bitnami/postgresql is recognised", () => {
  assert.equal(detectPostgres(compose({ db: pg({ image: "bitnami/postgresql:17" }) })).service, "db");
});

test("readCompose: a docker failure and non-JSON output are both 'no usable compose'", () => {
  assert.throws(() => readCompose("x", () => ({ status: 1, stdout: "", stderr: "no configuration file" })), (e) => e.code === "no-compose");
  assert.throws(() => readCompose("x", () => ({ status: 0, stdout: "not json", stderr: "" })), (e) => e.code === "no-compose");
  assert.deepEqual(readCompose("x", () => ({ status: 0, stdout: '{"name":"p"}', stderr: "" })), { name: "p" });
});

test("isRunning: exactly one running container, nothing else", () => {
  const found = { composeProject: "p", service: "db" };
  assert.equal(isRunning(found, () => ({ status: 0, stdout: "running\n", stderr: "" })), true);
  assert.equal(isRunning(found, () => ({ status: 0, stdout: "", stderr: "" })), false);
  assert.equal(isRunning(found, () => ({ status: 0, stdout: "exited\n", stderr: "" })), false);
  assert.equal(isRunning(found, () => ({ status: 0, stdout: "running\nrunning\n", stderr: "" })), false);
  assert.equal(isRunning(found, () => ({ status: 1, stdout: "running\n", stderr: "x" })), false);
});
