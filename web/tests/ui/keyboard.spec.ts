// V6: keyboard and focus at 390 and 1440 px, including a keyboard-only import -> search -> detail -> triage flow.
// The searchable, filterable list of every post is Saved > Posts (/library?view=posts) since D-72; Home (/) is the topic map.
import type { Page } from "@playwright/test";
import { focusProblems, tabTo } from "../keyboard-helpers";
import { ITEMS, expect, ready, test } from "./support";

/** Item views use roving focus: Tab reaches the selected view, arrow keys and Home/End move between views. */
async function openOrganizeByKeyboard(page: Page) {
  const organize = page.getByRole("tab", { name: "Organize" });
  if (!(await organize.isVisible())) return;
  await tabTo(page, page.getByRole("tab", { selected: true }));
  await page.keyboard.press("End");
  await expect(organize).toBeFocused();
  await expect(organize).toHaveAttribute("aria-selected", "true");
}

test.beforeEach(({}, info) => {
  test.skip(!["mobile-390", "desktop-1440"].includes(info.project.name), "V6 runs at 390 and 1440 px");
});


test("first stop is the skip link, and the first 30 stops show visible, unobscured focus", async ({ page }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  for (let i = 0; i < 30; i++) {
    await page.keyboard.press("Tab");
    expect(await focusProblems(page), `tab stop ${i + 2}`).toBeNull();
  }
});

test("keyboard-only flow: import, search, open an item and save triage", async ({ page }) => {
  await page.goto("/import");
  await ready(page, "ready");
  await page.locator("input[type=file]").setInputFiles({ name: "synthetic.json", mimeType: "application/json", buffer: Buffer.from('{"tweets":[]}') });
  await ready(page, "preview");
  await tabTo(page, page.getByRole("checkbox", { name: /skip 3 quarantined/ }));
  await page.keyboard.press("Space");
  await tabTo(page, page.getByRole("button", { name: /^Import \d/ }));
  await page.keyboard.press("Enter");
  await ready(page, "completed");

  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await tabTo(page, page.getByRole("searchbox", { name: "Search your library" }));
  await page.keyboard.type("zephyrquill");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "of 3 items matching" })).toBeVisible();
  await tabTo(page, page.locator("main ul a").first());
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/items\/[0-9a-f]{32}$/);   // the library's own "ready" state must not satisfy the wait
  await ready(page, "ready");

  await openOrganizeByKeyboard(page);   // below 1280 px triage is its own view
  await tabTo(page, page.getByRole("combobox", { name: "Intent" }));
  await page.keyboard.press("End");   // last option: Reference
  await tabTo(page, page.getByRole("button", { name: "Save triage" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Intent" })).toHaveValue("reference");
  await expect(page.getByRole("button", { name: "Save triage" }), "saving never drops keyboard focus").toBeFocused();
});

test("destructive confirmation takes focus, Escape cancels and focus returns to its opener", async ({ page }) => {
  await page.goto("/data-controls");
  await ready(page, "ready");
  const opener = page.getByRole("button", { name: "Erase library…" });
  await tabTo(page, opener);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Erase the whole library?" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: /to confirm/ })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(opener).toBeFocused();
});

test("open dialogs hold focus: Tab and Shift+Tab wrap inside the sheet and the confirmation", async ({ page }, info) => {
  const insideDialog = () => page.evaluate(() => Boolean(document.activeElement?.closest("dialog[open]")));
  const cycle = async () => {
    for (const key of [...Array(14).fill("Tab"), ...Array(14).fill("Shift+Tab")]) {
      await page.keyboard.press(key);
      expect(await focusProblems(page)).toBeNull();
      expect(await insideDialog(), `${key} keeps focus inside the open dialog`).toBe(true);
    }
  };
  if (info.project.name === "mobile-390") {   // the filter sheet exists below 1280 px
    await page.goto("/library?view=posts");
    await ready(page, "ready");
    await tabTo(page, page.getByRole("button", { name: /^Filters/ }));
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog", { name: "Filters" })).toBeVisible();
    await cycle();
  }
  await page.goto("/data-controls");
  await ready(page, "ready");
  await tabTo(page, page.getByRole("button", { name: "Erase library…" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Erase the whole library?" })).toBeVisible();
  await cycle();
});

test("removing filter chips keeps keyboard focus on the next chip, then the search box", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop-1440", "the persistent filter rail sets filters directly at 1440 px");
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  const rail = page.getByRole("complementary", { name: "Filters" });
  await rail.getByRole("combobox", { name: "Intent" }).selectOption("learn");
  await rail.getByRole("combobox", { name: "Content" }).selectOption("text_present");
  const chips = page.getByRole("group", { name: "Active filters" });
  await tabTo(page, chips.getByRole("button", { name: /^Intent: Learn/ }));
  await page.keyboard.press("Enter");
  await expect(chips.getByRole("button", { name: /^With text/ })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("searchbox", { name: "Search your library" })).toBeFocused();
  await expect(chips).toHaveCount(0);
});

test("Load more keeps keyboard focus while the next page is appended", async ({ page }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  const more = page.getByRole("button", { name: "Load more" });
  await tabTo(page, more, 200);
  await page.keyboard.press("Enter");
  await expect(page.locator("main ul > li")).toHaveCount(50);
  await expect(more).toBeFocused();
});

test("conflict revisions are selectable by keyboard", async ({ page }) => {
  await page.goto(`/items/${ITEMS.conflict}`);
  await ready(page, "ready");
  await openOrganizeByKeyboard(page);   // below 1280 px revisions sit under Organize
  await tabTo(page, page.getByRole("radio", { name: /Original revision/ }));
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /Revision 2/ })).toBeChecked();
  await tabTo(page, page.getByRole("button", { name: "Show this revision" }));
  await page.keyboard.press("Enter");
  await expect(page.getByText("This revision is now shown and pinned.")).toBeVisible();
  // The pressed button is now disabled: focus moves to the panel heading, and keyboard navigation continues.
  await expect(page.getByRole("heading", { name: "Conflicting revisions" })).toBeFocused();
  await page.keyboard.press("Tab");
  expect(await focusProblems(page)).toBeNull();
});
