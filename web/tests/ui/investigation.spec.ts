// S6 "Research this" in mock mode (UI evidence only; the backend is covered by tests/test_research_ai.py). The
// mock investigation advances one step per status read (the page polls every 5 s), so a run takes about 10-15 s.
import type { Page } from "@playwright/test";
import { hexId } from "../../src/mocks/mock-knowledge";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "Research this runs at 360 and 1024 px");
});

const SEEDED = `/research/${hexId("research", "seed-1")}`;
const card = (page: Page) => page.getByTestId("investigation");
const RUN = { timeout: 30_000 };

async function openDialog(page: Page, scenario: string) {
  await page.goto(`${SEEDED}?scenario=${scenario}`);
  await ready(page, "ready");
  await card(page).getByRole("button", { name: "Research this…" }).click();
  return page.getByRole("dialog", { name: "Research this question?" });
}

test("one approval runs the investigation; the report shows In short first and keeps technical detail behind Details", async ({ page }) => {
  const dialog = await openDialog(page, "ai-ready");
  for (const [label, value] of [["Searches (0–12)", "6"], ["Pages (1–20)", "12"], ["Rounds (1–3)", "2"], ["₹ cap for this run (optional)", ""]]) {
    await expect(dialog.getByRole("textbox", { name: label })).toHaveValue(value!);
  }
  const disclosure = dialog.getByTestId("investigation-disclosure");
  await expect(disclosure).toContainText("Sharing with Sarvam (India): the question, the saved item it started from, the search queries");
  await expect(disclosure).toContainText("Fetching and saving up to 12 pages");
  await expect(disclosure).toContainText("charging at most ₹1.50");
  expect(await axeViolations(page), "axe on the Research this dialog").toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
  await dialog.getByRole("textbox", { name: "₹ cap for this run (optional)" }).fill("1");
  await expect(disclosure).toContainText("charging at most ₹1.00");
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(dialog).toBeHidden();

  await expect(card(page)).toHaveAttribute("data-investigation-state", "running");
  await expect(card(page).getByRole("button", { name: "Stop" })).toBeVisible();
  await expect(card(page).getByTestId("investigation-progress")).toContainText("2 of 12 pages read", RUN);
  await expect(card(page)).toHaveAttribute("data-investigation-state", "done", RUN);
  await expect(card(page).getByTestId("investigation-stage")).toHaveText("Done: report version 1 is saved below for your review.");
  // The single approval granted sharing the question and saving the report.
  await expect(page.getByRole("region", { name: "Permissions", exact: true }).getByRole("list", { name: "Permission ledger" }).locator("[data-permission-active=true]")).toHaveCount(5);

  const sources = card(page).getByRole("list", { name: "Investigation sources" });
  await expect(sources.locator("[data-source-status=read]")).toHaveCount(2);
  await expect(sources.locator("[data-source-status=failed]")).toHaveCount(1);
  await expect(sources.getByText("Primary source: 78% (model judgement)")).toBeVisible();
  await expect(sources.getByText("arXiv · round 1")).toBeVisible();

  const report = page.getByTestId("report-body");
  await expect(report.getByTestId("report-summary")).toContainText("In short");
  await expect(report.getByTestId("report-summary")).toContainText("Invented mock summary");
  // In short comes before the findings; the sources examined are behind Details, closed.
  const order = await report.evaluate((el) => el.textContent!.indexOf("In short") < el.textContent!.indexOf("Findings"));
  expect(order).toBe(true);
  await expect(report.getByTestId("report-details")).not.toHaveAttribute("open", "");
  await expect(report.getByText("Sources examined")).toBeHidden();
  await report.getByTestId("report-details").getByText("Details", { exact: true }).click();
  await expect(report.getByText("Sources examined")).toBeVisible();
});

