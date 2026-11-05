// AI spending page in mock mode (UI evidence only; the backend is covered by tests/test_ai_platform.py). Limits are
// versioned: an edit made elsewhere is refused (412) and never overwritten.
import type { Page } from "@playwright/test";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "spending flows run at 360 and 1024 px");
});

const row = (page: Page, feature: string) => page.getByRole("list", { name: "Spending by feature" }).locator(`[data-feature=${feature}]`);

test("Data controls lead to AI spending; a feature's limits are changed exactly as entered", async ({ page }) => {
  await page.goto("/data-controls");
  await ready(page, "ready");
  await page.getByRole("link", { name: "Open AI spending" }).click();
  await expect(page).toHaveURL(/\/ai-spending$/);
  await ready(page, "ready");
  await expect(page.getByTestId("shared-allowance")).toHaveText("₹0.00 of ₹100.00 used · 0 of 400 requests");
  await expect(page.getByRole("list", { name: "Spending by feature" }).locator("[data-feature]")).toHaveCount(5);
  await expect(row(page, "ask").getByTestId("feature-limits")).toHaveText(/Limit: no limit.*Requests: no limit.*Per answer: ₹1.50/);
  expect(await axeViolations(page)).toEqual([]);

  await row(page, "ask").getByRole("button", { name: "Change limits for Ask my library" }).click();
  await row(page, "ask").getByRole("textbox", { name: /limit in ₹ \(empty: only the shared allowance\)/ }).fill("2.50");
  await row(page, "ask").getByRole("textbox", { name: /request limit/ }).fill("abc");
  await row(page, "ask").getByRole("button", { name: "Save limits" }).click();
  await expect(row(page, "ask").getByText("Write a whole number of requests between 0 and 400, or leave it empty for no limit.")).toBeVisible();
  await row(page, "ask").getByRole("textbox", { name: /request limit/ }).fill("50");
  await row(page, "ask").getByRole("textbox", { name: /per answer limit/ }).fill("");
  expect(await targetOffenders(page)).toEqual([]);
  await row(page, "ask").getByRole("button", { name: "Save limits" }).click();
  await expect(row(page, "ask").getByText("Limits for Ask my library saved.")).toBeVisible();
  await expect(row(page, "ask").getByTestId("feature-limits")).toHaveText(/Limit: ₹2.50.*Requests: 50.*Per answer: no limit/);
});

test("an edit made elsewhere is refused and reloaded, never overwritten", async ({ page }) => {
  await page.goto("/ai-spending?scenario=ai-failing");
  await ready(page, "ready");
  await row(page, "learn").getByRole("button", { name: "Change limits for Learn" }).click();
  await row(page, "learn").getByRole("textbox", { name: /limit in ₹/ }).fill("5");
  await row(page, "learn").getByRole("button", { name: "Save limits" }).click();
  await expect(row(page, "learn").getByText("This changed since you looked — review and retry. Nothing was overwritten.")).toBeVisible();
  await expect(row(page, "learn").getByTestId("feature-limits")).toHaveText(/Limit: no limit/);
  await row(page, "learn").getByRole("button", { name: "Reload" }).click();
  await row(page, "learn").getByRole("button", { name: "Change limits for Learn" }).click();
  await row(page, "learn").getByRole("textbox", { name: /limit in ₹/ }).fill("5");
  await row(page, "learn").getByRole("button", { name: "Save limits" }).click();
  await expect(row(page, "learn").getByTestId("feature-limits")).toHaveText(/Limit: ₹5.00/);
});
