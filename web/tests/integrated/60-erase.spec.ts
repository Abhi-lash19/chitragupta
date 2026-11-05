// Last in the chain: owner-wide erasure through the UI against real SQLite, then ending the session.
import { expect, ready, test } from "./support";

test.use({ allowedConsole: [/status of 401/] });   // the library request after the session ends

test("erasure removes the whole library, and ending the session revokes API access", async ({ page }) => {
  await page.goto("/data-controls");
  await ready(page, "ready");
  // 620 synthetic posts plus the 3 starred repositories 79-github imports earlier in the chain.
  await expect(page.getByRole("region", { name: "Erase the whole library" }).getByText("Items", { exact: true })
    .locator("xpath=following-sibling::dd[1]")).toHaveText("623");
  await page.getByRole("button", { name: "Erase library…" }).click();
  const confirm = page.getByRole("button", { name: "Erase everything" });
  await expect(page.getByRole("textbox", { name: /to confirm/ })).toBeFocused();
  await page.getByRole("textbox", { name: /to confirm/ }).fill("erase my librar");
  await expect(confirm).toBeDisabled();
  await page.getByRole("textbox", { name: /to confirm/ }).fill("erase my library");
  await confirm.click();
  await ready(page, "completed");
  await expect(page.getByText(/Erased 623 items, \d+ revisions and \d+ import runs\./)).toBeVisible();

  await page.goto("/");
  await ready(page, "empty");
  const preview = await (await page.request.get("/api/v1/erasure")).json();
  expect(preview).toMatchObject({ items: 0, revisions: 0, collections: 0, import_runs: 0, annotations: 0 });

  await page.goto("/data-controls");
  await ready(page, "ready");
  await page.getByRole("button", { name: "End session" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Unlock your library" })).toBeVisible();
  const after = await page.request.get("/api/v1/items");
  expect(after.status()).toBe(401);
  expect(await after.json()).toEqual({ error: { code: "unauthenticated" } });
});
