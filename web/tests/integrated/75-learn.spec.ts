// Learn against the real loopback FastAPI through the production Next proxy. The only stand-in is the model:
// tests/integrated_server.py answers as a loopback Sarvam SSE endpoint (and Prism) with an invented key. Everything else
// (session, CSRF, streaming through the proxy, persistence, cost accounting, the page) is the real stack.
import { expect, ready, test } from "./support";

test("Learn: one click, streamed answer, follow-up with context, persistence after reload, honest failure", async ({ page }) => {
  const list = await (await page.request.get("/api/v1/items?body_state=text_present&limit=1")).json();
  const id: string = list.items[0].id;
  // v2 (D-81): Learn is an item view; #learn opens it (the Learn tab is selected).
  await page.goto(`/items/${id}#learn`);
  await ready(page, "ready");
  await expect(page.getByRole("tab", { name: "Learn" })).toHaveAttribute("aria-selected", "true");

  const learn = page.getByRole("region", { name: "Learn", exact: true });
  await expect(learn.getByTestId("learn-budget")).toHaveText("Learn allowance this month: ₹0.00 of ₹100.00 used · 0 of 400 requests");
  await expect(learn.getByTestId("learn-setup")).toHaveCount(0);
  const box = learn.getByRole("textbox", { name: "Your question" });
  await expect(box).toBeVisible();

  // A starter question sends immediately: no form, no worker command, no refresh.
  await learn.getByRole("button", { name: "Explain this post simply" }).click();
  const answers = learn.locator("li[data-role=assistant]");
  await expect(answers.first()).toHaveAttribute("data-state", "streaming");
  await expect(answers.first()).toHaveAttribute("data-state", "complete");
  await expect(answers.first()).toContainText("The post says this is a synthetic example. Beyond the post: I can see 0 earlier questions.");
  await expect(answers.first()).toContainText("sarvam-105b · 520 tokens · ₹0.0132");
  await expect(learn.getByRole("status")).toHaveText("Answer ready.");

  // A typed follow-up (Enter sends) carries the earlier turn as context.
  await box.fill("What did I ask before?");
  await box.press("Enter");
  await expect(answers.nth(1)).toHaveAttribute("data-state", "complete");
  await expect(answers.nth(1)).toContainText("I can see 1 earlier question (last: Explain this post simply).");

  // The conversation is stored on the server, not in the page.
  await page.reload();
  await ready(page, "ready");
  await expect(learn.locator("li[data-role=user]")).toHaveText(["Explain this post simply", "What did I ask before?"]);
  await expect(answers).toHaveCount(2);
  // Two answers at ₹0.0132 each. Since S4 each new question first makes one Prism relevance check (the loopback
  // stand-in: 300 input tokens = ₹0.0012) once other posts are indexed; the background indexer may reach them at
  // any point, so 0, 1 or 2 checks are valid, each with its exact total.
  await expect(learn.getByTestId("learn-budget")).toHaveText(new RegExp("^Learn allowance this month: (₹0\\.0264 of ₹100\\.00 used · 2 " +
    "|₹0\\.0276 of ₹100\\.00 used · 3 |₹0\\.0288 of ₹100\\.00 used · 4 )of 400 requests$"));

  // A provider error is shown as a failed answer with a retry, never as a successful one.
  await box.fill("Please FAIL this one");
  await box.press("Enter");
  await expect(answers.nth(2)).toHaveAttribute("data-state", "failed");
  await expect(answers.nth(2)).toContainText("Sarvam returned an error.");
  await expect(answers.nth(2).getByRole("button", { name: "Ask again" })).toBeVisible();
  await learn.screenshot({ path: test.info().outputPath("learn-panel.png") });   // for human review, not a baseline

  const state = await (await page.request.get(`/api/v1/items/${id}/learn`)).json();
  expect(state.messages.map((m: { role: string; state: string }) => `${m.role}:${m.state}`)).toEqual([
    "user:complete", "assistant:complete", "user:complete", "assistant:complete", "user:complete", "assistant:failed"]);
  expect(state.messages[5].usage_source).toBe("worst_case");   // HTTP 500 may have run: charged in full
  const checks = state.budget.requests - 3;            // three answer calls plus 0–3 relevance checks (see above)
  expect(checks).toBeGreaterThanOrEqual(0);
  expect(checks).toBeLessThanOrEqual(3);
  expect(state.budget.reserved_micros).toBe(0);
  expect(state.budget.spent_micros).toBe(26_400 + state.messages[5].cost_micros + checks * 1_200);

  // A long answer that hits the per-call limit continues automatically into the same message.
  await box.fill("Give me a LONG answer");
  await box.press("Enter");
  await expect(answers.nth(3)).toHaveAttribute("data-state", "complete");
  await expect(answers.nth(3)).toContainText("Part A starts a long answer. It stops at the per-call limit. Part B finishes the long answer.");
  await expect(answers.nth(3)).toContainText("· 2 parts ·");
  await expect(answers).toHaveCount(4);

  // A cut-off answer is continued in place with one click: same message, nothing repeated.
  await box.fill("Show me a CUT answer");
  await box.press("Enter");
  await expect(answers.nth(4)).toHaveAttribute("data-state", "interrupted");
  await answers.nth(4).getByRole("button", { name: "Continue" }).click();
  await expect(answers.nth(4)).toHaveAttribute("data-state", "complete");
  await expect(answers.nth(4)).toContainText("This answer is cut off …and here is the rest.");
  await expect(answers).toHaveCount(5);
  await expect(learn.locator("li[data-role=user]")).toHaveCount(5);
  await page.reload();
  await ready(page, "ready");
  await expect(answers.nth(4)).toContainText("This answer is cut off …and here is the rest.");
});
