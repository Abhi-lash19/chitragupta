// Phase 3 M7 plans, brainstorms and connections in mock mode (UI evidence only). Steps are tracked, never
// performed; every change carries the version shown; brainstorms are visibly speculative and use only ticked
// items; model drafts are labelled and a stale adoption is refused without overwriting.
import type { Page } from "@playwright/test";
import { hexId } from "../../src/mocks/mock-knowledge";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "plan flows run at 360 and 1024 px");
});

const PLAN = `/plans/${hexId("plan", "seed-1")}`;
const BRAINSTORM = `/brainstorms/${hexId("brainstorm", "seed-1")}`;
const steps = (page: Page) => page.getByRole("list", { name: "Plan steps" }).locator(":scope > li");
const versions = (page: Page) => page.getByRole("list", { name: "Plan versions" }).locator(":scope > li");
const drafts = (page: Page) => page.getByTestId("drafts-panel").getByRole("list", { name: "Drafts" }).locator(":scope > li");
// Anything that would act on a step for the person. Tracking controls (status, edit, pause) never match.
const PERFORM = /perform|execute|run step|start step|do (it|step)|automate|send/i;

test("a new plan is written by the person and its steps are only tracked", async ({ page }) => {
  await page.goto("/plans");
  await ready(page, "ready");
  await expect(page.getByRole("list", { name: "Your plans" }).getByRole("link")).toHaveCount(1);
  await page.getByRole("button", { name: "New plan…" }).click();
  const dialog = page.getByRole("dialog", { name: "New plan" });
  await dialog.getByRole("textbox", { name: "Goal" }).fill("Learn caching basics from saved posts");
  await dialog.getByRole("textbox", { name: "Step 1 title" }).fill("Read the posts");
  await dialog.getByRole("button", { name: "Add step" }).click();
  await dialog.getByRole("textbox", { name: "Step 2 title" }).fill("Write a summary");
  await dialog.getByRole("textbox", { name: "Risks (optional)" }).fill("Posts may be outdated");
  await dialog.getByRole("button", { name: "Create plan" }).click();
  await expect(page).toHaveURL(/\/plans\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  await expect(page.getByRole("heading", { level: 1, name: "Learn caching basics from saved posts" })).toBeVisible();
  await expect(steps(page)).toHaveCount(2);
  await expect(page.getByTestId("tracking-only")).toHaveText("Steps are only tracked here. Chitragupta never performs a step or acts on your behalf.");
  await expect(page.getByRole("button", { name: PERFORM })).toHaveCount(0);
  await expect(page.getByRole("link", { name: PERFORM })).toHaveCount(0);

  await page.getByRole("combobox", { name: "Status of step 1" }).selectOption("doing");
  await expect(page.getByText("Step 1 marked “Doing”.")).toBeVisible();
  await expect(steps(page).first()).toHaveAttribute("data-step-status", "doing");
  await expect(versions(page)).toHaveCount(2);
});

test("editing reorders and deletes steps with stable IDs and keeps every version readable", async ({ page }) => {
  await page.goto(PLAN);
  await ready(page, "ready");
  const ids = await steps(page).evaluateAll((els) => els.map((e) => e.getAttribute("data-step-id")));
  expect(ids).toHaveLength(3);
  await page.getByRole("button", { name: "Edit plan…" }).click();
  const edit = page.getByRole("dialog", { name: "Edit plan" });
  await edit.getByRole("button", { name: "Move step 3 up" }).click();
  await edit.getByRole("button", { name: "Remove step 3" }).click();   // the original step 2, now third
  await edit.getByRole("button", { name: "Add step" }).click();
  await edit.getByRole("textbox", { name: "Step 3 title" }).fill("Share what I learned");
  await edit.getByRole("button", { name: "Save as new version" }).click();
  await expect(edit).toBeHidden();
  await expect(page.getByText("Saved as a new version. Earlier versions are kept.")).toBeVisible();
  const after = await steps(page).evaluateAll((els) => els.map((e) => e.getAttribute("data-step-id")));
  expect(after.slice(0, 2)).toEqual([ids[0], ids[2]]);
  expect(after[2]).toMatch(/^[0-9a-f]{32}$/);
  expect(ids).not.toContain(after[2]);
  await expect(steps(page).first()).toHaveAttribute("data-step-status", "done");   // a tracked status survives the edit

  await expect(versions(page)).toHaveCount(3);
  await page.getByRole("button", { name: "View version 1" }).click();
  const old = page.getByRole("dialog", { name: "Plan version 1" });
  await expect(old.getByRole("list", { name: "Steps in this version" }).locator("li")).toHaveCount(3);
  await expect(old.getByText("Your edit", { exact: true })).toBeVisible();
});

test("pause, resume and abandon; an abandoned plan is read-only and asks for no drafts", async ({ page }) => {
  await page.goto(PLAN);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Pause plan" }).click();
  await expect(page.getByText("Paused", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Resume plan" }).click();
  await expect(page.getByText("Active", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Abandon…" }).click();
  await page.getByRole("dialog", { name: "Abandon this plan?" }).getByRole("button", { name: "Abandon plan" }).click();
  await expect(page.getByText("Abandoned. The plan and its history are kept.")).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Status of step 1" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Edit plan…" })).toBeDisabled();
  await expect(page.getByTestId("drafts-panel").getByRole("button", { name: "Ask for a model draft" })).toBeDisabled();
});

test("a model plan draft is labelled and adopted as a new model-attributed version", async ({ page }) => {
  await page.goto(PLAN);
  await ready(page, "ready");
  const draft = drafts(page).first();
  await expect(draft.getByText("Model draft", { exact: true })).toBeVisible();
  await expect(draft.getByText("Fake/offline", { exact: true })).toBeVisible();
  await expect(draft.getByTestId("draft-state")).toContainText("Made. Review the proposal below.");
  await draft.getByRole("button", { name: "Adopt as a new version" }).click();
  await expect(page.getByText("Adopted as a new plan version, attributed to the model.", { exact: false })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Fake draft goal/);
  const newest = versions(page).first();
  await expect(newest.getByText("Model draft", { exact: true })).toBeVisible();
  await expect(newest.getByText("Fake/offline", { exact: true })).toBeVisible();
  await expect(draft.getByText("Adopted", { exact: true })).toBeVisible();
  await expect(draft.getByRole("button", { name: "Adopt as a new version" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: PERFORM })).toHaveCount(0);
});

test("adopting a draft after a change made elsewhere is refused with no overwrite, then retried", async ({ page }) => {
  await page.goto(`${PLAN}?scenario=draft-stale`);
  await ready(page, "ready");
  const draft = drafts(page).first();
  await draft.getByRole("button", { name: "Adopt as a new version" }).click();
  await expect(page.getByText("This changed since you looked — review and retry. Nothing was overwritten.")).toBeVisible();
  // The page re-reads the plan: the other change is shown, the proposal is still only proposed.
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/\(edited elsewhere\)$/);
  await expect(draft).toHaveAttribute("data-proposal-state", "proposed");
  await expect(versions(page).first().getByText("Your edit", { exact: true })).toBeVisible();
  await draft.getByRole("button", { name: "Adopt as a new version" }).click();
  await expect(page.getByText("Adopted as a new plan version, attributed to the model.", { exact: false })).toBeVisible();
  await expect(versions(page)).toHaveCount(4);
});

test("without a learning policy a draft request is refused with its code and nothing is queued", async ({ page }) => {
  await page.goto(`${PLAN}?scenario=learning-off`);
  await ready(page, "ready");
  await page.getByTestId("drafts-panel").getByRole("button", { name: "Ask for a model draft" }).click();
  await expect(page.getByText("Nothing was queued: model drafts need an active learning policy. (policy_required)")).toBeVisible();
  await expect(drafts(page)).toHaveCount(1);
});

test("a brainstorm uses only ticked items, is labelled speculative, and can seed a plan", async ({ page }) => {
  await page.goto("/plans");
  await ready(page, "ready");
  const listed = page.getByRole("list", { name: "Your brainstorms" });          // reachable without a linked plan
  await expect(listed.getByRole("link")).toHaveCount(1);
  await expect(listed.getByText("Speculative")).toBeVisible();
  await page.getByRole("button", { name: "New brainstorm…" }).click();
  const dialog = page.getByRole("dialog", { name: "New brainstorm" });
  await expect(dialog.getByTestId("item-count")).toHaveText("0 of 8 selected");
  await dialog.getByRole("button", { name: "Create brainstorm" }).click();
  await expect(dialog.getByText("Write what you want to brainstorm about.")).toBeVisible();
  await dialog.getByRole("textbox", { name: "What do you want to brainstorm?" }).fill("Ways to use these synthetic posts");
  const boxes = dialog.getByRole("checkbox");
  await expect(boxes.first()).toBeVisible();
  for (let i = 0; i < 8; i++) await boxes.nth(i).check();
  await expect(dialog.getByTestId("item-count")).toHaveText("8 of 8 selected. Untick one to choose another.");
  await expect(boxes.nth(8)).toBeDisabled();
  for (let i = 2; i < 8; i++) await boxes.nth(i).uncheck();
  expect(await axeViolations(page), "axe on the brainstorm selector").toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
  await dialog.getByRole("button", { name: "Create brainstorm" }).click();
  await expect(page).toHaveURL(/\/brainstorms\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  await expect(page.getByText("Speculative", { exact: true })).toBeVisible();
  await expect(page.getByTestId("speculative-note")).toBeVisible();
  await expect(page.getByRole("region", { name: "Saved items you chose" }).getByRole("link")).toHaveCount(2);

  await page.getByRole("button", { name: "Write a new version…" }).click();
  const version = page.getByRole("dialog", { name: "New brainstorm version" });
  await version.getByRole("textbox", { name: "Uses" }).fill("Make a reading list\nCompare two explanations");
  await version.getByRole("button", { name: "Save as new version" }).click();
  await expect(page.getByRole("region", { name: "Ideas, version 1" }).getByText("Compare two explanations")).toBeVisible();

  await page.getByRole("button", { name: "Make a plan from this…" }).click();
  const plan = page.getByRole("dialog", { name: "Plan from this brainstorm" });
  await plan.getByRole("textbox", { name: "Goal" }).fill("Build a reading list");
  await plan.getByRole("textbox", { name: "Step 1 title" }).fill("List the posts");
  await plan.getByRole("button", { name: "Create plan" }).click();
  await expect(page).toHaveURL(/\/plans\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  await expect(page.getByRole("link", { name: "From a brainstorm" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Saved items it refers to" }).getByRole("link")).toHaveCount(2);
});

test("a brainstorm draft is labelled and a stale adoption is refused, then retried", async ({ page }) => {
  await page.goto(`${BRAINSTORM}?scenario=draft-stale`);
  await ready(page, "ready");
  const draft = drafts(page).first();
  await expect(draft.getByText("Model draft", { exact: true })).toBeVisible();
  await expect(draft.getByText("Fake/offline", { exact: true })).toBeVisible();
  await draft.getByRole("button", { name: "Adopt as a new version" }).click();
  await expect(page.getByText("This changed since you looked — review and retry. Nothing was overwritten.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Ideas, version 2" }).getByText("Edited elsewhere.")).toBeVisible();
  await draft.getByRole("button", { name: "Adopt as a new version" }).click();
  const ideas = page.getByRole("region", { name: "Ideas, version 3" });
  await expect(ideas.getByText("Model draft", { exact: true })).toBeVisible();
  await expect(ideas.getByText("Fake/offline", { exact: true })).toBeVisible();
  await expect(page.getByText("Speculative", { exact: true })).toBeVisible();
});

test("connections show only their reasons and can be dismissed", async ({ page }) => {
  await page.goto("/connections");
  await ready(page, "ready");
  const list = page.getByRole("list", { name: "Connections" }).locator(":scope > li");
  await expect(list).toHaveCount(2);
  await expect(page.getByRole("list", { name: "Reasons for connection 1" })).toHaveText("Both are in the topic “databases”");
  await expect(page.getByRole("list", { name: "Reasons for connection 2" }).locator("li")).toHaveText(["Both are by @synthetic_author", "Both are in the topic “learning”"]);
  await page.getByRole("button", { name: "Dismiss connection 1", exact: true }).click();
  await expect(page.getByText("Connection 1 dismissed. The items themselves are unchanged.")).toBeVisible();
  await expect(list).toHaveCount(1);
});
