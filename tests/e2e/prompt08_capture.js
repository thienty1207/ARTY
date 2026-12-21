// PROMPT 08 / Phase F. The release web build driven like a person would, synthetic fixtures only.
// Run from the repository root:
//   uv run --no-project python -m http.server 8095 --bind 127.0.0.1 -d frontend/build/web-release
//   uv run --no-project python -m http.server 8096 --bind 127.0.0.1 -d frontend/build/web-debug
// Everything is the release build, except the two Home shots named "debug-synthetic": the
// carousel only has content in a debug build (a release build shows no mock data).
//   uv run --no-project python tests/e2e/prompt08_capture.py <out-dir-for-the-filled-script>
// (the .py puts the app's own EN/VI strings into this file, so no label is typed here), then
//   playwright-cli -s=p08 run-code --filename <out>/prompt08_capture_<part>.js
//
// Every shot is taken after the text it is meant to show has been found on the page; a missing
// text, a failed click or a page error stops the run. Two things are not a person's action and
// are named so in the file name: "simulated-cancel" sends the browser's own `cancel` event to
// the file input (a native file dialog cannot be driven), and 2x text is set by the root font
// size of the page.
async page => {
  const PART = '@@PART@@';
  const ARB = @@ARB@@;
  const BASE = 'http://127.0.0.1:8095/';
  const DEBUG = 'http://127.0.0.1:8096/';
  const OUT = 'tests/evidence/SPEC-002/ui/prompt-08/';
  const FX = 'tests/fixtures/video/generated/';
  const browser = page.context().browser();
  const log = [];
  const problems = [];

  const P = 'personal_h264_portrait_12s.mp4';
  const R = 'reference_h264_landscape_15s.mp4';
  const SHORT = 'vfr_h264_8s.mp4';

  async function session({ w = 390, h = 844, scheme = 'dark', lang = 'en', scale = 1, base = BASE } = {}) {
    const ctx = await browser.newContext({
      viewport: { width: w, height: h }, colorScheme: scheme,
      locale: lang === 'vi' ? 'vi-VN' : 'en-US',
    });
    const p = await ctx.newPage();
    p.on('pageerror', e => problems.push('pageerror ' + String(e).slice(0, 200)));
    p.on('console', m => { if (m.type() === 'error') problems.push('console ' + m.text().slice(0, 200)); });
    if (scale !== 1) {
      await p.addInitScript(px => {
        addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = px; });
      }, `${16 * scale}px`);
    }
    const t = (key, args = {}) => Object.entries(args)
      .reduce((s, [k, v]) => s.replace(`{${k}}`, v), ARB[lang][key] ?? (() => { throw new Error('no key ' + key); })());
    const tag = `${w}x${h}-${scheme}-${lang}${scale === 1 ? '' : `-${scale}x`}`;
    const s = { ctx, p, t, tag, w, h };

    s.wait = (ms = 900) => p.waitForTimeout(ms);
    s.go = async path => {
      await p.goto(base + '#' + path);
      await s.wait(base === BASE ? 5000 : 12000);
      const ph = p.locator('flt-semantics-placeholder');
      if (await ph.count()) await ph.evaluate(e => e.click());
      await s.wait(1200);
    };
    s.text = () => p.evaluate(() => [...document.querySelectorAll('flt-semantics-host *')]
      .map(n => n.getAttribute('aria-label') || (n.childElementCount ? '' : n.textContent))
      .filter(Boolean).join('\n'));
    s.must = async (...expected) => {
      let text = '';
      for (let i = 0; i < 20; i++) {
        text = await s.text();
        if (expected.every(e => text.includes(e))) return;
        await s.wait(400);
      }
      throw new Error(`[${tag}] not on the page: ${expected.filter(e => !text.includes(e)).join(' | ')}`);
    };
    s.mustNot = async (...absent) => {
      const text = await s.text();
      const found = absent.filter(e => text.includes(e));
      if (found.length) throw new Error(`[${tag}] should not be on the page: ${found.join(' | ')}`);
    };
    s.shot = async (name, ...expected) => {
      if (expected.length) await s.must(...expected);
      await s.wait(500);
      const file = `p08-${name}-${tag}.png`;
      await p.screenshot({ path: OUT + file });
      log.push(file);
    };
    s.btn = name => p.getByRole('button', { name, exact: true });
    s.chip = name => p.getByRole('checkbox', { name, exact: true });
    s.click = async (locator, ms = 900) => { await locator.click({ timeout: 8000 }); await s.wait(ms); };
    s.of = (action, clip) => s.btn(t('viActionFor', { action: t(action), clip: t(clip) }));

    // Rights box, then the browser's file chooser. `file` null = the dialog is cancelled.
    s.choose = async (button, file) => {
      await s.click(button);
      await s.click(p.getByRole('checkbox', { name: new RegExp('^(' + [ARB[lang].viRightsCheckboxPersonal, ARB[lang].viRightsCheckboxReference].map(x => x.slice(0, 24)).join('|') + ')') }).first(), 400);
      const chooser = p.waitForEvent('filechooser');
      await s.btn(t('viRightsContinue')).last().click();
      const dialog = await chooser;
      if (file === null) await dialog.element().dispatchEvent('cancel');
      else await dialog.setFiles(FX + file);
      await s.wait(3500);
    };
    s.first = () => s.btn(t('viChoose')).first();
    s.addBoth = async (a = P, b = R) => {
      await s.choose(s.first(), a);
      await s.choose(s.first(), b);
    };
    s.next = () => s.click(s.btn(t('viContinue')).last(), 1500);
    s.answer = async (answers = ['viYes', 'viYes', 'viYes']) => {
      for (let q = 0; q < 3; q++) await s.click(s.chip(t(answers[q])).nth(q), 450);
      await s.wait(500);
    };
    s.toConfirm = async ({ a = P, b = R, mine, theirs, angle = 'viYes', foot = true } = {}) => {
      await s.addBoth(a, b);
      await s.next();
      await s.answer(mine);
      await s.answer(theirs);
      await s.next();
      if (foot) await s.click(s.btn(t('viFootRight')), 400);
      if (angle) await s.click(s.chip(t(angle)).last(), 400);
    };
    s.consent = async () => {
      const toggle = p.getByRole('switch').first();
      await s.click((await toggle.count()) ? toggle : p.getByRole('checkbox', { name: t('viConsentCheckbox').slice(0, 20) }).first(), 1500);
    };
    s.prepare = () => s.click(s.btn(t('viPrepare')), 1500);
    s.wheel = async dy => { await p.mouse.move(w / 2, h / 2); await p.mouse.wheel(0, dy); await s.wait(700); };
    s.done = () => ctx.close();
    return s;
  }

  const parts = {
    // The whole journey once, on the main phone size.
    async journey() {
      let s = await session({ base: DEBUG });
      await s.go('/');
      await s.shot('01-home-debug-synthetic', s.t('homeNewAnalysis'), s.t('homePause'));
      await s.click(s.btn(s.t('homePause')));
      await s.shot('02-home-carousel-paused-debug-synthetic', s.t('homeResume'));
      await s.done();

      s = await session();
      await s.go('/');
      await s.shot('01-home-release-no-mock', s.t('homeNewAnalysis'));
      await s.mustNot(s.t('homePause'));
      await s.click(s.btn(s.t('homeNewAnalysis')).first(), 1500);
      await s.shot('03-add-empty', s.t('viAddNeedBoth'));
      await s.choose(s.first(), P);
      await s.shot('04-add-personal-only', s.t('viAddNeedOne', { clip: s.t('viReferenceVideo') }));
      await s.choose(s.first(), R);
      await s.shot('06-add-both-real-web-thumbnails', s.t('viYourVideo'), s.t('viReferenceVideo'));
      await s.next();
      await s.shot('11-review-personal-open', s.t('viQuestionsTitle', { clip: s.t('viYourVideo') }));
      await s.answer();
      await s.shot('12-review-reference-open', s.t('viQuestionsTitle', { clip: s.t('viReferenceVideo') }));
      await s.click(s.of('viEditAnswers', 'viYourVideo'));
      await s.shot('14-review-edit-answers-other-unfinished', s.t('viQuestionsTitle', { clip: s.t('viYourVideo') }));
      await s.mustNot(s.t('viQuestionsTitle', { clip: s.t('viReferenceVideo') }));
      await s.click(s.of('viHideAnswers', 'viYourVideo'));
      await s.answer();
      await s.shot('13-review-both-folded', s.t('viStatusChecked'));
      await s.next();
      await s.prepare();
      await s.shot('28-confirm-multiple-blockers-after-prepare', s.t('viBlockersTitle'), s.t('viBlockerFoot'), s.t('viBlockerConsent'));
      await s.click(s.chip(s.t('viYes')).last(), 400);
      await s.consent();
      await s.prepare();
      await s.shot('27-confirm-missing-dominant-foot', s.t('viBlockerFoot'));
      await s.mustNot(s.t('viBlockerConsent'));
      await s.click(s.btn(s.t('viFootRight')), 400);
      await s.consent(); // off again
      await s.prepare();
      await s.shot('25-confirm-missing-consent', s.t('viBlockerConsent'));
      await s.mustNot(s.t('viBlockerFoot'));
      await s.consent();
      await s.prepare();
      await s.shot('30-ready', s.t('viReadyTitle'));
      await s.p.goBack(); await s.wait(1500);
      await s.shot('32-browser-back-to-review-keeps-both', s.t('viStatusChecked'));
      await s.p.goBack(); await s.wait(1500);
      await s.must(s.t('viYourVideo'), s.t('viReferenceVideo'));
      await s.click(s.btn('Back').first(), 1800);
      await s.shot('34-home-after-session', s.t('homeNewAnalysis'));
      await s.done();

      s = await session();
      await s.go('/analysis/new');
      await s.shot('33a-direct-url-has-back', s.t('viAddNeedBoth'));
      await s.click(s.btn('Back').first(), 1800);
      await s.shot('33b-direct-url-back-goes-home', s.t('homeNewAnalysis'));
      await s.done();
    },

    async replace(opts = {}) {
      const s = await session(opts);
      await s.go('/analysis/new');
      await s.toConfirm();
      await s.consent();
      await s.p.goBack(); await s.wait(1200);
      await s.p.goBack(); await s.wait(1200);
      await s.choose(s.of('viReplace', 'viYourVideo'), null);
      await s.shot('18-replace-simulated-cancel-unchanged', s.t('viYourVideo'));
      await s.mustNot(s.t('viReplaceKeptOld'));
      await s.choose(s.of('viReplace', 'viYourVideo'), 'truncated.mp4');
      await s.shot('15-replace-failed-previous-kept', s.t('viReplaceKeptOld'), s.t('viTryAgain'), s.t('viKeepCurrent'), s.t('viFixReplacement'));
      await s.click(s.btn(s.t('viTryAgain')));
      await s.shot('16-replace-retry-rights-box', s.t('viRightsHeadlinePersonal'));
      await s.click(s.p.getByRole('checkbox').first(), 400);
      const chooser = s.p.waitForEvent('filechooser');
      await s.btn(s.t('viRightsContinue')).last().click();
      await (await chooser).setFiles(FX + SHORT);
      await s.wait(3500);
      await s.shot('17-replace-success-new-clip-asks-again', s.t('viStatusNeedsAnswers'));
      await s.mustNot(s.t('viReplaceKeptOld'));
      await s.next();
      await s.answer(); // the new clip asks its questions again
      await s.next();
      await s.must(s.t('viConsentTitle'));
      await s.wheel(2000);
      await s.prepare();
      await s.shot('26-consent-reset-after-replace', s.t('viBlockerConsent'));
      await s.done();
    },

    async errors() {
      let s = await session();
      await s.go('/analysis/new');
      await s.choose(s.first(), 'size_over_100mb.mp4');
      await s.shot('08-add-personal-over-100mb', s.t('viDismiss'));
      await s.done();
      s = await session();
      await s.go('/analysis/new');
      await s.choose(s.first(), P);
      await s.choose(s.first(), 'size_over_100mb.mp4');
      await s.shot('09-add-reference-over-100mb', s.t('viDismiss'));
      await s.done();
      s = await session();
      await s.go('/analysis/new');
      await s.addBoth(P, 'duration_61s.mp4');
      await s.shot('10-add-rejected-duration', s.t('viStatusRejected'));
      await s.done();
      s = await session();
      await s.go('/analysis/new');
      await s.choose(s.btn(s.t('viChoose')).nth(1), R);
      await s.shot('05-add-reference-only', s.t('viAddNeedOne', { clip: s.t('viYourVideo') }));
      await s.done();
    },

    async warnings(opts = {}) {
      const run = async (name, setup, ...expected) => {
        const s = await session(opts);
        await s.go('/analysis/new');
        await s.toConfirm(setup);
        await s.wheel(300);
        await s.shot(name, ...expected.map(e => s.t(e)));
        return s;
      };
      const yes = 'viYes';
      await (await run('19-confirm-lighting-no', { mine: [yes, yes, 'viNo'] }, 'viFlagLowLightReported')).done();
      await (await run('20-confirm-lighting-not-sure', { mine: [yes, yes, 'viUnsure'] }, 'viFlagLowLightUnsure')).done();
      await (await run('21-confirm-no-and-not-sure-kept-apart', { mine: [yes, yes, 'viNo'], theirs: [yes, yes, 'viUnsure'] }, 'viFlagLowLightReported', 'viFlagLowLightUnsure')).done();
      let s = await run('22-confirm-shared-warning-both-videos', { a: SHORT, b: SHORT }, 'viScopeBoth', 'viStatusSuggestions');
      await s.consent();
      await s.prepare();
      await s.shot('31-ready-with-suggestions', s.t('viReadyTitle'), s.t('viStatusSuggestions'));
      await s.done();
      await (await run('23-confirm-different-warnings', { a: SHORT, b: 'duration_60s.mp4' }, 'viYourVideo', 'viReferenceVideo')).done();
      await (await run('24-confirm-camera-angle-warning', { angle: 'viNo' }, 'viScopeSession')).done();
    },

    // Add, Review and Confirm (with "Prepare" pressed) at each size, theme, language and scale.
    async layout(opts) {
      const s = await session(opts);
      await s.go('/analysis/new');
      await s.shot('03-add-empty', s.t('viAddNeedBoth'));
      await s.addBoth(P, SHORT);
      await s.shot('07-add-two-thumbnails', s.t('viYourVideo'));
      await s.next();
      await s.shot('11-review-personal-open', s.t('viQuestionsTitle', { clip: s.t('viYourVideo') }));
      await s.answer();
      await s.answer();
      await s.next();
      await s.prepare();
      await s.shot('29-footer-spacing-after-prepare', s.t('viBlockersTitle'));
      await s.done();
    },
  };

  const plan = {
    journey: [['journey']],
    replace: [['replace'], ['replace', { lang: 'vi' }]],
    errors: [['errors']],
    warnings: [['warnings']],
    vi: [['warnings', { lang: 'vi' }]],
    sizes: [[320, 568], [430, 932], [844, 390], [820, 1180], [1366, 768], [1920, 1080], [390, 844]]
      .map(([w, h]) => ['layout', { w, h }]),
    themes: [
      ['layout', { scheme: 'light' }], ['layout', { lang: 'vi' }],
      ['layout', { scheme: 'light', lang: 'vi' }],
      ['layout', { scale: 2 }], ['layout', { w: 320, h: 568, scale: 2, lang: 'vi' }],
    ],
  };
  try {
    for (const [name, opts] of plan[PART]) await parts[name](opts);
  } catch (e) {
    return JSON.stringify({ stopped: String(e).slice(0, 600), taken: log, problems: problems.slice(0, 5) });
  }
  return JSON.stringify({ taken: log.length, problems: problems.slice(0, 5) });
}
