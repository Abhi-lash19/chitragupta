// S4 Learn with saved context in mock mode (UI evidence only; the backend is covered by tests/test_learn.py). In
// "ai-ready" the mock answers with invented text that cites one other saved item, so chips, the one-tap follow-ups
// and "Research this" can be exercised; refusals keep the question and name the fix.
import type { Page } from "@playwright/test";
import { ITEMS, axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "Learn follow-ups run at 360 and 1024 px");
});

const learn = (page: Page) => page.getByRole("region", { name: "Learn", exact: true });
const answers = (page: Page) => learn(page).locator("li[data-role=assistant]");

test("a complete answer offers follow-ups: simpler, example, a drawn diagram, and Research this", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=ai-ready#learn`);
  await ready(page, "ready");
  await expect(learn(page)).toContainText("A relevance check may also send excerpts of other things you saved (and your notes on them)");
  await expect(learn(page).getByTestId("learn-setup")).toHaveCount(0);
  await learn(page).getByRole("button", { name: "Explain this post simply" }).click();
  await expect(answers(page).first()).toHaveAttribute("data-state", "complete");
  await expect(answers(page).first().locator("[data-citation=L1]")).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);
  const followUps = learn(page).getByRole("group", { name: "Follow-up questions" });
  await expect(followUps.getByRole("button")).toHaveText(["Explain more simply", "Give an example", "Show as a diagram", "Research this"]);
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);

  await followUps.getByRole("button", { name: "Show as a diagram" }).click();
  await expect(answers(page)).toHaveCount(2);
  await expect(answers(page).nth(1)).toHaveAttribute("data-state", "complete");
  await expect(answers(page).nth(1).locator("[data-diagram=flow] svg")).toHaveAttribute("aria-label", /Question, Saved post, Answer/);
  // Only the latest complete answer carries follow-ups.
  await expect(learn(page).getByRole("group", { name: "Follow-up questions" })).toHaveCount(1);
  await expect(answers(page).nth(1).getByRole("group", { name: "Follow-up questions" })).toBeVisible();

  await learn(page).getByRole("button", { name: "Research this" }).click();
  await expect(page).toHaveURL(/\/research\/[0-9a-f]{32}\?investigate=1$/);
  const dialog = page.getByRole("dialog", { name: "Research this question?" });
  await expect(dialog).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Research: Show that as a diagram/);
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(page).toHaveURL(/\/research\/[0-9a-f]{32}$/);
});

test("refusals keep the question and name the fix: a feature limit, then the missing training opt-out", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=ai-failing#learn`);
  await ready(page, "ready");
  const box = learn(page).getByRole("textbox", { name: "Your question" });
  await box.fill("Why does this matter?");
  await box.press("Enter");
  await expect(learn(page).getByRole("status")).toHaveText("Not sent: the spending limit you set for this feature is reached. Change it on the AI spending page.");
  await expect(box).toHaveValue("Why does this matter?");
  await expect(answers(page)).toHaveCount(0);

  await page.goto(`/items/${ITEMS.typical}?scenario=ai-training#learn`);
  await ready(page, "ready");
  await expect(learn(page).getByTestId("learn-setup")).toContainText("SARVAM_TRAINING=opted_out");
  await expect(learn(page).getByRole("group", { name: "Starter questions" })).toHaveCount(0);
});
