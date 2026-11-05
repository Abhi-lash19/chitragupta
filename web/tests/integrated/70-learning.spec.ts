// Phase 3A (M1/M2) against the real loopback FastAPI through the production proxy: honest coverage before and
// after an explicit offline-fake policy, bounded reconcile, manual category authority persisted by the real
// backend (If-Match annotation version), and the dashboard. No worker runs from HTTP and no provider is contacted.
import type { Page } from "@playwright/test";
import { expect, ready, test } from "./support";

async function buckets(page: Page) {
  const number = async (text: string) => Number(text.replace(/[^\d]/g, ""));
  const values: Record<string, number> = {};
  for (const cell of await page.locator("[data-bucket]").all())
    values[(await cell.getAttribute("data-bucket"))!] = await number(await cell.locator("dd").innerText());
  const targets = await number(await page.getByTestId("coverage-targets").innerText());
  expect(Object.values(values).reduce((a, b) => a + b, 0), JSON.stringify(values)).toBe(targets);
  return { targets, values };
}

test("learning coverage, fake policy and bounded queueing use the real backend honestly", async ({ page }) => {
  await page.goto("/learning");
  await ready(page, "paused");
  await expect(page.getByRole("heading", { name: "Learning is paused: no policy" })).toBeVisible();
  const before = await buckets(page);
  expect(before.targets).toBe(620);
  expect(before.values.paused).toBe(620);

  await page.getByRole("button", { name: "Set up a policy…" }).click();
  const dialog = page.getByRole("dialog", { name: "Set up learning" });
  await expect(dialog.getByRole("combobox", { name: "Provider" }).locator("option")).toHaveText(["Fake (offline test output)"]);
  await dialog.getByRole("checkbox", { name: "Share each item's source text with this provider" }).check();
  await dialog.getByRole("checkbox", { name: "Save generated cards" }).check();
  await dialog.getByRole("button", { name: "Save policy" }).click();
  await expect(dialog).toBeHidden();
  await ready(page, "ready");
  await expect(page.getByText("Fake provider.")).toBeVisible();
  expect((await buckets(page)).values.waiting).toBe(620);

  await page.getByRole("button", { name: "Queue unscheduled items" }).click();
  await expect(page.getByText("Queued 200 items. More remain: queue again to continue.")).toBeVisible();
  const queued = await buckets(page);
  expect(queued.values.waiting).toBe(620);           // queued and still-unscheduled items both wait
  const coverage = await (await page.request.get("/api/v1/learning")).json();
  expect(coverage.unscheduled).toBe(420);
});

test("a manual category choice is stored by the real backend and clearing it returns to suggestion mode", async ({ page }) => {
  const list = await (await page.request.get("/api/v1/items?limit=1")).json();
  const id = list.items[0].id as string;
  await page.goto(`/items/${id}`);
  await ready(page, "ready");
  const panel = page.getByRole("region", { name: "Labels" });
  await panel.getByRole("checkbox", { name: "Technology" }).check();
  await panel.getByRole("button", { name: "Save categories" }).click();
  await expect(panel.getByTestId("category-summary")).toContainText("Your choice");

  await page.reload();
  await ready(page, "ready");
  const stored = await (await page.request.get(`/api/v1/items/${id}`)).json();
  expect(stored.labels.categories).toEqual([{ id: "technology", origin: "manual" }]);
  const filtered = await (await page.request.get("/api/v1/items?category=technology&label_origin=manual")).json();
  expect(filtered.items.map((i: { id: string }) => i.id)).toEqual([id]);

  await page.getByRole("region", { name: "Labels" }).getByRole("button", { name: "Use AI suggestions" }).click();
  // No card exists yet (HTTP never runs the worker), so clearing the override honestly leaves no suggestions.
  await expect(page.getByRole("region", { name: "Labels" }).getByTestId("category-summary"))
    .toHaveText("No categories yet. AI suggestions appear after a card is made.");
  expect((await (await page.request.get(`/api/v1/items/${id}`)).json()).labels.categories).toEqual([]);
});

test("Home shows only shelves the real library supports", async ({ page }) => {
  await page.goto("/home");
  await ready(page, "ready");
  const shelves = page.locator("[data-shelf]");
  await expect(shelves.first()).toBeVisible();   // shelves load below the topic map after "ready" (D-72)
  expect(await shelves.count()).toBeGreaterThanOrEqual(1);
  for (const shelf of await shelves.all()) expect(await shelf.locator("a").count()).toBeGreaterThan(0);
});
