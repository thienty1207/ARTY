// PROMPT 09 / K5 + L. The web builds driven like a person would, synthetic fixtures only.
// Run from the repository root:
//   flutter build web --release --output build/web-release   (in frontend/)
//   flutter build web --debug --output build/web-debug       (in frontend/)
//   uv run --no-project python tests/e2e/prompt09_run.py [--parts history] [--evidence prompt-NN]
// The runner fills this template, serves both builds on 127.0.0.1, drives it with playwright-cli
// and exits non-zero on any failed, missing or blocked part. By hand:
//   uv run --no-project python tests/e2e/prompt09_capture.py <out-dir-for-the-filled-scripts>
//   playwright-cli open && playwright-cli run-code --filename <out>/prompt09_capture_<part>.js
//
// Parts: history (browser Back, Forward and reload, release; a PASS/FAIL row per case),
// flows (navigation and browser history, release), tabs_release (empty screens),
// tabs_debug (sample data, debug build), sizes (viewports and 2x text), video (the two-video
// flow after the navigation change). The .py puts the app's own EN/VI strings into this file.
// A screenshot is taken only after the expected tab, address and text are on the page and two
// frames in a row are identical. A page error or a console error stops the run. 2x text is set
// by the root font size of the page. The history part never stops at the first failure: it runs
// every case, then throws if any case failed, is missing or is repeated, with the whole report in
// the message, so playwright-cli exits non-zero and no evidence is lost.
async page => {
  const PART = '@@PART@@';
  const ARB = @@ARB@@;
  const RELEASE = 'http://127.0.0.1:8765/';
  const DEBUG = 'http://127.0.0.1:8766/';
  const OUT = '@@OUT@@';
  const PREFIX = '@@PREFIX@@';
  const FX = 'tests/fixtures/video/generated/';
  const P = 'personal_h264_portrait_12s.mp4';
  const R = 'reference_h264_landscape_15s.mp4';
  const browser = page.context().browser();
  const shots = [];
  const checks = [];
  const problems = [];
  const consoleLines = [];
  const table = [];

  async function session({ w = 390, h = 844, scheme = 'dark', lang = 'en', scale = 1, base = RELEASE } = {}) {
    const ctx = await browser.newContext({
      viewport: { width: w, height: h }, colorScheme: scheme,
      locale: lang === 'vi' ? 'vi-VN' : 'en-US',
    });
    const p = await ctx.newPage();
    p.on('pageerror', e => problems.push('pageerror ' + String(e).slice(0, 300)));
    p.on('console', m => {
      consoleLines.push(m.type() + ' ' + m.text().slice(0, 300));
      if (m.type() === 'error') problems.push('console ' + m.text().slice(0, 300));
    });
    if (scale !== 1) {
      await p.addInitScript(px => {
        addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = px; });
      }, `${16 * scale}px`);
    }
    const t = (key, args = {}) => {
      const value = ARB[lang][key];
      if (value === undefined) throw new Error('no key ' + key);
      return Object.entries(args).reduce((s, [k, v]) => s.replace(`{${k}}`, v), value);
    };
    const tag = `${w}x${h}-${scheme}-${lang}${scale === 1 ? '' : `-${scale}x`}`;
    const s = { ctx, p, t, tag, w, h, base };
    const labels = () => ({ home: t('homeTab'), analyze: t('homeAnalyze'), training: t('homeTraining'), progress: t('homeProgress'), profile: t('homeProfile') });

    s.wait = (ms = 700) => p.waitForTimeout(ms);
    s.ready = async () => {
      const placeholder = p.locator('flt-semantics-placeholder');
      const host = p.locator('flt-semantics-host flt-semantics');
      for (let i = 0; i < 150; i++) {
        if (await host.count() > 1) return;
        if (await placeholder.count()) await placeholder.evaluate(e => e.click());
        await s.wait(400);
      }
      throw new Error(`[${tag}] the app never appeared`);
    };
    s.go = async path => {
      await p.goto(base + '#' + path, { waitUntil: 'load' });
      await s.ready();
      await s.wait(base === DEBUG ? 2500 : 1200);
    };
    s.reload = async () => { await p.reload({ waitUntil: 'load' }); await s.ready(); await s.wait(1500); };
    s.text = () => p.evaluate(() => [...document.querySelectorAll('flt-semantics-host *')]
      .map(n => n.getAttribute('aria-label') || (n.childElementCount ? '' : n.textContent))
      .filter(Boolean).join('\n'));
    s.must = async (...expected) => {
      let text = '';
      for (let i = 0; i < 25; i++) {
        text = await s.text();
        if (expected.every(e => text.includes(e))) return;
        await s.wait(300);
      }
      throw new Error(`[${tag}] not on the page: ${expected.filter(e => !text.includes(e)).join(' | ')} :: ${text.slice(0, 600)}`);
    };
    s.mustNot = async (...absent) => {
      const text = await s.text();
      const found = absent.filter(e => text.includes(e));
      if (found.length) throw new Error(`[${tag}] should not be on the page: ${found.join(' | ')}`);
    };
    // The bottom bar is the only thing with aria-current.
    s.navItems = () => p.locator('flt-semantics[aria-current]').filter({ hasText: new RegExp('^(' + Object.values(labels()).join('|') + ')$') });
    s.nav = name => s.navItems().filter({ hasText: new RegExp(`^${labels()[name]}$`) });
    s.onTab = async (name, path) => {
      await p.locator('flt-semantics[aria-current="true"]').filter({ hasText: new RegExp(`^${labels()[name]}$`) }).waitFor({ timeout: 10000 });
      const count = await s.navItems().count();
      if (count !== 5) throw new Error(`[${tag}] ${count} items in the bottom bar`);
      const at = p.url().split('#')[1] ?? '/';
      if (path !== undefined && at !== path) throw new Error(`[${tag}] address ${p.url()} is not ${path}`);
      checks.push(`tab ${name} ${tag}`);
    };
    s.noBar = async () => {
      for (let i = 0; i < 25; i++) {
        if (await s.navItems().count() === 0) return;
        await s.wait(300);
      }
      throw new Error(`[${tag}] the bottom bar is still there`);
    };
    s.tab = async name => { await s.nav(name).click({ timeout: 8000 }); await s.onTab(name); await s.wait(700); };
    s.stable = async () => {
      let previous = await p.screenshot();
      for (let i = 0; i < 25; i++) {
        await s.wait(350);
        const current = await p.screenshot();
        if (current.equals(previous)) return;
        previous = current;
      }
      throw new Error(`[${tag}] the page never stopped changing`);
    };
    s.shot = async (folder, name, ...expected) => {
      if (expected.length) await s.must(...expected);
      await s.stable();
      const file = `${folder}/${PREFIX}-${name}-${tag}.png`;
      await p.screenshot({ path: OUT + file });
      shots.push(file);
    };
    s.btn = name => p.getByRole('button', { name, exact: true });
    s.starts = text => p.getByRole('button', { name: new RegExp('^' + text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')) });
    s.chip = name => p.getByRole('checkbox', { name, exact: true });
    s.click = async (locator, ms = 900) => { await locator.click({ timeout: 8000 }); await s.wait(ms); };
    s.of = (action, clip) => s.btn(t('viActionFor', { action: t(action), clip: t(clip) }));
    s.wheel = async dy => { await p.mouse.move(w / 2, h / 2); await p.mouse.wheel(0, dy); await s.wait(700); };
    s.step = n => t('viStepLabel', { current: n, total: 3, name: t(['viStepAdd', 'viStepReview', 'viStepConfirm'][n - 1]) });
    // The app bar's own arrow.
    s.appBack = () => s.click(p.getByRole('button', { name: lang === 'vi' ? 'Quay lại' : 'Back' }).first(), 1500);
    s.choose = async (button, file) => {
      await s.click(button);
      await s.click(p.getByRole('checkbox', { name: new RegExp('^(' + [t('viRightsCheckboxPersonal'), t('viRightsCheckboxReference')].map(x => x.slice(0, 24)).join('|') + ')') }).first(), 400);
      const chooser = p.waitForEvent('filechooser');
      await s.btn(t('viRightsContinue')).last().click();
      await (await chooser).setFiles(FX + file);
      await s.wait(3500);
    };
    s.first = () => s.btn(t('viChoose')).first();
    s.addBoth = async (a = P, b = R) => { await s.choose(s.first(), a); await s.choose(s.first(), b); };
    s.next = () => s.click(s.btn(t('viContinue')).last(), 1500);
    s.answer = async () => {
      for (let q = 0; q < 3; q++) await s.click(s.chip(t('viYes')).nth(q), 450);
      await s.wait(500);
    };
    s.toConfirm = async (a = P, b = R) => {
      await s.addBoth(a, b);
      await s.next();
      await s.answer();
      await s.answer();
      await s.next();
      await s.must(s.step(3));
      await s.click(s.btn(t('viFootRight')), 400);
      await s.click(s.chip(t('viYes')).last(), 400);
    };
    s.consent = async () => {
      const toggle = p.getByRole('switch').first();
      await s.click((await toggle.count()) ? toggle : p.getByRole('checkbox', { name: t('viConsentCheckbox').slice(0, 20) }).first(), 1500);
    };
    s.done = () => ctx.close();
    return s;
  }

  // Every history case one run must record, exactly once.
  const HISTORY_CASES = [
    'CASE01', 'CASE02', 'CASE03', 'CASE03b', 'CASE03c', 'CASE04', 'CASE04b', 'CASE05', 'CASE06',
    'CASE06b', 'CASE07', 'CASE08', 'CASE09', 'CASE09b', 'CASE10', 'CASE10b', 'CASE11', 'CASE12',
  ];

  // BEGIN verdict (tests/harness/history_runner.test.mjs loads this block on its own)
  // A run passes only if every required case was recorded once, every row is PASS and the page
  // raised no error. An empty table, a missing or repeated case, a result other than PASS or a
  // page error is a failure.
  function historyVerdict(required, rows, problems) {
    const faults = [];
    if (required.length === 0) faults.push('no required case is listed');
    if (rows.length === 0) faults.push('no case was executed');
    const seen = new Map();
    for (const row of rows) seen.set(row.id, (seen.get(row.id) ?? 0) + 1);
    for (const id of required) if (!seen.has(id)) faults.push(`${id}: required case has no result`);
    for (const [id, count] of seen) {
      if (count > 1) faults.push(`${id}: recorded ${count} times`);
      if (!required.includes(id)) faults.push(`${id}: not a required case`);
    }
    for (const row of rows) if (row.result !== 'PASS') faults.push(`${row.id}: ${row.result}`);
    for (const problem of problems) faults.push(`page problem: ${problem}`);
    const passed = rows.filter(row => row.result === 'PASS').length;
    return { ok: faults.length === 0, required: required.length, recorded: rows.length, passed, failed: rows.length - passed, faults };
  }
  // END verdict

  // Where one element is on screen, to show that a tab kept its place.
  async function top(s, text) {
    const box = await s.p.locator('flt-semantics').filter({ hasText: new RegExp(text) }).last().boundingBox();
    if (!box) throw new Error(`[${s.tag}] no box for ${text}`);
    return Math.round(box.y);
  }

  const parts = {
    // PROMPT 10 / W4: the browser's own Back, Forward and reload (page.goBack and friends, never
    // an app button), on the release build. Every case is measured and recorded; a FAIL does not
    // stop the run, so one run shows all of the behaviour.
    async history() {
      const BEFORE = 'version.json';
      const open_ = [];
      // One scenario records the listed cases. If it throws, every case it has not recorded yet
      // fails; if it throws after recording them all, that is a failure too (a page problem).
      const scenario = async (ids, run) => {
        try {
          await run();
        } catch (e) {
          const message = String(e.message ?? e).split('\n').slice(0, 3).join(' ');
          const missing = ids.filter(id => !table.some(row => row.id === id));
          for (const id of missing) table.push({ id, expected: 'runs to the end', actual: message, result: 'FAIL' });
          if (!missing.length) problems.push(`${ids.join('+')} threw after recording its result: ${message}`);
        }
        while (open_.length) await open_.pop().done().catch(() => {});
      };
      const start = async options => {
        const s = await session(options);
        open_.push(s);
        return s;
      };
      const record = (id, expected, actual, ok) => {
        table.push({ id, expected, actual, result: ok ? 'PASS' : 'FAIL' });
      };
      // What is on screen: the address, the step of the flow (0 = not in the flow), the active
      // tab when the bottom bar is shown, and which clips the flow holds. Each step is counted with
      // what that step shows: Add and Review have a Replace button per clip, Confirm has a summary
      // row per clip (an Edit button and a thumbnail named with the clip's real duration).
      const videos = [['viYourVideo', '12.0'], ['viReferenceVideo', '15.0']]; // the fixtures' seconds
      const where = async s => {
        await s.wait(1600);
        const text = await s.text();
        const bar = await s.navItems().count();
        const step = [1, 2, 3].find(n => text.includes(s.step(n))) ?? 0;
        let clips = 0;
        if (step) for (const [video] of videos) clips += await s.of(step === 3 ? 'viEdit' : 'viReplace', video).count();
        return {
          at: s.p.url().replace(s.base, ''),
          step,
          tab: bar === 5 ? (await s.p.locator('flt-semantics[aria-current="true"]').filter({ hasText: /\S/ }).first().innerText()).trim() : '',
          clips,
          summary: step === 3 ? videos.filter(([video, seconds]) => text.includes(
            s.t('viThumbnailLabel', { clip: s.t(video), duration: s.t('viDurationSeconds', { seconds }) }))).length : 0,
          ready: step === 3 && text.includes(s.t('viReadyTitle')),
          blank: text.trim() === '',
          app: s.p.url().startsWith(s.base) && !s.p.url().endsWith(BEFORE),
        };
      };
      const show = w => !w.app ? `left the app (${w.at})` : w.blank ? 'blank page'
        : w.step ? `flow step ${w.step}, ${w.clips} clip(s)${w.step === 3 ? `, ${w.summary} summarised${w.ready ? ', ready' : ''}` : ''}, ${w.at}`
          : `tab ${w.tab || '(no bar)'}, ${w.at}`;
      // Confirm (or Ready) still holding both videos, seen in its own summary.
      const bothSummarised = w => w.step === 3 && w.clips === 2 && w.summary === 2;
      const back = async s => { await s.p.goBack(); return where(s); };
      const forward = async s => { await s.p.goForward(); return where(s); };
      const onTab = (s, w, name) => w.step === 0 && w.tab === s.t(name);
      const open = async s => { await s.click(s.starts(s.t('analyzeIdolTitle')), 1800); };
      const fromHome = async s => {
        await s.go('/');
        await s.tab('analyze');
        await open(s);
      };

      let s;
      let w;
      let length;

      // CASE01: Home -> Analyze -> flow, browser Back.
      await scenario(['CASE01'], async () => {
        let s = await start();
        await fromHome(s);
        let w = await back(s);
        await s.shot('browser-history', 'case01-back-to-analyze');
        await open(s);
        const again = await where(s);
        record('CASE01', 'Back -> Analyze tab with the bar; opening again starts empty',
          `${show(w)}; reopened: ${show(again)}`, onTab(s, w, 'homeAnalyze') && again.step === 1 && again.clips === 0);
      });

      // CASE02: Confirm -> Review -> Add -> Analyze, one step per press, clips and answers kept.
      await scenario(['CASE02'], async () => {
        s = await start();
        await fromHome(s);
        await s.toConfirm();
        const two = await back(s);
        const answered = (await s.text()).split(s.t('viStatusChecked')).length - 1;
        await s.shot('browser-history', 'case02-review-kept');
        const one = await back(s);
        await s.shot('browser-history', 'case02-add-kept');
        const out = await back(s);
        const home = await back(s);
        record('CASE02', 'Review, then Add, then Analyze, then Home; 2 clips and their answers kept until leaving',
          `${show(two)}, ${answered} clip(s) still answered; ${show(one)}; ${show(out)}; ${show(home)}`,
          two.step === 2 && two.clips === 2 && answered === 2 && one.step === 1 && one.clips === 2 && onTab(s, out, 'homeAnalyze') && onTab(s, home, 'homeTab'));
      });

      // CASE03: the address typed into a fresh tab, then Back. The browser's start page is the
      // entry before it, so browser Back goes there; only app-owned Back leads to Analyze.
      await scenario(['CASE03', 'CASE03c'], async () => {
        s = await start();
        await s.go('/analysis/new');
        let length = await s.p.evaluate(() => history.length);
        const direct = await where(s);
        await s.p.goBack();
        await s.wait(1600);
        const leftTo = s.p.url();
        await s.p.goForward();
        await s.ready();
        const forwardAgain = await where(s);
        record('CASE03', 'Fresh tab: browser Back returns to the page before (the start page), no loop; Forward shows an empty flow',
          `history.length ${length}; opened: ${show(direct)}; Back: ${leftTo}; Forward: ${show(forwardAgain)}`,
          direct.step === 1 && leftTo === 'about:blank' && forwardAgain.step === 1 && forwardAgain.clips === 0);
        await s.appBack();
        const byArrow = await where(s);
        await s.shot('browser-history', 'case03-direct-app-bar-back');
        const thenBrowser = await back(s);
        record('CASE03c', 'App bar Back on the direct entry -> Analyze tab; a later browser Back may only show an empty flow',
          `app bar: ${show(byArrow)}; browser Back: ${show(thenBrowser)}`,
          onTab(s, byArrow, 'homeAnalyze') && !thenBrowser.blank && thenBrowser.clips === 0);
      });

      // CASE03b: a tab with nothing before it (opened by a link): browser Back has nowhere to go.
      await scenario(['CASE03b'], async () => {
        const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: 'dark', locale: 'en-US' });
        try {
          const opener = await ctx.newPage();
          await opener.goto(RELEASE + BEFORE);
          const [popup] = await Promise.all([
            opener.waitForEvent('popup'),
            opener.evaluate(u => { window.open(u); }, RELEASE + '#/analysis/new'),
          ]);
          popup.on('pageerror', e => problems.push('pageerror ' + String(e).slice(0, 300)));
          popup.on('console', m => { if (m.type() === 'error') problems.push('console ' + m.text().slice(0, 300)); });
          await popup.waitForLoadState('load');
          await popup.waitForTimeout(4000);
          length = await popup.evaluate(() => history.length);
          await popup.evaluate(() => history.back());
          await popup.waitForTimeout(2000);
          const still = popup.url();
          record('CASE03b', 'Tab opened by a link: history.length 1, browser Back changes nothing',
            `history.length ${length}; after Back: ${still.replace(RELEASE, '')}`,
            length === 1 && still.endsWith('#/analysis/new'));
        } finally {
          await ctx.close();
        }
      });

      // CASE04: the address opened from another document: Back returns to that document.
      await scenario(['CASE04'], async () => {
        s = await start();
        await s.p.goto(s.base + BEFORE);
        await s.go('/analysis/new');
        w = await back(s);
        record('CASE04', 'Browser Back returns to the page that was there before (history respected)',
          show(w), s.p.url().endsWith(BEFORE));
      });

      // CASE04b: the address changed by hand while the app is open on Home.
      await scenario(['CASE04b'], async () => {
        s = await start();
        await s.go('/');
        await s.p.goto(s.base + '#/analysis/new');
        const typed = await where(s);
        w = await back(s);
        record('CASE04b', 'Browser Back returns to Home, where the address was typed',
          `${show(typed)}; after Back: ${show(w)}`, typed.step === 1 && onTab(s, w, 'homeTab'));
      });

      // CASE05: direct address, two videos, reload, then Back and Forward.
      await scenario(['CASE05'], async () => {
        s = await start();
        await s.p.goto(s.base + BEFORE);
        await s.go('/analysis/new');
        await s.addBoth();
        await s.next();
        await s.reload();
        const reloaded = await where(s);
        w = await back(s);
        await s.p.goForward();
        await s.ready();
        const returned = await where(s);
        record('CASE05', 'Reload gives an empty step 1; Back -> previous page; Forward gives an empty flow',
          `reload: ${show(reloaded)}; Back: ${show(w)}; Forward: ${show(returned)}`,
          reloaded.step === 1 && reloaded.clips === 0 && w.at.endsWith(BEFORE) && returned.step === 1 && returned.clips === 0);
      });

      // CASE06: leave from Confirm, then Forward as far as it goes, then Back again.
      await scenario(['CASE06'], async () => {
        s = await start();
        await fromHome(s);
        await s.toConfirm();
        await back(s); await back(s); await back(s);
        const forwards = [];
        for (let i = 0; i < 3; i++) forwards.push(await forward(s));
        await s.shot('browser-history', 'case06-forward-after-leaving');
        const backs = [];
        for (let i = 0; i < 4; i++) {
          const next = await back(s);
          backs.push(next);
          if (onTab(s, next, 'homeAnalyze')) break;
        }
        record('CASE06', 'Forward shows an empty step 1 (no Review/Confirm, no video); one Back leaves again',
          `Forward x3: ${forwards.map(show).join(' | ')}; Back: ${backs.map(show).join(' | ')}`,
          forwards.every(f => f.step === 1 && f.clips === 0) && backs.length === 1);
      });

      // CASE06b: Forward inside the same session is still allowed.
      await scenario(['CASE06b'], async () => {
        s = await start();
        await fromHome(s);
        await s.toConfirm();
        await back(s); await back(s);
        const toReview = await forward(s);
        const toConfirm = await forward(s);
        record('CASE06b', 'Back twice then Forward twice walks Review and Confirm with the clips still there',
          `${show(toReview)}; ${show(toConfirm)}`, toReview.step === 2 && toReview.clips === 2 && bothSummarised(toConfirm));
      });

      // CASE07 and CASE08: reload in Review and in Confirm.
      await scenario(['CASE07', 'CASE08'], async () => {
        for (const [id, target] of [['CASE07', 2], ['CASE08', 3]]) {
          s = await start();
          await fromHome(s);
          if (target === 3) await s.toConfirm();
          else { await s.addBoth(); await s.next(); }
          await s.reload();
          const after = await where(s);
          await s.shot('browser-history', `${id.toLowerCase()}-after-reload`);
          const presses = [];
          for (let i = 0; i < 4; i++) {
            const next = await back(s);
            presses.push(next);
            if (!next.app || onTab(s, next, 'homeTab')) break;
          }
          const fresh = after.step === 0 ? true : after.step === 1 && after.clips === 0;
          record(id, `Reload in step ${target} keeps no video, answer or later step; Back reaches Analyze then Home`,
            `reload: ${show(after)}; Back: ${presses.map(show).join(' | ')}`,
            fresh && !after.blank && presses.every(p => p.app && !p.blank && p.clips === 0 && p.step <= 1) && onTab(s, presses[presses.length - 1], 'homeTab'));
        }
      });

      // CASE09: two and three presses of Back faster than the screen can follow.
      await scenario(['CASE09', 'CASE09b'], async () => {
        s = await start();
        await fromHome(s);
        await s.toConfirm();
        await s.p.evaluate(() => { history.back(); setTimeout(() => history.back(), 20); });
        const twice = await where(s);
        await s.p.evaluate(() => { history.back(); setTimeout(() => history.back(), 20); });
        const then = await where(s);
        record('CASE09', 'Two quick Backs from Confirm -> Add with both clips; two more -> Home: one level per press, never more',
          `${show(twice)}; ${show(then)}`,
          twice.step === 1 && twice.clips === 2 && then.app && onTab(s, then, 'homeTab'));

        s = await start();
        await fromHome(s);
        await s.toConfirm();
        await s.p.getByRole('button', { name: 'Back' }).first().dblclick();
        w = await where(s);
        record('CASE09b', 'A double click on the app bar arrow stays in the flow with both clips', show(w), (w.step === 2) || (w.step === 1 && w.clips === 2));
      });

      // CASE10: a replacement that failed on Review, then Back, Forward, and leaving.
      await scenario(['CASE10', 'CASE10b'], async () => {
        s = await start();
        await fromHome(s);
        await s.toConfirm();
        await back(s);
        await s.choose(s.of('viReplace', 'viYourVideo'), 'truncated.mp4');
        const undecided = (await s.text()).includes(s.t('viReplaceKeptOld'));
        const down = await back(s);
        const stillOpen = (await s.text()).includes(s.t('viKeepCurrent'));
        const up = await forward(s);
        const further = await forward(s);
        const ready = (await s.text()).includes(s.t('viReadyTitle'));
        await s.shot('browser-history', 'case10-undecided-replacement');
        const leaving = [];
        for (let i = 0; i < 5; i++) {
          const next = await back(s);
          leaving.push(next);
          if (onTab(s, next, 'homeAnalyze')) break;
        }
        await open(s);
        const reopened = await where(s);
        record('CASE10', 'The replacement stays undecided, Confirm cannot be reached, leaving drops everything',
          `undecided ${undecided}; Back: ${show(down)} (choice still offered ${stillOpen}); Forward: ${show(up)} | ${show(further)}, ready shown ${ready}; Back: ${leaving.map(show).join(' | ')}; reopened: ${show(reopened)}`,
          undecided && down.step === 1 && stillOpen && up.step <= 2 && further.step <= 2 && !ready && reopened.step === 1 && reopened.clips === 0);
        record('CASE10b', 'No Back press is wasted on the way out (each one visibly moves)',
          `from ${show(further)}: ${leaving.map(show).join(' | ')}`, leaving.every((x, i) => show(x) !== show(i ? leaving[i - 1] : further)));
      });

      // CASE11: from Ready, with the app bar and with the browser.
      await scenario(['CASE11'], async () => {
        s = await start();
        await fromHome(s);
        await s.toConfirm();
        await s.consent();
        await s.click(s.btn(s.t('viPrepare')), 1500);
        await s.must(s.t('viReadyTitle'));
        await s.shot('browser-history', 'case11-ready');
        const atReady = await where(s);
        await s.appBack();
        const byBar = await where(s);
        const again3 = await forward(s);
        const byBrowser = await back(s);
        const add = await back(s);
        const gone = await back(s);
        record('CASE11', 'App bar and browser Back both go Ready -> Review; the videos and the result are kept until leaving',
          `ready: ${show(atReady)}; app bar: ${show(byBar)}; Forward: ${show(again3)}; browser Back: ${show(byBrowser)} | ${show(add)} | ${show(gone)}`,
          bothSummarised(atReady) && atReady.ready && byBar.step === 2 && byBar.clips === 2 && bothSummarised(again3) && again3.ready
            && byBrowser.step === 2 && byBrowser.clips === 2 && add.step === 1 && add.clips === 2 && onTab(s, gone, 'homeAnalyze'));
      });

      // CASE12: the five tabs, all the way back and all the way forward.
      await scenario(['CASE12'], async () => {
        s = await start();
        await s.go('/');
        const order = [['analyze', 'homeAnalyze', '/analyze'], ['training', 'homeTraining', '/training'], ['progress', 'homeProgress', '/progress'], ['profile', 'homeProfile', '/profile']];
        const path = () => s.p.url().split('#')[1] ?? '/';
        for (const [name] of order) await s.tab(name);
        const trail = [];
        let good = true;
        for (const [, key, hash] of [order[2], order[1], order[0], ['home', 'homeTab', '/']]) {
          const next = await back(s);
          trail.push(show(next));
          good = good && onTab(s, next, key) && path() === hash;
        }
        for (const [, key, hash] of order) {
          const next = await forward(s);
          trail.push(show(next));
          good = good && onTab(s, next, key) && path() === hash;
        }
        await s.shot('browser-history', 'case12-forward-to-profile');
        record('CASE12', 'Back x4 to Home and Forward x4 to Profile, the bar and the address agreeing each time', trail.join(' | '), good);
      });
    },

    async flows() {
      let s = await session();
      await s.go('/');
      await s.onTab('home', '/');
      for (const [name, path] of [['analyze', '/analyze'], ['training', '/training'], ['progress', '/progress'], ['profile', '/profile'], ['home', '/']]) {
        await s.tab(name);
        await s.onTab(name, path);
      }
      // Home button, then the card, then the three steps with two real files.
      await s.click(s.btn(s.t('homeNewAnalysis')), 1500);
      await s.onTab('analyze', '/analyze');
      await s.must(s.t('analyzeSubtitle'));
      await s.click(s.starts(s.t('analyzeIdolTitle')), 1800);
      await s.must(s.step(1));
      await s.noBar();
      await s.shot('navigation', '01-video-input-no-bar', s.t('viAddNeedBoth'));
      await s.toConfirm();
      await s.p.goBack(); await s.wait(1500);
      await s.must(s.step(2)); await s.noBar(); checks.push('browser back: Confirm -> Review');
      await s.p.goBack(); await s.wait(1500);
      await s.must(s.step(1), s.t('viYourVideo'), s.t('viReferenceVideo'));
      await s.mustNot(s.t('viChoose') + '\n');
      checks.push('browser back: Review -> Add keeps both videos');
      await s.p.goBack(); await s.wait(1800);
      await s.onTab('analyze', '/analyze'); checks.push('browser back: Add -> Analyze tab');
      await s.shot('navigation', '02-back-to-analyze-with-bar', s.t('analyzeSubtitle'));
      await s.p.goForward(); await s.wait(2500);
      await s.must(s.step(1), s.t('viAddNeedBoth'));
      await s.noBar();
      checks.push('browser forward: a new empty session, the old one is not revived');
      await s.p.goBack(); await s.wait(1800);
      await s.onTab('analyze', '/analyze');
      await s.p.goBack(); await s.wait(1800);
      await s.onTab('home', '/'); checks.push('browser back: Analyze tab -> Home');
      await s.done();

      // App bar Back from a flow opened from the tab, and from its address alone.
      s = await session();
      await s.go('/analyze');
      await s.click(s.starts(s.t('analyzeIdolTitle')), 1800);
      await s.appBack();
      await s.onTab('analyze', '/analyze'); checks.push('app bar back: Add -> Analyze tab');
      await s.go('/analysis/new');
      await s.noBar();
      await s.must(s.step(1));
      await s.reload();
      await s.must(s.step(1)); checks.push('reload on /analysis/new stays on the flow');
      await s.appBack();
      await s.onTab('analyze', '/analyze'); checks.push('direct address: Back -> Analyze tab');
      await s.done();

      // Deep links and reload of each tab; nothing personal comes back after a reload.
      s = await session();
      for (const [name, path] of [['analyze', '/analyze'], ['training', '/training'], ['progress', '/progress'], ['profile', '/profile']]) {
        await s.go(path);
        await s.onTab(name, path);
        await s.reload();
        await s.onTab(name, path);
        checks.push(`reload keeps ${path}`);
      }
      await s.go('/analyze');
      await s.click(s.starts(s.t('analyzeIdolTitle')), 1800);
      await s.choose(s.first(), P);
      await s.reload();
      await s.ready();
      await s.wait(1500);
      const after = await s.text();
      if (after.includes(s.t('viReplace') + '\n') || after.includes(s.t('viRemove') + '\n')) throw new Error('a video came back after a reload');
      checks.push('reload in the flow restores no video');
      await s.done();

      // Home keeps its place while another tab is shown.
      s = await session({ h: 568, w: 320, base: DEBUG });
      await s.go('/');
      await s.onTab('home', '/');
      await s.click(s.btn(s.t('homePause')), 500);
      await s.wheel(500);
      const before = await top(s, s.t('homeDribbling'));
      await s.shot('navigation', '03-home-scrolled-before', s.t('homeRecent'));
      await s.tab('progress');
      await s.tab('home');
      const kept = await top(s, s.t('homeDribbling'));
      if (before !== kept) throw new Error(`Home moved: ${before} -> ${kept}`);
      checks.push(`Home scroll kept (${before} == ${kept})`);
      await s.shot('navigation', '04-home-scrolled-after-return', s.t('homeRecent'));
      await s.tab('home');
      await s.wait(900);
      await s.shot('navigation', '05-home-reselect-top', s.t('homeNewAnalysis'));
      await s.done();
    },

    async tabs_release() {
      for (const [scheme, lang] of [['dark', 'en'], ['light', 'en'], ['dark', 'vi'], ['light', 'vi']]) {
        const s = await session({ scheme, lang });
        await s.go('/');
        await s.onTab('home', '/');
        if (lang === 'en') await s.shot('home', 'release-empty', s.t('homeEmptyTitle'));
        await s.tab('analyze');
        await s.mustNot(s.t('homeRecent'));
        await s.shot('analyze', 'release-default', s.t('analyzeIdolTitle'), s.t('soonBadge'));
        await s.tab('training');
        await s.mustNot(s.t('trainingContinue'), 'Weak-foot');
        await s.shot('training', 'release-empty', s.t('trainingEmptyTitle'), s.t('homeNewAnalysis'));
        await s.tab('progress');
        await s.mustNot(s.t('homeScore') + '\n', '/100');
        await s.shot('progress', 'release-empty', s.t('progressEmptyTitle'));
        await s.tab('profile');
        await s.mustNot('Sample Player');
        await s.shot('profile', 'release-guest', s.t('profileGuestName'), s.t('profileGuestBody'));
        await s.wheel(1500);
        await s.shot('profile', 'release-settings-end', s.t('profileAbout'));
        if (scheme === 'dark' && lang === 'en') {
          await s.tab('training');
          await s.click(s.btn(s.t('homeNewAnalysis')), 1200);
          await s.onTab('analyze', '/analyze');
          await s.shot('training', 'release-cta-lands-on-analyze', s.t('analyzeSubtitle'));
          await s.click(s.starts(s.t('analyzeMineTitle')), 1200);
          await s.shot('analyze', 'release-unavailable-mode', s.t('soonBody'));
        }
        await s.done();
      }
      const release = consoleLines.filter(l => /blob:|\.mp4|[A-Z]:\\/.test(l));
      if (release.length) throw new Error('a video address or path reached the console: ' + release[0]);
      checks.push('no video address or path in the release console');
    },

    async tabs_debug() {
      for (const [scheme, lang] of [['dark', 'en'], ['light', 'en'], ['dark', 'vi'], ['light', 'vi']]) {
        const s = await session({ scheme, lang, base: DEBUG });
        await s.go('/');
        await s.onTab('home', '/');
        await s.click(s.btn(s.t('homePause')), 500);
        await s.shot('home', 'debug-sample', s.t('homeResume'), s.t('homeScore'));
        if (scheme === 'dark' && lang === 'en') {
          await s.wheel(600);
          await s.shot('home', 'debug-sample-recent', s.t('homeRecent'), s.t('homeDribbling'));
          await s.tab('progress');
          await s.tab('home');
          await s.shot('home', 'debug-sample-after-return', s.t('homeRecent'));
        }
        await s.tab('analyze');
        await s.shot('analyze', 'debug-sample', s.t('analyzeIdolTitle'), s.t('homeRecent'));
        await s.tab('training');
        await s.shot('training', 'debug-sample', s.t('trainingCurrent'), s.t('trainingContinue'));
        await s.wheel(900);
        await s.shot('training', 'debug-sample-end', s.t('trainingHistory'));
        await s.tab('progress');
        await s.shot('progress', 'debug-sample', s.t('homeScore'), s.t('progressNow'));
        await s.wheel(900);
        await s.shot('progress', 'debug-sample-history', s.t('progressHistory'));
        await s.tab('profile');
        await s.shot('profile', 'debug-sample', lang === 'vi' ? 'Cầu thủ mẫu' : 'Sample Player');
        await s.done();
      }
    },

    async sizes() {
      // Width 1366 and up uses the release build: the debug build draws a phone frame there.
      const cases = [
        { w: 320, h: 568, base: DEBUG }, { w: 320, h: 568, base: DEBUG, scale: 2, lang: 'vi' },
        { w: 430, h: 932, base: DEBUG }, { w: 844, h: 390, base: RELEASE },
        { w: 820, h: 1180, base: RELEASE }, { w: 1366, h: 768, base: RELEASE }, { w: 1920, h: 1080, base: RELEASE },
      ];
      for (const c of cases) {
        const s = await session(c);
        await s.go('/analyze');
        await s.onTab('analyze', '/analyze');
        await s.shot('analyze', 'size', s.t('analyzeIdolTitle'));
        await s.tab('progress');
        await s.shot('navigation', 'size-progress', c.base === DEBUG ? s.t('homeScore') : s.t('progressEmptyTitle'));
        await s.tab('training');
        await s.shot('navigation', 'size-training', s.t('homeTraining'));
        await s.tab('profile');
        await s.shot('navigation', 'size-profile', s.t('profileGroupPlayer'));
        await s.done();
      }
    },

    async video() {
      let s = await session();
      await s.go('/analyze');
      await s.click(s.starts(s.t('analyzeIdolTitle')), 1800);
      await s.shot('video-input', '01-add-empty', s.t('viAddNeedBoth'));
      await s.addBoth();
      await s.shot('video-input', '02-add-two-real-thumbnails', s.t('viYourVideo'), s.t('viReferenceVideo'));
      await s.next();
      await s.shot('video-input', '03-review', s.step(2));
      await s.answer();
      await s.answer();
      await s.next();
      await s.must(s.step(3));
      await s.click(s.btn(s.t('viFootRight')), 400);
      await s.click(s.chip(s.t('viYes')).last(), 400);
      await s.shot('video-input', '04-confirm', s.step(3));
      await s.consent();
      await s.click(s.btn(s.t('viPrepare')), 1500);
      await s.wheel(2000);
      await s.shot('video-input', '05-ready-footer', s.t('viReadyTitle'));
      // Replacing a video withdraws the consent given for the previous pair.
      await s.p.goBack(); await s.wait(1200);
      await s.p.goBack(); await s.wait(1200);
      await s.choose(s.of('viReplace', 'viYourVideo'), 'truncated.mp4');
      await s.shot('video-input', '06-replacement-failed', s.t('viReplaceKeptOld'), s.t('viTryAgain'), s.t('viKeepCurrent'));
      await s.click(s.btn(s.t('viKeepCurrent')), 900);
      await s.choose(s.of('viReplace', 'viYourVideo'), 'vfr_h264_8s.mp4');
      await s.next();
      await s.answer();
      await s.next();
      await s.wheel(2000);
      await s.click(s.btn(s.t('viPrepare')), 1500);
      await s.shot('video-input', '07-consent-asked-again', s.t('viBlockerConsent'));
      // A new video also withdraws the answer about the angle of the pair.
      await s.click(s.chip(s.t('viYes')).last(), 400);
      await s.consent();
      await s.click(s.btn(s.t('viPrepare')), 1500);
      await s.wheel(-4000);
      await s.shot('video-input', '08-ready-with-suggestions', s.t('viReadyTitle'), s.t('viStatusSuggestions'));
      await s.done();

      // A refused pair, then a failed replacement: the verdict waits for the answer (B4).
      s = await session();
      await s.go('/analyze');
      await s.click(s.starts(s.t('analyzeIdolTitle')), 1800);
      await s.addBoth(P, 'duration_61s.mp4');
      await s.shot('video-input', '09-rejected-pair', s.t('viStatusRejected'), s.t('viRejectedTitle'));
      await s.choose(s.of('viReplace', 'viYourVideo'), 'truncated.mp4');
      await s.must(s.t('viReplaceKeptOld'), s.t('viTryAgain'), s.t('viKeepCurrent'));
      await s.mustNot(s.t('viRejectedTitle'));
      await s.shot('video-input', '10-rejected-pair-replacement-undecided', s.t('viReplaceKeptOld'));
      await s.click(s.btn(s.t('viKeepCurrent')), 900);
      await s.shot('video-input', '11-rejected-pair-verdict-returns', s.t('viRejectedTitle'));
      await s.done();
    },
  };

  await parts[PART]();
  if (PART === 'history') {
    const verdict = historyVerdict(HISTORY_CASES, table, problems);
    const report = { part: PART, verdict, table, shots: shots.length, files: shots };
    if (!verdict.ok) throw new Error('ARTY_HISTORY_REPORT ' + JSON.stringify(report));
    return report;
  }
  if (problems.length) throw new Error('page problems: ' + problems.slice(0, 5).join(' || '));
  return { part: PART, shots: shots.length, files: shots, checks: checks.length, detail: PART === 'flows' ? checks : undefined };
}
