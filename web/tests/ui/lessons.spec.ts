// Phase 3 M3 lessons, versions, progress and tutor in mock mode (UI evidence only; backend evidence lives in
// the Python suites and the integrated run). Every generated version and tutor answer here is visibly fake.
import type { Page } from "@playwright/test";
import { hexId } from "../../src/mocks/mock-knowledge";
import { DATA, FROZEN_NOW, ITEMS, expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "lesson flows run at 360 and 1024 px");
});

const SEEDED = `/lessons/${hexId("lesson", "seed-1")}`;
const CHANGED = `/lessons/${hexId("lesson", "seed-2")}`;
const conversation = (page: Page) => page.getByRole("list", { name: "Conversation" }).locator(":scope > li");

test("Teach me on a topic: sources are chosen explicitly, at most eight, and the new lesson waits honestly", async ({ page }) => {
  await page.goto(`/topics/${hexId("topic", "databases")}`);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Teach me from this topic…" }).click();
  const dialog = page.getByRole("dialog", { name: "Teach me" });
  await expect(dialog.getByTestId("source-count")).toHaveText("0 of 8 selected");
  await expect(dialog.getByText("Only the sources you tick are used: the AI cannot add others.", { exact: false })).toBeVisible();
  const boxes = dialog.getByRole("checkbox");
  expect(await boxes.count()).toBeGreaterThan(8);
  for (let i = 0; i < 8; i++) await boxes.nth(i).check();
  await expect(dialog.getByTestId("source-count")).toHaveText("8 of 8 selected. Untick one to choose another.");
  await expect(boxes.nth(8)).toBeDisabled();
  for (let i = 2; i < 8; i++) await boxes.nth(i).uncheck();
  await expect(dialog.getByTestId("source-count")).toHaveText("2 of 8 selected");
  await dialog.getByRole("textbox", { name: "What do you want to learn?" }).fill("How these synthetic posts describe databases.");
  await dialog.getByRole("button", { name: "Create lesson" }).click();
  await expect(page).toHaveURL(/\/lessons\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  await expect(page.getByRole("heading", { level: 1, name: "Learn: databases" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Selected sources" }).getByRole("link")).toHaveCount(2);
  await expect(page.getByTestId("lesson-pending")).toContainText("No version yet.");
  await expect(page.getByText("Fake test output")).toHaveCount(0);
});

test("Teach me on an item preselects only that item, and without a policy nothing is created", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}?scenario=learning-off`);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Teach me from this item…" }).click();
  const dialog = page.getByRole("dialog", { name: "Teach me" });
  await expect(dialog.getByTestId("source-count")).toHaveText("1 of 8 selected");
  await dialog.getByRole("textbox", { name: "What do you want to learn?" }).fill("The main idea.");
  await dialog.getByRole("button", { name: "Create lesson" }).click();
  await expect(dialog.getByText("Nothing was created: lessons need an active learning policy.", { exact: false })).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/items/${ITEMS.typical}`));
});

