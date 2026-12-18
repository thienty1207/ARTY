async page => {
  await page.addInitScript({ path: 'tests/e2e/web_blob_lifecycle_init.js' });
  await page.goto('http://127.0.0.1:8091/#/analysis/new');
  await page.waitForTimeout(7000);
  return await page.title();
}
