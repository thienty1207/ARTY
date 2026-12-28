// Rules behind arty-privacy.mjs: no AI agent opens the folders that hold a real person's video, pictures, labels or results
// (AGENTS §9). They hold for the main session and every specialist, and only allow or refuse. This is one layer of several and not
// a security boundary: a command that reaches a folder without naming it (`grep -r` from above it, a script that builds the name)
// gets past. The list of layers and gaps: docs/agents/data-privacy.md. Tests: tests/harness/claude_privacy.test.mjs
import { realpathSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';

// The same names are in .claude/settings.json (deny), .gitignore, backend/.dockerignore and backend/app/tools/private_data.py.
// A name that only begins like one counts too: "arty-private - Copy" and "arty-private.zip" hold the same data.
const NAMES = ['.annotations', 'arty-private', 'arty-annotate-', 'arty-predict-'];
const SHORT = /^(?:annota|arty-[ap])~\d/; // what Windows shortens them to
const NAMED = '(?:\\.annotations|arty-private|arty-annotate-|arty-predict-)';
const IN_TEXT = new RegExp(`(?<![\\w-])${NAMED}|(?<!\\S)-[a-z]${NAMED}|(?<!\\w)(?:annota|arty-[ap])~\\d`, 'i'); // -C.annotations too

/** One part of a path, as Windows compares it: no letter case, trailing dots and spaces, or ":stream". A wildcard counts when what
 *  stands before it begins a protected name: `.annot*` and `arty-{private,x}` do, `*annotation*` and `*.json` do not. */
function isFolder(part) {
  const name = part.split(':')[0].replace(/[. ]+$/, '').toLowerCase();
  if (SHORT.test(name) || NAMES.some((one) => name.startsWith(one))) return true;
  const start = /^([^*?[{]*)[*?[{]/.exec(name)?.[1] ?? '';
  return start.length >= (start.startsWith('.') ? 2 : 3) && NAMES.some((one) => one.startsWith(start));
}
const inFolder = (path) => path.split(/[\\/]+/).some(isFolder) || (path.includes('{') && path.split(/[\\/{},]+/).some(isFolder));

/** Where a path leads, with links and short names resolved; the part that does not exist stays as written. */
function real(path) {
  for (let dir = path, rest = []; ; rest = [basename(dir), ...rest], dir = dirname(dir)) {
    try {
      return join(realpathSync.native(dir), ...rest);
    } catch {
      if (dirname(dir) === dir) return path;
    }
  }
}

/** Percent signs of a URL; one that is only a percent sign stays. */
const decoded = (value) => value.replace(/(?:%[0-9a-f]{2})+/gi, (coded) => { try { return decodeURIComponent(coded); } catch { return coded; } });

/** Whether a path or a glob pattern points into a protected folder. */
export function isPrivate(value, cwd) {
  const path = decoded(value);
  if (inFolder(value) || inFolder(path)) return true;
  if (/^(?:\\\\|\/\/)(?![?.])/.test(path)) return false; // a network path is not opened to look at it
  return inFolder(real(resolve(cwd, path.replace(/^file:\/\/\/?/i, ''))));
}

// Text that is written or sent may name the folders: documents and tests do.
const TEXT_KEYS = new Set(['content', 'old_string', 'new_string', 'new_source', 'old_text', 'new_text', 'markdown', 'prompt', 'message', 'description', 'caption', 'summary',
  'title', 'question', 'label']);
const CODE_KEYS = new Set(['command', 'cmd', 'code', 'script']);

/** Every [name, string] of a call at any depth, names included, without the texts. A command given as a list also counts as one line. */
function strings(value, key = '') {
  if (typeof value === 'string') return TEXT_KEYS.has(key) ? [] : [[key, value]];
  if (Array.isArray(value)) return [...value.flatMap((one) => strings(one, key)), ...(CODE_KEYS.has(key) ? [[key, value.join(' ')]] : [])];
  return value && typeof value === 'object' ? Object.entries(value).flatMap(([name, one]) => [['', name], ...strings(one, name)]) : [];
}

// What makes Git take the files it ignores. Git also accepts the beginning of a long option: --forc.
const PUBLISHES_IGNORED = [
  [/^(?:add|stage)$/, /^(?:-[a-z]*f|--f(?:o(?:r(?:ce?)?)?)?$)/i, 'git add --force'],
  [/^update-index$/, /^--add$/, 'git update-index --add'],
  [/^stash$/, /^(?:-[a-z]*a|--al?l?$)/, 'git stash --all'],
  [/^clean$/, /^-[a-z]*x/i, 'git clean -x'],
];

function reachesIgnored(command) {
  for (const line of command.replace(/"[^"]*"|'[^']*'/g, 'quoted').split(/[\n;|&()]+/)) {
    const words = line.trim().split(/\s+/);
    let at = words.findIndex((word) => /(?:^|[\\/])git(?:\.exe)?$/i.test(word)) + 1;
    if (at === 0) continue;
    while (words[at]?.startsWith('-')) at += /^(?:-[cC]|--git-dir|--work-tree|--namespace)$/.test(words[at]) ? 2 : 1;
    const end = words.indexOf('--', at);
    const options = words.slice(at + 1, end < 0 ? undefined : end);
    const found = PUBLISHES_IGNORED.find(([name, option]) => name.test(words[at] ?? '') && options.some((word) => option.test(word)));
    if (found) return found[2];
  }
  return null;
}

/** Why a shell command is refused, or null. Any mention of a folder counts, quoted or not. */
export function commandProblem(command) {
  const text = command.replace(/['"`^]/g, '');
  if (IN_TEXT.test(text) || IN_TEXT.test(text.replaceAll('\\', ''))) return 'This command names a folder';
  if (text.split(/[\s;|&()<>=:]+/).some((word) => /[*?[{]/.test(word) && inFolder(word))) return 'A wildcard of this command fits a folder';
  const git = reachesIgnored(command);
  return git && `"${git}" reaches the files Git ignores, and with them a folder`;
}

const WHY = 'that is kept for real people\'s data (AGENTS §9): no AI agent opens, changes, copies or lists it. The owner does that himself. '
  + 'Test with made-up files in a folder of another name; to look for the word in documents use the Grep tool, to write it use Edit or Write, '
  + 'and for a commit message a file.';

/** The reason to refuse a tool call, or null to let it through. */
export function privacyProblem({ tool_name: tool = '', tool_input: args = {}, cwd }, { root }) {
  if (/graphify__/i.test(tool)) return null; // hosted: it only has what is on GitHub
  const here = cwd || root;
  if (isPrivate(here, root)) return `The session's working folder is one ${WHY}`;
  const { pattern, ...rest } = args;
  const search = tool === 'Grep' || tool === 'Glob';
  for (const [key, value] of strings(tool === 'Grep' ? rest : args)) {
    if (search && (key === 'glob' || key === 'pattern') && value.startsWith('!')) continue; // a pattern that leaves something out
    // Several lines or a very long value are no path: code for a tool that runs it, whatever the argument is called.
    const code = CODE_KEYS.has(key) || value.length > 2000 || value.includes('\n');
    const problem = code ? commandProblem(value) : isPrivate(value, here) && 'The path is in a folder';
    if (problem) return `${problem} ${WHY}`;
  }
  return null;
}
