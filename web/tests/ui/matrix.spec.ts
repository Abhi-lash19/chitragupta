// V1 matrix: every route x required state at every viewport project, with V2-V4, V7 and (via the fixture)
// V13 checks; V12 screenshots only for the A4 representative set below (plan section 20, D-60).
// Mock-mode evidence is UI evidence only, never backend (P2-02/P2-05) evidence.
import type { Page } from "@playwright/test";
import { join } from "node:path";
import { hexId } from "../../src/mocks/mock-knowledge";
import { ITEMS, axeViolations, expect, overflowOffenders, ready, targetOffenders, test, typography } from "./support";

type Cell = { name: string; path: string; state: string; dialog?: boolean; prepare?: (page: Page) => Promise<void> };

// Screenshot-only: full-page capture keeps fixed/sticky bars at their first-screen position, which misleads
// review. Bars are laid out in normal flow for the capture; V2/V4 above run on the real layout.
const SCREENSHOT_CSS = join(__dirname, "screenshot.css");

const ODD_EXPORT = { name: "synthetic-export.json", mimeType: "application/json", buffer: Buffer.from('{"tweets":[]}') };

async function chooseExport(page: Page) {
  await page.locator("input[type=file]").setInputFiles(ODD_EXPORT);
}

const item = (name: string, id: string, state = "ready"): Cell => ({ name, path: `/items/${id}`, state });

