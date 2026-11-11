// V9 layout stability, V10 motion, and V2 reflow at 320 CSS px.
import type { Page } from "@playwright/test";
import { ITEMS, expect, overflowOffenders, ready, test } from "./support";

async function observeShifts(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number };
    w.__cls = 0;
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries() as (PerformanceEntry & { value: number; hadRecentInput: boolean })[]) {
        if (!entry.hadRecentInput) w.__cls += entry.value;
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
}
const cls = (page: Page) => page.evaluate(() => (window as unknown as { __cls: number }).__cls);

test("V9: cumulative layout shift stays at or below 0.05 on load and load more", async ({ page }) => {
  await observeShifts(page);
  await page.goto("/library?view=posts");   // the paged list of every post (All posts) since D-72
  await ready(page, "ready");
  await page.getByRole("button", { name: "Load more" }).click();
  await expect(page.locator("main ul > li")).toHaveCount(50);
  { const value = await cls(page); expect(value, `CLS ${value.toFixed(4)}`).toBeLessThanOrEqual(0.05); }
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  await expect(page.getByText(/import observation/)).toBeVisible();
  { const value = await cls(page); expect(value, `CLS ${value.toFixed(4)}`).toBeLessThanOrEqual(0.05); }
});

async function motion(page: Page) {
  return page.evaluate(() => {
    const seconds = (value: string) => Math.max(...value.split(",").map((v) => (v.trim().endsWith("ms") ? parseFloat(v) / 1000 : parseFloat(v))));
    const problems: string[] = [];
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (const element of Array.from(document.querySelectorAll<HTMLElement>("*"))) {
      const style = getComputedStyle(element);
      const transition = seconds(style.transitionDuration);
      const animation = seconds(style.animationDuration);
      if (reduce && (transition > 0 || animation > 0)) problems.push(`${element.tagName}: motion under reduced motion`);
      if (!reduce && (transition > 0.2 || animation > 0.2)) problems.push(`${element.tagName}: motion longer than 200 ms`);
      if (!reduce && transition > 0) {
        const props = style.transitionProperty.split(",").map((p) => p.trim());
        if (props.some((p) => !["opacity", "transform", "none"].includes(p))) problems.push(`${element.tagName}: transitions ${style.transitionProperty}`);
      }
    }
    return problems.slice(0, 10);
  });
}

for (const reducedMotion of ["reduce", "no-preference"] as const) {
  test(`V10: motion rules hold with prefers-reduced-motion: ${reducedMotion}`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion });
    for (const path of ["/", `/items/${ITEMS.conflict}`, "/import", "/data-controls"]) {
      await page.goto(path);
      await ready(page);
      expect(await motion(page), path).toEqual([]);
    }
  });
}

test("V2: content reflows at 320 CSS px without horizontal scrolling", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile-360", "reflow check runs once at 320 px");
  await page.setViewportSize({ width: 320, height: 640 });
  for (const path of ["/", `/items/${ITEMS.unbroken}`, `/items/${ITEMS.long}`, `/items/${ITEMS.rtl}`, "/import", "/learning", "/home", "/data-controls"]) {
    await page.goto(path);
    await ready(page);
    expect(await overflowOffenders(page), path).toEqual([]);
    // Mobile emulation widens the layout viewport to fit overflowing content, so innerWidth alone cannot reveal
    // it (found live, D-75: the phone header's third link pushed the page to 346 px). Compare with 320 itself.
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${path} page width`).toBeLessThanOrEqual(320);
  }
});
