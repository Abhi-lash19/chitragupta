// S5 Connections on an item page in mock mode (UI evidence only). Reading is free and never names a relationship;
// typing and explaining are owner actions whose labels are shown as model judgements; failures name their code.
import type { Page } from "@playwright/test";
import { DATA, ITEMS, axeViolations, expect, ready, targetOffenders, test, openOrganize } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "connection flows run at 360 and 1024 px");
});

const card = (page: Page) => page.getByTestId("item-connections");
const rows = (page: Page) => card(page).getByRole("list", { name: "Connected items" }).locator(":scope > li");

test("connections read for free, then are typed and explained as model judgements", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=ai-ready#connections`);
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
  await page.goto(`/items/${ITEMS.typical}#connections`);
  await ready(page, "ready");
  await expect(rows(page)).toHaveCount(4);
  await card(page).getByRole("button", { name: "Type these connections" }).click();
  await expect(card(page).getByText("Sarvam is turned off on this server. Start it with Learn enabled. (learn_disabled)")).toBeVisible();
  await expect(card(page).getByText(/model judgement ·/)).toHaveCount(0);

  await page.goto(`/items/${ITEMS.typical}?scenario=ai-failing#connections`);
  await ready(page, "ready");
  await rows(page).first().getByRole("button", { name: /^Explain how this relates to / }).click();
  await expect(card(page).getByText("Sarvam failed while doing this. Anything it charged is recorded in the allowance. Try again later. (ai_provider_failed)")).toBeVisible();
  await expect(card(page).getByTestId("connection-explanation")).toHaveCount(0);
});

// D-78: the owner's feedback on a connection. Confirm keeps it, Correct relation replaces the model's type (shown as
// set by you), Reject hides it (undoable at once); shared concepts quote both items exactly; doubt is shown.
test("the owner confirms, corrects and rejects connections; shared concepts quote both items", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=ai-ready#connections`);
  await ready(page, "ready");
  await expect(rows(page)).toHaveCount(4);
  await card(page).getByRole("button", { name: "Type these connections" }).click();
  await expect(rows(page).nth(1).getByText("Uncertain", { exact: true })).toBeVisible();   // Prism's confidence is low (64%)

  const first = rows(page).first();
  const firstTitle = (await first.getByRole("link").innerText()).trim();
  await first.getByRole("button", { name: `Confirm the connection to ${firstTitle}` }).click();
  await expect(first).toHaveAttribute("data-feedback", "confirmed");
  await expect(first.getByText("Confirmed by you")).toBeVisible();
  await expect(first.getByText("builds on · model judgement · 72%")).toBeVisible();

  const second = rows(page).nth(1);
  const secondTitle = (await second.getByRole("link").innerText()).trim();
  await second.getByRole("button", { name: `Correct the relation to ${secondTitle}` }).click();
  const form = second.getByRole("form", { name: `Correct the relation to ${secondTitle}` });
  await expect(form.getByRole("combobox", { name: "Relation" }).locator("option")).toHaveText(
    ["Choose a relation", "builds on", "alternative to", "contradicts", "same idea", "uses", "related"]);
  await form.getByRole("combobox", { name: "Relation" }).selectOption("uses");
  await form.getByRole("button", { name: "Save relation" }).click();
  await expect(second).toHaveAttribute("data-origin", "owner");
  await expect(second.getByText("uses · set by you")).toBeVisible();
  await expect(second.getByText("Corrected by you")).toBeVisible();
  await expect(second.getByText("Uncertain", { exact: true })).toHaveCount(0);
  await second.getByRole("button", { name: `Clear your feedback on ${secondTitle}` }).click();
  await expect(second).toHaveAttribute("data-origin", "model");

  const third = rows(page).nth(2);
  const thirdTitle = (await third.getByRole("link").innerText()).trim();
  await third.getByRole("button", { name: `Reject the connection to ${thirdTitle}` }).click();
  await expect(card(page).getByText(`Rejected: “${thirdTitle}” is no longer shown as connected.`)).toBeVisible();
  await expect(rows(page)).toHaveCount(3);
  await card(page).getByRole("button", { name: `Undo rejecting ${thirdTitle}` }).click();
  await expect(rows(page)).toHaveCount(4);

  const shared = card(page).getByTestId("shared-concepts").first();
  await shared.locator("summary").click();
  const quotes = await shared.locator("blockquote").allInnerTexts();
  expect(quotes.length).toBeGreaterThanOrEqual(2);
  const typical = DATA.items.find((e) => e.detail.id === ITEMS.typical)!.detail.text.replace(/\s+/g, " ");
  expect(typical.includes(quotes[0]!.replace(/\s+/g, " ").trim()), "the first quote is this item's exact text").toBe(true);
  await expect(shared.getByText("In this item")).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
});

test("feedback given before the item changed says so", async ({ page }) => {
  await page.goto(`/items/${ITEMS.conflict}#connections`);
  await ready(page, "ready");
  const first = rows(page).first();
  const title = (await first.getByRole("link").innerText()).trim();
  await first.getByRole("button", { name: `Confirm the connection to ${title}` }).click();
  await expect(first.getByText("Confirmed by you")).toBeVisible();
  await expect(first.getByText("Your feedback was given on an older version")).toHaveCount(0);
  await openOrganize(page);
  await page.getByRole("radio", { name: /Revision 3/ }).check();
  await page.getByRole("button", { name: "Show this revision" }).click();
  await expect(page.getByRole("group", { name: "Revisions" }).getByText("Your choice", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Connections" }).click();
  // Any later feedback rereads the list: the earlier confirmation is now marked as given on an older version.
  const second = rows(page).nth(1);
  await second.getByRole("button", { name: /^Confirm the connection to / }).click();
  await expect(rows(page).filter({ hasText: title }).getByText("Your feedback was given on an older version")).toBeVisible();
});