test("pausing before writing lets the person exclude a read page, then continue", async ({ page }) => {
  const dialog = await openDialog(page, "ai-ready");
  await dialog.getByRole("checkbox", { name: "Pause before writing so I can review sources" }).check();
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(card(page)).toHaveAttribute("data-investigation-state", "waiting_approval", RUN);
  const review = card(page).getByRole("group", { name: "Review the pages read before the report is written" });
  await expect(review.getByRole("checkbox")).toHaveCount(2);
  await review.getByRole("checkbox", { name: "Invented paper on memoization (mock)" }).uncheck();
  await expect(review.getByTestId("review-count")).toHaveText("1 of 2 pages will be used.");
  expect(await axeViolations(page)).toEqual([]);
  await review.getByRole("button", { name: "Continue: write the report" }).click();
  await expect(card(page)).toHaveAttribute("data-investigation-state", "done", RUN);
  await expect(card(page).getByRole("list", { name: "Investigation sources" }).locator("[data-source-status=excluded]")).toHaveText(/Excluded by you/);
  await expect(page.getByTestId("report-details")).toContainText("Invented survey of caching (mock)");
  await expect(page.getByTestId("report-details")).not.toContainText("Invented paper on memoization (mock)");
});

test("a run that reaches its cap says so; invalid caps and Sarvam turned off refuse before anything starts", async ({ page }) => {
  let dialog = await openDialog(page, "ai-failing");
  await dialog.getByRole("textbox", { name: "Pages (1–20)" }).fill("25");
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(dialog.getByText("Use whole numbers: searches 0–12, pages 1–20, rounds 1–3.")).toBeVisible();
  await dialog.getByRole("textbox", { name: "Pages (1–20)" }).fill("4");
  await dialog.getByRole("textbox", { name: "₹ cap for this run (optional)" }).fill("9");
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(dialog.getByText("The ₹ cap must be between ₹0.05 and ₹1.50 (the research run limit), or empty.")).toBeVisible();
  await dialog.getByRole("textbox", { name: "₹ cap for this run (optional)" }).fill("");
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(card(page)).toHaveAttribute("data-investigation-state", "failed", RUN);
  await expect(card(page).getByTestId("investigation-stage")).toHaveText("It reached the ₹ cap for this run before finishing. What was already read stays as evidence.");
  await expect(card(page).getByRole("button", { name: "Research this again…" })).toBeVisible();

  dialog = await openDialog(page, "default");
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(dialog.getByText("Sarvam is turned off on this server. Start it with Learn enabled. (learn_disabled)")).toBeVisible();
  await expect(card(page)).toHaveAttribute("data-investigation-state", "none");
});

// D-78: with a Tavily key the run also searches the web. The status shows usage, never key details; web results
// are leads only, and only pages that are read become evidence.
test("web search is named where it applies; its results are leads, never evidence", async ({ page }) => {
  let dialog = await openDialog(page, "default");
  await expect(card(page).getByTestId("web-search-status")).toHaveText("Web search is not set up, so only scholarly sources and the saved item's own links are searched.");
  await expect(dialog.getByTestId("investigation-disclosure")).toContainText("Web search is not set up.");
  await expect(dialog.getByTestId("investigation-disclosure")).not.toContainText("Tavily");
  await dialog.getByRole("button", { name: "Cancel" }).click();

  dialog = await openDialog(page, "ai-ready");
  const disclosure = dialog.getByTestId("investigation-disclosure");
  await expect(disclosure).toContainText("and the web through Tavily (United States; the search queries only)");
  await expect(disclosure).toContainText("Web results are leads: their snippets are never used as evidence.");
  await dialog.getByRole("button", { name: "Start research" }).click();
  await expect(card(page)).toHaveAttribute("data-investigation-state", "done", RUN);
  await expect(card(page).getByTestId("web-search-status")).toHaveText(
    "Web search (Tavily) is on: 3 of 40 searches today, 41 of 800 this month. Results are leads; only pages that are read become evidence.");
  const sources = card(page).getByRole("list", { name: "Investigation sources" });
  const web = sources.locator("li").filter({ hasText: "Web search · round 1" });
  await expect(web).toHaveAttribute("data-source-status", "found");
  await expect(web.getByTestId("web-lead")).toHaveText("Web search result: a lead only. Its snippet is not evidence; only a page that is read becomes evidence.");
  await expect(sources.locator("[data-source-status=read]")).toHaveCount(2);
  await card(page).getByText("Details", { exact: true }).click();
  await expect(card(page).getByRole("list", { name: "Searches" })).toContainText("Web search: “cache invalidation trade-offs” · ok · 1 results · round 1");
  await expect(page.getByTestId("report-details")).not.toContainText("Invented web search result (mock)");
});