test("the reader labels sections, keeps older versions readable, cites exact passages and marks progress explicitly", async ({ page }) => {
  await page.goto("/lessons");
  await ready(page, "ready");
  await page.getByRole("link", { name: /Synthetic lesson: reading one saved post/ }).click();
  await ready(page, "ready");
  const content = page.getByRole("region", { name: /^Version / });
  await expect(content).toHaveAttribute("data-version", "2");
  await expect(content.getByText("Your edit", { exact: true })).toBeVisible();
  for (const label of await content.locator("[data-section-label]").evaluateAll((els) => els.map((e) => e.getAttribute("data-section-label"))))
    expect(label).toBe("user_interpretation");
  await expect(content.getByRole("link", { name: "Resume at section 2: Why it matters to me" })).toBeVisible();
  await expect(content.getByRole("combobox", { name: "Your progress on section 1" })).toHaveValue("completed");

  await content.getByRole("combobox", { name: "Your progress on section 3" }).selectOption("completed");
  await expect(content.getByText("Section 3 marked “Completed (marked by you)”.")).toBeVisible();
  await expect(content.getByRole("combobox", { name: "Your progress on section 3" })).toHaveValue("completed");

  await content.getByRole("combobox", { name: "Show version" }).selectOption({ label: "Version 1 · generated · fake test output" });
  await expect(content).toHaveAttribute("data-version", "1");
  await expect(content.getByText("Older version", { exact: true })).toBeVisible();
  await expect(content.getByText("Made by the offline fake provider for testing. It is not a real lesson.")).toBeVisible();
  await expect(content.locator("[data-section-label=source_supported]")).toHaveCount(1);
  await expect(content.locator("[data-section-label=explanatory]")).toHaveCount(3);
  // Progress is per version: version 1 has only "opened" on section 1, nothing mapped from version 2.
  await expect(content.getByRole("combobox", { name: "Your progress on section 1" })).toHaveValue("opened");
  await expect(content.getByRole("combobox", { name: "Your progress on section 2" })).toHaveValue("");
  await content.getByRole("combobox", { name: "Your progress on section 2" }).selectOption("in_progress");
  await expect(content).toHaveAttribute("data-version", "1");
  await expect(content.getByRole("combobox", { name: "Your progress on section 2" })).toHaveValue("in_progress");

  await content.getByRole("button", { name: "Show citation 1 for section 1" }).click();
  const cited = page.getByRole("dialog", { name: "Cited passage" });
  const mark = await cited.locator("mark").innerText();
  const source = DATA.items.find((e) => e.detail.text.startsWith(mark) && e.detail.text.length > 80);
  expect(source, "the highlight is the start of the selected source").toBeTruthy();
  await page.keyboard.press("Escape");
  await expect(cited).toBeHidden();

  await content.getByRole("button", { name: "Show current version" }).click();
  await expect(content).toHaveAttribute("data-version", "2");
});

test("editing appends a user version, regeneration only queues, and a spending cap is reported", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  const content = page.getByRole("region", { name: /^Version / });
  await content.getByRole("button", { name: "Edit as a new version…" }).click();
  const edit = page.getByRole("dialog", { name: "Edit as a new version" });
  await edit.getByRole("textbox", { name: "Title" }).first().fill("My clearer overview");
  await edit.getByRole("button", { name: "Save as new version" }).click();
  await expect(edit).toBeHidden();
  await expect(content).toHaveAttribute("data-version", "3");
  await expect(content.getByText("Saved as version 3, labelled as your interpretation. Earlier versions are kept.")).toBeVisible();
  await expect(content.getByRole("heading", { level: 3, name: "My clearer overview" })).toBeVisible();
  await expect(content.getByRole("combobox", { name: "Show version" }).locator("option")).toHaveCount(3);

  await content.getByRole("button", { name: "Regenerate lesson" }).click();
  await expect(content.getByText(/^New version: Queued\. .*a generated version never replaces your edit\.$/)).toBeVisible();
  await expect(content).toHaveAttribute("data-version", "3");

  await page.goto(`${SEEDED}?scenario=lesson-budget`);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Regenerate lesson" }).click();
  await expect(page.getByText(/^New version: Paused: a spending cap was reached\./)).toBeVisible();
});

test("a changed source is marked on the lesson and its versions", async ({ page }) => {
  await page.goto(CHANGED);
  await ready(page, "ready");
  await expect(page.getByRole("region", { name: "Selected sources" }).getByText("Changed since selected")).toBeVisible();
  const content = page.getByRole("region", { name: /^Version / });
  await expect(content.getByText("Sources changed", { exact: true })).toBeVisible();
  await expect(content.getByText("A selected source changed after this version was made.", { exact: false })).toBeVisible();
});

