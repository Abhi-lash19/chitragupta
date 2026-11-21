// Read-only reproduction against the integrated synthetic test stack. No source text or cookies printed.
const { chromium } = require('../../web/node_modules/playwright-core');
const path = require('node:path');
(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const width = Number(process.argv[2] ?? 390);
    if (![390, 1024].includes(width)) throw new Error('Unsupported diagnostic viewport');
    const context = await browser.newContext({ viewport: { width, height: width < 768 ? 844 : 768 }, isMobile: width < 768, hasTouch: width < 768,
      storageState: path.resolve(__dirname, '../../web/.cache/integrated/state.json') });
    const page = await context.newPage();
    await page.addInitScript(() => {
      window.__layout = [];
      new PerformanceObserver(list => {
        for (const e of list.getEntries()) if (!e.hadRecentInput) window.__layout.push({ value: e.value,
          sources: e.sources.map(s => ({ tag: s.node?.tagName, id: s.node?.id,
            previous: s.previousRect.toJSON(), current: s.currentRect.toJSON() })) });
      }).observe({ type: 'layout-shift', buffered: true });
    });
    await page.goto('http://127.0.0.1:3200/library?view=posts');
    await page.locator('[data-ui-state="ready"]').waitFor();
    await page.getByRole('button', { name: 'Load more', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('main ul > li').length === 50);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: path.resolve(__dirname, `../../tmp/d82-demo/library-count-fixed-${width}.png`) });
    console.log(JSON.stringify({ shifts: await page.evaluate(() => window.__layout) }));
  } finally { await browser.close(); }
})().catch(() => { console.log('Synthetic layout diagnostic failed; no request diagnostics displayed.'); process.exitCode = 1; });
