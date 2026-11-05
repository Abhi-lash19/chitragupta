// S2 Home search in mock mode ("map-ready": a small invented topic map; UI evidence only, the passage index is
// covered by tests/test_library_map.py). A result shows its best matching paragraph, and research hits are grouped.
import { hexId } from "../../src/mocks/mock-knowledge";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "Home search runs at 360 and 1024 px");
});

test("results show the matching paragraph inside an item and a Research group that opens the session", async ({ page }) => {
  await page.goto("/?scenario=map-ready");
  await ready(page, "ready");
  await page.getByRole("searchbox", { name: "Search topics and posts" }).fill("cache");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const results = page.getByTestId("map-search-results");
  await expect(results.getByRole("heading", { name: "Results for “cache”" })).toBeVisible();
  const passage = results.getByTestId("search-passage");
  await expect(passage).toHaveCount(1);
  await expect(passage).toContainText("From an earlier Learn answer · Earlier Learn answer");
  await expect(passage).toContainText("an invented passage that mentions cache");
  const research = results.getByRole("list", { name: "Matching research" });
  await expect(research.getByRole("link", { name: "Invented page about indexes (mock)" })).toHaveAttribute("href", `/research/${hexId("research", "seed-1")}`);
  await expect(research).toContainText("From research evidence");
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
});

test("a query with no searchable words is refused with a plain message", async ({ page }) => {
  await page.goto("/?scenario=map-ready");
  await ready(page, "ready");
  await page.getByRole("searchbox", { name: "Search topics and posts" }).fill("%%%");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.locator("main").getByRole("alert")).toHaveText("Try fewer or simpler words.");
  await expect(page.getByTestId("map-search-results")).toHaveCount(0);
});
