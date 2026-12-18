// PROMPT-05 A3: replace a clip 20 times in a real browser and audit the object URLs.
// Run (after serving a debug web build on :8091 and injecting web_blob_lifecycle_init.js):
//   playwright-cli -s=web run-code --filename=tests/e2e/web_blob_lifecycle.js
// Synthetic fixtures only. Prints one JSON line with the audit after every step that matters.
async page => {
  const files = [
    'tests/fixtures/video/generated/personal_h264_portrait_12s.mp4',
    'tests/fixtures/video/generated/h264_landscape_10s.mov',
    'tests/fixtures/video/generated/reference_h264_landscape_15s.mp4',
  ];
  const audit = () => page.evaluate(() => window.__blobAudit());
  const heap = async () => {
    const s = await page.context().newCDPSession(page);
    await s.send('Performance.enable');
    const { metrics } = await s.send('Performance.getMetrics');
    await s.detach();
    return Math.round(metrics.find(m => m.name === 'JSHeapUsedSize').value / 1048576 * 10) / 10;
  };
  const out = { steps: [] };
  const pick = async (i) => {
    // The slot's own button: "Choose video" while empty, "Replace" once a clip is in.
    const btn = page.getByRole('button', { name: /^(choose video|replace)/i }).first();
    await btn.click();
    await page.waitForTimeout(600);
    const box = page.getByRole('checkbox', { name: /right|rights|permission|allowed|have the/i }).last();
    if (await box.count()) await box.check({ force: true }).catch(() => {});
    const go = page.getByRole('button', { name: /continue|choose|pick|open/i }).last();
    const [chooser] = await Promise.all([page.waitForEvent('filechooser', { timeout: 8000 }), go.click()]);
    await chooser.setFiles(files[i % files.length]);
    await page.waitForTimeout(1800);
  };
  out.start = await audit();
  out.heapStartMb = await heap();
  for (let i = 0; i < 20; i++) {
    await pick(i);
    if (i === 0 || i === 9 || i === 19) out.steps.push({ replacement: i + 1, ...(await audit()) });
  }
  out.afterTwenty = await audit();
  out.heapAfterMb = await heap();
  return JSON.stringify(out);
}
