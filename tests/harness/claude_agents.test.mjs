// Offline checks for the ARTY agent team in .claude/: roles, tools, shared text, settings and the guard hook.
// They need no Claude account, plugin or personal file, and never call a model.
//   node --test tests/harness/claude_agents.test.mjs
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { REPOSITORY, ZONES, commandProblem, decide, drift, mayEdit, sqlProblem } from '../../.claude/hooks/arty-rules.mjs';

const root = fileURLToPath(new URL('../..', import.meta.url));
const read = (path) => readFileSync(join(root, path), 'utf8').replaceAll('\r\n', '\n');

const OPUS = 'claude-opus-5-6';
const SONNET = 'claude-sonnet-5-6';
const ORCHESTRATOR = 'arty-orchestrator';
const ROLES = {
  [ORCHESTRATOR]: [OPUS, 'xhigh'],
  'arty-mobile-engineer': [SONNET, 'high'],
  'arty-ai-vision-engineer': [OPUS, 'high'],
  'arty-backend-engineer': [SONNET, 'high'],
  'arty-qa-engineer': [SONNET, 'high'],
  'arty-security-engineer': [OPUS, 'high'],
  'arty-devops-engineer': [SONNET, 'high'],
};
const SPECIALISTS = Object.keys(ROLES).filter((name) => name !== ORCHESTRATOR);

// Skills checked against the installed plugins on 25/12/2026. An agent file may not name any other plugin skill.
const PLUGIN_SKILLS = new Set([
  ...['tdd', 'diagnosing-bugs', 'codebase-design', 'domain-modeling', 'writing-for-agents'].map((s) => `mattpocock-skills:${s}`),
  ...['flutter-build-responsive-layout', 'flutter-fix-layout-issues', 'flutter-add-widget-test', 'flutter-add-integration-test',
    'flutter-add-widget-preview', 'flutter-apply-architecture-best-practices', 'flutter-setup-declarative-routing',
    'flutter-setup-localization', 'dart-run-static-analysis', 'dart-fix-runtime-errors', 'dart-add-unit-test',
    'dart-collect-coverage'].map((s) => `dart-flutter:${s}`),
  ...['docker-build-strategies', 'docker-compose-patterns', 'docker-project-foundations', 'docker-destructive-guardrails']
    .map((s) => `docker-skills:${s}`),
  'property-based-testing:property-based-testing',
]);
const FIELDS = new Set(['name', 'description', 'tools', 'disallowedTools', 'model', 'effort', 'color', 'maxTurns',
  'autoCompactWindow', 'skills', 'hooks']);
const BUILT_IN_TOOLS = new Set(['Read', 'Grep', 'Glob', 'Skill', 'ToolSearch', 'LSP', 'WebFetch', 'WebSearch', 'Edit', 'Write',
  'PowerShell', 'Bash', 'Monitor', 'TaskStop']);
const CAN_WRITE = ['Edit', 'Write', 'NotebookEdit', 'Bash', 'PowerShell', 'Monitor'];

