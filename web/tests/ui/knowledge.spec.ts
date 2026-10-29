// Phase 3 M2 item card, labels, topics, filters and Home in mock mode (UI evidence only). Every card in the
// mock is visibly fake fixture output; nothing here is evidence of real generation quality (E5).
import { MockApiClient } from "../../src/mocks/mock-client";
import { DATA, ITEMS, expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "knowledge flows run at 360 and 1024 px");
});

const typical = DATA.items.find((e) => e.detail.id === ITEMS.typical)!.detail;

test("a card labels every claim, never as checked, and its evidence highlights the exact cited passage", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  const card = page.getByRole("region", { name: "Knowledge card" });
  await expect(card.getByText("Fake test output")).toBeVisible();
  await expect(card.getByText("Made by the offline fake provider for testing.")).toBeVisible();
  const labels = await card.locator("[data-claim] .rounded-full").allInnerTexts();
  expect(labels.length).toBeGreaterThan(0);
  for (const label of labels) expect(["Source report", "Inference", "Recommendation", "Unknown basis"]).toContain(label);
  await expect(card).not.toContainText(/verif/i);

  const opener = card.getByRole("button", { name: "Show evidence 1 for claim 1" });
  await opener.click();
  const drawer = page.getByRole("dialog", { name: "Evidence" });
  await expect(drawer.getByText("The highlighted passage matches the text this citation was saved from.")).toBeVisible();
  const quote = await drawer.locator("mark").innerText();
  expect(quote.length).toBeGreaterThan(10);
  expect(typical.text.startsWith(quote), "the highlight is the cited span of the original revision").toBe(true);
  await expect(drawer.getByTestId("evidence-text")).toHaveText(typical.text);
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(opener).toBeFocused();
});

test("regenerating queues a new card without hiding the current one, and needs an active policy", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  const card = page.getByRole("region", { name: "Knowledge card" });
  const title = await card.getByRole("heading", { level: 3 }).innerText();
  await card.getByRole("button", { name: "Regenerate card" }).click();
  await expect(card.getByText("Regeneration queued. The current card stays until a new one is made successfully.")).toBeVisible();
  await expect(card.getByRole("button", { name: "Card queued" })).toBeVisible();
  await expect(card.getByRole("heading", { level: 3 })).toHaveText(title);

  await page.goto(`/items/${ITEMS.typical}?scenario=learning-off`);
  await ready(page, "ready");
  const off = page.getByRole("region", { name: "Knowledge card" });
  await expect(off.getByTestId("learning-state")).toHaveText("Learning is not enabled. Nothing has been sent or generated for this item.");
  await expect(off.getByText("Fake test output")).toHaveCount(0);
  await off.getByRole("button", { name: "Generate card" }).click();
  await expect(off.getByText("Nothing was queued: learning needs an active policy.")).toBeVisible();
});

test("a metadata-only item shows an honest limited card with no cited claims", async ({ page }) => {
  await page.goto(`/items/${ITEMS.metadataOnly}`);
  await ready(page, "ready");
  const card = page.getByRole("region", { name: "Knowledge card" });
  await expect(card).toHaveAttribute("data-card-state", "limited");
  await expect(card.getByText("Abstained", { exact: true })).toBeVisible();
  await expect(card.getByText("No source text", { exact: true })).toBeVisible();
  await expect(card.getByRole("button", { name: /Show evidence/ })).toHaveCount(0);
});

test("categories: an explicit empty choice wins over suggestions, clearing restores them, and a 412 is explained", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  const panel = page.getByRole("region", { name: "Labels" });
  await expect(panel.getByTestId("category-summary")).toHaveText("Using AI suggestions.");
  const suggested = await panel.getByRole("checkbox", { checked: true }).count();
  expect(suggested).toBeGreaterThan(0);
  for (const box of await panel.getByRole("checkbox", { checked: true }).all()) await box.uncheck();
  await panel.getByRole("button", { name: "Save: no categories" }).click();
  await expect(panel.getByTestId("category-summary")).toHaveText("Your choice: no categories. AI suggestions are ignored.");
  await expect(panel.locator("dd").nth(2)).toHaveText("None");

  // The category save advanced the annotation version, so triage still saves without a conflict.
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();

  await panel.getByRole("button", { name: "Use AI suggestions" }).click();
  await expect(panel.getByTestId("category-summary")).toHaveText("Using AI suggestions.");
  await expect(panel.getByRole("checkbox", { checked: true })).toHaveCount(suggested);
  await expect(panel.getByText("AI suggestion").first()).toBeVisible();

  await page.goto(`/items/${ITEMS.typical}?scenario=annotation-conflict`);
  await ready(page, "ready");
  await page.getByRole("region", { name: "Labels" }).getByRole("checkbox").first().check();
  await page.getByRole("region", { name: "Labels" }).getByRole("button", { name: "Save categories" }).click();
  await expect(page.getByText("This item changed elsewhere. Reload it to see the latest labels before saving again.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Reload item" })).toBeVisible();
});

