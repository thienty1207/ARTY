// Windows PowerShell started by Node must not depend on the PSModulePath it inherits.
// Real Windows PowerShell, synthetic data only. Reproduces the failure Codex Astra saw when the parent
// process came from another PowerShell edition: `ConvertTo-SecureString` was "found in the module
// Microsoft.PowerShell.Security, but the module could not be loaded".
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import {
  PowerShellError, classifyPowerShellFailure, dpapiProtect, dpapiUnprotect, ownStartStamp,
  powershellEnv, windowsLauncherStart,
} from "../lib.mjs";

const SECRET = "p@ss/w:rd#1 $x `y' \"z\" %41 ;&|";

/** A Microsoft.PowerShell.Security module that is newer than the built-in one and cannot be loaded. */
function brokenModuleRoot() {
  const root = mkdtempSync(join(tmpdir(), "pgmcp-psmod-"));
  const dir = join(root, "Microsoft.PowerShell.Security");
  mkdirSync(dir);
  writeFileSync(join(dir, "Microsoft.PowerShell.Security.psd1"),
    "@{ ModuleVersion='7.9.0.0'; GUID='00000000-0000-0000-0000-0000000000aa'; PowerShellVersion='3.0';\n" +
    "RootModule='Missing.Security.dll'; CmdletsToExport=@('ConvertTo-SecureString','ConvertFrom-SecureString') }\n");
  return root;
}

function withPsModulePath(value, fn) {
  const had = Object.prototype.hasOwnProperty.call(process.env, "PSModulePath");
  const before = process.env.PSModulePath;
  if (value === undefined) delete process.env.PSModulePath; else process.env.PSModulePath = value;
  try { return fn(); } finally { if (had) process.env.PSModulePath = before; else delete process.env.PSModulePath; }
}

test("normal environment: DPAPI round trip keeps every character", () => {
  assert.equal(dpapiUnprotect(dpapiProtect(SECRET)), SECRET);
});

test("no PSModulePath at all: DPAPI round trip works", () => {
  withPsModulePath(undefined, () => assert.equal(dpapiUnprotect(dpapiProtect(SECRET)), SECRET));
});

