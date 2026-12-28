// Section 11 mock-browser interaction flows (UI evidence only; never P2-05 backend security evidence).
import { IMAGE_PREFERENCE_KEY } from "../../src/lib/images";
import { MOCK_LAUNCH_TOKEN, MOCK_PASSPHRASE } from "../../src/mocks/mock-client";
import { ITEMS, expect, ready, test, openOrganize } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "interaction flows run at 360 and 1024 px");
});

// Saved > Posts (/library?view=posts) holds the paged, filterable list since D-72; Home (/) is the topic map.
test("load more pages to the 200-item cap, then asks to refine", async ({ page }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  const rows = page.locator("main ul > li");
  for (let shown = 25; shown < 200; shown += 25) {
    await page.getByRole("button", { name: "Load more" }).click();
    await expect(rows).toHaveCount(shown + 25);
  }
  await expect(page.getByText("Showing the first 200 items.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Load more" })).toHaveCount(0);
});

test("filters narrow results and reset restores them", async ({ page }) => {
  await page.goto("/library?view=posts");
  await ready(page, "ready");
  await page.getByRole("button", { name: /^Filters/ }).click();   // below 1280 px filters live in a sheet
  await page.getByRole("combobox", { name: "Content" }).selectOption("metadata_only");
  await page.getByRole("button", { name: /^Show 2 results/ }).click();
  await expect(page.getByRole("status").filter({ hasText: "of 2 items" })).toBeVisible();
  await expect(page.getByText("No text was captured for this item.").first()).toBeVisible();
  await page.getByRole("button", { name: /^Filters/ }).click();
  await page.getByRole("button", { name: "Reset" }).click();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("status").filter({ hasText: "of 612 items" })).toBeVisible();
});

test("long text expands and collapses", async ({ page }) => {
  await page.goto(`/items/${ITEMS.long}`);
  await ready(page, "ready");
  const toggle = page.getByRole("button", { name: /Show full text/ });
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await toggle.click();
  await expect(page.getByRole("button", { name: "Show less" })).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByText("Section 23:")).toBeVisible();
});

test("triage saves, and a 412 version conflict is explained", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  await openOrganize(page);
  await page.getByRole("textbox", { name: "Your title" }).fill("Read before the prototype");
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Read before the prototype" })).toBeVisible();

  await page.goto(`/items/${ITEMS.typical}?scenario=annotation-conflict`);
  await ready(page, "ready");
  await openOrganize(page);
  await page.getByRole("button", { name: "Save triage" }).click();
  await expect(page.getByText("This item changed elsewhere.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Reload item" })).toBeVisible();
});

test("revision choice succeeds, and a 409 revision change is explained", async ({ page }) => {
  await page.goto(`/items/${ITEMS.conflict}`);
  await ready(page, "ready");
  await openOrganize(page);
  await page.getByRole("radio", { name: /Revision 3/ }).check();
  await expect(page.getByText("Update 2: the author revised this claim")).toBeVisible();
  await page.getByRole("button", { name: "Show this revision" }).click();
  // Scoped to the revisions: a manual label badge elsewhere on the page also reads "Your choice" (3A labels).
  await expect(page.getByRole("group", { name: "Revisions" }).getByText("Your choice", { exact: true })).toBeVisible();

  await page.goto(`/items/${ITEMS.conflict}?scenario=revision-changed`);
  await ready(page, "ready");
  await openOrganize(page);
  await page.getByRole("radio", { name: /Revision 2/ }).check();
  await page.getByRole("button", { name: "Show this revision" }).click();
  await expect(page.getByText("The current revision changed since you opened this item.")).toBeVisible();
});

