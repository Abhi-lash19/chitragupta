// V6: keyboard and focus at 390 and 1440 px, including a keyboard-only import -> search -> detail -> triage flow.
import type { Locator, Page } from "@playwright/test";
import { ITEMS, expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-390", "desktop-1440"].includes(info.project.name), "V6 runs at 390 and 1440 px");
});

/** The focused element shows a >= 2 px outline and is not hidden behind another layer. */
async function focusProblems(page: Page): Promise<string | null> {
  return page.evaluate(() => {
    const element = document.activeElement as HTMLElement | null;
    if (!element || element === document.body) return "focus lost to <body>";
    const style = getComputedStyle(element);
    const width = parseFloat(style.outlineWidth);
    if (style.outlineStyle === "none" || width < 2) {
      const label = element.closest("label");
      const labelStyle = label ? getComputedStyle(label) : null;
      if (!labelStyle || labelStyle.outlineStyle === "none" || parseFloat(labelStyle.outlineWidth) < 2) {
        return `${element.tagName} "${(element.textContent ?? "").trim().slice(0, 30)}" has no visible focus indicator`;
      }
    }
    const target = element.getBoundingClientRect().width <= 1 ? element.closest("label") ?? element : element;
    const rect = target.getBoundingClientRect();
    const x = Math.min(Math.max(rect.left + rect.width / 2, 0), window.innerWidth - 1);
    const y = Math.min(Math.max(rect.top + Math.min(rect.height / 2, 20), 0), window.innerHeight - 1);
    const top = document.elementFromPoint(x, y);
    if (!top || !(target.contains(top) || top.contains(target))) return `${element.tagName} "${(element.textContent ?? "").trim().slice(0, 30)}" is obscured`;
    return null;
  });
}

/** Presses Tab until `target` has focus, checking every stop on the way (keyboard-only navigation). */
async function tabTo(page: Page, target: Locator, limit = 80) {
  for (let i = 0; i < limit; i++) {
    await page.keyboard.press("Tab");
    expect(await focusProblems(page)).toBeNull();
    if (await target.evaluate((el) => el === document.activeElement || el.contains(document.activeElement))) return;
  }
  throw new Error("target never received keyboard focus");
}

test("first stop is the skip link, and the first 30 stops show visible, unobscured focus", async ({ page }) => {
  await page.goto("/");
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

  await page.goto("/");
  await ready(page, "ready");
  await tabTo(page, page.getByRole("searchbox", { name: "Search your library" }));
  await page.keyboard.type("zephyrquill");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "of 3 items matching" })).toBeVisible();
  await tabTo(page, page.locator("main ul a").first());
  await page.keyboard.press("Enter");
  await ready(page, "ready");
  await expect(page).toHaveURL(/\/items\/[0-9a-f]{32}$/);

  await tabTo(page, page.getByRole("combobox", { name: "Intent" }));
  await page.keyboard.press("End");   // last option: Reference
  await tabTo(page, page.getByRole("button", { name: "Save triage" }));
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "Saved." })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Intent" })).toHaveValue("reference");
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

test("conflict revisions are selectable by keyboard", async ({ page }) => {
  await page.goto(`/items/${ITEMS.conflict}`);
  await ready(page, "ready");
  await tabTo(page, page.getByRole("radio", { name: /Original revision/ }));
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("radio", { name: /Revision 2/ })).toBeChecked();
  await tabTo(page, page.getByRole("button", { name: "Show this revision" }));
  await page.keyboard.press("Enter");
  await expect(page.getByText("This revision is now shown and pinned.")).toBeVisible();
});
