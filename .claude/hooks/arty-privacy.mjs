// PreToolUse hook for ARTY, registered in .claude/settings.json for the main session and every specialist. Rules: arty-privacy-rules.mjs
// Exit 0 allows, exit 2 refuses. Any other exit is a failure: shell, MCP and unknown tools are then refused (onFailure "block"), while the
// file tools go on, because settings.json denies the same folders by itself and the hook has to stay repairable. It is separate from
// arty-guard.mjs so that a mistake in the team's rules cannot switch this one off.
// It works when Grep with the path arty-private/guard-check is refused with "ARTY privacy" (for Read, settings.json answers first).
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { privacyProblem } from './arty-privacy-rules.mjs';

const root = process.env.CLAUDE_PROJECT_DIR || fileURLToPath(new URL('../..', import.meta.url));
try {
  const reason = privacyProblem(JSON.parse(readFileSync(0, 'utf8')), { root });
  if (reason) {
    process.stderr.write(`ARTY privacy: ${reason}\n`);
    process.exitCode = 2;
  }
} catch (error) {
  process.stderr.write(`ARTY privacy failed (${error.name}). Repair .claude/hooks/arty-privacy*.mjs, or see docs/agents/data-privacy.md.\n`);
  process.exitCode = 1;
}