test("remove and restore an item", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  await openOrganize(page);
  await page.getByRole("button", { name: "Remove from library" }).click();
  await expect(page.getByText("Removed", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Restore to library" }).click();
  await expect(page.getByText("Restored to your library.")).toBeVisible();
});

test("import polling stops once the run completes", async ({ page }) => {
  await page.goto("/import");
  await ready(page, "ready");
  await page.locator("input[type=file]").setInputFiles({ name: "even.json", mimeType: "application/json", buffer: Buffer.from('{"tweets": []}') });
  await ready(page, "preview");
  await expect(page.getByRole("checkbox")).toHaveCount(0);   // even size: no quarantined records
  await page.getByRole("button", { name: /^Import 620 records/ }).click();
  await ready(page, "completed");
  const state = page.locator("[data-ui-state]");
  await page.waitForTimeout(4500);   // two more poll intervals: nothing changes once completed
  await expect(state).toHaveAttribute("data-ui-state", "completed");
});

test("post images load lazily without a referrer, fall back when missing, and follow the opt-out", async ({ page, hygiene }) => {
  await page.goto(`/items/${ITEMS.fourImages}`);
  await ready(page, "ready");
  await page.getByText("Images load directly from their source").scrollIntoViewIfNeeded();
  await expect(page.getByText("Image unavailable")).toBeVisible();   // the "-3.jpg" test image answers 404
  const images = page.getByRole("img", { name: /^Post image \d of 4$/ });
  await expect(images).toHaveCount(3);
  for (const image of await images.all()) {
    await expect(image).toHaveAttribute("loading", "lazy");
    await expect(image).toHaveAttribute("referrerpolicy", "no-referrer");
    await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0)).toBe(true);
  }
  await page.getByRole("link", { name: "Image settings" }).click();
  await ready(page, "ready");
  await page.getByRole("checkbox", { name: "Show saved-post images" }).uncheck();
  await expect(page.getByRole("status").filter({ hasText: "Post images are off." })).toBeVisible();
  expect(await page.evaluate((key) => window.localStorage.getItem(key), IMAGE_PREFERENCE_KEY)).toBe("off");
  const before = hygiene.images.length;
  await page.goto(`/items/${ITEMS.fourImages}`);   // a fresh load keeps the choice
  await ready(page, "ready");
  await expect(page.getByText("Post images are turned off.")).toBeVisible();
  await expect(page.locator("main img")).toHaveCount(0);
  await page.goto("/");
  await ready(page, "ready");
  await expect(page.locator("main img")).toHaveCount(0);
  await page.waitForLoadState("networkidle");
  expect(hygiene.images.slice(before), "opted out: no external image request leaves the browser").toEqual([]);
  // Turning images back on removes the key instead of storing a second value.
  await page.goto("/data-controls");
  await ready(page, "ready");
  await page.getByRole("checkbox", { name: "Show saved-post images" }).check();
  expect(await page.evaluate((key) => window.localStorage.getItem(key), IMAGE_PREFERENCE_KEY)).toBeNull();
});

test("library cards show eligible images and nothing for other media", async ({ page }) => {
  await page.goto("/");
  await ready(page, "ready");
  const cardImages = page.locator("main ul > li img");
  await expect.poll(() => cardImages.count()).toBeGreaterThan(0);
  for (const image of await cardImages.all()) {
    await expect(image).toHaveAttribute("alt", "");   // the card link already names the item
    await expect(image).toHaveAttribute("src", /^https:\/\/media\.example\.net\//);
  }
});

test("unlock with the passphrase (the default) explains a wrong one and lands on Home", async ({ page }) => {
  await page.goto("/unlock");
  await ready(page, "ready");
  const field = page.getByLabel("Passphrase", { exact: true });
  await expect(field).toBeFocused();
  await expect(field).toHaveAttribute("type", "password");
  await field.fill("short");
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page.getByText("A passphrase has at least 12 characters.")).toBeVisible();
  await field.fill("an invented wrong passphrase");
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page.getByText("That passphrase was not accepted.", { exact: false })).toBeVisible();
  await field.fill(MOCK_PASSPHRASE);
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Home" })).toBeVisible();
});

test("unlock explains a rejected token, exchanges the launch token, and end session returns to unlock", async ({ page }) => {
  await page.goto("/library?view=posts&scenario=unauthenticated");
  await ready(page, "error");
  await page.getByRole("link", { name: "Unlock" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Unlock your library" })).toBeVisible();
  await expect(page.getByLabel("Passphrase", { exact: true })).toBeFocused();   // D-83: passphrase is the default
  await page.getByText("Use launch token", { exact: true }).click();   // the label: the radio itself is visually hidden
  await page.getByLabel("Launch token", { exact: true }).fill("not-the-launch-token-0000");
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page.getByText("That token was not accepted.")).toBeVisible();
  await page.getByLabel("Launch token", { exact: true }).fill(MOCK_LAUNCH_TOKEN);
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Home" })).toBeVisible();   // unlocking lands on Home
  await ready(page, "ready");
  const more = page.getByRole("button", { name: "More" });   // phones keep Import and Data under More
  const phone = await more.isVisible();
  if (phone) await more.click();
  await page.getByRole("link", { name: phone ? "Data controls" : "Data", exact: true }).click();
  await page.getByRole("button", { name: "End session" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Unlock your library" })).toBeVisible();
  await page.getByRole("link", { name: "Knowledge", exact: true }).first().click();   // the ended session no longer reads data
  await expect(page.getByRole("heading", { name: "Your session has ended" })).toBeVisible();
});

test("erasure requires the exact phrase and reports counts", async ({ page }) => {
  await page.goto("/data-controls");
  await ready(page, "ready");
  await page.getByRole("button", { name: "Erase library…" }).click();
  const confirm = page.getByRole("button", { name: "Erase everything" });
  await expect(confirm).toBeDisabled();
  await page.getByRole("textbox", { name: /to confirm/ }).fill("erase my library");
  await confirm.click();
  await ready(page, "completed");
  await expect(page.getByText(/Erased 620 items/)).toBeVisible();
});
