// PreToolUse hook for ARTY, registered in .claude/settings.json. The rules and their limits: arty-rules.mjs
import { readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const root = process.env.CLAUDE_PROJECT_DIR || fileURLToPath(new URL('../..', import.meta.url));
let input = {};
let reason;
try {
  input = JSON.parse(readFileSync(0, 'utf8'));
  const { decide } = await import('./arty-rules.mjs'); // in here, so that a broken rules file also counts as a failure
  reason = decide(input, { root, cwd: input.cwd || root, temp: [tmpdir(), input.scratchpad_dir] });
} catch (error) {
  // A broken guard must not lock the owner's own session; for a specialist it stays closed.
  reason = input?.agent_id ? `the guard failed (${error.message}). Report this in the handoff.` : null;
}
if (reason) {
  process.stderr.write(`ARTY guard: ${reason}\n`);
  process.exitCode = 2;
}
