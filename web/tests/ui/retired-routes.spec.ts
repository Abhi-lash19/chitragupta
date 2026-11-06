// Plans, Brainstorms and the library-wide /connections page were retired in the 2026-11-05 legacy cleanup.
// Their routes must be gone (404 with the app's not-found page), and no remaining page may link to them.
// Item-level Connections stay on item pages (connections-item.spec.ts).
import { expect, test } from "./support";

const RETIRED = ["/plans", `/plans/${"a".repeat(32)}`, `/brainstorms/${"b".repeat(32)}`, "/connections"];

test.beforeEach(({}, info) => {
  test.skip(info.project.name !== "desktop-1024", "route checks are viewport-independent");
});

test("retired routes answer 404 with the not-found page", async ({ page }) => {
  for (const path of RETIRED) {
    const response = await page.request.get(path);
    expect(response.status(), path).toBe(404);
    expect(await response.text(), path).toContain('data-ui-state="not-found"');
  }
});

test("no active page links to a retired route", async ({ page }) => {
  for (const path of ["/", "/learning", "/research", "/library", "/ask", "/knowledge"]) {
    await page.goto(path);
    await expect(page.locator("main")).toBeVisible();
    const hrefs = await page.locator("a[href]").evaluateAll((links) => links.map((a) => a.getAttribute("href") ?? ""));
    expect(hrefs.filter((href) => /^\/(plans|brainstorms|connections)(\/|$|\?)/.test(href)), path).toEqual([]);
  }
});
