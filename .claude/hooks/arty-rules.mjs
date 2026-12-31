// Rules behind arty-guard.mjs. They catch mistakes; they are not a security boundary, because a command can always
// be spelled in a way they do not recognise. They only allow or refuse and never rewrite a call.
//   - Only the six ARTY specialists can be started.
//   - A specialist edits files inside its own folders and leaves Git, GitHub and data volumes alone.
//   - In the team, PostgreSQL goes through the backend engineer, without prompts; schema changes go through Alembic.
//   - Graphify is asked about this repository only.
//   - A session on another model or effort than its agent file says is reported, never stopped.
// The orchestrator's own commands and edits are not checked. Tests: tests/harness/claude_agents.test.mjs
import { readFileSync, realpathSync } from 'node:fs';
import { basename, dirname, isAbsolute, join, relative, resolve } from 'node:path';

export const REPOSITORY = 'thienty1207/ARTY';
const ORCHESTRATOR = 'arty-orchestrator';
const BACKEND = 'arty-backend-engineer';
const AI_MODULES = ['backend/app/modules/pose/**', 'backend/app/modules/motion/**', 'backend/app/modules/analysis/**'];
const DART_MOTION = [
  'frontend/lib/features/motion/**', 'frontend/android/pose_engine/**', 'frontend/android/pose_spike/**',
];

// The widest set of files each specialist may edit; the work packet names the actual files inside it. Each
// agent file shows its own list to the model, and the test keeps the two equal.
export const ZONES = {
  'arty-mobile-engineer': { own: ['frontend/**', 'tests/evidence/**'], except: DART_MOTION },
  'arty-ai-vision-engineer': {
    own: [
      ...AI_MODULES, 'backend/app/tools/**', 'backend/tests/**',
      ...DART_MOTION, 'frontend/test/motion/**', 'frontend/tool/motion_*', 'frontend/integration_test/motion_*',
      'tests/contract/**', 'tests/fixtures/**', 'tests/evidence/**', 'scripts/prepare_*', 'scripts/smoke_pose_inference.py',
    ],
    except: [],
  },
  [BACKEND]: { own: ['backend/**', 'tests/contract/**', 'tests/evidence/**'], except: AI_MODULES },
  'arty-qa-engineer': {
    own: [
      'tests/**', 'backend/tests/**', 'frontend/test/**', 'frontend/integration_test/**', 'frontend/test_driver/**',
      'scripts/spike_bench.py',
    ],
    except: ['tests/harness/claude_agents.test.mjs'],
  },
  'arty-security-engineer': { own: [], except: [] },
  'arty-devops-engineer': {
    own: [
      '.github/**', 'compose.yaml', 'compose.test.yaml', '.env.example', '.gitattributes', '.gitignore', 'scripts/**',
      'backend/Dockerfile', 'backend/.dockerignore', 'backend/pyproject.toml', 'backend/uv.lock',
      'frontend/android/**/*.gradle.kts', 'frontend/android/gradle.properties', 'frontend/android/gradle/**',
      'tests/evidence/**',
    ],
    except: [],
  },
};

const toRegExp = (glob) => new RegExp(`^${glob
  .replace(/[.+^${}()|[\]\\]/g, '\\$&')
  .replace(/\*\*\/|\*\*|\*/g, (m) => (m === '**/' ? '(?:.*/)?' : m === '**' ? '.*' : '[^/]*'))}$`, 'i');
const matches = (path, globs) => globs.some((glob) => toRegExp(glob).test(path));
const inside = (path, dir) => {
  const rel = relative(dir, path);
  return rel === '' || (!rel.startsWith('..') && !isAbsolute(rel));
};

/** The path with links and short names resolved; the part that does not exist yet stays as written. */
function real(path) {
  for (let dir = path, rest = []; ; rest = [basename(dir), ...rest], dir = dirname(dir)) {
    try {
      return join(realpathSync.native(dir), ...rest);
    } catch {
      if (dirname(dir) === dir) return path;
    }
  }
}

