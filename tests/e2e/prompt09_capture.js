// PROMPT 09 / K5 + L. The web builds driven like a person would, synthetic fixtures only.
// Run from the repository root:
//   flutter build web --release --output build/web-release   (in frontend/)
//   flutter build web --debug --output build/web-debug       (in frontend/)
//   uv run --no-project python -m http.server 8765 --bind 127.0.0.1 -d frontend/build/web-release
//   uv run --no-project python -m http.server 8766 --bind 127.0.0.1 -d frontend/build/web-debug
//   uv run --no-project python tests/e2e/prompt09_capture.py <out-dir-for-the-filled-scripts>
//   playwright-cli open && playwright-cli run-code --filename <out>/prompt09_capture_<part>.js
//
// Parts: flows (navigation and browser history, release), tabs_release (empty screens),
// tabs_debug (sample data, debug build), sizes (viewports and 2x text), video (the two-video
// flow after the navigation change). The .py puts the app's own EN/VI strings into this file.
// A screenshot is taken only after the expected tab, address and text are on the page and two
// frames in a row are identical. A page error or a console error stops the run. 2x text is set
// by the root font size of the page.
async page => {
  const PART = '@@PART@@';
  const ARB = @@ARB@@;
  const RELEASE = 'http://127.0.0.1:8765/';
  const DEBUG = 'http://127.0.0.1:8766/';
  const OUT = 'tests/evidence/SPEC-002/ui/prompt-09/';
  const FX = 'tests/fixtures/video/generated/';
  const P = 'personal_h264_portrait_12s.mp4';
  const R = 'reference_h264_landscape_15s.mp4';
  const browser = page.context().browser();
  const shots = [];
  const checks = [];
  const problems = [];
  const consoleLines = [];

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
      const file = `${folder}/p09-${name}-${tag}.png`;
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

  // Where one element is on screen, to show that a tab kept its place.
  async function top(s, text) {
    const box = await s.p.locator('flt-semantics').filter({ hasText: new RegExp(text) }).last().boundingBox();
    if (!box) throw new Error(`[${s.tag}] no box for ${text}`);
    return Math.round(box.y);
  }

  const parts = {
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
  if (problems.length) throw new Error('page problems: ' + problems.slice(0, 5).join(' || '));
  return { part: PART, shots: shots.length, files: shots, checks: checks.length, detail: PART === 'flows' ? checks : undefined };
}
