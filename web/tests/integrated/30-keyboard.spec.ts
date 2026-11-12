// V6 / P2-01 keyboard-only run at 390 px against the integrated stack: re-import (three conflicting edits),
// filter to conflicts, open an item, pin a revision and save triage. Every tab stop is checked for a
// visible, unobscured focus indicator. The OS file chooser itself cannot be driven by automation, so the
// file input receives the file directly; every other step uses only the keyboard.
import { join } from "node:path";
import { tabTo } from "../keyboard-helpers";
import { expect, ready, test } from "./support";

test("keyboard-only: re-import conflicts, find them, pin a revision and save triage", async ({ page }) => {
  const request = page.request;
  await page.goto("/import");
  await ready(page, "ready");
  await page.locator("input[type=file]").setInputFiles(join(process.env.CHITRAGUPTA_E2E_DIRECTORY!, "synthetic-620-reimport.json"));
  await ready(page, "preview");
  const outcomes = page.getByRole("region", { name: "2. Review the preview" });
  await expect(outcomes.getByText("Conflict", { exact: true }).locator("xpath=following-sibling::dd[1]")).toHaveText("3");
  await tabTo(page, page.getByRole("button", { name: /^Import 620 records/ }));
  await page.keyboard.press("Enter");
  await ready(page, "completed");

  // Saved > Posts (/library?view=posts) is the filterable list since D-72; .last() is the phone bottom bar.
  // v2 (D-81): Saved left the primary navigation; Search library (Ctrl+K from anywhere) offers "Browse all saved
  // posts". Its dialog takes focus on open.
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog")).toBeVisible();
  await tabTo(page, page.getByRole("button", { name: "Browse all saved posts" }));
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname === "/library" && url.searchParams.get("view") === "posts");
  await ready(page, "ready");
  await tabTo(page, page.getByRole("button", { name: /^Filters/ }));
  await page.keyboard.press("Enter");
  const sheet = page.getByRole("dialog", { name: "Filters" });
  await expect(sheet).toBeVisible();
  await tabTo(page, sheet.getByRole("combobox", { name: "Conflicts" }));
  await page.keyboard.press("ArrowDown");   // Any -> Has conflicting revisions
  await expect(sheet.getByRole("combobox", { name: "Conflicts" })).toHaveValue("true");
  await tabTo(page, sheet.getByRole("button", { name: /^Show 3 results/ }));
  await page.keyboard.press("Enter");
  await expect(sheet).toBeHidden();
  await expect(page.getByRole("status").filter({ hasText: "of 3 items" })).toBeVisible();

  await tabTo(page, page.locator("main ul > li a").first());
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/items\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  // The item page loads Learn, research, related items, connections and provenance after "ready"; under real latency
  // and load they grow under the focus walk (the mock answers instantly). Every stop is still checked, once no
  // loading placeholder is left and the network is quiet.
  await expect(page.locator("main [data-skeleton]")).toHaveCount(0);
  await page.waitForLoadState("networkidle");
  const itemId = new URL(page.url()).pathname.split("/").pop()!;
  // v2 (D-81): below 1280 px triage and the revision choice sit in the Organize view. Item views use roving focus:
  // Tab reaches the selected view, End moves to Organize.
  await tabTo(page, page.getByRole("tab", { selected: true }));
  await page.keyboard.press("End");
  await expect(page.getByRole("tab", { name: "Organize" })).toHaveAttribute("aria-selected", "true");
  await tabTo(page, page.getByRole("combobox", { name: "Intent" }));
  await page.keyboard.press("End");   // last option: Reference
  await tabTo(page, page.getByRole("button", { name: "Save triage" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Intent" })).toHaveValue("reference");
  await expect(page.getByRole("button", { name: "Save triage" }), "saving never drops keyboard focus").toBeFocused();

  await tabTo(page, page.getByRole("radio", { name: /Original revision/ }));
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /Revision 2/ })).toBeChecked();
  await expect(page.getByText("Edited after export: a synthetic conflicting revision.")).toBeVisible();
  await tabTo(page, page.getByRole("button", { name: "Show this revision" }));
  await page.keyboard.press("Enter");
  await expect(page.getByText("This revision is now shown and pinned.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Conflicting revisions" }), "focus survives the pin").toBeFocused();
  // The keyboard flow is complete (triage and pin). The pinned revision is the text the Source view shows; focus is
  // below the views after pinning, so this last check switches views by pointer.
  await page.getByRole("tab", { name: "Source" }).click();
  await expect(page.getByRole("tab", { name: "Source" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Source text" })).toContainText("Edited after export");

  // Server state, not just UI state: the selection is pinned and the pinned text is what search indexes.
  const revisions = await (await request.get(`/api/v1/items/${itemId}/revisions`)).json();
  expect(revisions.revisions.filter((r: { is_selected_by_user: boolean; is_current: boolean }) => r.is_selected_by_user && r.is_current)).toHaveLength(1);
  const found = await (await request.get(`/api/v1/search?${new URLSearchParams({ q: "synthetic conflicting revision" })}`)).json();
  expect(found.items.map((i: { id: string }) => i.id)).toContain(itemId);
});
