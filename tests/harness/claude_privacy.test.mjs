// Offline checks of what keeps AI agents out of real people's data (AGENTS §9): deny rules, the hook and the shared list of folder names.
// They run the real hook process with made-up calls. What Claude Code itself does with the rules is measured by privacy_probe.mjs.
//   node --test tests/harness/claude_privacy.test.mjs
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { cpSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { commandProblem, isPrivate, privacyProblem } from '../../.claude/hooks/arty-privacy-rules.mjs';

const root = fileURLToPath(new URL('../..', import.meta.url));
const read = (path) => readFileSync(join(root, path), 'utf8').replaceAll('\r\n', '\n');
const settings = JSON.parse(read('.claude/settings.json'));
const FOLDERS = ['.annotations*', 'arty-private*', 'arty-annotate-*', 'arty-predict-*'];
const windows = process.platform === 'win32';

test('every folder is denied to the file tools at any depth, on any drive', () => {
  // A bare name would only cover the session's own folders; NotebookEdit follows Edit rules, not Read rules.
  for (const name of FOLDERS) {
    for (const tool of ['Read', 'Edit']) {
      for (const tail of ['', '/**']) assert.ok(settings.permissions.deny.includes(`${tool}(//**/${name}${tail})`), `${tool} ${name}${tail}`);
    }
  }
  for (const rule of settings.permissions.allow) assert.doesNotMatch(rule, /^(Read|Edit|Write|Bash|PowerShell|Grep|Glob)/, rule);
  for (const server of ['claude-in-chrome', 'computer-use']) assert.ok(settings.permissions.deny.includes(`mcp__${server}__*`), server);
});

test('the other places that name the folders name the same ones', () => {
  const python = read('backend/app/tools/private_data.py');
  const lines = { git: read('.gitignore').split('\n'), docker: read('backend/.dockerignore').split('\n') };
  for (const name of FOLDERS) {
    assert.ok(python.includes(`"${name.replace('*', '')}"`), `private_data.py ${name}`);
    assert.ok(lines.git.includes(name), `.gitignore ${name}`);
    assert.ok(lines.docker.includes(`**/${name}`), `.dockerignore ${name}`);
    assert.ok(isPrivate(`x/${name.replace('*', '1')}/y`, root), `hook ${name}`);
  }
});

const matching = (tool) => settings.hooks.PreToolUse.filter(({ matcher }) => (/^[\w|-]+$/.test(matcher) ? matcher.split('|').includes(tool)
  : new RegExp(matcher).test(tool))).flatMap(({ hooks }) => hooks).filter(({ args }) => args[0].endsWith('/arty-privacy.mjs'));

// Claude Code reads .claude/settings.json of the folder it was started in and no other (measured on 2.1.358: a session started in backend/
// had none of these rules). The two folders where work is started by habit carry a copy; every other folder is a known gap.
test('a session started in backend or frontend has the same rules', () => {
  const kept = (rule) => /\((?:\/\/|\.env|!\.env)/.test(rule) || /chrome|computer-use/.test(rule);
  const privacy = ({ hooks: [hook] }) => hook.args[0].endsWith('/arty-privacy.mjs');
  for (const folder of ['backend', 'frontend']) {
    const nested = JSON.parse(read(`${folder}/.claude/settings.json`));
    assert.deepEqual(nested.permissions.deny, settings.permissions.deny.filter(kept), folder);
    assert.equal(nested.permissions.disableBypassPermissionsMode, 'disable');
    assert.deepEqual(JSON.parse(JSON.stringify(nested.hooks.PreToolUse).replaceAll('/../.claude/', '/.claude/')), settings.hooks.PreToolUse.filter(privacy), folder);
  }
});

test('the hook sees every tool that can reach a file, and where nothing else denies it a broken hook refuses', () => {
  for (const tool of ['Read', 'Grep', 'Glob', 'Edit', 'Write', 'NotebookEdit']) { // settings.json denies these by itself
    assert.deepEqual(matching(tool).map((hook) => hook.onFailure), [undefined], tool);
  }
  for (const tool of ['Bash', 'PowerShell', 'Monitor', 'LSP', 'SendUserFile', 'Artifact', 'WebFetch', 'SavePlugin', 'EnterWorktree', 'mcp__claude-artifacts__publish_files',
    'mcp__plugin_dart-flutter_dart-mcp-server__rip_grep_packages', 'mcp__postgres-arty-dev__execute_sql', 'AToolOfNextYear']) {
    assert.deepEqual(matching(tool).map((hook) => hook.onFailure), ['block'], tool);
  }
  for (const hook of settings.hooks.PreToolUse.flatMap(({ hooks }) => hooks)) assert.ok(hook.timeout >= 5 && hook.timeout <= 30);
  for (const file of ['.claude/settings.json', ...readdirSync(join(root, '.claude/agents')).map((name) => `.claude/agents/${name}`)]) {
    assert.doesNotMatch(read(file), /disableAllHooks/, file);
  }
});

const CLOSED = [
  '.annotations', '.annotations/pilot-01/annotator-a/draft.json', 'backend/.annotations/x.json', './tests/../.annotations/x',
  'D:/data/arty-private/clips/one.mp4', 'D:\\data\\arty-private\\clips\\one.mp4', 'E:\\ARTY-PRIVATE\\x', '/mnt/d/Arty-Private/x', '~/arty-private/x',
  'C:/data/arty-private./x', 'C:/data/arty-private /x', 'C:/data/arty-private::$INDEX_ALLOCATION/x', '\\\\?\\D:\\arty-private\\x', '\\\\localhost\\d$\\arty-private\\x',
  'C:/Temp/arty-annotate-ab12/clip.mp4', 'C:/Temp/arty-predict-ab12/kept/x.json', 'D:/ARTY-P~1/x', 'D:/ANNOTA~1/x',
  'file:///D:/arty-private/x', 'file:///D:/%2Eannotations/x', '**/.annotations/**', '**/.annot*/**', 'D:/arty-pr*/**', '{docs,.annotations}/**', '.anno{tations,}/x', 'D:/arty-{private,x}/x',
  'file:///D:/100%/arty%2Dprivate/x', '!/../arty-private/x',
  // Copies that Explorer, a backup or a packer makes beside the folder.
  'D:/arty-private - Copy/x', 'D:/arty-private (2)/x', 'D:/arty-private-backup/x', 'D:/arty-private.zip', 'backend/.annotations - Copy/x', '.annotations.bak/x',
];
const OPEN = [
  'docs/STATUS.md', 'tests/fixtures/football/README.md', 'tests/fixtures/football/dataset.json', 'backend/app/tools/annotation/session.py',
  'backend/app/tools/private_data.py', 'scripts/prepare_annotation.py', 'scripts/predict_clips.py', 'my-arty-private-notes.md', '.claude/hooks/arty-privacy.mjs', 'C:/Temp/arty-probe-1/open/x',
  'annotations/x', 'frontend/lib/annotations.dart', '**/*.json', '**/*', '*', '**/*annotation*', '**/*predict*', 'docs/agents/*priv*', '{docs,tests}/**', 'https://example.org/a?b=c', '100% sure',
];

test('paths: every spelling of a folder is closed, neighbours stay open', () => {
  for (const path of CLOSED) assert.ok(isPrivate(path, root), path);
  for (const path of OPEN) assert.ok(!isPrivate(path, root), path);
  assert.ok(isPrivate('one.json', join(root, '.annotations')), 'a relative name inside a folder');
});

test('a link or junction into a folder is closed', (t) => {
  const place = mkdtempSync(join(tmpdir(), 'arty-hook-'));
  t.after(() => rmSync(place, { recursive: true, force: true }));
  mkdirSync(join(place, 'arty-private', 'clips'), { recursive: true });
  symlinkSync(join(place, 'arty-private'), join(place, 'shortcut'), 'junction');
  assert.ok(isPrivate(join(place, 'shortcut', 'clips', 'not-there-yet.json'), root));
  assert.ok(isPrivate('clips/x.json', join(place, 'shortcut')));
  assert.ok(!isPrivate(join(place, 'clips'), root));
});

const REFUSED_COMMANDS = [
  'ls .annotations', 'cat "D:/arty-private/pilot.json"', "Get-Content 'D:\\arty-private\\pilot.json'", 'cd D:/ARTY-PRIVATE && ls', 'cp -r ./.annotations /tmp/x',
  'uv run python -c "print(open(r\'D:/arty-private/x\').read())"', '[IO.File]::ReadAllText("D:\\arty-private\\x")', 'docker run -v D:/arty-private:/x alpine ls /x',
  'cat .anno"tations"/x', 'cat .anno\\tations/x', 'cat D:/arty-`private/x', 'ls .annot*', 'Get-ChildItem D:\\arty-pr*', 'tar cf - $TEMP/arty-annotate-12', 'dir D:\\ARTY-P~1',
  'Copy-Item "D:/arty-private - Copy" C:/x', 'tar xf D:/arty-private.zip', 'ls .annotations-old',
  'cat .anno{tations,}/a.json', 'ls D:/arty-{private,x}', 'cat .a*/pilot/a/draft.json', 'tar -C.annotations -cf x .',
  'git stage -f .', 'git stage --force .', 'git add --forc .', 'git -C x add -Af', 'git -c core.x=1 add --f .', 'git update-index --add --stdin', 'git stash --al', 'cd x && git add -f y',
  'git add -f .', 'git add --force x.json', 'git -C . add -Af', 'git stash --all', 'git stash push -a', 'git clean -xfd', 'git clean -fdX',
];
const ALLOWED_COMMANDS = [
  'git status --short', 'git add docs/STATUS.md', 'git add -A', 'git stash list', 'git clean -n', 'git diff -- .claude', 'git commit -F message.txt',
  'uv run --no-project python scripts/prepare_annotation.py lic-single-kick --annotator annotator-a --work-dir C:/Temp/work', 'uv run pytest tests/unit/test_annotation_prepare.py -q',
  'rg "from __future__ import annotations" backend', 'grep -rn "x.annotations" frontend/lib', 'ls *.json', 'node --test tests/harness/*.test.mjs', 'git log --format=%an',
  'ls scripts/*predict* scripts/*annotation*', 'ls backend/tests/unit/*private*', 'git log -- "*annotation*"', 'git worktree add -f ../x', 'git remote add -f x y',
  'git commit -m "refuse git add -f and git stash --all"', 'git add -- -f', 'git stash push -m all', 'git clean -nd', 'docker compose up -d --wait', 'ls {docs,tests}/*.md',
  'powershell -File scripts\\cleanup_disk.ps1 -ReportOnly', "Get-ChildItem env: | Where-Object { $_.Name -match '^(CLAUDE|AGENT)' }", 'cat docs/agents/data-privacy.md',
];

test('commands: naming a folder is refused, other work is not', () => {
  for (const command of REFUSED_COMMANDS) assert.ok(commandProblem(command), command);
  for (const command of ALLOWED_COMMANDS) assert.equal(commandProblem(command), null, command);
});

test('a very long command is judged long before the hook would time out', () => {
  for (const command of ['git add '.repeat(20000), 'a '.repeat(80000), '*'.repeat(100000), `git ${'-c x=y '.repeat(20000)}add`, "'".repeat(100001), '{'.repeat(100000), '~1'.repeat(50000)]) {
    const start = performance.now();
    commandProblem(command);
    privacyProblem({ tool_name: 'Bash', tool_input: { command }, cwd: root }, { root });
    assert.ok(performance.now() - start < 2000, command.slice(0, 20));
  }
});

test('commands that reach a folder without naming it get past: the known gap that only separation closes', () => {
  for (const command of ['grep -r word D:/', 'ls D:/*private*', 'Get-ChildItem D:\\ -Recurse | Get-Content', 'python -c "open(\'D:/arty-\' + \'private/x\')"', 'python reader.py']) {
    assert.equal(commandProblem(command), null, command);
  }
});

test('the main session and every specialist get the same answer, whichever tool carries the path', () => {
  const calls = [
    ['Read', { file_path: 'D:/arty-private/x' }], ['Grep', { pattern: 'x', path: '.annotations' }], ['Grep', { pattern: 'x', glob: '**/.annotations/**' }], ['Glob', { pattern: '.annotations/**' }],
    ['Write', { file_path: '.annotations/x', content: 'x' }], ['NotebookEdit', { notebook_path: '.annotations/x.ipynb', new_source: 'x' }], ['LSP', { operation: 'hover', filePath: '.annotations/x.py' }],
    ['SendUserFile', { files: ['docs/a.md', 'D:/arty-private/x.png'] }], ['mcp__claude-artifacts__publish_files', { files: [{ as: 'x', path: 'D:/arty-private/x' }] }],
    ['mcp__plugin_dart-flutter_dart-mcp-server__roots', { roots: [{ uri: 'file:///D:/arty-private' }] }], ['Bash', { command: 'ls .annotations' }],
    ['mcp__ide__executeCode', { code: 'import os\nprint(os.listdir("D:/arty-private"))' }], ['mcp__x__run', { steps: [{ command: ['ls', '-la', '.annotations'] }] }],
    ['mcp__x__run', { command: ['git', 'add', '-f', '.'] }], ['mcp__x__eval', { body: 'const a = 1;\nread("D:/arty-private/x");' }], ['mcp__x__eval', { body: `${' '.repeat(3000)}.annotations` }],
    ['LSP', { operation: 'hover', filePath: `D:/${'x/../'.repeat(600)}arty-private/x.py` }], ['mcp__x__put', { files: { 'D:/arty-private/x': 1 } }], ['mcp__x__open', { target: '!/../arty-private/x' }], ['Monitor', { command: 'tail -f .annotations/x' }],
  ];
  const callers = [{}, { agent_type: 'arty-orchestrator' }, { agent_type: 'claude' }, ...['mobile', 'ai-vision', 'backend', 'qa', 'security', 'devops']
    .map((name) => ({ agent_id: 'a1', agent_type: `arty-${name}-engineer` }))];
  for (const [tool_name, tool_input] of calls) {
    for (const caller of callers) assert.match(privacyProblem({ tool_name, tool_input, cwd: root, ...caller }, { root }) ?? '', /AGENTS §9/, `${tool_name} ${caller.agent_type}`);
  }
  // Text that is written or searched for may name the folders: documents, tests and packets do.
  for (const [tool_name, tool_input] of [
    ['Edit', { file_path: 'docs/a.md', old_string: '.annotations/x', new_string: 'arty-private' }], ['Grep', { pattern: '.annotations', path: 'docs', glob: '!**/.annotations/**' }], ['Read', { file_path: 'AGENTS.md' }],
    ['mcp__claude_ai_Graphify__graphify_search_code', { query: '.annotations' }], ['WebFetch', { url: 'https://code.claude.com/docs/en/hooks', prompt: '.annotations' }],
    ['Agent', { subagent_type: 'arty-qa-engineer', prompt: 'Goal: x\nRead only: .annotations is closed' }], ['mcp__claude-artifacts__edit_version', { edits: [{ old_text: 'a\nb', new_text: 'arty-private\nx' }] }],
  ]) assert.equal(privacyProblem({ tool_name, tool_input, cwd: root }, { root }), null, tool_name);
  assert.ok(privacyProblem({ tool_name: 'Bash', tool_input: { command: 'ls' }, cwd: join(root, '.annotations') }, { root }), 'a session that stands in a folder');
});

test('the hook process refuses, allows, and fails loudly', (t) => {
  const run = (file, input) => spawnSync('node', [file], { input, encoding: 'utf8', env: { ...process.env, CLAUDE_PROJECT_DIR: root } });
  const hook = join(root, '.claude/hooks/arty-privacy.mjs');
  const call = (tool_name, tool_input) => JSON.stringify({ tool_name, tool_input, cwd: root });
  const refused = run(hook, call('Bash', { command: 'cat .annotations/secret-name.json' }));
  assert.equal(refused.status, 2);
  assert.match(refused.stderr, /^ARTY privacy: /);
  assert.doesNotMatch(refused.stderr, /secret-name/);
  assert.equal(run(hook, call('Read', { file_path: join(root, 'README.md') })).status, 0);
  assert.equal(run(hook, 'not json').status, 1);
  const place = mkdtempSync(join(tmpdir(), 'arty-hook-'));
  t.after(() => rmSync(place, { recursive: true, force: true }));
  cpSync(hook, join(place, 'arty-privacy.mjs'));
  assert.notEqual(run(join(place, 'arty-privacy.mjs'), call('Bash', { command: 'ls' })).status, 0, 'without its rules');
  writeFileSync(join(place, 'arty-privacy-rules.mjs'), 'export const other = 1;\n');
  assert.notEqual(run(join(place, 'arty-privacy.mjs'), call('Bash', { command: 'ls' })).status, 0, 'with other rules');
});

test('short names are resolved where Windows has them', { skip: !windows }, () => {
  assert.ok(isPrivate('C:\\ANNOTA~1\\x', root));
});
