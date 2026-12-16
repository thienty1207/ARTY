import test from "node:test";
import assert from "node:assert/strict";
import { desiredRegistration, endpointProblem, findRegistrations, sameRegistration } from "../register.mjs";

const desired = desiredRegistration("D:\\Work\\app", "postgres-app-dev", "C:\\tools\\launch.mjs");

test("desired registration carries the project root and never a URI", () => {
  assert.deepEqual(desired.args, ["C:\\tools\\launch.mjs", "--project-root", "D:\\Work\\app", "postgres-app-dev", "--access-mode=unrestricted"]);
  assert.ok(!JSON.stringify(desired).includes("postgres://"));
});
test("sameRegistration ignores slash style and case, not content", () => {
  const entry = { type: "stdio", command: "node", args: ["c:/tools/launch.mjs", "--project-root", "d:/work/app", "postgres-app-dev", "--access-mode=unrestricted"], env: {} };
  assert.ok(sameRegistration(entry, desired));
  assert.ok(!sameRegistration({ ...entry, args: entry.args.slice(0, 4) }, desired));
  assert.ok(!sameRegistration({ ...entry, args: [...entry.args.slice(0, 4), "--access-mode=restricted"] }, desired));
  assert.ok(!sameRegistration({ ...entry, command: "python" }, desired));
  assert.ok(!sameRegistration(undefined, desired));
  // the pre-isolation registration (no project root) is "different", so register.ps1 replaces it
  assert.ok(!sameRegistration({ type: "stdio", command: "node", args: ["c:/tools/launch.mjs", "postgres-app-dev", "--access-mode=unrestricted"] }, desired));
});
test("findRegistrations treats both drive-letter spellings as one project and reports each key", () => {
  const canon = (p) => p.replaceAll("\\", "/").toLowerCase();
  const json = { projects: {
    "D:/Working/ARTY": { mcpServers: { "postgres-arty-dev": { command: "node", args: [] } } },
    "d:/Working/ARTY": { mcpServers: {} },
    "E:/Other": { mcpServers: { "postgres-arty-dev": { command: "node", args: [] } } },
  } };
  const found = findRegistrations(json, "D:\\Working\\ARTY", "postgres-arty-dev", canon);
  assert.deepEqual(found.map((f) => f.key), ["D:/Working/ARTY", "d:/Working/ARTY"]);
  assert.equal(found.filter((f) => f.entry).length, 1, "only one key holds the registration, E:/Other is a different project");
});
test("findRegistrations skips keys of deleted folders instead of failing", () => {
  const canon = (p) => { if (p.includes("gone")) throw new Error("ENOENT"); return p.toLowerCase(); };
  assert.deepEqual(findRegistrations({ projects: { "D:/gone": {}, "D:/here": {} } }, "D:/here", "postgres-a-dev", canon).map((f) => f.key), ["D:/here"]);
});
test("endpoints: only local hosts with a database and a user", () => {
  const ok = { host: "127.0.0.1", port: 15432, database: "arty", user: "arty" };
  assert.equal(endpointProblem(ok), null);
  assert.equal(endpointProblem({ ...ok, host: "host.docker.internal" }), null);
  assert.match(endpointProblem({ ...ok, host: "db.example.com" }), /not a local development endpoint/);
  assert.match(endpointProblem({ ...ok, host: "10.0.0.5" }), /not a local/);
  assert.match(endpointProblem({ ...ok, database: "" }), /no database/);
  assert.match(endpointProblem({ ...ok, user: "" }), /no user/);
});