/** Inside the repository: the agent's own folders. Outside it: temporary folders only. */
export function mayEdit(agent, file, { root, cwd = root, temp = [] }) {
  const path = real(resolve(cwd, file));
  const base = real(resolve(root));
  if (!inside(path, base)) return temp.some((dir) => dir && inside(path, real(resolve(dir))));
  const zone = Object.hasOwn(ZONES, agent) ? ZONES[agent] : { own: [], except: [] };
  const rel = relative(base, path).replaceAll('\\', '/');
  return matches(rel, zone.own) && !matches(rel, zone.except);
}

const GIT_READ = new Set(['status', 'diff', 'log', 'show', 'rev-parse', 'rev-list', 'ls-files', 'ls-tree', 'ls-remote', 'blame',
  'grep', 'cat-file', 'describe', 'merge-base', 'shortlog', 'check-ignore', 'check-attr', 'name-rev', 'for-each-ref', 'show-ref',
  'diff-tree', 'diff-index', 'diff-files', 'count-objects', 'version', 'help', '--version', '--help']);
// Commands that read or write depending on their arguments: the first one must ask, and none may change anything.
const GIT_READ_FORMS = {
  branch: /^(--show-current|-a|-r|-v|-vv|--list|--contains|--merged|--no-merged)?$/,
  stash: /^(list|show)$/, remote: /^(-v|show|get-url)?$/, tag: /^(-l|--list|--contains)?$/,
  config: /^(--get\S*|--list|-l|get|list)$/, worktree: /^list$/, submodule: /^status$/, reflog: /^(show)?$/,
};
const GIT_CHANGE = /^(-[a-z]*[dDmMcCfu]|--(delete|move|copy|force|edit|unset|add|set-upstream|unset-upstream|replace-all).*|add|remove|rm|rename|set-url|set-head|set-branches|prune|update)$/;
const GIT_VALUE_OPTIONS = new Set(['-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env']);
const GH_READ = /^(run (list|view|watch|download)|pr (list|view|diff|checks|status)|issue (list|view|status)|repo (view|list)|release (list|view|download)|workflow (list|view)|cache list|search \S+|auth status|status|help|version|--version|--help)\b/;

function git(rest) {
  let i = 0;
  while (rest[i]?.startsWith('-') && !GIT_READ.has(rest[i])) i += GIT_VALUE_OPTIONS.has(rest[i]) ? 2 : 1;
  const [sub = '', ...args] = rest.slice(i);
  if (sub === '' || GIT_READ.has(sub)) return null;
  if (Object.hasOwn(GIT_READ_FORMS, sub) && GIT_READ_FORMS[sub].test(args[0] ?? '') && !args.some((arg) => GIT_CHANGE.test(arg))) return null;
  return `"git ${sub}" changes the repository or a remote.`;
}

function gh(rest) {
  const line = rest.join(' ');
  if (rest[0] === 'auth' && /\s(-t|--show-token)\b/.test(line)) return 'This prints the GitHub token.';
  if (rest[0] !== 'api') return line === '' || GH_READ.test(line) ? null : `"gh ${rest.slice(0, 2).join(' ')}" can change GitHub.`;
  const methods = [...line.matchAll(/\s(?:-X|--method)[\s=]?(\w+)/gi)].map((match) => match[1].toUpperCase());
  const body = rest.some((word) => /^(-f|-F|--field|--raw-field|--input)/.test(word));
  const reads = methods.length ? methods.every((method) => method === 'GET') : !body;
  return reads ? null : '"gh api" with a method or a body can change GitHub.';
}

