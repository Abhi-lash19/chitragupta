// Phase 3 M1/M2 learning page in mock mode (UI evidence only; backend P3 evidence lives in the Python suites
// and the integrated run). Polling is driven by Playwright's clock so the 5 s cadence, error backoff and the
// 5-minute inactivity stop are exercised without real waiting.
import type { Locator, Page } from "@playwright/test";
import { FROZEN_NOW, expect, ready, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "learning flows run at 360 and 1024 px");
});

const root = (page: Page) => page.locator("[data-ui-state]").first();

async function counts(page: Page): Promise<{ targets: number; buckets: Record<string, number> }> {
  const number = async (locator: Locator) => Number((await locator.innerText()).replace(/[^\d]/g, ""));
  const buckets: Record<string, number> = {};
  for (const cell of await page.locator("[data-bucket]").all()) buckets[(await cell.getAttribute("data-bucket"))!] = await number(cell.locator("dd"));
  return { targets: await number(page.getByTestId("coverage-targets")), buckets };
}

/** I10: every target sits in exactly one bucket, so the buckets always add up to the target count. */
async function expectBalanced(page: Page) {
  const { targets, buckets } = await counts(page);
  expect(Object.keys(buckets)).toHaveLength(10);
  expect(Object.values(buckets).reduce((a, b) => a + b, 0), JSON.stringify(buckets)).toBe(targets);
  return buckets;
}

/** Freezes timers once the page is interactive; each runFor then fires exactly the polls that fall due. */
async function pauseClock(page: Page) {
  await page.clock.pauseAt(new Date(FROZEN_NOW.getTime() + 1_000));
}

test("polling advances honest counts while work is active and stops at the terminal state", async ({ page }) => {
  await page.goto("/learning?scenario=learning-active");
  await ready(page, "ready");
  await pauseClock(page);
  await expect(page.getByText("Fake provider.")).toBeVisible();
  await expect(root(page)).toHaveAttribute("data-polling", "live");
  const first = await expectBalanced(page);
  expect(first.waiting).toBe(40);
  for (let poll = 0; poll < 12 && (await root(page).getAttribute("data-polling")) !== "off"; poll++) {
    const before = Number(await root(page).getAttribute("data-refreshes"));
    await page.clock.runFor(5_000);
    await expect(root(page)).toHaveAttribute("data-refreshes", String(before + 1));
    await expectBalanced(page);
  }
  await expect(root(page)).toHaveAttribute("data-polling", "off");
  const done = await expectBalanced(page);
  expect((done.waiting ?? 0) + (done.active ?? 0) + (done.retry ?? 0)).toBe(0);
  await expect(page.getByRole("heading", { name: "Learning is up to date" })).toBeVisible();
  const settled = await root(page).getAttribute("data-refreshes");
  await page.clock.runFor(60_000);
  await expect(root(page), "no reads after the terminal state").toHaveAttribute("data-refreshes", settled!);
});

test("failed refreshes back off 10, 20 and 40 seconds, then return to 5 seconds", async ({ page }) => {
  await page.goto("/learning?scenario=learning-flaky");
  await ready(page, "ready");
  await pauseClock(page);
  await expectBalanced(page);
  const before = await counts(page);
  for (const delay of [10_000, 20_000, 40_000]) {
    await page.clock.runFor(delay / 2);   // first iteration: the 5 s poll fails; later: the previous backoff elapses
    await expect(root(page)).toHaveAttribute("data-poll-delay", String(delay));
    await expect(root(page)).toHaveAttribute("data-polling", "backoff");
    await expect(page.getByText(`Trying again in ${delay / 1000} seconds.`)).toBeVisible();
    expect(await counts(page), "a failed read keeps the last good counts").toEqual(before);
  }
  await page.clock.runFor(40_000);
  await expect(root(page)).toHaveAttribute("data-polling", "live");
  await expect(root(page)).toHaveAttribute("data-poll-delay", "5000");
  await expectBalanced(page);
});