function loadAgent(file) {
  const match = read(`.claude/agents/${file}`).match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  assert.ok(match, `${file} has no frontmatter`);
  const fields = {};
  const rest = match[1].replace(/^(\w+): (\[[^\]]*\]|.*)$/gm, (_, key, value) => {
    assert.ok(!(key in fields), `${file}: ${key} is set twice`);
    fields[key] = value.startsWith('[')
      ? value.slice(1, -1).split(',').map((item) => item.trim().replace(/^"|"$/g, '')).filter(Boolean)
      : value.startsWith('{') ? JSON.parse(value) : value.replace(/^"|"$/g, '');
    return '';
  });
  assert.equal(rest.trim(), '', `${file}: frontmatter this test cannot read`);
  return { ...fields, body: match[2], text: match[0] };
}
const files = readdirSync(join(root, '.claude/agents'));
const agents = Object.fromEntries(files.map((file) => [file.replace(/\.md$/, ''), loadAgent(file)]));
const settings = JSON.parse(read('.claude/settings.json'));
const section = (body, heading) => body.split(/^## /m).find((part) => part.startsWith(`${heading}\n`)) ?? '';

test('the team is one orchestrator and six specialists', () => {
  assert.deepEqual(files.toSorted(), Object.keys(ROLES).map((name) => `${name}.md`).toSorted());
  assert.deepEqual(Object.keys(ZONES).toSorted(), SPECIALISTS.toSorted());
  assert.equal(settings.agent, ORCHESTRATOR);
});

for (const [name, [model, effort]] of Object.entries(ROLES)) {
  test(`${name}: role, model, effort and skills`, () => {
    const agent = agents[name];
    assert.equal(agent.name, name);
    assert.equal(agent.model, model);
    assert.equal(agent.effort, effort);
    assert.ok(agent.body.trimStart().startsWith(`You are \`${name}\` (${model}, ${effort} effort)`), 'the body names another role');
    assert.ok(agent.description.length > 80, 'the description is too short to route by');
    for (const field of Object.keys(agent)) assert.ok(FIELDS.has(field) || ['body', 'text'].includes(field), `unexpected field ${field}`);
    // Claude Code ignores an unknown skill without a message, so a typo would go unnoticed.
    const mentioned = agent.text.match(/\b(?:mattpocock-skills|dart-flutter|docker-skills|property-based-testing):[a-z][\w-]*/g) ?? [];
    for (const skill of [...mentioned, ...(agent.skills ?? [])]) assert.ok(PLUGIN_SKILLS.has(skill), `unknown skill ${skill}`);
    assert.ok((agent.skills ?? []).length <= 2, 'preloading more than two skills costs context in every run');
  });
}

for (const name of SPECIALISTS) {
  test(`${name}: tools fit the role`, () => {
    const { tools } = agents[name];
    assert.ok(Array.isArray(tools), 'without a list the agent would inherit every tool');
    const unknown = tools.filter((tool) => !BUILT_IN_TOOLS.has(tool) && !/^mcp__(claude_ai_Graphify|plugin_context7_context7|plugin_dart-flutter_dart-mcp-server|postgres-arty-dev)__/.test(tool));
    assert.deepEqual(unknown, []);
    for (const tool of ['graph_stats', 'graphify_explore', 'graphify_find', 'graphify_tests_for']) {
      assert.ok(tools.includes(`mcp__claude_ai_Graphify__${tool}`), `Graphify ${tool} is missing`);
    }
    // Every Graphify and Context7 tool is one the project allows, which keeps write tools out.
    for (const tool of tools.filter((t) => /Graphify|context7/.test(t))) assert.ok(settings.permissions.allow.includes(tool), tool);
    assert.equal(tools.some((tool) => tool.startsWith('mcp__postgres-arty-dev__')), name === 'arty-backend-engineer');
    assert.equal(tools.some((tool) => CAN_WRITE.includes(tool)), name !== 'arty-security-engineer');
  });

  test(`${name}: the file list in the text is the one the hook applies`, () => {
    const lines = section(agents[name].body, 'Files you may change').split('\n').filter((line) => line.startsWith('- '));
    const globs = (prefix) => lines.filter((line) => line.startsWith(prefix)).map((line) => line.match(/`(.+)`/)[1]).toSorted();
    assert.deepEqual(globs('- `'), ZONES[name].own.toSorted());
    assert.deepEqual(globs('- Not: `'), ZONES[name].except.toSorted());
  });

  test(`${name}: shares the protocol and the handoff format`, () => {
    const shared = (agent) => agent.body.slice(agent.body.indexOf('## Working protocol'));
    assert.match(shared(agents[name]), /^## Working protocol[\s\S]*## Handoff[\s\S]*Write ownership released: yes/);
    // Prompt 14 measured what these prevent: whole files read at the start, compactions, and a cache that expires during long commands.
    for (const rule of ['**Read narrowly.**', '**Finish small.**', '**Long commands go back.**', '\nNeeds run: ']) {
      assert.ok(shared(agents[name]).includes(rule), rule);
    }
    assert.equal(shared(agents[name]), shared(agents[SPECIALISTS[0]]));
  });
}

test('the orchestrator knows every specialist, the packet and the closing steps', () => {
  const { body } = agents[ORCHESTRATOR];
  for (const name of SPECIALISTS) assert.ok(section(body, 'Routing').includes(`\`${name}\``), name);
  const packet = section(body, 'Work packet');
  for (const field of ['Task ID:', 'Goal:', 'SPEC / ADR:', 'Base commit:', 'Input:', 'Output:', 'May change:', 'Read only:',
    'Behaviour:', 'Accept when:', 'Tests:', 'Stop when:']) assert.ok(packet.includes(`\n${field}`), field);
  for (const rule of ['**One goal per packet**', '### Long commands are yours', '`Needs run:`']) assert.ok(packet.includes(rule), rule);
  assert.ok(section(body, 'Closing accepted work').includes('scripts/agent_usage.py'));
  for (const step of ['docs/STATUS.md', 'Handoff log', 'git diff --check', 'Push to `origin main`', 'CI run']) {
    assert.ok(section(body, 'Closing accepted work').includes(step), step);
  }
});

test('root permits an explicit CLI choice without enabling bypass or accepting its warning for anyone', () => {
  assert.equal(Object.hasOwn(settings.permissions, 'disableBypassPermissionsMode'), false);
  assert.equal(Object.hasOwn(settings.permissions, 'defaultMode'), false);
  assert.equal(Object.hasOwn(settings, 'skipDangerousModePermissionPrompt'), false);
  assert.equal(Object.hasOwn(settings, 'disableAllHooks'), false);
});

test('project settings: no nesting, only the six specialists', () => {
  const { permissions, env } = settings;
  assert.equal(settings.disableWorkflows, true); // a workflow starts agents without the Agent tool, so no rule above would see it
  assert.deepEqual(env, { CLAUDE_CODE_FORK_SUBAGENT: '0', CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH: '1' });
  assert.equal(settings.modelSettings[OPUS].effortLevel, 'xhigh');
  for (const type of ['Explore', 'Plan', 'general-purpose', 'claude', 'fork']) assert.ok(permissions.deny.includes(`Agent(${type})`), type);
  for (const field of ['model', 'effort', 'isolation']) assert.ok(permissions.deny.includes(`Agent(${field}:*)`), field);
  for (const server of ['claude_ai_Graphify', 'plugin_graphify_graphify']) {
    for (const tool of ['remember', 'save_wiki_page', 'index_repository', 'set_workspace', 'run_repository_starter_task']) {
      assert.ok(permissions.deny.includes(`mcp__${server}__${tool}`), `${server} ${tool}`);
    }
  }
  // The shared allow list holds read-only lookups. Shell, edit and database permissions stay personal.
  for (const rule of permissions.allow) assert.match(rule, /^mcp__(claude_ai_Graphify|plugin_context7_context7)__\w[\w-]*$/);
  for (const rule of permissions.allow) assert.ok(!permissions.deny.includes(rule), rule);
  // "!" carves out of the rules listed before it, so the order counts.
  assert.deepEqual(permissions.deny.filter((rule) => rule.startsWith('Read(') && rule.includes('.env')), ['Read(.env)', 'Read(.env.*)', 'Read(!.env.example)']);
  // Skills that start agents of their own. The bundled ones are hidden from the agents and stay in the owner's "/" menu.
  for (const skill of ['mattpocock-skills:code-review', 'mattpocock-skills:research', 'anthropic-skills:deep-research']) {
    assert.ok(permissions.deny.includes(`Skill(${skill})`), skill);
  }
  assert.deepEqual(settings.skillOverrides, { 'code-review': 'user-invocable-only', 'security-review': 'user-invocable-only' });
});

test('the team page shows the same models and efforts', () => {
  const rows = [...read('docs/agents/multi-agent.md').matchAll(/^\| \[`(arty-[\w-]+)`\]\(([^)]+)\) \|.*\| `([\w-]+)` · `(\w+)` \|$/gm)];
  assert.deepEqual(Object.fromEntries(rows.map(([, name, , model, effort]) => [name, [model, effort]])), ROLES);
  for (const [, name, link] of rows) assert.equal(link, `../../.claude/agents/${name}.md`);
});

// A hook that cannot start, crashes or times out lets the call through unless its registration says onFailure: "block"
// (measured on Claude Code 2.1.358). Whoever may go on without the guard is therefore decided in the registrations.
// The privacy hook sits beside the guard and has its own rules and tests: claude_privacy.test.mjs
const ofGuard = ({ args }) => args[0].endsWith('/arty-guard.mjs');
const matching = (groups, tool) => groups.filter(({ matcher }) => (/^[\w|-]+$/.test(matcher) ? matcher.split('|').includes(tool)
  : new RegExp(matcher).test(tool))).flatMap(({ hooks }) => hooks).filter(ofGuard);
const SHARED = ['Agent', 'mcp__claude_ai_Graphify__query_graph', 'mcp__plugin_graphify_graphify__query_graph', 'mcp__postgres-arty-dev__execute_sql'];

test('the guard is registered for every tool it judges, and a broken guard stops what it protects', () => {
  const session = settings.hooks.PreToolUse;
  for (const tool of SHARED) assert.deepEqual(matching(session, tool).map((hook) => hook.onFailure), ['block'], tool);
  // The main session keeps its shell and editor when the guard is broken: that is how it gets repaired.
  for (const tool of CAN_WRITE) assert.deepEqual(matching(session, tool).map((hook) => hook.onFailure), [undefined], tool);
  assert.deepEqual(matching(session, 'Read'), []);
  for (const name of SPECIALISTS) {
    const own = agents[name].hooks?.PreToolUse ?? [];
    const writes = agents[name].tools.some((tool) => CAN_WRITE.includes(tool));
    for (const tool of CAN_WRITE) assert.deepEqual(matching(own, tool).map((hook) => hook.onFailure), writes ? ['block'] : [], `${name} ${tool}`);
  }
  assert.equal(agents[ORCHESTRATOR].hooks, undefined);
  const guard = '${CLAUDE_PROJECT_DIR}/.claude/hooks/arty-guard.mjs';
  const registered = [[session, [guard]], ...SPECIALISTS.map((name) => [agents[name].hooks?.PreToolUse ?? [], [guard, 'specialist']])];
  for (const [groups, args] of registered) {
    for (const hook of groups.flatMap(({ hooks }) => hooks).filter((one) => groups !== session || !one.args[0].endsWith('/arty-privacy.mjs'))) {
      assert.deepEqual([hook.type, hook.command, hook.args], ['command', 'node', args]);
      assert.ok(hook.timeout >= 5 && hook.timeout <= 30);
    }
  }
});

test('plugins are pinned to a full commit', () => {
  const marketplaces = settings.extraKnownMarketplaces ?? {};
  for (const plugin of Object.keys(settings.enabledPlugins ?? {})) assert.ok(plugin.split('@')[1] in marketplaces, plugin);
  for (const [name, { source, autoUpdate }] of Object.entries(marketplaces)) {
    assert.match(source.ref ?? source.sha ?? '', /^[0-9a-f]{40}$/, name);
    assert.notEqual(autoUpdate, true, name);
  }
});

test('shared files hold no secret, personal path or permission bypass', () => {
  const shared = readdirSync(join(root, '.claude'), { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile() && entry.name !== 'settings.local.json')
    .map((entry) => join(entry.parentPath, entry.name));
  assert.ok(shared.length >= 10);
  for (const file of shared) {
    const text = readFileSync(file, 'utf8');
    for (const pattern of [/[A-Z]:[\\/]+Users/i, /\/(?:home|Users)\/\w/, /[\w.+-]+@[\w-]+\.(?:com|net|org|vn)\b/, /gh[opsu]_\w{20}/, /github_pat_/,
      /sk-[\w-]{20}/, /Bearer \S/, /postgres(?:ql)?:\/\//, /"bypassPermissions"|dangerously/]) {
      assert.ok(!pattern.test(text), `${file} matches ${pattern}`);
    }
  }
  assert.match(read('.gitignore'), /^\.claude\/settings\.local\.json$/m);
});

// --- the guard hook -------------------------------------------------------------------------------------------

const options = { root, cwd: root, temp: [tmpdir()] };
const asMain = (tool_name, tool_input, agent_type = ORCHESTRATOR) => decide({ tool_name, tool_input, agent_type }, options);
const as = (name, tool_name, tool_input) => decide({ tool_name, tool_input, agent_type: name, agent_id: 'a1' }, options);

test('only specialists can be started, and only by the orchestrator', () => {
  for (const name of SPECIALISTS) assert.equal(asMain('Agent', { subagent_type: name }), null);
  for (const type of ['general-purpose', 'Explore', ORCHESTRATOR, 'toString', undefined]) assert.match(asMain('Agent', { subagent_type: type }), /six specialists/);
  assert.match(as('arty-backend-engineer', 'Agent', { subagent_type: 'arty-qa-engineer' }), /Only the orchestrator/);
});

test('each specialist edits its own files', () => {
  const cases = [
    ['arty-mobile-engineer', 'frontend/lib/features/home/home_page.dart', true],
    ['arty-mobile-engineer', 'frontend/lib/features/motion/domain/angles.dart', false],
    ['arty-mobile-engineer', 'frontend/android/pose_spike/src/main/Main.kt', false],
    ['arty-mobile-engineer', 'frontend/android/pose_engine/src/main/kotlin/app/arty/pose/PoseSession.kt', false],
    ['arty-ai-vision-engineer', 'frontend/android/pose_engine/src/main/kotlin/app/arty/pose/PoseSession.kt', true],
    ['arty-mobile-engineer', 'backend/app/main.py', false],
    ['arty-ai-vision-engineer', 'frontend/lib/features/motion/domain/angles.dart', true],
    ['arty-ai-vision-engineer', 'backend/app/modules/pose/extract.py', true],
    ['arty-ai-vision-engineer', 'frontend/tool/motion_bench.dart', true],
    ['arty-ai-vision-engineer', 'frontend/lib/main.dart', false],
    ['arty-ai-vision-engineer', 'backend/app/modules/identity/api.py', false],
    ['arty-backend-engineer', 'backend/app/modules/identity/api.py', true],
    ['arty-backend-engineer', 'backend/app/modules/motion/angles.py', false],
    ['arty-backend-engineer', 'docs/STATUS.md', false],
    ['arty-qa-engineer', 'backend/tests/unit/test_new.py', true],
    ['arty-qa-engineer', 'backend/app/main.py', false],
    ['arty-qa-engineer', 'tests/harness/claude_agents.test.mjs', false],
    ['arty-qa-engineer', 'frontend/lib/main.dart', false],
    ['arty-security-engineer', 'tests/evidence/note.md', false],
    ['arty-devops-engineer', 'frontend/android/app/build.gradle.kts', true],
    ['arty-devops-engineer', '.github/workflows/ci.yml', true],
    ['arty-devops-engineer', 'backend/app/main.py', false],
    ['arty-devops-engineer', '.claude/settings.json', false],
    ['someone-else', 'backend/app/main.py', false],
    ['constructor', 'backend/app/main.py', false],
  ];
  for (const [name, file, allowed] of cases) {
    for (const path of [file, join(root, file)]) assert.equal(mayEdit(name, path, options), allowed, `${name} ${path}`);
    assert.equal(as(name, 'Edit', { file_path: join(root, file) }) === null, allowed, `${name} ${file}`);
  }
  assert.ok(mayEdit('arty-qa-engineer', join(tmpdir(), 'arty', 'scratch.py'), options));
  assert.ok(!mayEdit('arty-qa-engineer', join(root, '..', 'other-project', 'file.py'), { root }));
  assert.ok(!mayEdit('arty-qa-engineer', 'tests/../backend/app/main.py', options));
  assert.equal(asMain('Edit', { file_path: join(root, 'docs/STATUS.md') }), null);
});

test('specialists read Git and GitHub but do not change them', () => {
  const allowed = [
    'git status --short', 'git diff --check', 'git -C backend log -3 --oneline', 'git stash list', 'git branch --show-current',
    'git show HEAD:docs/STATUS.md', 'gh run view 123 --log-failed', 'gh pr list', 'gh api repos/o/r/commits/abc/check-runs',
    'uv run pytest tests/unit -k "git push"', 'echo "git commit"', 'grep -rn "git push" scripts', 'docker compose config --quiet',
    'docker compose -p arty-test down -v', 'docker run --rm postgres:18', 'flutter test --name "a; git push"', 'rtk git status',
    'cat <<EOF\nplain text\nEOF', '', 'grep -rn "git" scripts', 'git remote -v', 'git config --get remote.origin.url', 'gh auth status',
    'docker volume rm arty-test-pg', 'docker volume ls', 'claude plugin validate .claude/agents', 'npx playwright test',
    'grep -rnE "commit|git" scripts', "docker inspect --format '{{.State.Health.Status}}' arty-db-1", 'docker image inspect arty-api:latest',
    'docker volume prune -f', "python - <<'E'\nprint('git push')\n# don't\nE\ngit status", 'uv run --project backend pytest -q',
  ];
  const refused = [
    'git commit -m "x"', 'git add .', 'git push origin main', 'git -C . push', 'git -c user.name=x commit', 'git stash', 'git stash drop',
    'git checkout -- file', 'git reset --hard', 'git branch -D old', 'git clean -fd', 'git config user.name x', 'git tag v1',
    'cd backend && git commit -am x', 'uv run ruff check . ; git push', 'FOO=1 git commit', 'echo $(git push)', 'rtk git commit -m x',
    'bash -c "git push"', "sh -c 'cd x && git commit'", 'powershell -Command "git push"', 'timeout 10 git push', 'xargs git add',
    '"C:/Program Files/Git/cmd/git.exe" push', 'gh pr create --fill', 'gh run rerun 1', 'gh api -X POST repos/o/r/issues',
    'gh api repos/o/r/issues -f title=x', 'gh release create v1', 'docker compose down -v', 'docker compose down --volumes',
    'docker volume rm arty_db-data', 'docker system prune -a --volumes', 'docker volume prune -a',
    // Found by arty-security-engineer in the first review of this hook (25/12/2026).
    'uv run git push origin main', '"git" push origin main', 'bash -e -c "git push"', 'git branch -v -D old',
    'git remote -v add x https://example.invalid/x.git', 'gh api -X GET repos/o/r/issues -X POST -f title=x',
    'gh auth status --show-token', 'docker compose config', 'docker volume rm "arty_db-data"', 'docker compose -p "arty" down -v',
    'docker volume rm $(docker volume ls -q)', 'docker volume ls -q | xargs docker volume rm', 'claude -p "task"', 'npx codex exec x',
    // Found in its second review: ordinary spellings, and text that hid the command after it.
    'docker volume prune -af', 'docker system prune -af --volumes', 'docker compose \\\n  down -v', 'docker inspect arty-db-1',
    'docker container inspect arty-db-1', "docker inspect --format '{{json .Config.Env}}' arty-db-1", 'docker compose exec db env',
    "# Don't forget the lockfile\ngit commit -am 'update lockfile'", "ls # it's here\ngit push", "cat <<'EOF' > note.md\nDon't\nEOF\ngit push",
    'bash <<EOF\ngit push\nEOF', 'uv run --project backend git push', 'claude.cmd -p x', 'npx @anthropic-ai/claude-code@latest -p x', 'gh auth token',
  ];
  assert.deepEqual(allowed.filter((command) => commandProblem(command) !== null), [], 'refused by mistake');
  assert.deepEqual(refused.filter((command) => commandProblem(command) === null), [], 'got through');
  assert.notEqual(commandProblem('& git push', 'PowerShell'), null);
  assert.notEqual(commandProblem('$x = git commit -m "a`"b"', 'PowerShell'), null);
  assert.equal(commandProblem('Write-Output "git push"; git status', 'PowerShell'), null);
  assert.equal(commandProblem("$t = @'\nit's git push\n'@\ngit status", 'PowerShell'), null);
  assert.notEqual(commandProblem("$t = @'\nit's\n'@\ngit push", 'PowerShell'), null);
  assert.notEqual(commandProblem('docker compose `\n down -v', 'PowerShell'), null);
  for (const tool of ['Bash', 'PowerShell', 'Monitor']) {
    assert.match(as('arty-devops-engineer', tool, { command: 'git push' }), /orchestrator owns Git/);
    assert.equal(asMain(tool, { command: 'git push' }), null);
  }
});

test('the development database: who may use it', () => {
  const tool = 'mcp__postgres-arty-dev__execute_sql';
  const select = { sql: 'SELECT 1' };
  assert.equal(as('arty-backend-engineer', tool, select), null);
  assert.equal(asMain(tool, select, 'arty-backend-engineer'), null);
  for (const name of [ORCHESTRATOR, ...SPECIALISTS.filter((name) => name !== 'arty-backend-engineer')]) {
    assert.match(asMain(tool, select, name), /arty-backend-engineer/, name);
  }
  for (const name of SPECIALISTS.filter((name) => name !== 'arty-backend-engineer')) assert.match(as(name, tool, select), /arty-backend-engineer/, name);
  // The owner's own session outside the team keeps its access: no agent at all, or `claude --agent claude`, which reports "claude".
  for (const type of [undefined, '', 'claude']) assert.equal(decide({ tool_name: tool, tool_input: select, agent_type: type }, options), null, String(type));
  // A subagent that does not say who it is, or is not of the team, is not the owner.
  for (const type of [undefined, '', 'claude', 'general-purpose']) {
    assert.match(decide({ tool_name: tool, tool_input: select, agent_type: type, agent_id: 'a1' }, options), /arty-backend-engineer/, String(type));
  }
  // Nobody changes the schema through this connection.
  for (const type of ['', 'claude', 'arty-backend-engineer']) assert.match(asMain(tool, { sql: 'DROP TABLE users' }, type), /Alembic/, type);
});

test('the development database: no schema changes', () => {
  for (const sql of ['SELECT * FROM users', "UPDATE jobs SET note = 'drop table x'", 'EXPLAIN ANALYZE SELECT 1', 'CREATE TEMP TABLE t (id int)',
    'CREATE TABLE mcp_probe_1a2b (id int, note text)', 'DROP TABLE mcp_probe_1, mcp_probe_2', 'DELETE FROM jobs WHERE id = 1 -- drop table',
    'INSERT INTO jobs SELECT * FROM old_jobs', "-- it's fine\nSELECT 'into'",
    'WITH s AS (SELECT 1 AS id) INSERT INTO jobs SELECT * FROM s', 'CREATE INDEX i ON mcp_probe_1a2b (id)']) assert.equal(sqlProblem(sql), null, sql);
  for (const sql of ['CREATE TABLE t (id int)', 'ALTER TABLE users ADD x int', 'drop index concurrently i', 'TRUNCATE users', 'GRANT ALL ON users TO x',
    'SELECT 1; DROP SCHEMA public CASCADE', 'CREATE UNIQUE INDEX i ON users (email)', 'CREATE TABLE mcp_probe_1 (id int); DROP TABLE users',
    'create /* x */ table t (id int)', "SELECT '--'; DROP TABLE users", 'SELECT * INTO t2 FROM users', 'DROP TABLE users, mcp_probe_1',
    "DO $$ BEGIN EXECUTE 'DROP TABLE users'; END $$", 'WITH s AS (SELECT * FROM jobs) SELECT * INTO jobs_copy FROM s',
    'CREATE INDEX mcp_probe_idx ON jobs (id)']) assert.notEqual(sqlProblem(sql), null, sql);
});

test('Graphify answers for this repository only', () => {
  const tool = 'mcp__claude_ai_Graphify__query_graph';
  for (const repository_id of [REPOSITORY, 'ARTY', `https://github.com/${REPOSITORY}.git`, undefined, null]) assert.equal(asMain(tool, { repository_id }), null);
  for (const repository_id of ['someone/other', `x${REPOSITORY}`, 'not-ARTY']) assert.match(as('arty-qa-engineer', tool, { repository_id }), /out of scope/);
});

test('a session on another model or effort than its agent file says is reported, not stopped', () => {
  const session = (model, level, agent_type = ORCHESTRATOR) => ({ agent_type, model, ...(level && { effort: { level } }) });
  const seen = (input, env = {}) => drift(input, { root, env });
  assert.equal(seen(session(OPUS, 'xhigh')), null);
  assert.equal(seen(session(`${OPUS}[1m]`, 'xhigh')), null);
  assert.match(seen(session(OPUS, 'max')), /max.*xhigh.*\/effort xhigh/s);
  assert.match(seen(session(SONNET, 'xhigh')), new RegExp(`${SONNET}.*${OPUS}.*/model ${OPUS}`, 's'));
  assert.match(seen({ agent_type: ORCHESTRATOR }), /UNVERIFIED/);
  assert.match(seen(session(OPUS, 'xhigh'), { CLAUDE_CODE_EFFORT_LEVEL: 'max' }), /CLAUDE_CODE_EFFORT_LEVEL/);
  assert.match(seen(session(OPUS, 'xhigh'), { CLAUDE_CODE_SUBAGENT_MODEL_FORCE: '1' }), /CLAUDE_CODE_SUBAGENT_MODEL_FORCE/);
  // Sessions outside the team have no agreed level.
  for (const name of ['', 'claude', '../settings']) assert.equal(seen(session(SONNET, 'low', name)), null, name);
  // The check before the first packet names the level, so that one call shows both.
  const check = (level) => decide({ ...session(OPUS, level), tool_name: 'mcp__claude_ai_Graphify__graph_stats', tool_input: { repository_id: 'guard/check' } }, { ...options, env: {} });
  assert.match(check('xhigh'), /xhigh effort, as configured/);
  assert.match(check('max'), /\/effort xhigh/);
});

/** What Claude Code does with one registration: the documented rules, with the real process (see the evidence for the runtime check). */
function outcome(hook, input, { dir = root, env = {}, timeout = hook.timeout * 1000 } = {}) {
  const args = hook.args.map((arg) => arg.replace('${CLAUDE_PROJECT_DIR}', dir));
  const done = spawnSync(hook.command, args, {
    input: typeof input === 'string' ? input : JSON.stringify(input), encoding: 'utf8', timeout, killSignal: 'SIGKILL',
    env: { ...process.env, CLAUDE_PROJECT_DIR: dir, ...env },
  });
  if (!done.error && done.status === 0) return { goes: true, failed: false, ...done };
  if (!done.error && done.status === 2) return { goes: false, failed: false, ...done };
  return { goes: hook.onFailure !== 'block', failed: true, ...done };
}
const PUSH = { tool_name: 'Bash', tool_input: { command: 'git push' }, cwd: root };
const QA = { agent_id: 'a1', agent_type: 'arty-qa-engineer' };
const START_QA = { tool_name: 'Agent', tool_input: { subagent_type: 'arty-qa-engineer' }, agent_type: ORCHESTRATOR, model: OPUS, effort: { level: 'xhigh' }, cwd: root };
const [SESSION_SHELL] = matching(settings.hooks.PreToolUse, 'Bash');
const [SESSION_AGENT] = matching(settings.hooks.PreToolUse, 'Agent');
const [QA_SHELL] = matching(agents['arty-qa-engineer'].hooks?.PreToolUse ?? [], 'Bash');

test('the hook process: refuses, allows and reports', () => {
  const refused = outcome(QA_SHELL, { ...PUSH, ...QA });
  assert.deepEqual([refused.goes, refused.failed, refused.stdout], [false, false, '']);
  assert.match(refused.stderr, /^ARTY guard: /);
  assert.ok(outcome(QA_SHELL, { ...PUSH, ...QA, tool_input: { command: 'git status' } }).goes);
  assert.deepEqual(outcome(SESSION_SHELL, { ...PUSH, agent_type: ORCHESTRATOR }).status, 0);
  assert.equal(outcome(SESSION_AGENT, START_QA).stdout, '');
  assert.ok(!outcome(SESSION_AGENT, { ...START_QA, tool_input: { subagent_type: 'general-purpose' } }).goes);
  // Drift goes to the owner and to Claude, and the call still runs.
  const drifted = outcome(SESSION_AGENT, { ...START_QA, effort: { level: 'max' } });
  assert.equal(drifted.status, 0);
  const said = JSON.parse(drifted.stdout);
  assert.match(said.systemMessage, /\/effort xhigh/);
  assert.equal(said.hookSpecificOutput.hookEventName, 'PreToolUse');
  assert.match(said.hookSpecificOutput.additionalContext, /\/effort xhigh/);
  assert.equal(said.hookSpecificOutput.permissionDecision, undefined);
});

test('a guard that fails stops specialists and delegation, never the main session\'s shell', (t) => {
  const copy = mkdtempSync(join(tmpdir(), 'arty-guard-'));
  t.after(() => rmSync(copy, { recursive: true, force: true }));
  const hooks = join(copy, '.claude/hooks');
  const restore = () => { rmSync(hooks, { recursive: true, force: true }); cpSync(join(root, '.claude'), join(copy, '.claude'), { recursive: true, filter: (file) => !file.endsWith('settings.local.json') }); };
  const status = { ...PUSH, tool_input: { command: 'git status' } }; // a command that is fine while the guard works
  const check = (label, settingsFor = {}, input = null) => {
    const run = (hook, own) => outcome(hook, input ?? own, { dir: copy, ...settingsFor });
    const specialist = run(QA_SHELL, { ...status, ...QA });
    assert.ok(!specialist.goes, `${label}: a specialist went on`);
    assert.ok(!run(SESSION_AGENT, START_QA).goes, `${label}: a specialist was started`);
    assert.ok(run(SESSION_SHELL, { ...PUSH, agent_type: ORCHESTRATOR }).goes, `${label}: the owner's session is locked`);
  };
  const works = () => {
    assert.ok(outcome(QA_SHELL, { ...status, ...QA }, { dir: copy }).goes);
    assert.ok(!outcome(QA_SHELL, { ...PUSH, ...QA }, { dir: copy }).goes);
    assert.ok(outcome(SESSION_AGENT, START_QA, { dir: copy }).goes);
  };
  restore();
  works();
  rmSync(join(hooks, 'arty-guard.mjs'));
  check('the hook file is missing');
  restore();
  rmSync(join(hooks, 'arty-rules.mjs'));
  check('the rules cannot be read');
  const said = outcome(QA_SHELL, { ...status, ...QA }, { dir: copy }).stderr;
  assert.match(said, /ARTY guard failed: /);
  for (const path of [copy, copy.replaceAll('\\', '/')]) assert.ok(!said.includes(path), said); // the text reaches transcripts and handoffs
  restore();
  writeFileSync(join(hooks, 'arty-rules.mjs'), 'export const = broken');
  check('the rules do not parse');
  restore();
  check('the launcher is missing', { env: { PATH: '', Path: '' } });
  check('the input is not JSON', {}, 'not json');
  check('the input is empty', {}, '');
  writeFileSync(join(hooks, 'arty-rules.mjs'), 'export const drift = () => null; export function decide() { throw new Error("inside"); }');
  check('an exception inside');
  writeFileSync(join(hooks, 'arty-rules.mjs'), 'await new Promise((done) => setTimeout(done, 60000)); export const decide = () => null, drift = () => null;');
  check('a timeout', { timeout: 1500 });
  restore();
  works();
  // Known limit: an empty guard exits 0, which is not a failure. Only guard/check notices, because the refusal it expects is missing.
  writeFileSync(join(hooks, 'arty-guard.mjs'), '');
  assert.ok(outcome(QA_SHELL, { ...PUSH, ...QA }, { dir: copy }).goes);
  const guardCheck = { tool_name: 'mcp__claude_ai_Graphify__graph_stats', tool_input: { repository_id: 'guard/check' }, agent_type: ORCHESTRATOR };
  assert.ok(outcome(SESSION_AGENT, guardCheck, { dir: copy }).goes);
  restore();
  assert.ok(!outcome(SESSION_AGENT, guardCheck, { dir: copy }).goes);
  // Without the agent file's hook (Claude Code skips it in a folder nobody trusted) a specialist is still stopped by broken rules.
  writeFileSync(join(hooks, 'arty-rules.mjs'), 'export const = broken');
  assert.ok(!outcome(SESSION_SHELL, { ...status, ...QA }, { dir: copy }).goes);
});

test('a link in a temporary folder does not open the repository', (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'arty-link-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  mkdirSync(join(dir, 'repo/docs'), { recursive: true });
  mkdirSync(join(dir, 'tmp'));
  symlinkSync(join(dir, 'repo'), join(dir, 'tmp/link'), 'junction');
  const inCopy = { root: join(dir, 'repo'), temp: [join(dir, 'tmp')] };
  assert.ok(mayEdit('arty-qa-engineer', join(dir, 'tmp/new/note.md'), inCopy));
  assert.ok(!mayEdit('arty-qa-engineer', join(dir, 'tmp/link/docs/STATUS.md'), inCopy));
  assert.ok(mayEdit('arty-qa-engineer', join(dir, 'tmp/link/tests/new.py'), inCopy));
});
