// S5 Connections on an item page in mock mode (UI evidence only). Reading is free and never names a relationship;
// typing and explaining are owner actions whose labels are shown as model judgements; failures name their code.
import type { Page } from "@playwright/test";
import { ITEMS, axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "connection flows run at 360 and 1024 px");
});

const card = (page: Page) => page.getByTestId("item-connections");
const rows = (page: Page) => card(page).getByRole("list", { name: "Connected items" }).locator(":scope > li");

test("connections read for free, then are typed and explained as model judgements", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=ai-ready`);
  await ready(page, "ready");
  await expect(rows(page)).toHaveCount(4);
  await expect(rows(page).first().getByTestId("connection-reasons")).toContainText("similar in meaning");
  await expect(rows(page).first().getByTestId("connection-reasons")).toContainText("(83%)");
  await expect(card(page).locator("[data-relation=none]")).toHaveCount(4);   // no relationship until typed
  await expect(card(page).getByText(/model judgement ·/)).toHaveCount(0);

  await card(page).getByRole("button", { name: "Type these connections" }).click();
  await expect(card(page).getByText("Connections typed. The labels are model judgements.")).toBeVisible();
  await expect(rows(page).first().getByText("builds on · model judgement · 72%")).toBeVisible();
  await expect(rows(page).nth(3).getByText("not meaningfully related · model judgement · 93%")).toBeVisible();

  await rows(page).nth(1).getByRole("button", { name: /^Explain how this relates to / }).click();
  await expect(rows(page).nth(1).getByTestId("connection-explanation")).toContainText("Sarvam (generated): Invented mock explanation");
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);

  await rows(page).first().getByRole("link").click();
  await expect(page).toHaveURL(/\/items\/[0-9a-f]{32}$/);
});

test("typing and explaining fail visibly: Sarvam off, or the provider failing (HTTP 502)", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  await expect(rows(page)).toHaveCount(4);
  await card(page).getByRole("button", { name: "Type these connections" }).click();
  await expect(card(page).getByText("Sarvam is turned off on this server. Start it with Learn enabled. (learn_disabled)")).toBeVisible();
  await expect(card(page).getByText(/model judgement ·/)).toHaveCount(0);

  await page.goto(`/items/${ITEMS.typical}?scenario=ai-failing`);
  await ready(page, "ready");
  await rows(page).first().getByRole("button", { name: /^Explain how this relates to / }).click();
  await expect(card(page).getByText("Sarvam failed while doing this. Anything it charged is recorded in the allowance. Try again later. (ai_provider_failed)")).toBeVisible();
  await expect(card(page).getByTestId("connection-explanation")).toHaveCount(0);
});