test("polling stops after 5 minutes without interaction and resumes on request", async ({ page }) => {
  await page.goto("/learning?scenario=learning-queued");
  await ready(page, "ready");
  await pauseClock(page);
  expect((await expectBalanced(page)).waiting).toBe(30);   // queued work with no worker running
  await expect(root(page)).toHaveAttribute("data-polling", "live");
  await page.clock.runFor(5 * 60_000);
  await expect(root(page)).toHaveAttribute("data-polling", "idle");
  const stopped = await root(page).getAttribute("data-refreshes");
  expect(Number(stopped)).toBeLessThanOrEqual(60);   // never more often than every 5 s
  await page.clock.runFor(60_000);
  await expect(root(page)).toHaveAttribute("data-refreshes", stopped!);
  await page.getByRole("button", { name: "Resume updates" }).click();
  await expect(root(page)).toHaveAttribute("data-polling", "live");
  await page.clock.runFor(5_000);
  await expect(root(page)).toHaveAttribute("data-refreshes", String(Number(stopped) + 1));
});

test("without a policy everything is paused, nothing polls and no provider can be chosen", async ({ page }) => {
  await page.goto("/learning?scenario=learning-off");
  await ready(page, "paused");
  await expect(page.getByRole("heading", { name: "Learning is paused: no policy" })).toBeVisible();
  const buckets = await expectBalanced(page);
  const { targets } = await counts(page);
  expect(buckets.paused).toBe(targets);
  await expect(page.getByText(`${targets} items have no work scheduled yet.`)).toBeVisible();
  await expect(page.getByText("This server does not allow any AI provider")).toBeVisible();
  await expect(page.getByRole("button", { name: /policy/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Queue unscheduled items" })).toHaveCount(0);
  await expect(page.getByText("Fake provider.")).toHaveCount(0);
  await expect(root(page)).toHaveAttribute("data-polling", "off");
});

test("policy setup offers only the providers the server allows, labels fake output, then queues work", async ({ page }) => {
  await page.goto("/learning?scenario=learning-setup");
  await ready(page, "paused");
  await page.getByRole("button", { name: "Set up a policy…" }).click();
  const dialog = page.getByRole("dialog", { name: "Set up learning" });
  const provider = dialog.getByRole("combobox", { name: "Provider" });
  await expect(provider.locator("option")).toHaveText(["Fake (offline test output)"]);
  await expect(dialog.getByText("deterministic offline test output")).toBeVisible();
  await dialog.getByRole("checkbox", { name: "Share each item's source text with this provider" }).check();
  await dialog.getByRole("checkbox", { name: "Save generated cards" }).check();
  await dialog.getByRole("button", { name: "Save policy" }).click();
  await expect(dialog).toBeHidden();
  await ready(page, "ready");
  await expect(page.getByText("Fake provider.")).toBeVisible();
  const { targets } = await counts(page);
  expect((await expectBalanced(page)).waiting).toBe(targets);   // no work exists yet: unscheduled items wait
  await page.getByRole("button", { name: "Queue unscheduled items" }).click();
  await expect(page.getByText("Queued 200 items. More remain: queue again to continue.")).toBeVisible();
  await expectBalanced(page);
});

test("a batch can be paused, resumed and cancelled after confirmation", async ({ page }) => {
  await page.goto("/learning?scenario=learning-active");
  await ready(page, "ready");
  await pauseClock(page);
  const batch = page.locator("[data-batch]").first();
  await expect(batch).toContainText("Batch of 40 items");
  await batch.getByRole("button", { name: "Pause" }).click();
  await expect(page.getByText("Batch paused.")).toBeVisible();
  await expect(batch).toContainText("40 paused");
  await expect(root(page)).toHaveAttribute("data-polling", "off");   // nothing can change while paused
  await batch.getByRole("button", { name: "Resume" }).click();
  await expect(batch).toContainText("40 waiting or running");
  await batch.getByRole("button", { name: "Cancel…" }).click();
  const confirm = page.getByRole("dialog", { name: "Cancel this batch?" });
  await confirm.getByRole("button", { name: "Keep it" }).click();
  await expect(batch).toContainText("Active");
  await batch.getByRole("button", { name: "Cancel…" }).click();
  await confirm.getByRole("button", { name: "Cancel batch" }).click();
  await expect(batch).toContainText("Cancelled");
  await expect(batch.getByRole("button")).toHaveCount(0);
  // Work the stand-in worker had already claimed still finishes; only unstarted items are cancelled.
  const summary = (await batch.innerText()).match(/(\d+) with a card · (\d+) cancelled/);
  expect(summary, await batch.innerText()).not.toBeNull();
  expect(Number(summary![1]) + Number(summary![2])).toBe(40);
  await expect(batch).not.toContainText("waiting or running");
  await expectBalanced(page);
});