export const CELLS: Cell[] = [
  { name: "library-ready", path: "/library?view=posts", state: "ready" },
  { name: "library-loading", path: "/library?view=posts&scenario=loading", state: "loading" },
  { name: "library-empty", path: "/library?view=posts&scenario=empty", state: "empty" },
  {
    name: "library-no-results", path: "/library?view=posts", state: "no-results", prepare: async (page) => {
      await ready(page, "ready");
      await page.getByRole("searchbox", { name: "Search your library" }).fill("nonexistentsynthword");
      await page.getByRole("button", { name: "Search", exact: true }).click();
    },
  },
  {
    name: "library-filters", path: "/library?view=posts", state: "ready", dialog: true, prepare: async (page) => {
      await ready(page, "ready");
      const button = page.getByRole("button", { name: /^Filters/ });
      if (await button.isVisible()) {
        await button.click();
        await expect(page.getByRole("dialog", { name: "Filters" })).toBeVisible();
      }
    },
  },
  { name: "library-unavailable", path: "/library?view=posts&scenario=unavailable", state: "error" },
  { name: "library-session-ended", path: "/library?view=posts&scenario=unauthenticated", state: "error" },
  { name: "library-rate-limited", path: "/library?view=posts&scenario=rate-limited", state: "error" },
  item("item-typical", ITEMS.typical),
  item("item-conflict", ITEMS.conflict),
  item("item-metadata-only", ITEMS.metadataOnly),
  item("item-long", ITEMS.long),
  item("item-unbroken", ITEMS.unbroken),
  item("item-rtl", ITEMS.rtl),
  item("item-astral", ITEMS.astral),
  item("item-bidi", ITEMS.bidi),
  item("item-markup", ITEMS.markup),
  item("item-instruction", ITEMS.instruction),
  item("item-javascript-url", ITEMS.jsUrl),
  item("item-not-found", ITEMS.otherOwner, "not-found"),
  item("item-images", ITEMS.fourImages),
  { name: "unlock", path: "/unlock", state: "ready" },
  {
    name: "unlock-rejected", path: "/unlock", state: "error", prepare: async (page) => {
      await ready(page, "ready");
      await page.getByText("Use launch token", { exact: true }).click();   // the label: the radio itself is visually hidden
      await page.getByLabel("Launch token", { exact: true }).fill("not-the-launch-token-0000");
      await page.getByRole("button", { name: "Unlock" }).click();
    },
  },
  { name: "item-loading", path: `/items/${ITEMS.typical}?scenario=loading`, state: "loading" },
  { name: "item-unavailable", path: `/items/${ITEMS.typical}?scenario=unavailable`, state: "error" },
  { name: "import-ready", path: "/import", state: "ready" },
  { name: "import-preview", path: "/import", state: "preview", prepare: async (page) => { await ready(page, "ready"); await chooseExport(page); } },
  {
    name: "import-completed", path: "/import", state: "completed", prepare: async (page) => {
      await ready(page, "ready");
      await chooseExport(page);
      await page.getByRole("checkbox", { name: /skip 3 quarantined records/ }).check();
      await page.getByRole("button", { name: /^Import \d/ }).click();
    },
  },
  { name: "import-too-large", path: "/import?scenario=upload-too-large", state: "error", prepare: async (page) => { await ready(page, "ready"); await chooseExport(page); } },
  { name: "learning", path: "/learning", state: "ready" },
  // Phase 3 M1/M2 states: asserted at every viewport, no V12 baselines (not in the A4 set below).
  { name: "learning-paused", path: "/learning?scenario=learning-off", state: "paused" },
  { name: "learning-active", path: "/learning?scenario=learning-active", state: "ready" },
  {
    name: "learning-policy-dialog", path: "/learning?scenario=learning-setup", state: "paused", dialog: true, prepare: async (page) => {
      await ready(page, "paused");
      await page.getByRole("button", { name: "Set up a policy…" }).click();
      await expect(page.getByRole("dialog", { name: "Set up learning" })).toBeVisible();
    },
  },
  { name: "learning-unavailable", path: "/learning?scenario=unavailable", state: "error" },
  // Home is "/" and Saved "/library" (Posts: ?view=posts); /home redirects to "/" without its query, so scenarios use "/".
  { name: "home-ready", path: "/", state: "ready" },
  { name: "home-empty", path: "/?scenario=empty", state: "empty" },
  { name: "home-unavailable", path: "/?scenario=unavailable", state: "error" },
  { name: "home-map", path: "/?scenario=map-ready", state: "ready" },
  // Saved (v2): Everything (the topic map), GitHub Stars and Review; Posts is library-* above.
  { name: "saved-everything", path: "/library?scenario=map-ready", state: "ready" },
  { name: "saved-everything-unavailable", path: "/library", state: "empty" },
  { name: "saved-stars", path: "/library?view=stars", state: "ready" },
  { name: "saved-review", path: "/library?view=review&scenario=map-ready", state: "empty" },
  { name: "topic-ready", path: `/topics/${hexId("topic", "databases")}`, state: "ready" },
  { name: "topic-not-found", path: `/topics/${"0".repeat(32)}`, state: "not-found" },
  { name: "item-learning-off", path: `/items/${ITEMS.typical}?scenario=learning-off`, state: "ready" },
  {
    name: "item-card-evidence", path: `/items/${ITEMS.typical}`, state: "ready", dialog: true, prepare: async (page) => {
      await ready(page, "ready");
      await page.getByRole("button", { name: "Show evidence 1 for claim 1" }).click();
      await expect(page.getByRole("dialog", { name: "Evidence" }).locator("mark")).toBeVisible();
    },
  },
  // Phase 3 M3/M4: lessons, the tutor and memory (asserted at every viewport, no V12 baselines).
  { name: "lessons-ready", path: "/lessons", state: "ready" },
  { name: "lessons-empty", path: "/lessons?scenario=empty", state: "empty" },
  { name: "lessons-unavailable", path: "/lessons?scenario=unavailable", state: "error" },
  { name: "lesson-ready", path: `/lessons/${hexId("lesson", "seed-1")}`, state: "ready" },
  { name: "lesson-stale", path: `/lessons/${hexId("lesson", "seed-2")}`, state: "ready" },
  { name: "lesson-not-found", path: `/lessons/${"0".repeat(32)}`, state: "not-found" },
  {
    name: "lesson-edit-dialog", path: `/lessons/${hexId("lesson", "seed-1")}`, state: "ready", dialog: true, prepare: async (page) => {
      await ready(page, "ready");
      await page.getByRole("button", { name: "Edit as a new version…" }).click();
      await expect(page.getByRole("dialog", { name: "Edit as a new version" })).toBeVisible();
    },
  },
  // No topic-teach-me cell: D-72 retired the "Teach me" entry point on topics and items (lesson routes and data are kept).
  { name: "memory-ready", path: "/memory", state: "ready" },
  { name: "memory-off", path: "/memory?scenario=memory-off", state: "empty" },
  // Phase 3 M5/M6: research (asserted at every viewport, no V12 baselines). Plans, Brainstorms and the
  // library-wide /connections page were retired in the 2026-11-05 cleanup (retired-routes.spec.ts).
  { name: "research-ready", path: "/research", state: "ready" },
  { name: "research-empty", path: "/research?scenario=empty", state: "empty" },
  { name: "research-session", path: `/research/${hexId("research", "seed-1")}`, state: "ready" },
  { name: "research-not-found", path: `/research/${"0".repeat(32)}`, state: "not-found" },
  // S2-S6: Ask My Library, Research this and AI spending (asserted at every viewport, no V12 baselines).
  { name: "ask-ready", path: "/ask?scenario=ai-ready", state: "ready" },
  { name: "ask-setup", path: "/ask", state: "ready" },
  { name: "ask-unavailable", path: "/ask?scenario=unavailable", state: "error" },
  {
    name: "research-investigate-dialog", path: `/research/${hexId("research", "seed-1")}?scenario=ai-ready&investigate=1`, state: "ready", dialog: true,
    prepare: async (page) => {
      await ready(page, "ready");
      await expect(page.getByRole("dialog", { name: "Research this question?" })).toBeVisible();
    },
  },
  // D-78: Knowledge (asserted at every viewport, no V12 baselines): the four views and a large invented graph.
  { name: "knowledge-ready", path: "/knowledge", state: "ready" },
  { name: "knowledge-pending", path: "/knowledge?scenario=graph-pending", state: "ready" },
  { name: "knowledge-concepts", path: "/knowledge?view=concepts", state: "ready" },
  { name: "knowledge-discoveries", path: "/knowledge?view=discoveries", state: "ready" },
  { name: "knowledge-path", path: "/knowledge?view=path", state: "ready" },
  { name: "knowledge-large", path: "/knowledge?scenario=graph-large", state: "ready" },
  { name: "knowledge-empty", path: "/knowledge?scenario=empty", state: "empty" },
  { name: "knowledge-unavailable", path: "/knowledge?scenario=unavailable", state: "error" },
  { name: "ai-spending-ready", path: "/ai-spending", state: "ready" },
  { name: "data-ready", path: "/data-controls", state: "ready" },
  {
    name: "data-confirm", path: "/data-controls", state: "confirming", dialog: true, prepare: async (page) => {
      await ready(page, "ready");
      await page.getByRole("button", { name: "Erase library…" }).click();
    },
  },
  { name: "data-unavailable", path: "/data-controls?scenario=unavailable", state: "error" },
];

