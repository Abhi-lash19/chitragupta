// Section 11 mock-browser interaction flows (UI evidence only; never P2-05 backend security evidence).
import { ITEMS, expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "interaction flows run at 360 and 1024 px");
});

test("load more pages to the 200-item cap, then asks to refine", async ({ page }) => {
  await page.goto("/");
  await ready(page, "ready");
  const rows = page.locator("main ul > li");
  for (let shown = 25; shown < 200; shown += 25) {
    await page.getByRole("button", { name: "Load more" }).click();
    await expect(rows).toHaveCount(shown + 25);
  }
  await expect(page.getByText("Showing the first 200 items.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Load more" })).toHaveCount(0);
});

test("filters narrow results and reset restores them", async ({ page }) => {
  await page.goto("/");
  await ready(page, "ready");
  await page.getByRole("button", { name: /^Filters/ }).click();   // below 1280 px filters live in a sheet
  await page.getByRole("combobox", { name: "Content" }).selectOption("metadata_only");
  await page.getByRole("button", { name: /^Show 2 results/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "of 2 items" })).toBeVisible();
  await expect(page.getByText("No text was captured for this item.").first()).toBeVisible();
  await page.getByRole("button", { name: /^Filters/ }).click();
  await page.getByRole("button", { name: "Reset" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("status").filter({ hasText: "of 612 items" })).toBeVisible();
});

test("long text expands and collapses", async ({ page }) => {
  await page.goto(`/items/${ITEMS.long}`);
  await ready(page, "ready");
  const toggle = page.getByRole("button", { name: /Show full text/ });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await expect(page.getByRole("button", { name: "Show less" })).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByText("Section 23:")).toBeVisible();
});

test("triage saves, and a 412 version conflict is explained", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  await page.getByRole("textbox", { name: "Your title" }).fill("Read before the prototype");
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Read before the prototype" })).toBeVisible();

  await page.goto(`/items/${ITEMS.typical}?scenario=annotation-conflict`);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByText("This item changed elsewhere.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Reload item" })).toBeVisible();
});

test("revision choice succeeds, and a 409 revision change is explained", async ({ page }) => {
  await page.goto(`/items/${ITEMS.conflict}`);
  await ready(page, "ready");
  await page.getByRole("radio", { name: /Revision 3/ }).check();
  await expect(page.getByText("Update 2: the author revised this claim")).toBeVisible();
  await page.getByRole("button", { name: "Show this revision" }).click();
  await expect(page.getByText("Your choice", { exact: true })).toBeVisible();

  await page.goto(`/items/${ITEMS.conflict}?scenario=revision-changed`);
  await ready(page, "ready");
  await page.getByRole("radio", { name: /Revision 2/ }).check();
  await page.getByRole("button", { name: "Show this revision" }).click();
  await expect(page.getByText("The current revision changed since you opened this item.")).toBeVisible();
});

test("remove and restore an item", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Remove from library" }).click();
  await expect(page.getByText("Removed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Restore to library" }).click();
  await expect(page.getByText("Restored to your library.")).toBeVisible();
});

test("import polling stops once the run completes", async ({ page }) => {
  await page.goto("/import");
  await ready(page, "ready");
  await page.locator("input[type=file]").setInputFiles({ name: "even.json", mimeType: "application/json", buffer: Buffer.from('{"tweets": []}') });
  await ready(page, "preview");
  await expect(page.getByRole("checkbox")).toHaveCount(0);   // even size: no quarantined records
  await page.getByRole("button", { name: /^Import 620 records/ }).click();
  await ready(page, "completed");
  const state = page.locator("[data-ui-state]");
  await page.waitForTimeout(4500);   // two more poll intervals: nothing changes once completed
  await expect(state).toHaveAttribute("data-ui-state", "completed");
});

test("erasure requires the exact phrase and reports counts", async ({ page }) => {
  await page.goto("/data-controls");
  await ready(page, "ready");
  await page.getByRole("button", { name: "Erase library…" }).click();
  const confirm = page.getByRole("button", { name: "Erase everything" });
  await expect(confirm).toBeDisabled();
  await page.getByRole("textbox", { name: /to confirm/ }).fill("erase my library");
  await confirm.click();
  await ready(page, "completed");
  await expect(page.getByText(/Erased 620 items/)).toBeVisible();
});
