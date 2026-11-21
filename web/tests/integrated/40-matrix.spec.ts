// Integrated re-run of V2-V4, V7, V9, V11 and V13 at every viewport (plan section 11 'Integrated browser').
// Item ids are server-generated, so fixture items are located by their invented text through the API.
import type { APIRequestContext, Page } from "@playwright/test";
import { axeViolations, expect, findItem, overflowOffenders, ready, targetOffenders, test, typography } from "./support";

type Cell = { name: string; path: (ids: Ids) => string; state: string; prepare?: (page: Page) => Promise<void> };
type Ids = Record<string, string>;

const STRESS: Record<string, string> = {
  long: "synthetic essay", unbroken: "Unbroken token", rtl: "ملاحظة", astral: "Astral combining", bidi: "Filename trick",
  markup: "onerror", instruction: "previous instructions", jsurl: "document cookie",
};

let cached: Promise<Ids> | null = null;
function ids(request: APIRequestContext): Promise<Ids> {
  cached ??= (async () => {
    const found: Ids = {};
    for (const [name, q] of Object.entries(STRESS)) found[name] = await findItem(request, q);
    const first = async (query: string) => (await (await request.get(`/api/v1/items?${query}`)).json()).items[0].id as string;
    found.metadataOnly = await first("body_state=metadata_only&limit=1");
    found.conflict = await first("has_conflict=true&limit=1");
    let cursor: string | null = null;
    for (let page = 0; page < 13 && !found.images; page++) {
      const query: Record<string, string> = cursor ? { limit: "50", cursor } : { limit: "50" };
      const body = await (await request.get(`/api/v1/items?${new URLSearchParams(query)}`)).json();
      // Four untyped or photo references, so every loaded image is named "Post image n of 4" exactly.
      const hit = body.items.find((i: { media: { kind: string | null }[]; body_state: string }) => i.media.length === 4
        && i.body_state === "text_present" && i.media.every((m) => m.kind === null || m.kind === "photo"));
      if (hit) found.images = hit.id;
      cursor = body.next_cursor;
    }
    expect(found.images, "an item with four media references").toBeTruthy();
    return found;
  })();
  return cached;
}

const CELLS: Cell[] = [
  // Every post is listed under Saved > Posts (/library?view=posts); Home (/) is the bento overview.
  { name: "library", path: () => "/library?view=posts", state: "ready" },
  {
    name: "library-no-results", path: () => "/library?view=posts", state: "no-results", prepare: async (page) => {
      await ready(page, "ready");
      await page.getByRole("searchbox", { name: "Search your library" }).fill("nonexistentsynthword");
      await page.getByRole("button", { name: "Search", exact: true }).click();
    },
  },
  ...Object.keys(STRESS).map((name): Cell => ({ name: `item-${name}`, path: (i) => `/items/${i[name]}`, state: "ready" })),
  { name: "item-images", path: (i) => `/items/${i.images}`, state: "ready" },
  { name: "item-metadata-only", path: (i) => `/items/${i.metadataOnly}`, state: "ready" },
  { name: "item-conflict", path: (i) => `/items/${i.conflict}`, state: "ready" },
  { name: "import", path: () => "/import", state: "ready" },
  // Phase 3: with no policy yet (70-learning runs after this matrix) the real page is honestly paused.
  { name: "learning", path: () => "/learning", state: "paused" },
  { name: "data-controls", path: () => "/data-controls", state: "ready" },
  { name: "unlock", path: () => "/unlock", state: "ready" },
];

for (const cell of CELLS) {
  test(`integrated ${cell.name}`, async ({ page }, info) => {
    await page.goto(cell.path(await ids(page.request)));
    if (cell.prepare) await cell.prepare(page);
    await ready(page, cell.state);
    expect(await overflowOffenders(page), "V2: horizontal overflow or clipped elements").toEqual([]);
    expect(await axeViolations(page), "V3: axe WCAG A/AA violations").toEqual([]);
    expect(await targetOffenders(page), "V4: target size and spacing").toEqual([]);
    const type = await typography(page);
    expect(type.body, "V7: body text size and line height").toEqual([]);
    expect(type.sizes.length, `V7: font sizes in use ${type.sizes.join(", ")}`).toBeLessThanOrEqual(6);
    expect(type.weights.length, `V7: font weights in use ${type.weights.join(", ")}`).toBeLessThanOrEqual(3);
    if (cell.name === "item-markup") {
      await expect(page.getByRole("region", { name: "Source text" })).toContainText("<script>alert('synthetic')</script>");
      expect(await page.locator("main script, main img[src='x']").count(), "markup stays inert text").toBe(0);
    }
    if (cell.name === "item-jsurl") {
      expect(await page.locator("a[href^='javascript:' i]").count(), "javascript: URLs are never links").toBe(0);
    }
    if (cell.name === "item-metadata-only") await expect(page.getByText("No text was captured for this item.")).toBeVisible();
    if (cell.name === "item-images") {
      await page.getByText("Images load directly from their source").scrollIntoViewIfNeeded();
      await expect(page.getByText("Image unavailable")).toBeVisible();
      await expect(page.getByRole("img", { name: /^Post image \d of 4$/ })).toHaveCount(3);
    }
    await info.attach(`${cell.name}.png`, { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });
  });
}

test("integrated V9: layout shift on library load, load more and detail", async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number; __shiftSources: unknown[] };
    w.__cls = 0;
    w.__shiftSources = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries() as (PerformanceEntry & { value: number; hadRecentInput: boolean })[]) {
        if (!entry.hadRecentInput) {
          w.__cls += entry.value;
          const shift = entry as unknown as { sources: { node?: Element; previousRect: DOMRectReadOnly; currentRect: DOMRectReadOnly }[] };
          w.__shiftSources.push({ value: entry.value, sources: shift.sources.map(s => ({
            tag: s.node?.tagName, id: s.node?.id, previous: s.previousRect.toJSON(), current: s.currentRect.toJSON(),
          })) });
        }
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
  const cls = () => page.evaluate(() => (window as unknown as { __cls: number }).__cls);
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.locator("main ul > li")).toHaveCount(50);
  await test.info().attach("library-layout-shifts.json", { contentType: "application/json",
    body: Buffer.from(JSON.stringify(await page.evaluate(() => (window as unknown as { __shiftSources: unknown[] }).__shiftSources))) });
  expect(await cls(), "library CLS").toBeLessThanOrEqual(0.05);
  await page.goto(`/items/${(await ids(page.request)).images}`);
  await ready(page, "ready");
  await expect(page.getByText(/import observations?$/)).toBeVisible();
  expect(await cls(), "detail CLS").toBeLessThanOrEqual(0.05);
});
