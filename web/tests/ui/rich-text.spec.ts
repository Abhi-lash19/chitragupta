// S1 rich answer rendering on the invented /gallery page: hostile Markdown stays inert under the strict CSP, tables,
// code, diagrams and citations work, and wide content scrolls inside its own box. The hygiene fixture in support.ts
// also fails every test on a CSP violation, a console error or a request leaving the page origin.
import type { Page } from "@playwright/test";
import { axeViolations, expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "the gallery runs at 360 and 1024 px");
});

const sample = (page: Page, id: string) => page.getByTestId(`gallery-${id}`);

async function openGallery(page: Page) {
  await page.goto("/gallery");
  await ready(page, "ready");
  // The rich renderer is a lazy chunk; until it arrives the plain fallback shows the same text.
  await expect(page.locator("[data-rich-text]")).toHaveCount(4);
}

test("hostile answer content renders inert: no style, script, image, frame, event handler or unsafe link", async ({ page }) => {
  await openGallery(page);
  const found = await page.evaluate(() => {
    const roots = Array.from(document.querySelectorAll("[data-rich-text]"));
    const all = roots.flatMap((root) => [root, ...Array.from(root.querySelectorAll("*"))]);
    return {
      styled: all.filter((el) => el.hasAttribute("style")).map((el) => el.tagName),
      blocked: all.filter((el) => ["SCRIPT", "IMG", "IFRAME", "OBJECT", "EMBED", "FORM", "STYLE"].includes(el.tagName)).map((el) => el.tagName),
      handlers: all.flatMap((el) => el.getAttributeNames().filter((name) => name.startsWith("on"))),
      hrefs: all.filter((el) => el.hasAttribute("href")).map((el) => el.getAttribute("href")!),
    };
  });
  // The serialised markup, as renderToStaticMarkup would give it for the client-rendered answers.
  const markup = (await page.locator("[data-rich-text]").evaluateAll((roots) => roots.map((r) => r.outerHTML))).join("\n");
  expect(markup).not.toMatch(/style=|<script|<img|<iframe|\son[a-z]+=|javascript:/i);
  expect(found.styled, "style attributes").toEqual([]);
  expect(found.blocked, "script/img/iframe and similar elements").toEqual([]);
  expect(found.handlers, "on* attributes").toEqual([]);
  expect(found.hrefs.length).toBeGreaterThan(0);
  for (const href of found.hrefs) expect(href, "only internal routes or https").toMatch(/^(\/(?![/\\])|https:\/\/)/);

  const hostile = sample(page, "adversarial");
  for (const name of ["a javascript link", "a data link", "a protocol-relative link", "plain http"]) {
    await expect(hostile.getByText(name)).toBeVisible();
    await expect(hostile.getByRole("link", { name })).toHaveCount(0);
  }
  // Markdown percent-encodes the backslash, so `/\host` stays a harmless path on this origin, never another host.
  await expect(hostile.getByRole("link", { name: "a backslash link" })).toHaveAttribute("href", "/%5Cevil.example");
  await expect(hostile.getByText("raw block html")).toHaveCount(0);   // raw HTML blocks are skipped entirely
  // The 60-node spec exceeds the 50-node limit: shown as code text, never drawn.
  await expect(hostile.locator("svg")).toHaveCount(0);
  await expect(hostile.locator("[data-code-block=graph]")).toContainText('"id":"n59"');
  // The unclosed fence is still shown, as plain unhighlighted code.
  const unfinished = hostile.locator("[data-code-block=python]");
  // Exactly the arriving code: nothing that closes earlier Markdown (an unclosed **) may be appended into it.
  await expect(unfinished.locator("pre")).toHaveText("def unfinished(:");
  await expect(unfinished.locator("pre")).not.toHaveAttribute("data-highlighted", "true");
});

