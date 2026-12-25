// PreToolUse hook for ARTY, registered in .claude/settings.json and in the agent files. The rules and their limits: arty-rules.mjs
// Exit 0 allows, exit 2 refuses. Any other exit is a failure, and the registration decides: onFailure "block" stops delegation, the
// database, Graphify and every specialist; without it the main session keeps its shell and editor, to repair the guard. The agent files
// pass the word "specialist" only to keep the two registrations of a shell or edit call distinct: both run (checked on 2.1.358).
import { readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const root = process.env.CLAUDE_PROJECT_DIR || fileURLToPath(new URL('../..', import.meta.url));
let input = {};
try {
  input = JSON.parse(readFileSync(0, 'utf8'));
  const { decide, drift } = await import('./arty-rules.mjs'); // in here, so that a broken rules file also counts as a failure
  const options = { root, cwd: input.cwd || root, temp: [tmpdir(), input.scratchpad_dir], env: process.env };
  const reason = decide(input, options);
  const notice = !reason && input.tool_name === 'Agent' ? drift(input, options) : null;
  if (reason) {
    process.stderr.write(`ARTY guard: ${reason}\n`);
    process.exitCode = 2;
  } else if (notice) {
    process.stdout.write(JSON.stringify({
      systemMessage: `ARTY guard: ${notice}`, hookSpecificOutput: { hookEventName: 'PreToolUse', additionalContext: `ARTY guard: ${notice}` },
    }));
  }
} catch (error) {
  const where = [root, root.replaceAll('\\', '/'), root.replaceAll('/', '\\')].reduce((text, path) => text.replaceAll(path, '.'), error.message); // no personal path
  process.stderr.write(`ARTY guard failed: ${where}. Repair .claude/hooks, or see "Khi hook hỏng" in docs/agents/multi-agent.md.\n`);
  process.exitCode = input?.agent_id ? 2 : 1; // a specialist stays stopped even where its agent file's hook was skipped
}