function docker(rest) {
  const line = ` ${rest.join(' ')} `;
  const project = line.match(/\s(?:-p|--project-name)[\s=](\S+)/)?.[1] ?? 'arty';
  if (project === 'arty' && /\sdown\s(.*\s)?(-\w*v\w*|--volumes)[\s=]/.test(line)) return '"down -v" deletes the project\'s data volumes.';
  if (/^ volume (rm|remove)\s/.test(line)) {
    const names = rest.slice(2).filter((word) => !word.startsWith('-'));
    if (names.length === 0 || names.some((name) => !/^[\w.-]+$/.test(name) || name.startsWith('arty_'))) {
      return 'Remove volumes by their literal name, and never the arty_ ones: they hold the owner\'s data.';
    }
  }
  if (/^ volume prune\s(.*\s)?(-\w*a\w*|--all)[\s=]/.test(line) || /^ system prune\s.*--volumes[\s=]/.test(line)) return 'This deletes named data volumes.';
  if (/^ (compose|-\S+)\s(.*\s)?config\s/.test(line) && !/\s(-q|--quiet|--services|--images|--volumes|--profiles|--hash\S*|--no-interpolate)[\s=]/.test(line)) {
    return '"compose config" prints passwords; add --quiet or --no-interpolate.';
  }
  const format = line.match(/\s(?:-f|--format)[\s=](\S+)/)?.[1];
  if (/^ (container )?inspect\s/.test(line) && (!format || /\.Env\b|^json$|\.(Config)?·/.test(format))) {
    return 'Inspecting a container prints its passwords; ask for the fields you need with a quoted --format.';
  }
  if (/\sexec\s.*\s(env $|printenv\s)/.test(line)) return 'This prints the passwords of the container.';
  return null;
}

const otherAgent = (rest) => (/^(--version|-v|--help|-h|plugin (list|validate)|mcp (list|get))\b/.test(rest.join(' ')) ? null
  : 'This starts another agent session without your limits.');
const CHECKS = {
  git, gh, docker, 'docker-compose': (rest) => docker(['compose', ...rest]), claude: otherAgent, 'claude-code': otherAgent, codex: otherAgent,
};
const NESTED_SHELL = /\b(?:ba|z|da)?sh(?:\.exe)?\s+(?:-\S+\s+)*-\w*c\b|\b(?:powershell|pwsh)(?:\.exe)?\s.*-c\w*\b|\bcmd(?:\.exe)?\s+\/c\b|\b(?:eval|iex|Invoke-Expression)\b/i;
const BEFORE_COMMAND = /^(?:rtk|bypass|proxy|sudo|time|timeout|exec|command|nohup|env|xargs|uv|run|npx|then|do|else|if|while|until|!|start|start-process|\d+[smh]?|-.*|=|\$[\w:]+|\w+=.*)$/i;
const TAKES_A_VALUE = /^(?:-p|--(?:project|directory|python|with|with-requirements|group|extra|package|env-file))$/; // uv and npx

