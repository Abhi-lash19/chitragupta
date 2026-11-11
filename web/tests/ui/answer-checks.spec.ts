// D-78 on Learn and Ask answers in mock mode (UI evidence only; the backend is covered by tests/test_ask.py and
// tests/test_learn_context.py): a context entry brought in by a knowledge-graph link says so, and a complete answer
// shows Prism's citation check per cited sentence, apart from the answer text and labelled a model judgement.
import type { Page } from "@playwright/test";
import { ITEMS, axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "answer checks run at 360 and 1024 px");
});

const learnAnswers = (page: Page) => page.getByRole("region", { name: "Learn", exact: true }).locator("li[data-role=assistant]");
const askAnswers = (page: Page) => page.getByRole("list", { name: "Ask conversation", exact: true }).locator("li[data-role=assistant]");

test("Learn: the linked context chip names its link, and the citation check sits apart from the answer", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=ai-ready#learn`);
  await ready(page, "ready");
  await page.getByRole("region", { name: "Learn", exact: true }).getByRole("button", { name: "Explain this post simply" }).click();
  const answer = learnAnswers(page).first();
  await expect(answer).toHaveAttribute("data-state", "complete");
  await expect(answer.getByTestId("context-via")).toHaveText("L1 · linked: same idea (model judgement)");
  const checks = answer.getByTestId("citation-checks");
  await expect(checks.locator("summary")).toHaveText("Citation check: 1 supported (model judgement)");
  await expect(checks).not.toHaveAttribute("open", "");
  // Targets are judged with the conversation pinned to its newest content (opening the check scrolls the list).
  expect(await targetOffenders(page)).toEqual([]);
  await checks.locator("summary").click();
  const row = checks.getByRole("list", { name: "Checked sentences" }).locator(":scope > li");
  await expect(row).toHaveCount(1);
  await expect(row.first()).toHaveAttribute("data-verdict", "supported");
  await expect(row.first()).toContainText("Supported by L1");
  await expect(row.first()).toContainText("86% confidence");
  await expect(row.first()).toContainText("Answer sentence: Another saved post makes the same point.");
  await expect(checks).toContainText("A model judgement, not proof.");
  expect(await axeViolations(page)).toEqual([]);
});

test("Ask: each cited sentence gets its own verdict; a general answer has no context and no check", async ({ page }) => {
  await page.goto("/ask?scenario=ai-ready");
  await ready(page, "ready");
  await page.getByRole("textbox", { name: "Your question" }).fill("What have I saved about caching?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  const answer = askAnswers(page).first();
  await expect(answer).toHaveAttribute("data-state", "complete");
  await expect(answer.getByTestId("context-via")).toHaveText("L2 · linked: builds on (you)");
  const checks = answer.getByTestId("citation-checks");
  await expect(checks.locator("summary")).toHaveText("Citation check: 1 supported · 1 unclear (model judgement)");
  await checks.locator("summary").click();
  await expect(checks.locator("[data-verdict]")).toHaveText([/Supported by L1/, /Unclear: L2 does not say/]);

  await page.getByRole("textbox", { name: "Your question" }).fill("How do I bake sourdough bread?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await askAnswers(page).nth(1).getByRole("button", { name: "Answer from general knowledge" }).click();
  await expect(askAnswers(page).nth(2)).toHaveAttribute("data-state", "complete");
  await expect(askAnswers(page).nth(2).getByTestId("citation-checks")).toHaveCount(0);
  await expect(askAnswers(page).nth(2).getByTestId("context-via")).toHaveCount(0);
});
