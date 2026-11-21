// Knowledge (D-78) against the real stack: the server builds the knowledge graph from the imported synthetic posts in
// the background (no provider: concepts come from matching the saved text). The page draws under the production CSP,
// a concept's mentions are linked exact quotes, and a confirmed connection persists across a reload.
import { axeViolations, expect, ready, test } from "./support";

test("Knowledge: concepts with exact quotes, the graph under the real CSP, and connection feedback that persists", async ({ page }) => {
  test.setTimeout(240_000);
  await expect.poll(async () => (await (await page.request.get("/api/v1/knowledge")).json()).concept_count as number,
    { timeout: 180_000, intervals: [2_000] }).toBeGreaterThan(0);
  await page.goto("/knowledge");
  await ready(page, "ready");
  // v2 (D-81): the graph is the default view, drawn under the real CSP, with its stats on the canvas.
  await expect(page.getByRole("tab", { name: "Graph" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("source-neighborhood-graph")).toHaveAttribute("data-graph-state", "ready");
  expect(await page.getByTestId("source-neighborhood-graph").locator("canvas").count()).toBeGreaterThan(0);
  await page.getByRole("tab", { name: "Concepts" }).click();
  const concepts = page.getByTestId("concepts");
  await concepts.getByRole("list", { name: "Concepts", exact: true }).locator(":scope > li").first().getByRole("button").first().click();
  const mentions = page.getByTestId("concept-detail").getByRole("list", { name: /^Mentions of / });
  await expect(mentions.locator("blockquote").first()).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await mentions.getByRole("link").first().click();
  await ready(page, "ready");
  await page.getByRole("tab", { name: "Connections" }).click();   // v2 (D-81): an item view
  const rows = page.getByTestId("item-connections").getByRole("list", { name: "Connected items" }).locator(":scope > li");
  await expect(rows.first()).toBeVisible({ timeout: 30_000 });
  const title = (await rows.first().getByRole("link").innerText()).trim();
  await rows.first().getByRole("button", { name: `Confirm the connection to ${title}` }).click();
  await expect(page.getByTestId("item-connections").getByText("Confirmed. This connection is kept and used.")).toBeVisible();

  await page.reload();
  await ready(page, "ready");
  await page.getByRole("tab", { name: "Connections" }).click();
  const confirmed = page.getByTestId("item-connections").locator("li[data-feedback=confirmed]").filter({ hasText: title });
  await expect(confirmed).toBeVisible({ timeout: 30_000 });
  await expect(confirmed.getByText("Confirmed by you")).toBeVisible();
});
