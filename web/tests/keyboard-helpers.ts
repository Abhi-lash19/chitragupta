// V6 keyboard helpers shared by the mock and integrated suites.
import { expect, type Locator, type Page } from "@playwright/test";

/** The focused element shows a >= 2 px outline and is not hidden behind another layer. */
export async function focusProblems(page: Page): Promise<string | null> {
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
    if (!top || !(target.contains(top) || top.contains(target))) return `${element.tagName}[type=${element.getAttribute("type")} name=${element.getAttribute("name")} id=${element.id} label=${(element.closest("label")?.textContent ?? element.getAttribute("aria-label") ?? "").trim().slice(0, 40)} rect=${Math.round(rect.top)}+${Math.round(rect.height)} vh=${window.innerHeight} scrollY=${Math.round(window.scrollY)}] "${(element.textContent ?? "").trim().slice(0, 30)}" is obscured by ${top ? `${top.tagName}.${String(top.className).slice(0, 60)} "${(top.textContent ?? "").trim().slice(0, 30)}"` : "nothing (off screen)"}`;
    return null;
  });
}

/** Presses Tab until `target` has focus, checking every stop on the way (keyboard-only navigation). */
export async function tabTo(page: Page, target: Locator, limit = 80) {
  for (let i = 0; i < limit; i++) {
    await page.keyboard.press("Tab");
    expect(await focusProblems(page)).toBeNull();
    if (await target.evaluate((el) => el === document.activeElement || el.contains(document.activeElement))) return;
  }
  throw new Error("target never received keyboard focus");
}
