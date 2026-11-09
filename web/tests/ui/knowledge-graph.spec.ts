// Knowledge (D-78) in mock mode (UI evidence only; the backend is covered by tests/test_knowledge_graph.py): the
// concept list and graph, concept feedback, discoveries, the learning path and generated suggestions. Concepts come
// from invented phrases in the synthetic posts (src/mocks/mock-graph.ts); every quote must be the post's exact text.
import type { Page } from "@playwright/test";
import { MOCK_CONCEPTS } from "../../src/mocks/mock-graph";
import { DATA, ITEMS, axeViolations, expect, overflowOffenders, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-390", "desktop-1024"].includes(info.project.name), "knowledge graph flows run at 390 and 1024 px");
});

const TEXTS = DATA.items.map((e) => e.detail.text);
const concepts = (page: Page) => page.getByTestId("concepts");
const detail = (page: Page) => page.getByTestId("concept-detail");

async function openConcept(page: Page, label: string) {
  if (await concepts(page).getAttribute("data-view") === "graph") await concepts(page).getByRole("button", { name: "List" }).click();
  await concepts(page).getByRole("list", { name: "Concepts" }).getByRole("button", { name: new RegExp(`^${label}`) }).click();
  await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText(label);
}

test("concepts list by default on a phone and draw as a graph on wider screens, both without CSP or console problems", async ({ page }, info) => {
  await page.goto("/knowledge");
  await ready(page, "ready");
  await expect(page.getByTestId("graph-counts")).toContainText(`${MOCK_CONCEPTS.length} concepts`);
  const phone = info.project.name === "mobile-390";
  await expect(concepts(page)).toHaveAttribute("data-view", phone ? "list" : "graph");
  // The most mentioned concept comes first; every concept is reachable from the list.
  const rows = concepts(page).getByRole("list", { name: "Concepts" }).locator(":scope > li");
  if (phone) {
    await expect(rows).toHaveCount(MOCK_CONCEPTS.length);
    await expect(rows.first().getByRole("button")).toContainText("rollback");
  }
  await concepts(page).getByRole("button", { name: "Graph" }).click();
  await expect(concepts(page).getByRole("button", { name: "Graph" })).toHaveAttribute("aria-pressed", "true");
  const graph = page.getByTestId("concept-graph");
  await expect(graph).toHaveAttribute("data-graph-state", "ready");
  expect(await graph.locator("canvas").count()).toBeGreaterThan(0);
  await expect(graph.getByRole("img", { name: /^Concept graph of 11 concepts/ })).toBeVisible();
  await graph.getByRole("button", { name: "Zoom in" }).click();
  await graph.getByRole("button", { name: "Fit" }).click();
  await concepts(page).getByRole("button", { name: "List" }).click();
  await expect(rows).toHaveCount(MOCK_CONCEPTS.length);
});

test("a concept shows exact quotes linked to their items; confirm, rename, reject and undo are the owner's", async ({ page }) => {
  await page.goto("/knowledge");
  await ready(page, "ready");
  await openConcept(page, "query planner");
  const mentions = detail(page).getByRole("list", { name: "Mentions of query planner" }).locator(":scope > li");
  expect(await mentions.count()).toBeGreaterThan(1);
  for (const quote of await mentions.locator("blockquote").allInnerTexts()) {
    expect(TEXTS.some((text) => text.replace(/\s+/g, " ").includes(quote.replace(/\s+/g, " "))), `quote is exact saved text: ${quote}`).toBe(true);
  }
  await expect(mentions.first().getByRole("link")).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);

  await detail(page).getByRole("button", { name: "Confirm concept query planner" }).click();
  await expect(detail(page).getByText("Confirmed by you")).toBeVisible();
  await expect(detail(page).getByRole("button", { name: "Confirm concept query planner" })).toHaveAttribute("aria-pressed", "true");

  await detail(page).getByRole("button", { name: "Rename concept query planner" }).click();
  await detail(page).getByRole("textbox", { name: "New name" }).fill("query planning");
  await detail(page).getByRole("button", { name: "Save name" }).click();
  await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText("query planning");
  await expect(detail(page).getByText("Renamed by you")).toBeVisible();
  await expect(concepts(page).getByRole("list", { name: "Concepts" }).getByRole("button", { name: /^query planning/ })).toBeVisible();

  await detail(page).getByRole("button", { name: "Reject concept query planning" }).click();
  await expect(detail(page).getByText("Rejected by you")).toBeVisible();
  await expect(detail(page).getByText("Not in the graph: too rare, too common or rejected")).toBeVisible();
  await expect(page.getByTestId("graph-counts")).toContainText(`${MOCK_CONCEPTS.length - 1} concepts`);
  await detail(page).getByRole("button", { name: "Undo feedback" }).click();
  await expect(page.getByTestId("graph-counts")).toContainText(`${MOCK_CONCEPTS.length} concepts`);
  await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText("query planner");
});