test("tables align with classes, code highlights and copies, diagrams draw and citations link", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await openGallery(page);
  const comparison = sample(page, "comparison");
  const table = comparison.getByRole("table");
  await expect(table.getByRole("columnheader")).toHaveText(["Setting", "Default", "Range"]);
  const classes = await table.locator("tr").evaluateAll((rows) => rows.map((row) => Array.from(row.children, (cell) =>
    ["text-left", "text-center", "text-right"].find((c) => cell.classList.contains(c)) ?? "none")));
  expect(classes).toEqual(Array(4).fill(["text-left", "text-center", "text-right"]));

  const code = sample(page, "code");
  const python = code.locator("[data-code-block=python]");
  await expect(python.getByText("python", { exact: true })).toBeVisible();
  await expect(python.locator("pre")).toHaveAttribute("data-highlighted", "true");
  await expect(python.locator(".hljs-string").first()).toBeVisible();
  await expect(code.locator("[data-code-block=typescript] .hljs-keyword").first()).toBeVisible();
  await python.getByRole("button", { name: "Copy python code" }).click();
  await expect(python.getByRole("button", { name: "Copied python code" })).toBeVisible();
  // The Windows clipboard hands text back with CRLF line ends.
  expect((await page.evaluate(() => navigator.clipboard.readText())).replace(/\r\n/g, "\n")).toBe(
    'cache = TinyCache(limit=40)  # invented example\ncache.put("alpha", 1)\nprint(cache.get("alpha"))');

  const diagrams = sample(page, "diagrams");
  const flow = diagrams.locator("[data-diagram=flow] svg");
  await expect(flow).toHaveAttribute("role", "img");
  await expect(flow).toHaveAttribute("aria-label", /Question, Search saved items, Read pages, Write report/);
  await expect(flow.locator("[data-node] rect")).toHaveCount(4);
  await expect(flow.getByText("top 5")).toBeVisible();
  const sequence = diagrams.locator("[data-diagram=sequence] svg");
  await expect(sequence.locator("[data-node] rect")).toHaveCount(3);
  await expect(sequence).toHaveAttribute("aria-label", /Messages: You to App \(ask\);/);
  await expect(sequence).toHaveAttribute("aria-label", /App to Model \(question and context\); Model to App \(answer\); App to App \(check citations\); App to You \(show answer\)\.$/);
  // Long labels wrap onto several lines; short ones are drawn whole.
  for (const label of ["ask", "answer", "show answer"]) await expect(sequence.getByText(label, { exact: true })).toBeVisible();

  const internal = comparison.locator("[data-citation=L1]");
  await expect(internal).toHaveAttribute("href", "/items/invented-cache-post");
  await expect(internal).toHaveAttribute("title", "Invented post: a tiny cache");
  await expect(comparison.locator("[data-citation=L2]")).toHaveAttribute("href", "/github/invented-repo");
  const external = comparison.locator("[data-citation=S2]");
  await expect(external).toHaveAttribute("href", "https://example.com/invented-evidence");
  await expect(external).toHaveAttribute("rel", "noopener noreferrer");
  await expect(external).toHaveAttribute("target", "_blank");
  // Unknown labels and a citation whose link is unsafe stay literal text.
  await expect(comparison.locator("[data-citation]")).toHaveCount(3);
  await expect(comparison.getByText("[L9]")).toBeVisible();
  await expect(comparison.getByText("[L3]")).toBeVisible();
  await expect(comparison.getByRole("link", { name: "external link (opens in a new tab)" })).toHaveAttribute("rel", "noopener noreferrer");

  await internal.click();
  await expect(page).toHaveURL(/\/items\/invented-cache-post$/);
});

test("the gallery has no axe violations and no page-level horizontal scroll at 320 and 360 px", async ({ page }, info) => {
  await openGallery(page);
  expect(await axeViolations(page)).toEqual([]);
  test.skip(info.project.name !== "mobile-360", "width checks run on the phone project");
  for (const width of [360, 320]) {
    await page.setViewportSize({ width, height: 800 });
    await openGallery(page);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `page width at ${width}`).toBeLessThanOrEqual(width);
    // Wide tables, code and diagrams scroll inside their own box; that box stays within the viewport.
    const outside = await page.evaluate((w) => Array.from(document.querySelectorAll<HTMLElement>("[data-rich-text] *"))
      .filter((el) => {
        const rect = el.getBoundingClientRect();
        if (!rect.width || rect.right <= w + 0.5) return false;
        for (let up = el.parentElement; up; up = up.parentElement) if (getComputedStyle(up).overflowX === "auto") return false;
        return true;
      }).map((el) => el.tagName), width);
    expect(outside, `elements beyond ${width} px outside a scroll box`).toEqual([]);
  }
});
