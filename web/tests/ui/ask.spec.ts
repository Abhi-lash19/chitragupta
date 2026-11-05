// S5 Ask My Library in mock mode (UI evidence only; the backend is covered by tests/test_ask.py). The mock answers
// with visibly invented text only in the "ai-ready" scenario; by default Sarvam reads as turned off.
import type { Page } from "@playwright/test";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "Ask flows run at 360 and 1024 px");
});

const panel = (page: Page) => page.locator("[data-ask-state]");
const answers = (page: Page) => page.getByRole("list", { name: "Ask conversation", exact: true }).locator("li[data-role=assistant]");

async function ask(page: Page, question: string) {
  await page.getByRole("textbox", { name: "Your question" }).fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
}

test("Ask cites saved items as chips, says honestly when nothing matches, and labels a general answer", async ({ page }) => {
  await page.goto("/ask?scenario=ai-ready");
  await ready(page, "ready");
  await expect(page.getByRole("link", { name: "Ask", exact: true }).first()).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("No conversations yet.")).toBeVisible();

  await ask(page, "What have I saved about caching?");
  await expect(answers(page).first()).toHaveAttribute("data-state", "complete");
  const first = answers(page).first();
  await expect(first).toContainText("How these connect");
  await expect(first.locator("[data-citation=L1]")).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);
  await expect(first.locator("[data-citation=L2]")).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);
  await expect(first.getByText("1 citation removed: named nothing it was given")).toBeVisible();
  await expect(panel(page).getByRole("status")).toHaveText("Answer ready.");
  await expect(page.getByRole("list", { name: "Ask conversations" }).getByRole("button", { name: /^What have I saved about caching\?/ })).toBeVisible();
  await expect(page.getByTestId("ask-budget")).toContainText("₹0.12 of ₹100.00 used · 1 of 400 requests");

  // Nothing saved covers baking: the fixed answer at ₹0, then a general answer only when asked, labelled as such.
  await ask(page, "How do I bake sourdough bread?");
  const noMatch = answers(page).nth(1);
  await expect(noMatch).toContainText("Nothing saved in your library covers this.");
  await expect(noMatch.getByText("Nothing saved matched · ₹0")).toBeVisible();
  await expect(noMatch.locator("[data-citation]")).toHaveCount(0);
  await expect(page.getByTestId("ask-budget")).toContainText("1 of 400 requests");   // no model call
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
  await noMatch.getByRole("button", { name: "Answer from general knowledge" }).click();
  const general = answers(page).nth(2);
  await expect(general).toHaveAttribute("data-state", "complete");
  await expect(general).toHaveAttribute("data-mode", "general");
  await expect(general.getByText("General knowledge, not from your library")).toBeVisible();
  await expect(general).toContainText("In general,");
  await expect(general.locator("[data-citation]")).toHaveCount(0);
  // The general answer re-sent the same question in the same conversation.
  await expect(page.getByRole("list", { name: "Ask conversation", exact: true }).locator("li[data-role=user]"))
    .toHaveText(["What have I saved about caching?", "How do I bake sourdough bread?", "How do I bake sourdough bread?"]);
  await expect(page.getByRole("list", { name: "Ask conversations" }).locator("li")).toHaveCount(1);

  // Deleting the conversation removes it and starts a new question.
  await page.getByRole("button", { name: "Delete conversation: What have I saved about caching?" }).click();
  const dialog = page.getByRole("dialog", { name: "Delete this conversation?" });
  await dialog.getByRole("button", { name: "Delete conversation" }).click();
  await expect(page.getByText("No conversations yet.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "New question" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Ask conversation", exact: true })).toHaveCount(0);
});

test("a long answer can be stopped and continued in place", async ({ page }) => {
  await page.goto("/ask?scenario=ai-ready");
  await ready(page, "ready");
  await ask(page, "Give me a long answer about caching");
  await expect(answers(page).first()).toHaveAttribute("data-state", "streaming");
  await expect(answers(page).first()).toContainText("Invented");   // part of the answer arrived
  await page.getByRole("button", { name: "Stop answer" }).click();
  const answer = answers(page).first();
  await expect(answer).toHaveAttribute("data-state", "interrupted");
  await expect(answer).toContainText("You stopped this answer.");
  await answer.getByRole("button", { name: "Continue" }).click();
  await expect(answer).toHaveAttribute("data-state", "complete");
  await expect(answer).toContainText("The rest of the invented mock answer arrives here.");
  await expect(answers(page)).toHaveCount(1);
});

test("Ask names the missing training opt-out, and refuses honestly when the relevance check fails", async ({ page }) => {
  await page.goto("/ask?scenario=ai-training");
  await ready(page, "ready");
  await expect(page.getByTestId("ask-setup")).toContainText("SARVAM_TRAINING=opted_out");
  await ask(page, "What have I saved about caching?");
  await expect(panel(page).getByRole("status")).toContainText("SARVAM_TRAINING=opted_out");
  await expect(page.getByRole("textbox", { name: "Your question" })).toHaveValue("What have I saved about caching?");
  expect(await axeViolations(page)).toEqual([]);

  await page.goto("/ask?scenario=ai-failing");
  await ready(page, "ready");
  await ask(page, "What have I saved about caching?");
  await expect(panel(page).getByRole("status")).toContainText("the relevance check of your library could not run right now");
  await expect(page.getByRole("list", { name: "Ask conversation", exact: true })).toHaveCount(0);   // nothing is claimed about the library
});