test("an incompatible module path inherited from the parent does not break DPAPI", () => {
  const root = brokenModuleRoot();
  try {
    withPsModulePath(`${root};${process.env.PSModulePath ?? ""}`, () => {
      assert.equal(dpapiUnprotect(dpapiProtect(SECRET)), SECRET);
    });
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("the child environment drops PSModulePath in any letter case and keeps the rest", () => {
  const env = powershellEnv({ PGMCP_X: "1" }, { Path: "p", PSMODULEPATH: "bad", psmodulepath: "bad2", KEEP: "k" });
  assert.deepEqual(Object.keys(env).sort(), ["KEEP", "PGMCP_X", "Path"]);
});

test("the inherited environment is not modified", () => {
  withPsModulePath("C:\\Somewhere", () => { powershellEnv({}); assert.equal(process.env.PSModulePath, "C:\\Somewhere"); });
});

test("process start time: own pid has a stamp, a dead pid is reported gone, even with a bad module path", () => {
  const root = brokenModuleRoot();
  try {
    withPsModulePath(`${root};${process.env.PSModulePath ?? ""}`, () => {
      assert.match(String(ownStartStamp()), /^\d{15,}$/);
      assert.equal(windowsLauncherStart([2147483000])(2147483000), null);
    });
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("a malformed credential is a DPAPI decrypt failure, and the text is not echoed", () => {
  const junk = "not-a-protected-blob-XYZ-synthetic";
  assert.throws(() => dpapiUnprotect(junk), (e) => {
    assert.ok(e instanceof PowerShellError);
    assert.equal(e.kind, "dpapi-decrypt");
    assert.ok(!e.message.includes(junk));
    return true;
  });
});

test("an empty credential is a DPAPI decrypt failure", () => {
  assert.throws(() => dpapiUnprotect("   "), (e) => e instanceof PowerShellError && e.kind === "dpapi-decrypt");
});

/**
 * A DPAPI payload exactly as the previous launcher wrote it: the same PowerShell script, a plain `spawnSync`.
 * Deliberately NOT built with powershellEnv() or dpapiProtect(), so "old format still decrypts" cannot
 * pass just because the new code agrees with itself. Only this fixture's own child environment is
 * cleaned of PSModulePath (inline, here), so the fixture works whatever module path the parent inherited;
 * the process environment, the user's profile and the registry are not touched.
 */
function legacyPayload(secret) {
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => key.toLowerCase() !== "psmodulepath"));
  const written = spawnSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command",
    "ConvertTo-SecureString $env:OLD_PLAIN -AsPlainText -Force | ConvertFrom-SecureString"],
  { encoding: "utf8", windowsHide: true, env: { ...env, OLD_PLAIN: secret } });
  assert.equal(written.status, 0, "the legacy fixture itself could not be created (not a test of the implementation)");
  assert.match(written.stdout.trim(), /^[0-9a-f]{100,}$/i);
  return written.stdout.trim();
}

test("legacy payload: a credential written the old way still decrypts with the new implementation", () => {
  const blob = legacyPayload(SECRET);
  assert.equal(dpapiUnprotect(blob), SECRET);
});

test("legacy payload: it also decrypts when the parent process inherited an incompatible module path", () => {
  const root = brokenModuleRoot();
  try {
    const blob = legacyPayload(SECRET); // made before the broken path is in place, as an old file on disk would be
    withPsModulePath(`${root};${process.env.PSModulePath ?? ""}`, () => assert.equal(dpapiUnprotect(blob), SECRET));
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("legacy payload: the fixture works whatever module path the parent inherited", () => {
  const root = brokenModuleRoot();
  try {
    withPsModulePath(`${root};${process.env.PSModulePath ?? ""}`, () => assert.ok(legacyPayload("another synthetic value").length > 100));
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test("the payload the new code writes is a normal DPAPI payload an old, plain PowerShell can read", () => {
  const blob = dpapiProtect(SECRET);
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => key.toLowerCase() !== "psmodulepath"));
  const read = spawnSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command",
    "[System.Net.NetworkCredential]::new('', (ConvertTo-SecureString $env:OLD_BLOB.Trim())).Password"],
  { encoding: "utf8", windowsHide: true, env: { ...env, OLD_BLOB: blob } });
  assert.equal(read.status, 0);
  assert.equal(read.stdout.replace(/\r?\n$/, ""), SECRET);
});

test("a failure to read start times reaches the caller with its kind, not just 'unknown'", () => {
  const kinds = [];
  const broken = () => ({ error: Object.assign(new Error("spawn"), { code: "ENOENT" }), status: null, stdout: "", stderr: "" });
  assert.equal(windowsLauncherStart([123], broken, (kind) => kinds.push(kind))(123), undefined);
  assert.deepEqual(kinds, ["executable"]);
  const moduleBroken = () => ({ status: 1, stdout: "", stderr: "The member Sddl is already present." });
  windowsLauncherStart([123], moduleBroken, (kind) => kinds.push(kind));
  assert.deepEqual(kinds, ["executable", "module-load"]);
});

test("failures are told apart", () => {
  const fake = (r) => ({ error: undefined, status: 1, stdout: "", stderr: "", ...r });
  assert.equal(classifyPowerShellFailure(fake({ error: Object.assign(new Error("x"), { code: "ENOENT" }) }), "decrypt"), "executable");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "The 'ConvertTo-SecureString' command was found in the module 'Microsoft.PowerShell.Security', but the module could not be loaded." }), "decrypt"), "module-load");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "The member AuditToString is already present." }), "encrypt"), "module-load");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "Key not valid for use in specified state." }), "decrypt"), "dpapi-decrypt");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "Access is denied." }), "decrypt"), "permission");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "something else" }), "encrypt"), "dpapi-encrypt");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "something else" }), "decrypt"), "dpapi-decrypt");
  assert.equal(classifyPowerShellFailure(fake({ stderr: "" , status: null, error: Object.assign(new Error("t"), { code: "ETIMEDOUT" }) }), "decrypt"), "timeout");
});
