// PROMPT 06 E2. Real interactive flow in a real browser, with synthetic fixtures only.
// Prereq: `flutter run -d web-server --web-port 8092` (debug) is up, and this is run from the
// repository root as:  playwright-cli -s=p06 run-code --filename tests/e2e/prompt06_capture.js
//
// Every screenshot is taken after the clicks a person makes (rights box, Continue, the chooser of
// the browser, Yes/No chips...). Nothing is injected into the app and no state is set from the
// outside. The only fakes are the video files: tests/fixtures/video/generated/*.mp4 are synthetic.
// The lime round button at the top right is the debug-only Device Preview toolbar.
async page => {
  const BASE = 'http://localhost:8092/';
  const OUT = 'tests/evidence/SPEC-002/ui/prompt-06/';
  const FX = 'tests/fixtures/video/generated/';
  const browser = page.context().browser();
  const log = [];
  const L = {
    en: { choose: 'Choose video', cont: 'Continue', yes: 'Yes', no: 'No', right: 'Right',
          prepare: 'Prepare for analysis', replace: 'Replace video', remove: 'Remove', tips: 'Recording tips',
          rights: /^I (appear|have the right)/, consent: /allow ARTY/, back: 'Back' },
    vi: { choose: 'Chọn video', cont: 'Tiếp tục', yes: 'Có', no: 'Không', right: 'Phải',
          prepare: 'Chuẩn bị để phân tích', replace: 'Thay video', remove: 'Xóa', tips: /Mẹo/,
          rights: /^Tôi (xuất hiện|có quyền)/, consent: /cho phép ARTY/, back: 'Quay lại' },
  };

  async function open({ w, h, scheme, lang }) {
    const ctx = await browser.newContext({
      viewport: { width: w, height: h },
      colorScheme: scheme,
      locale: lang === 'vi' ? 'vi-VN' : 'en-US',
    });
    const p = await ctx.newPage();
    return { ctx, p };
  }
  async function go(p, hash) {
    await p.goto(BASE + '#' + hash);
    await p.waitForTimeout(5000);
    const ph = p.locator('flt-semantics-placeholder');
    if (await ph.count()) await ph.evaluate(e => e.click());
    await p.waitForTimeout(1500);
  }
  async function shot(p, name) {
    await p.screenshot({ path: OUT + name + '.png' });
    log.push(name);
  }
  const btn = (p, name) => p.getByRole('button', { name });
  const chk = (p, name) => p.getByRole('checkbox', { name, exact: true });
  async function pick(p, t, label, file, { replace = false } = {}) {
    const target = replace ? p.getByRole('button', { name: t.replace, exact: true }).first() : btn(p, label).first();
    await target.click();
    await p.waitForTimeout(700);
    await p.getByRole('checkbox', { name: t.rights }).first().click();
    await p.waitForTimeout(300);
    const chooser = p.waitForEvent('filechooser');
    await btn(p, t.cont).last().click();
    (await chooser).setFiles(FX + file);
    await p.waitForTimeout(3000);
  }
  async function chips(p, t, which, answer, n) {
    // Tap the first n not-yet-chosen "answer" chips of the page, as a person would.
    for (let i = 0; i < n; i++) {
      await chk(p, answer === 'yes' ? t.yes : t.no).nth(which + i * 0).click({ timeout: 8000 });
      await p.waitForTimeout(350);
    }
  }

  // ---------- real flow, one viewport/theme/language at a time ----------
  async function flow({ w, h, scheme, lang, tag, states }) {
    const t = L[lang];
    const { ctx, p } = await open({ w, h, scheme, lang });
    const n = (s) => `p06-${s}-${tag}`;
    await go(p, '/analysis/new');
    if (states.includes('addEmpty')) await shot(p, n('add-empty'));
    await pick(p, t, t.choose, 'personal_h264_portrait_12s.mp4');
    if (states.includes('oneClip')) await shot(p, n('add-one-clip'));
    // The reference is 61 s: over the 60 s limit. The pair must be refused right here.
    await pick(p, t, t.choose, 'duration_61s.mp4');
    if (states.includes('pairRejected')) await shot(p, n('add-pair-rejected'));
    // Recovery: replace the refused clip by a usable one.
    await pick(p, t, t.replace, 'reference_h264_landscape_15s.mp4', { replace: true });
    if (states.includes('recovered')) await shot(p, n('add-recovered-two-clips'));
    await btn(p, t.cont).click();
    await p.waitForTimeout(1200);
    if (states.includes('reviewEmpty')) await shot(p, n('review-unanswered'));
    // First clip: three answers; after the second one the screen is "answering".
    await chk(p, t.yes).first().click(); await p.waitForTimeout(350);
    await chk(p, t.yes).nth(1).click(); await p.waitForTimeout(350);
    if (states.includes('reviewAnswering')) await shot(p, n('review-answering'));
    await chk(p, t.yes).nth(2).click(); await p.waitForTimeout(700);
    // The second clip's questions have opened by themselves: answer the first with "No" (a warning).
    await chk(p, t.yes).first().click(); await p.waitForTimeout(350);
    await chk(p, t.no).nth(1).click(); await p.waitForTimeout(500);
    // The person scrolls down to read what their answer caused.
    await p.mouse.move(w / 2, h / 2); await p.mouse.wheel(0, Math.round(h * 0.4)); await p.waitForTimeout(600);
    if (states.includes('qualityWarning')) await shot(p, n('review-quality-warning'));
    // A warning blocks ready: the person changes that answer back (a real edit) before going on.
    await chk(p, t.yes).nth(1).click(); await p.waitForTimeout(400);
    await chk(p, t.yes).nth(2).click(); await p.waitForTimeout(700);
    if (states.includes('reviewDone')) await shot(p, n('review-complete'));
    await btn(p, t.cont).click();
    await p.waitForTimeout(1200);
    if (states.includes('confirm')) await shot(p, n('confirm'));
    // Prepare with nothing decided: must list what is missing, in view.
    await btn(p, t.prepare).click();
    await p.waitForTimeout(900);
    if (states.includes('missing')) await shot(p, n('confirm-missing-consent'));
    await btn(p, t.right).click(); await p.waitForTimeout(300);
    await chk(p, t.yes).last().click(); await p.waitForTimeout(300);
    await p.getByRole('switch').first().click().catch(async () => p.getByRole('checkbox', { name: t.consent }).first().click());
    await p.waitForTimeout(1500);
    await btn(p, t.prepare).click();
    await p.waitForTimeout(1200);
    if (states.includes('ready')) await shot(p, n('ready'));
    await ctx.close();
  }

  const all = ['addEmpty', 'oneClip', 'pairRejected', 'recovered', 'reviewEmpty', 'reviewAnswering',
    'qualityWarning', 'reviewDone', 'confirm', 'missing', 'ready'];
  await flow({ w: 390, h: 844, scheme: 'dark', lang: 'en', tag: '390x844-dark-en', states: all });
  await flow({ w: 390, h: 844, scheme: 'light', lang: 'en', tag: '390x844-light-en', states: all });
  await flow({ w: 390, h: 844, scheme: 'dark', lang: 'vi', tag: '390x844-dark-vi', states: all });
  for (const [w, h] of [[320, 568], [430, 932], [844, 390], [820, 1180]]) {
    await flow({ w, h, scheme: 'dark', lang: 'en', tag: `${w}x${h}-dark-en`,
      states: ['addEmpty', 'pairRejected', 'reviewEmpty', 'confirm', 'ready'] });
  }

  // ---------- Home ----------
  for (const [w, h, scheme, lang] of [[390, 844, 'dark', 'en'], [390, 844, 'light', 'en'], [390, 844, 'dark', 'vi'],
    [320, 568, 'dark', 'en'], [430, 932, 'dark', 'en'], [844, 390, 'dark', 'en'], [820, 1180, 'dark', 'en']]) {
    const { ctx, p } = await open({ w, h, scheme, lang });
    await go(p, '/');
    await shot(p, `p06-home-${w}x${h}-${scheme}-${lang}`);
    await ctx.close();
  }
  return JSON.stringify(log);
}