/** The command without comments and here-documents, and with every quoted text joined into one word ("a b" -> a·b). */
function withoutQuotes(command, powershell) {
  const text = powershell
    ? command.replace(/@(["'])[ \t]*\n[\s\S]*?\n\1@/g, '·').replace(/<#[\s\S]*?#>/g, ' ').replace(/`\n/g, ' ')
    : command.replace(/^(.*?)<<-?[ \t]*(["']?)(\w+)\2(.*)\n(?:([\s\S]*?)\n)??[ \t]*\3[ \t]*$/gm, // a shell runs its here-document
      (_, before, quote, tag, after, body = '') => (/\b(?:ba|z|da)?sh\b/.test(before) ? `${before} ${after}\n${body}` : `${before} ${after}`)).replace(/\\\n/g, ' ');
  const escape = powershell ? '`' : '\\';
  let out = '';
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (char === '#' && /^$|[\s;|&(]$/.test(out)) {
      const end = text.indexOf('\n', i);
      if (end < 0) break;
      i = end - 1;
    } else if (char === escape) {
      i += 1;
      out += /["']/.test(text[i] ?? '') ? '·' : char + (text[i] ?? '');
    } else if (char === '"' || char === "'") {
      let end = i + 1;
      while (end < text.length && text[end] !== char) end += char === '"' && text[end] === escape ? 2 : 1;
      if (end >= text.length) { out += ' '; continue; } // no closing quote: read on as commands
      out += text.slice(i + 1, end).replace(/[\s;|&(){}<>#]/g, '·') || '·';
      i = end;
    } else out += char;
  }
  return out;
}

/** Why a shell command is not for a specialist, or null. Quoted text does not count, except inside `bash -c "..."`. */
export function commandProblem(command, tool = 'Bash') {
  const raw = command.replaceAll('\r\n', '\n');
  let text = withoutQuotes(raw, tool === 'PowerShell');
  const nested = NESTED_SHELL.test(text);
  if (nested) text = raw.replace(/["']|[\\`]\n/g, ' ');
  for (const part of text.split(/[\n;|&(){}]/)) {
    const words = part.trim().split(/\s+/).filter(Boolean);
    let first = 0;
    while (first < words.length && BEFORE_COMMAND.test(words[first])) first += TAKES_A_VALUE.test(words[first]) ? 2 : 1;
    for (let i = nested ? 0 : first; i < (nested ? words.length : first + 1); i += 1) {
      const name = (words[i] ?? '').toLowerCase().replace(/^.*[\\/]/, '').replace(/@.*$/, '').replace(/\.(?:exe|cmd|bat|ps1)$/, '');
      const problem = Object.hasOwn(CHECKS, name) ? CHECKS[name](words.slice(i + 1)) : null;
      if (problem) return problem;
    }
  }
  return null;
}

const SCHEMA_CHANGE = /\b(?:create|alter|drop)\s+(?:or\s+replace\s+)?(?:(?:unlogged|foreign|unique|materialized|event|constraint)\s+)?(?:table|schema|index|view|sequence|type|domain|function|procedure|trigger|extension|role|user|database|policy|rule|publication|subscription|server|aggregate|operator|cast|collation|tablespace|system|statistics|default|language|owned)\b|\b(?:truncate|grant|revoke|reassign\s+owned)\b|^\s*(?:select|with)\b[\s\S]*(?<!\b(?:insert|merge)\s+)\binto\b/i;
const ON_A_TABLE = /^\s*create\s+(?:or\s+replace\s+)?(?:unique\s+|constraint\s+)?(?:index|trigger|policy|rule)\b/i; // its own name says nothing
const onScratchTables = (statement) => (/^\s*drop\b/i.test(statement) ? statement.split(',') : [statement])
  .every((part) => (ON_A_TABLE.test(part) ? /\bon\s+(?:only\s+)?\S*\bmcp_probe_\w+/i : /\bmcp_probe_\w+/i).test(part));

/** Why a statement does not belong in the MCP connection, or null. Temporary and mcp_probe_* tables are fine. */
export function sqlProblem(sql) {
  const plain = sql.replace(/'(?:''|[^'])*'|--[^\n]*|\/\*[\s\S]*?\*\//g, (match) => (match[0] === "'" ? "''" : ' '));
  const text = /\bdo\b|\bexecute\b/i.test(plain) ? sql : plain; // SQL that runs a string
  const bad = text.split(';').find((statement) => SCHEMA_CHANGE.test(statement) && !onScratchTables(statement));
  return bad ? `"${bad.trim().split(/\s+/).slice(0, 3).join(' ')}" changes the schema or its permissions.` : null;
}

const inTeam = (name) => name === ORCHESTRATOR || Object.hasOwn(ZONES, name);
const OVERRIDES = ['CLAUDE_CODE_EFFORT_LEVEL', 'CLAUDE_CODE_SUBAGENT_MODEL_FORCE']; // both beat the agent files

/** How this session differs from its agent file, or null. The owner may change model and effort at any time, so this only tells. */
export function drift({ agent_type: name = '', model, effort }, { root, env = {} }) {
  if (!inTeam(name)) return null;
  const file = readFileSync(join(root, '.claude/agents', `${name}.md`), 'utf8');
  const [wantedModel, wantedEffort] = ['model', 'effort'].map((field) => file.match(new RegExp(`^${field}: (\\S+)`, 'm'))?.[1]);
  const found = OVERRIDES.filter((key) => env[key]).map((key) => `${key} is set on this machine and overrides the agent files, the specialists' too. Remove it and start a new session.`);
  const actual = model?.replace(/\[.*\]$/, '');
  if (!actual || !effort?.level) found.push(`Claude Code did not report this session's model and effort: UNVERIFIED. ${name} should run ${wantedModel} at ${wantedEffort} effort.`);
  else if (actual !== wantedModel || effort.level !== wantedEffort) {
    const fixes = [actual !== wantedModel && `/model ${wantedModel}`, effort.level !== wantedEffort && `/effort ${wantedEffort}`].filter(Boolean);
    found.push(`This session runs ${actual} at ${effort.level} effort; ${name} is configured for ${wantedModel} at ${wantedEffort}. The owner can put it back with ${fixes.join(' and ')}. Work may go on.`);
  }
  return found.length ? found.join(' ') : null;
}

/** The reason to refuse a tool call, or null to let it through. */
export function decide(input, options) {
  const { tool_name: tool = '', tool_input: args = {}, agent_type: agent = '' } = input;
  const isSpecialist = Boolean(input.agent_id);

  if (tool === 'Agent' || tool === 'Task') {
    if (isSpecialist) return 'Only the orchestrator starts agents. Finish your packet and name the follow-up under "Next action".';
    if (Object.hasOwn(ZONES, args.subagent_type ?? '')) return null;
    return `ARTY has six specialists: ${Object.keys(ZONES).join(', ')}. Pick the one that owns the work, or do it yourself.`;
  }
  if (tool.startsWith('mcp__postgres-arty-dev__')) {
    // A main session outside the team is the owner's own (no agent, or "claude"). A subagent without a name is not.
    if (agent !== BACKEND && (isSpecialist || inTeam(agent))) return `The development database belongs to ${BACKEND}. Hand the question over.`;
    const problem = sqlProblem(String(args.sql ?? args.query ?? ''));
    return problem && `${problem} Write an Alembic migration instead. Scratch tables named mcp_probe_<hex> are allowed; drop them afterwards.`;
  }
  if (/^mcp__.*graphify__/i.test(tool)) {
    const repo = args.repository_id;
    if (repo === 'guard/check') { // the orchestrator asks this before the first packet
      const problem = drift(input, options);
      return `the guard works. ${problem ?? (inTeam(agent) ? `This session runs ${input.model} at ${input.effort.level} effort, as configured.` : 'This session is outside the team.')}`;
    }
    if (!repo || new RegExp(`(^|[/:])${REPOSITORY}(\\.git)?$|^ARTY$`, 'i').test(repo)) return null;
    return `Pass repository_id "${REPOSITORY}": other repositories are out of scope here.`;
  }
  if (!isSpecialist) return null;

  if (tool === 'Bash' || tool === 'PowerShell' || tool === 'Monitor') {
    const problem = commandProblem(String(args.command ?? ''), tool);
    return problem && `${problem} The orchestrator owns Git, GitHub, agents and data volumes: leave your files changed and say what you need in the handoff.`;
  }
  if (tool === 'Edit' || tool === 'Write' || tool === 'NotebookEdit') {
    const file = String(args.file_path ?? args.notebook_path ?? '');
    if (mayEdit(agent, file, options)) return null;
    return `${file} is outside the files ${agent || 'this agent'} may change. Describe the change in the handoff so the orchestrator can route it.`;
  }
  return null;
}