test("discoveries show both items with both exact quotes; responses remove them, and Home shows at most three", async ({ page }) => {
  await page.goto("/");
  await ready(page, "ready");
  const home = page.getByTestId("home-knowledge");
  const homeList = home.getByRole("list", { name: "Discoveries" }).locator(":scope > li");
  await expect(homeList).toHaveCount(3);
  const first = homeList.first();
  await expect(first.getByRole("link")).toHaveCount(2);
  const quotes = await first.getByRole("list", { name: "Shared concepts" }).locator("blockquote").allInnerTexts();
  expect(quotes.length).toBeGreaterThanOrEqual(4);   // at least two shared concepts, each quoted in both items
  for (const quote of quotes) expect(TEXTS.some((text) => text.includes(quote.trim()))).toBe(true);
  await first.getByRole("button", { name: "Useful", exact: true }).click();
  await expect(home.getByText("Marked useful: the connection is confirmed.")).toBeVisible();
  await expect(homeList).toHaveCount(3);   // the next open discovery takes its place (five are open)
  await home.getByRole("link", { name: "Open Knowledge" }).click();
  await ready(page, "ready");

  const list = page.getByTestId("discoveries").getByRole("list", { name: "Discoveries" }).locator(":scope > li");
  await expect(list).toHaveCount(4);   // the mock state is kept across client-side navigation
  await list.first().getByRole("button", { name: "Not useful" }).click();
  await expect(page.getByText("Marked not useful: this connection will not be suggested again.")).toBeVisible();
  await list.first().getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByText("Dismissed. The items stay as they are.")).toBeVisible();
  await expect(list).toHaveCount(2);
  await expect(page.getByRole("navigation", { name: "On this page" }).getByRole("link", { name: /^Discoveries/ })).toHaveText("Discoveries (2)");
});

test("the learning path uses only explicit marks; corrections can be undone", async ({ page }) => {
  await page.goto("/knowledge");
  await ready(page, "ready");
  const path = page.getByTestId("learning-path");
  await expect(path).toHaveAttribute("data-basis", "library");
  await expect(path.getByText("Nothing is marked yet, so these come from what you saved most about.")).toBeVisible();
  await expect(path.getByText("You have not marked any concept yet.")).toBeVisible();
  const next = path.getByRole("list", { name: "Recommended concepts" }).locator(":scope > li");
  const label = (await next.first().locator("p").first().innerText()).trim();
  await expect(next.first().locator("blockquote").first()).toBeVisible();   // evidence excerpt

  await next.first().getByRole("combobox", { name: `Your mark for ${label}` }).selectOption("learning");
  await expect(path).toHaveAttribute("data-basis", "progress");
  const marks = path.getByRole("list", { name: "Your marked concepts" }).locator(":scope > li");
  await expect(marks).toHaveCount(1);
  await expect(marks.first().getByRole("combobox", { name: `Your mark for ${label}` })).toHaveValue("learning");
  await expect(next.first().getByText(`Because you marked: ${label}`)).toBeVisible();

  const target = (await next.first().locator("p").first().innerText()).trim();
  await next.first().getByRole("button", { name: `${target} is not relevant` }).click();
  await expect(path.getByText(`${target} marked not relevant: it will not be recommended again.`)).toBeVisible();
  await expect(path.getByRole("list", { name: "Recommended concepts" }).getByText(target, { exact: true })).toHaveCount(0);
  await path.getByRole("button", { name: `Undo the correction for ${target}` }).click();
  await expect(path.getByText(`${target} can be recommended again.`)).toBeVisible();
  await expect(path.getByRole("list", { name: "Recommended concepts" }).getByText(target, { exact: true })).toHaveCount(1);

  await marks.first().getByRole("combobox", { name: `Your mark for ${label}` }).selectOption("");
  await expect(path).toHaveAttribute("data-basis", "library");
});

