// Regression for the browser history runner (tests/e2e/prompt09_capture.js): a run with a failed,
// missing or repeated case, or a page error, must fail. No browser is needed: the verdict block and
// the whole runner are loaded from the file itself.
//   node --test tests/harness/history_runner.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../e2e/prompt09_capture.js', import.meta.url), 'utf8');

const block = source.match(/\/\/ BEGIN verdict[^\n]*\n([\s\S]*?)\/\/ END verdict/);
assert.ok(block, 'the runner has no BEGIN/END verdict block');
const historyVerdict = vm.runInNewContext(`${block[1]}; historyVerdict`);

const rows = (ids, result = 'PASS') => ids.map(id => ({ id, result }));
const ids = ['CASE01', 'CASE02'];

test('a run with every required case passed once is ok', () => {
  const verdict = historyVerdict(ids, rows(ids), []);
  assert.equal(verdict.ok, true);
  assert.equal(verdict.passed, 2);
  assert.deepEqual([...verdict.faults], []);
});

for (const [name, table, problems, fault] of [
  ['one FAIL row', [{ id: 'CASE01', result: 'PASS' }, { id: 'CASE02', result: 'FAIL' }], [], /CASE02: FAIL/],
  ['an assertion that returned false without throwing', rows(ids, 'FAIL'), [], /CASE01: FAIL/],
  ['a result that is neither PASS nor FAIL', [{ id: 'CASE01', result: 'PASS' }, { id: 'CASE02' }], [], /CASE02: undefined/],
  ['no case executed', [], [], /no case was executed/],
  ['a missing required case', rows(['CASE01']), [], /CASE02: required case has no result/],
  ['a repeated case', rows(['CASE01', 'CASE01', 'CASE02']), [], /CASE01: recorded 2 times/],
  ['a case that is not required', rows([...ids, 'CASE99']), [], /CASE99: not a required case/],
  ['a page error with every case green', rows(ids), ['pageerror boom'], /page problem: pageerror boom/],
  ['a console error with every case green', rows(ids), ['console bad'], /page problem: console bad/],
]) {
  test(`not ok: ${name}`, () => {
    const verdict = historyVerdict(ids, table, problems);
    assert.equal(verdict.ok, false);
    assert.ok(verdict.faults.some(f => fault.test(f)), `${fault} not in ${[...verdict.faults]}`);
  });
}

test('not ok: a matrix with no required case', () => {
  assert.equal(historyVerdict([], [], []).ok, false);
});

// The whole runner, with a browser that cannot open any context: every case fails to run.
function runner(part) {
  const code = source
    .replace('@@ARB@@', '{"en":{},"vi":{}}')
    .replaceAll('@@PART@@', part)
    .replaceAll('@@OUT@@', 'out/')
    .replaceAll('@@PREFIX@@', 'x');
  return vm.runInNewContext(`(${code})`, { setTimeout });
}
const brokenPage = {
  context: () => ({
    browser: () => ({ newContext: async () => { throw new Error('browser context unavailable'); } }),
  }),
};

test('the history part rejects when no browser context can open, with every case in the report', async () => {
  const error = await runner('history')(brokenPage).then(
    () => assert.fail('the runner resolved: automation would read it as success'),
    e => e,
  );
  const message = String(error.message);
  assert.ok(message.startsWith('ARTY_HISTORY_REPORT '), message.slice(0, 80));
  const report = JSON.parse(message.slice('ARTY_HISTORY_REPORT '.length));
  assert.equal(report.verdict.ok, false);
  assert.equal(report.verdict.required, 18);
  assert.equal(report.table.length, 18);
  assert.equal(new Set(report.table.map(r => r.id)).size, 18);
  assert.ok(report.table.every(r => r.result === 'FAIL' && r.actual.includes('browser context unavailable')));
});

test('another part rejects when its browser context cannot open', async () => {
  await assert.rejects(runner('flows')(brokenPage), /browser context unavailable/);
});