// A4 (D-60): the only cell x viewport pairs with a V12 baseline (31). Every other pair is still rendered and
// asserted above; it simply takes no screenshot.
const CORE = ["library-ready", "library-loading", "library-empty", "library-filters", "library-unavailable",
  "item-typical", "item-conflict", "item-metadata-only", "item-images", "item-unbroken",
  "import-preview", "import-completed", "data-confirm", "unlock-rejected", "home-map", "saved-everything"];
const SNAPSHOTS: Record<string, readonly string[]> = {
  "mobile-390": CORE,
  "tablet-768": ["library-ready", "item-typical", "import-preview"],
  "desktop-1440": CORE,
};
const unknown = Object.values(SNAPSHOTS).flat().filter((name) => !CELLS.some((cell) => cell.name === name));
if (unknown.length) throw new Error(`A4 snapshot list names unknown cells: ${unknown.join(", ")}`);

for (const cell of CELLS) {
  test(`${cell.name}`, async ({ page }) => {
    await page.goto(cell.path);
    if (cell.prepare) await cell.prepare(page);
    await ready(page, cell.state);

    expect(await overflowOffenders(page), "V2: horizontal overflow or clipped elements").toEqual([]);
    expect(await axeViolations(page), "V3: axe WCAG A/AA violations").toEqual([]);
    expect(await targetOffenders(page), "V4: target size and spacing").toEqual([]);
    const type = await typography(page);
    expect(type.body, "V7: body text size and line height").toEqual([]);
    expect(type.sizes.length, `V7: font sizes in use ${type.sizes.join(", ")}`).toBeLessThanOrEqual(6);
    expect(type.weights.length, `V7: font weights in use ${type.weights.join(", ")}`).toBeLessThanOrEqual(3);

    if (!SNAPSHOTS[test.info().project.name]?.includes(cell.name)) return;
    if (cell.dialog) {
      // Modal states are judged as the viewer sees them: the dialog over the current viewport.
      await expect(page).toHaveScreenshot(`${cell.name}.png`);
    } else {
      await page.evaluate(() => window.scrollTo(0, 0));
      await expect(page).toHaveScreenshot(`${cell.name}.png`, { fullPage: true, stylePath: SCREENSHOT_CSS });
    }
  });
}