test("tutor: explicit actions, labelled fake answers, edit, delete one question and clear with confirmation", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  const tutor = page.getByRole("region", { name: "Tutor" });
  await expect(conversation(page)).toHaveCount(4);
  await expect(tutor.locator("[data-role=assistant]").getByText("Fake test output")).toHaveCount(2);

  await tutor.getByRole("button", { name: "Ask" }).click();
  await expect(tutor.getByText("Type a question first.")).toBeVisible();
  await tutor.getByRole("textbox", { name: "Your question" }).fill("What does section 2 mean?");
  await tutor.getByRole("button", { name: "Ask" }).click();
  await expect(tutor.getByText("Sent. Queued. It is made only while the learning worker is running.")).toBeVisible();
  await expect(conversation(page)).toHaveCount(5);
  await expect(conversation(page).last().getByTestId("turn-state")).toHaveText("Queued. It is made only while the learning worker is running.");
  await tutor.getByRole("button", { name: "Show example" }).click();
  await expect(conversation(page).last()).toContainText("Show an example from this lesson.");
  await expect(conversation(page).last()).toContainText("Show example");

  await tutor.getByRole("button", { name: "Edit question 1" }).click();
  await tutor.getByRole("textbox", { name: "Edit question 1" }).fill("What is the single main point?");
  await tutor.getByRole("button", { name: "Save edit" }).click();
  await expect(tutor.getByText(/^Edited\. Your edited question replaces the original and its answer\./)).toBeVisible();
  await expect(tutor.locator("[data-role=assistant]")).toHaveCount(1);
  await expect(tutor.getByText("What is the main point of this post?")).toHaveCount(0);
  await expect(tutor.getByText("What is the single main point?")).toBeVisible();

  const before = await conversation(page).count();
  await tutor.getByRole("button", { name: "Delete question 1" }).click();
  const remove = page.getByRole("dialog", { name: "Delete this question?" });
  await remove.getByRole("button", { name: "Keep it" }).click();
  await expect(conversation(page)).toHaveCount(before);
  await tutor.getByRole("button", { name: "Delete question 1" }).click();
  await remove.getByRole("button", { name: "Delete question" }).click();
  await expect(tutor.getByText("Question 1 and its answers were deleted.")).toBeVisible();
  await expect(conversation(page)).toHaveCount(before - 2);   // the question and its fake answer

  await tutor.getByRole("button", { name: "Clear history…" }).click();
  await page.getByRole("dialog", { name: "Clear the tutor history?" }).getByRole("button", { name: "Clear history" }).click();
  await expect(tutor.getByText("No questions yet.")).toBeVisible();
  await expect(page.getByRole("region", { name: /^Version / })).toHaveAttribute("data-version", "2");   // the lesson is kept
});

test("a lost tutor response is retried with the same turn key and never duplicated", async ({ page }) => {
  await page.goto(`${SEEDED}?scenario=lesson-flaky`);
  await ready(page, "ready");
  const tutor = page.getByRole("region", { name: "Tutor" });
  await tutor.getByRole("textbox", { name: "Your question" }).fill("A question whose reply is lost");
  await tutor.getByRole("button", { name: "Ask" }).click();
  await expect(tutor.getByText("We could not confirm whether this was sent. Send it again: it will not be duplicated.")).toBeVisible();
  await expect(tutor.getByRole("textbox", { name: "Your question" })).toHaveValue("A question whose reply is lost");
  await tutor.getByRole("button", { name: "Ask" }).click();
  await expect(tutor.getByText(/^Sent\./)).toBeVisible();
  await expect(tutor.getByText("A question whose reply is lost", { exact: true })).toHaveCount(1);
});

test("with a worker running, a queued answer arrives through bounded polling", async ({ page }) => {
  await page.goto(`${SEEDED}?scenario=learning-active`);
  await ready(page, "ready");
  await page.clock.pauseAt(new Date(FROZEN_NOW.getTime() + 1_000));
  const tutor = page.getByRole("region", { name: "Tutor" });
  await tutor.getByRole("textbox", { name: "Your question" }).fill("Answer me please");
  await tutor.getByRole("button", { name: "Ask" }).click();
  await expect(tutor).toHaveAttribute("data-polling", "live");
  await page.clock.runFor(5_000);
  await expect(tutor.locator("[data-role=assistant]")).toHaveCount(3);
  await expect(tutor.locator("[data-role=assistant]").last()).toContainText("Fake tutor answer (offline test output) to: “Answer me please”");
  await expect(tutor).toHaveAttribute("data-polling", "off");
});

test("deleting a lesson asks first and leaves the lessons list without it", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Delete lesson…" }).click();
  await page.getByRole("dialog", { name: "Delete this lesson?" }).getByRole("button", { name: "Delete lesson" }).click();
  await ready(page, "deleted");
  await expect(page.getByRole("heading", { name: "Lesson deleted" })).toBeVisible();
  await page.getByRole("link", { name: "Back to lessons" }).click();
  await ready(page, "ready");
  await expect(page.getByRole("link", { name: /Synthetic lesson: reading one saved post/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Synthetic lesson: a post that changed/ })).toHaveCount(1);
});
