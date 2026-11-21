// P2-01 end to end through Next -> FastAPI -> local SQLite with the synthetic-620 export:
// upload -> preview -> commit -> search -> detail -> triage, plus persistence, 412, removal and paging.
import { join } from "node:path";
import { NOTE_MARKER, TITLE_MARKER, expect, ready, test } from "./support";

test.describe.configure({ mode: "serial" });
test.use({ allowedConsole: [/status of 412 \(Precondition Failed\)/] });   // the deliberate stale save below

test("upload, preview and commit the synthetic-620 export", async ({ page }) => {
  await page.goto("/import");
  await ready(page, "ready");
  await expect(page.getByText("No imports yet.")).toBeVisible();
  await page.locator("input[type=file]").setInputFiles(join(process.env.CHITRAGUPTA_E2E_DIRECTORY!, "synthetic-620.json"));
  await ready(page, "preview");
  await expect(page.getByText("620 records checked.")).toBeVisible();
  const preview = page.getByRole("region", { name: "2. Review the preview" });
  await expect(preview.getByRole("checkbox")).toHaveCount(0);    // nothing quarantined
  await page.getByRole("button", { name: "Import 620 records" }).click();
  await ready(page, "completed");
  await expect(page.getByRole("status").filter({ hasText: "Import completed. 620 new items added." })).toBeVisible();
  await expect(page.getByRole("region", { name: "Import history" }).getByText("completed")).toBeVisible();
});

test("library lists, pages and searches the imported items with known synthetic results", async ({ page }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await expect(page.getByRole("status").filter({ hasText: "Showing 25 of 620 items" })).toBeVisible();
  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.locator("main ul > li")).toHaveCount(50);
  const search = async (q: string) => {
    await page.getByRole("searchbox", { name: "Search your library" }).fill(q);
    await page.getByRole("button", { name: "Search", exact: true }).click();
  };
  await search("zephyrquill");
  await expect(page.getByRole("status").filter({ hasText: "of 3 items matching" })).toBeVisible();
  await search("quokkadb tagged");
  await expect(page.getByRole("status").filter({ hasText: "of 5 items matching" })).toBeVisible();
  await search("nonexistentsynthword");
  await ready(page, "no-results");
  await search("\"NEAR(zephyrquill OR *");    // operators are literal text, never FTS syntax
  await ready(page, "no-results");
  await page.getByRole("button", { name: "Clear search and filters" }).click();
  // At 1440 px the filters live in the persistent rail (the sheet is covered by the keyboard run at 390 px).
  await page.getByRole("complementary", { name: "Filters" }).getByRole("combobox", { name: "Content" }).selectOption("metadata_only");
  await expect(page.getByRole("status").filter({ hasText: "of 2 items" })).toBeVisible();
  await expect(page.getByText("No text was captured for this item.")).toHaveCount(2);
  await page.getByRole("button", { name: "Metadata only (remove filter)" }).click();
  await expect(page.getByRole("status").filter({ hasText: "of 620 items" })).toBeVisible();
});

test("detail, triage, persistence, a 412 conflict, removal and restore", async ({ page, context }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await page.getByRole("searchbox", { name: "Search your library" }).fill("zephyrquill");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "of 3 items matching" })).toBeVisible();
  await page.locator("main ul > li a").first().click();
  await ready(page, "ready");
  await expect(page.getByRole("region", { name: "Source text" })).toContainText(/zephyrquill/i);
  const url = page.url();
  await page.getByText(/^\d+ import observations?$/).click();
  await expect(page.getByText(/Record #\d+ · xutil_json/)).toBeVisible();

  await page.getByRole("textbox", { name: "Your title" }).fill(TITLE_MARKER);
  await page.getByRole("combobox", { name: "Intent" }).selectOption("learn");
  await page.getByRole("textbox", { name: "Topics" }).fill("synthetic, integration");
  await page.getByRole("region", { name: "Triage and notes" }).getByText("In progress", { exact: true }).click();
  await expect(page.getByRole("radio", { name: "In progress" })).toBeChecked();
  await page.getByRole("textbox", { name: "Private note" }).fill(NOTE_MARKER);
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();

  await page.reload();
  await ready(page, "ready");
  await expect(page.getByRole("heading", { level: 1, name: TITLE_MARKER })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Private note" })).toHaveValue(NOTE_MARKER);
  await expect(page.getByRole("combobox", { name: "Intent" })).toHaveValue("learn");

  // Two tabs: the second save wins, the stale first one is refused with an explanation (412).
  const other = await context.newPage();
  await other.goto(url);
  await ready(other, "ready");
  await other.getByRole("textbox", { name: "Topics" }).fill("synthetic, integration, quillmarker");
  await other.getByRole("button", { name: "Save triage" }).click();
  await expect(other.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();
  await other.close();
  await page.getByRole("textbox", { name: "Your title" }).fill(`${TITLE_MARKER} stale`);
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByText("This item changed elsewhere.")).toBeVisible();

  await page.getByRole("button", { name: "Remove from library" }).click();
  await expect(page.getByText("Removed from your library.")).toBeVisible();
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await expect(page.getByRole("status").filter({ hasText: "of 619 items" })).toBeVisible();
  await page.goto(url);
  await ready(page, "ready");
  await expect(page.getByRole("heading", { name: "Understand this save" })).toHaveCount(0);
  await page.getByRole("button", { name: "Restore to library" }).click();
  await expect(page.getByText("Restored to your library.")).toBeVisible();
});

test("titles and topics are searchable, private notes are not, and the workflow view filters", async ({ page }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await expect(page.getByRole("status").filter({ hasText: "of 620 items" })).toBeVisible();
  const search = async (q: string) => {
    await page.getByRole("searchbox", { name: "Search your library" }).fill(q);
    await page.getByRole("button", { name: "Search", exact: true }).click();
  };
  await search(TITLE_MARKER);
  await expect(page.getByRole("status").filter({ hasText: "of 1 item matching" })).toBeVisible();
  await search("quillmarker");
  await expect(page.getByRole("status").filter({ hasText: "of 1 item matching" })).toBeVisible();
  await search(NOTE_MARKER);
  await ready(page, "no-results");
  await page.getByRole("button", { name: "Clear search and filters" }).click();
  await page.getByRole("group", { name: "Workflow view" }).getByText("In progress", { exact: true }).click();
  await expect(page.getByRole("radio", { name: "In progress" })).toBeChecked();
  await expect(page.getByRole("status").filter({ hasText: /of \d+ items?\./ })).toBeVisible();
  await expect(page.getByRole("heading", { level: 3, name: TITLE_MARKER })).toBeVisible();
});
