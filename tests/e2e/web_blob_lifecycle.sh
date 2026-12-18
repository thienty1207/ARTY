#!/usr/bin/env bash
# PROMPT-05 A3. Prereq: debug web build served on :8091, session "web" open on #/analysis/new with
# tests/e2e/web_blob_lifecycle_init.js injected and semantics enabled (see tests/e2e/README.md).
# Replaces the personal clip 20 times in a real browser and prints the object-URL audit.
S="playwright-cli -s=web"
FX=tests/fixtures/video/generated
FILES=("$FX/personal_h264_portrait_12s.mp4" "$FX/h264_landscape_10s.mov" "$FX/reference_h264_landscape_15s.mp4")
audit() { $S run-code "async page => JSON.stringify(await page.evaluate(() => window.__blobAudit()))" 2>&1 | grep -E '^"\{' ; }
heap() { $S run-code "async page => { const s = await page.context().newCDPSession(page); await s.send('Performance.enable'); const {metrics} = await s.send('Performance.getMetrics'); await s.detach(); return 'heapMB=' + (metrics.find(m=>m.name==='JSHeapUsedSize').value/1048576).toFixed(1); }" 2>&1 | grep -o "heapMB=[0-9.]*" | head -1; }
pick() { # $1 = button label regex, $2 = file
  $S click "getByRole('button', { name: /$1/ }).first()" >/dev/null 2>&1
  $S click "getByRole('checkbox', { name: /^I (appear|have the right)/ })" >/dev/null 2>&1
  $S click "getByRole('button', { name: 'Continue' }).last()" >/dev/null 2>&1
  $S upload "$2" >/dev/null 2>&1
  sleep 2
}
echo "start $(audit) $(heap)"
# first clip: the "Choose video" zone of the Add step (one blob URL is created)
pick "Choose video" "${FILES[0]}"
echo "after first pick $(audit)"

for i in $(seq 1 20); do
  pick "Replace" "${FILES[$((i % 3))]}"
  if [ $i = 1 ] || [ $i = 10 ] || [ $i = 20 ]; then echo "after replacement $i: $(audit) $(heap)"; fi
done
$S click "getByRole('button', { name: 'Remove' }).first()" >/dev/null 2>&1; sleep 1
echo "after remove: $(audit) $(heap)"
