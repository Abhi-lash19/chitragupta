// Phase 3 M4 "My memory" in mock mode (UI evidence only). Settings are independent; turning extraction off
// keeps stored memories; clearing is a separate typed confirmation; stale inferences are visibly unused.
import type { Page } from "@playwright/test";
import { expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "memory flows run at 360 and 1024 px");
});

const entry = (page: Page, text: string) => page.locator("li[data-memory-state]").filter({ hasText: text });
const settings = (page: Page) => page.getByRole("region", { name: "Memory settings" });

test("each memory shows provenance, support, state and whether it is used; stale inferences are unused", async ({ page }) => {
  await page.goto("/memory");
  await ready(page, "ready");
  await expect(page.locator("li[data-memory-state]")).toHaveCount(4);
  await expect(page.getByRole("status").filter({ hasText: "4 memories · 2 of at most 100 inferred kept." })).toBeVisible();
  const inferred = entry(page, "Prefers short code examples.");
  await expect(inferred).toContainText("Inferred from your tutor activity, not a confirmed fact · based on 3 activities");
  await expect(inferred.getByTestId("memory-usage")).toHaveText("May be used in answers and shared with the provider in your learning policy.");
  const stale = entry(page, "Interested in an earlier synthetic topic.");
  await expect(stale.getByText("Stale: not used")).toBeVisible();
  await expect(stale.getByTestId("memory-usage")).toHaveText("Not used: no new supporting activity for 90 days.");
  await expect(entry(page, "Reviews saved posts every week.").getByTestId("memory-usage")).toHaveText("Not used: you turned it off.");
  await expect(page.getByText(/confiden/i)).toHaveCount(0);
});

test("confirm, edit in your own words, turn off and on, and reject with confirmation", async ({ page }) => {
  await page.goto("/memory");
  await ready(page, "ready");
  const inferred = page.locator("li[data-memory-state]").first();   // stable while its text is being edited
  await expect(inferred).toContainText("Prefers short code examples.");
  await inferred.getByRole("button", { name: "Confirm" }).click();
  await expect(inferred.getByText("Confirmed by you")).toBeVisible();
  await inferred.getByRole("button", { name: "Edit" }).click();
  await inferred.getByRole("textbox", { name: "Your wording" }).fill("Prefers very short Python examples.");
  await inferred.getByRole("button", { name: "Save", exact: true }).click();
  const edited = entry(page, "Prefers very short Python examples.");
  await expect(edited).toContainText("Worded by you");
  await edited.getByRole("button", { name: "Turn off" }).click();
  await expect(edited.getByTestId("memory-usage")).toHaveText("Not used: you turned it off.");
  await edited.getByRole("button", { name: "Turn on" }).click();
  await expect(edited.getByText("Confirmed by you")).toBeVisible();

  const stale = entry(page, "Interested in an earlier synthetic topic.");
  await stale.getByRole("button", { name: "Reject…" }).click();
  const dialog = page.getByRole("dialog", { name: "Reject this memory?" });
  await dialog.getByRole("button", { name: "Keep it" }).click();
  await expect(stale).toHaveCount(1);
  await stale.getByRole("button", { name: "Reject…" }).click();
  await dialog.getByRole("button", { name: "Reject memory" }).click();
  await expect(stale).toHaveCount(0);
  await expect(page.getByText("Rejected. It was deleted and will not be suggested again from the same activity.")).toBeVisible();
});

test("turning extraction off keeps memories; turning use off marks them unused; settings are independent", async ({ page }) => {
  await page.goto("/memory");
  await ready(page, "ready");
  await settings(page).getByRole("checkbox", { name: "Suggest memories automatically" }).uncheck();
  await expect(settings(page).getByTestId("memory-extraction-state")).toHaveText(/^No new memories are suggested/);
  await settings(page).getByRole("button", { name: "Save settings" }).click();
  await expect(settings(page).getByText("Settings saved. Existing memories are kept; clearing them is separate.")).toBeVisible();
  await expect(page.locator("li[data-memory-state]")).toHaveCount(4);
  await expect(settings(page).getByRole("checkbox", { name: "Use memories in answers" })).toBeChecked();

  await settings(page).getByRole("checkbox", { name: "Use memories in answers" }).uncheck();
  await settings(page).getByRole("button", { name: "Save settings" }).click();
  await expect(entry(page, "Prefers short code examples.").getByTestId("memory-usage")).toHaveText("Not used: using memories in answers is off.");
});

test("clearing needs the exact phrase, deletes every memory and keeps settings saveable", async ({ page }) => {
  await page.goto("/memory");
  await ready(page, "ready");
  await page.getByRole("button", { name: "Clear memory…" }).click();
  const dialog = page.getByRole("dialog", { name: "Clear all memory?" });
  const field = dialog.getByRole("textbox", { name: /to confirm/ });
  await expect(field).toBeFocused();
  await field.fill("clear my memor");
  await expect(dialog.getByRole("button", { name: "Clear memory" })).toBeDisabled();
  await field.fill("clear my memory");
  await dialog.getByRole("button", { name: "Clear memory" }).click();
  await expect(page.getByText("No memories are stored.")).toBeVisible();
  await expect(page.getByText("Your memory was cleared.", { exact: false })).toBeVisible();
  await settings(page).getByRole("checkbox", { name: "Share memories with the provider" }).uncheck();
  await settings(page).getByRole("button", { name: "Save settings" }).click();
  await expect(settings(page).getByText("Settings saved.")).toBeVisible();
});

test("with memory never enabled, every setting is off and nothing is stored", async ({ page }) => {
  await page.goto("/memory?scenario=memory-off");
  await ready(page, "empty");
  for (const box of await settings(page).getByRole("checkbox").all()) await expect(box).not.toBeChecked();
  await expect(page.getByText("No memories are stored.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Clear memory…" })).toBeDisabled();
});
