// Real production Next → FastAPI → SQLite synthetic journey. No provider credentials.
const { chromium } = require('../../web/node_modules/playwright-core');
const fs = require('node:fs');
const path = require('node:path');
const { performance } = require('node:perf_hooks');
const root = path.resolve(__dirname, '../../tmp/d82-repair-demo');
const session = JSON.parse(fs.readFileSync(path.join(root, 'browser-session.json'), 'utf8'));
const results = [];
let runningBrowser;
function assert(value, message) { if (!value) throw new Error(message); }
(async () => {
  const browser = runningBrowser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  await page.goto('http://127.0.0.1:3210/unlock');
  await page.getByLabel('Launch token', { exact: true }).fill(session.launch_token);
  await page.getByRole('button', { name: 'Unlock', exact: true }).click();
  await page.waitForURL('http://127.0.0.1:3210/');
  const errors = [];
  page.on('pageerror', () => errors.push('page-error'));
  page.on('console', message => {
    if (['warning', 'error'].includes(message.type())) errors.push(`console-${message.type()}`);
  });
  const investigations = [];
  page.on('request', r => { if (r.method() === 'POST' && /investigations|\/fetches/.test(r.url())) investigations.push(r.url()); });
  for (const [name, size] of [['desktop', { width: 1440, height: 1000 }], ['mobile', { width: 390, height: 844 }]]) {
    await page.setViewportSize(size);
    let start = performance.now();
    await page.goto(`http://127.0.0.1:3210/knowledge?item=${session.ids['0']}`);
    await page.getByRole('region', { name: 'Explore saved sources' }).waitFor();
    const list = page.getByRole('region', { name: 'Connection list' });
    await list.getByRole('button').first().waitFor();
    const cold = performance.now() - start;
    start = performance.now();
    await list.getByRole('button').first().click();
    const panel = page.getByRole('region', { name: 'Connection evidence' });
    await panel.getByRole('textbox', { name: 'Question for Research' }).waitFor();
    const selection = performance.now() - start;
    assert(await panel.locator('blockquote').count() === 2, 'both source passages must be inspectable');
    assert(await panel.getByRole('link', { name: 'Open original', exact: true }).count() === 2, 'both originals remain reachable');
    await page.screenshot({ path: path.join(root, `${name}-knowledge.png`), fullPage: true });
    if (name === 'desktop') {
      await page.getByRole('button', { name: 'Use the night theme', exact: true }).click();
      assert(await page.locator('html').getAttribute('data-theme') === 'dark', 'theme switch applies');
      await page.screenshot({ path: path.join(root, 'desktop-knowledge-dark.png'), fullPage: true });
      await page.setViewportSize({ width: 390, height: 844 });
      await page.getByRole('dialog', { name: 'Connection evidence', exact: true }).waitFor();
      await page.setViewportSize(size);
      await page.getByRole('dialog', { name: 'Connection evidence', exact: true }).waitFor({ state: 'hidden' });
      await panel.getByRole('textbox', { name: 'Question for Research' }).waitFor();
      await page.getByRole('button', { name: 'Use the day theme', exact: true }).click();
    }
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow');
    if (name === 'mobile') {
      await page.keyboard.press('Escape');
      await page.getByRole('dialog', { name: 'Connection evidence', exact: true }).waitFor({ state: 'hidden' });
      assert(await list.getByRole('button').first().evaluate(e => e === document.activeElement), 'sheet returns focus to its opener');
    }
    start = performance.now();
    await page.getByRole('button', { name: 'Expand neighborhood' }).click();
    await list.getByRole('button').first().waitFor();
    const expansion = performance.now() - start;
    // Refreshed neighborhoods preserve evidence; choose it again for the handoff.
    await list.getByRole('button').first().click();
    await panel.getByRole('textbox', { name: 'Question for Research' }).fill('Does the transaction mechanism address the transfer failure described in the post?');
    const before = investigations.length;
    await page.getByRole('button', { name: 'Create Research draft' }).click();
    await page.waitForURL(/\/research\/[0-9a-f]{32}$/);
    await page.getByRole('region', { name: 'Selected library sources' }).waitFor();
    assert(await page.getByRole('region', { name: 'Selected library sources' }).getByRole('link').count() === 2, 'ordered references visible');
    assert(investigations.length === before, 'opening a draft must not start investigation or fetching');
    await page.screenshot({ path: path.join(root, `${name}-research.png`), fullPage: true });
    await page.getByRole('button', { name: 'Edit question', exact: true }).click();
    await page.getByRole('textbox', { name: 'Research question' }).fill('Edited question about the atomic transfer mechanism');
    await page.getByRole('button', { name: 'Save question', exact: true }).click();
    await page.getByRole('heading', { name: 'Edited question about the atomic transfer mechanism' }).waitFor();
    await page.goBack();
    await list.getByRole('button').first().waitFor();
    assert(new URL(page.url()).searchParams.has('pair'), 'selected pair survives Research back navigation');
    assert(new URL(page.url()).searchParams.get('neighbors') === '8', 'expanded count survives Research back navigation');
    await page.goto(`http://127.0.0.1:3210/items/${session.ids['0']}`);
    await page.getByRole('heading', { name: 'Understand this save' }).waitFor();
    await page.getByText("A debit and a credit need one success or failure outcome.", { exact: false }).waitFor();
    await page.reload();
    await page.getByText("A debit and a credit need one success or failure outcome.", { exact: false }).waitFor();
    await page.goto(`http://127.0.0.1:3210/github/${session.ids.repo}`);
    await page.getByRole('heading', { name: 'Understand this save' }).waitFor();
    await page.getByText("The usage example rolls back on an exception.", { exact:true }).waitFor();
    assert((await page.locator('body').innerText()).includes('implementation has not been inspected'), 'repo attribution limit is visible');
    results.push({ name, cold_ms: Math.round(cold), warm_selection_ms: Math.round(selection), expansion_ms: Math.round(expansion), investigation_requests: investigations.length - before });
  }
  // Metadata-only candidates still need a readable, accessible source name.
  await page.route('**/api/v1/knowledge/neighborhood?*', async route => {
    try {
      const response = await route.fetch();
      const data = await response.json();
      const node = data.nodes.find(n => n.item.id === data.candidates[0]);
      if (!node) throw new Error('Missing synthetic candidate');
      node.item = { ...node.item, user_title: null, repo: null, excerpt: '', body_state: 'metadata_only', author_label: 'Metadata-only saved post' };
      await route.fulfill({ response, json: data });
    } catch { errors.push('Synthetic metadata candidate fixture failed'); await route.abort().catch(() => {}); }
  });
  await page.goto(`http://127.0.0.1:3210/knowledge?item=${session.ids['0']}`);
  await page.getByRole('link', { name: 'Metadata-only saved post', exact: true }).waitFor();
  await page.unrouteAll({ behavior: 'wait' });
  await page.goto(`http://127.0.0.1:3210/github/${session.ids.repo}`);
  // Revise the controlled fixture out of band, then reopen through the normal UI.
  const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
  const project = path.resolve(__dirname, '../..');
  require('node:child_process').execFileSync(path.resolve(project, python), ['-B','-m','scripts.d82.demo_revision'], {cwd: project});
  await page.reload();
  await page.locator('[aria-labelledby="save-brief-title"] div.space-y-2 blockquote')
    .filter({hasText:"A failed debit example in this revision"}).waitFor();
  // Delay the brief response to inspect the first paint for a missing README.
  // Repository metadata must never be attributed to README text.
  const description = 'Synthetic repository description without a saved README';
  await page.route(`**/api/v1/github/repos/${session.ids.repo}`, async route => {
    try {
      const response = await route.fetch();
      const repo = await response.json();
      await route.fulfill({ response, json: { ...repo, description, readme: { ...repo.readme, state: 'missing', text: null } } });
    } catch {
      errors.push('Synthetic missing-README repository fixture failed');
      await route.abort().catch(() => {});
    }
  });
  let releaseBrief;
  const briefGate = new Promise(resolve => { releaseBrief = resolve; });
  await page.route(`**/api/v1/items/${session.ids.repo}/brief`, async route => {
    try {
      await briefGate;
      const response = await route.fetch();
      const brief = await response.json();
      await route.fulfill({ response, json: { ...brief, state: 'limited_context', spans: [] } });
    } catch {
      errors.push('Synthetic delayed brief fixture failed');
      await route.abort().catch(() => {});
    }
  });
  await page.reload();
  const briefPanel = page.locator('[aria-labelledby="save-brief-title"]');
  await briefPanel.waitFor();
  const misattributed = (await briefPanel.innerText()).includes(description);
  const briefResponse = page.waitForResponse(response => response.url().endsWith(`/items/${session.ids.repo}/brief`) && response.status() === 200);
  releaseBrief();
  await briefResponse;
  await briefPanel.getByText('Limited context: there is no saved text to explain.').waitFor();
  assert(!misattributed, 'missing README first paint must not attribute repository metadata to the README');
  await page.unrouteAll({ behavior: 'wait' });
  assert(errors.length === 0, 'no browser page errors: ' + errors.join(';'));
  fs.writeFileSync(path.join(root, 'browser-results.json'), JSON.stringify({ results, page_errors: errors, screenshots: 5, theme_and_resize: true, missing_readme: true, metadata_label: true }, null, 2));
  console.log(JSON.stringify({ results, page_errors: errors, screenshots: 5, theme_and_resize: true, missing_readme: true, metadata_label: true }));
  await browser.close();
})().catch(async () => { console.error('D-82 browser assertions failed; request diagnostics suppressed.'); await runningBrowser?.close(); process.exitCode = 1; });