test("related items list at most ten, each with its exact reason", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  const related = page.getByRole("region", { name: "Related items" });
  const entries = related.locator(":scope > ul > li");
  await expect.poll(() => entries.count()).toBeGreaterThan(0);
  expect(await entries.count()).toBeLessThanOrEqual(10);
  for (const reason of await related.getByRole("list", { name: "Why it is related" }).locator("li").allInnerTexts()) {
    expect(reason).toMatch(/^(Shared topic: .+|Same author: @.+)$/);
  }
});

test("topics: rename, merge with a previewed count, and remove with a previewed count", async ({ page }) => {
  await page.goto("/home");
  await ready(page, "ready");
  await page.locator("[data-shelf=shelf-topics] a").first().click();
  await ready(page, "ready");
  await page.getByRole("textbox", { name: "Topic name" }).fill("Renamed synthetic topic");
  await page.getByRole("button", { name: "Rename" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Renamed synthetic topic" })).toBeVisible();
  await expect(page.getByText("Topic renamed.")).toBeVisible();

  await page.getByRole("button", { name: "Merge into another topic…" }).click();
  const merge = page.getByRole("dialog", { name: "Merge topic" });
  const select = merge.getByRole("combobox", { name: "Merge into" });
  const target = (await select.locator("option").nth(1).innerText()).trim();
  await select.selectOption({ index: 1 });
  await expect(merge.getByText(new RegExp(`^\\d+ items? will move to “${target}”\\.$`))).toBeVisible();
  const before = page.url();
  await merge.getByRole("button", { name: "Merge topics" }).click();
  await expect(page).not.toHaveURL(before);
  await expect(page.getByRole("heading", { level: 1, name: target })).toBeVisible();

  await page.getByRole("button", { name: "Remove topic…" }).click();
  const remove = page.getByRole("dialog", { name: "Remove this topic?" });
  await expect(remove.getByText(/^\d+ items? will lose this topic\.$/)).toBeVisible();
  await remove.getByRole("button", { name: "Remove topic" }).click();
  await ready(page, "deleted");
  await expect(page.getByRole("heading", { name: "Topic removed" })).toBeVisible();

  await page.goto("/home?scenario=topic-conflict");
  await ready(page, "ready");
  await page.locator("[data-shelf=shelf-topics] a").first().click();
  await ready(page, "ready");
  await page.getByRole("textbox", { name: "Topic name" }).fill("Another synthetic name");
  await page.getByRole("button", { name: "Rename" }).click();
  await expect(page.getByText("This topic changed elsewhere.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Reload topic" })).toBeVisible();
});

test("library filters by category membership and label origin, matching the mock contract", async ({ page }) => {
  const expected = (await new MockApiClient(DATA).listItems({ category: "technology", label_origin: "suggested", limit: 1 })).total;
  expect(expected).toBeGreaterThan(0);
  await page.goto("/");
  await ready(page, "ready");
  await page.getByRole("button", { name: /^Filters/ }).click();   // below 1280 px filters live in a sheet
  await page.getByRole("combobox", { name: "Category" }).selectOption("technology");
  await page.getByRole("combobox", { name: "Labels set by" }).selectOption("suggested");
  await page.getByRole("button", { name: new RegExp(`^Show ${expected} results?`) }).click();
  await expect(page.getByRole("status").filter({ hasText: `of ${expected} item` })).toBeVisible();
  const chips = page.getByRole("group", { name: "Active filters" });
  await expect(chips.getByRole("button", { name: /^Category: Technology/ })).toBeVisible();
  await expect(chips.getByRole("button", { name: /^Labels from AI suggestions/ })).toBeVisible();
});

test("Home shows only shelves with data, links a category into the library, and has no shelves when empty", async ({ page }) => {
  await page.goto("/home");
  await ready(page, "ready");
  const shelves = page.locator("[data-shelf]");
  expect(await shelves.count()).toBeGreaterThanOrEqual(3);
  for (const shelf of await shelves.all()) expect(await shelf.locator("a").count(), await shelf.getAttribute("data-shelf") ?? "").toBeGreaterThan(0);
  const category = page.locator("[data-shelf=shelf-categories] a").first();
  const name = (await category.locator("span").first().innerText()).trim();
  await category.click();
  await ready(page, "ready");
  await expect(page.getByRole("group", { name: "Active filters" }).getByRole("button", { name: new RegExp(`^Category: ${name}`) })).toBeVisible();

  await page.goto("/home?scenario=empty");
  await ready(page, "empty");
  await expect(page.locator("[data-shelf]")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Nothing to show yet" })).toBeVisible();
});