test("suggestions are one explicit Sarvam call: refused when Sarvam is off, labelled generated with their sources when it runs", async ({ page }) => {
  await page.goto("/knowledge");
  await ready(page, "ready");
  await openConcept(page, "edge caching");
  const suggestions = detail(page).getByTestId("concept-suggestions");
  await expect(suggestions).toContainText("Makes one Sarvam call, charged to the shared allowance");
  await suggestions.getByRole("button", { name: "Suggest experiments and applications for edge caching" }).click();
  await expect(suggestions.getByText("Sarvam is turned off on this server. Start it with Learn enabled. (learn_disabled)")).toBeVisible();
  await expect(suggestions.locator("[data-generated]")).toHaveCount(0);

  await page.goto("/knowledge?scenario=ai-ready");
  await ready(page, "ready");
  await openConcept(page, "edge caching");
  await detail(page).getByRole("button", { name: "Suggest experiments and applications for edge caching" }).click();
  const generated = detail(page).locator("[data-generated=true]");
  await expect(generated).toHaveCount(1);
  await expect(generated.getByText("Generated by sarvam-105b")).toBeVisible();
  await expect(generated.getByText("Try edge caching on a toy project (invented mock suggestion)")).toBeVisible();
  await expect(generated.getByText("Based on S1, S2")).toBeVisible();
  const source = generated.getByRole("link", { name: /^S1: / });
  await expect(source).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);
  const quote = await generated.getByRole("figure").filter({ hasText: "Where S1 mentions edge caching" }).locator("blockquote").innerText();
  expect(TEXTS.some((text) => text.includes(quote.trim()))).toBe(true);
});

test("still adding sources and an empty graph are stated plainly", async ({ page }) => {
  await page.goto("/knowledge?scenario=graph-pending");
  await ready(page, "ready");
  await expect(page.getByTestId("graph-pending")).toHaveText("Still adding new or changed sources. Concepts and connections grow as they are read.");
  await page.goto("/knowledge?scenario=empty");
  await ready(page, "empty");
  await expect(page.getByRole("heading", { name: "No concepts yet" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Import your bookmarks" })).toBeVisible();
});

test("a 390 px phone: no horizontal overflow, axe clean and 44 px targets with a concept open", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile-390", "the phone check runs at 390 px");
  await page.goto("/knowledge?scenario=ai-ready");
  await ready(page, "ready");
  await openConcept(page, "compiler error messages");
  await detail(page).getByRole("button", { name: "Rename concept compiler error messages" }).click();
  expect(await overflowOffenders(page)).toEqual([]);
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
  await concepts(page).getByRole("button", { name: "Graph" }).click();
  await expect(page.getByTestId("concept-graph")).toHaveAttribute("data-graph-state", "ready");
  expect(await overflowOffenders(page)).toEqual([]);
});

test("an item lists its concepts with its own exact text, the owner's mark and Not about this post (undoable)", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}`);
  await ready(page, "ready");
  const panel = page.getByTestId("item-concepts");
  const rows = panel.getByRole("list", { name: "Concepts in this post" }).locator(":scope > li");
  await expect(rows).toHaveCount(2);
  const text = DATA.items.find((e) => e.detail.id === ITEMS.typical)!.detail.text;
  for (const quote of await rows.locator("blockquote").allInnerTexts()) expect(text.replace(/\s+/g, " ")).toContain(quote.replace(/\s+/g, " ").trim());
  await rows.filter({ hasText: "property-based testing" }).getByRole("combobox", { name: "Your mark for property-based testing" }).selectOption("known");
  await expect(panel.getByText("property-based testing: your mark is saved.")).toBeVisible();
  await expect(rows.filter({ hasText: "property-based testing" }).getByRole("combobox")).toHaveValue("known");

  await panel.getByRole("button", { name: "compiler error messages is not about this post" }).click();
  await expect(panel.getByText("“compiler error messages” is no longer linked to this post.")).toBeVisible();
  await expect(rows).toHaveCount(1);
  await panel.getByRole("button", { name: "Undo: compiler error messages is about this post" }).click();
  await expect(rows).toHaveCount(2);

  // The mark is the same one Knowledge shows (client-side navigation keeps the mock state).
  await panel.getByRole("link", { name: "See all concepts in Knowledge" }).click();
  await ready(page, "ready");
  await expect(page.getByTestId("learning-path").getByRole("list", { name: "Your marked concepts" })).toContainText("property-based testing");
});
