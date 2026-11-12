// Knowledge (D-78, v2 views) in mock mode (UI evidence only; the backend is covered by tests/test_knowledge_graph.py):
// the graph (fCoSE) with its inspector and line evidence, the Concepts list, explicit D-80 explanations, concept feedback, discoveries, the learning path and generated suggestions. Concepts come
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

const inspector = (page: Page) => page.getByTestId("graph-inspector");

/** Selects a concept through the graph's own Find box (the inspector's overview is off-screen on phones). */
async function pick(page: Page, label: string) {
  await page.getByRole("searchbox", { name: "Find a concept in the graph" }).fill(label);
  await page.getByRole("list", { name: "Matching concepts" }).getByRole("button", { name: new RegExp(`^${label}`) }).first().click();
  await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText(label);
  // Phones: the details peek as a bottom sheet by their head; expanding it shows the tabs.
  if ((page.viewportSize()?.width ?? 1024) < 768) await inspector(page).getByRole("button", { name: "Expand details" }).first().click();
}

async function openConcept(page: Page, label: string) {
  await page.getByRole("tab", { name: "Concepts" }).click();
  await concepts(page).getByRole("list", { name: "Concepts", exact: true }).locator(":scope > li > button").filter({ hasText: new RegExp(`^${label}`) }).click();
  await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText(label);
}

test("the graph is the default view and the Concepts view lists every concept, both without CSP or console problems", async ({ page }) => {
  await page.goto("/knowledge");
  await ready(page, "ready");
  await expect(page.getByTestId("graph-counts")).toContainText(`${MOCK_CONCEPTS.length} concepts`);
  await expect(page.getByRole("tab", { name: "Graph" })).toHaveAttribute("aria-selected", "true");
  const graph = page.getByTestId("concept-graph");
  await expect(graph).toHaveAttribute("data-graph-state", "ready");
  expect(await graph.locator("canvas").count()).toBeGreaterThan(0);
  await expect(graph.getByRole("img", { name: /^Concept graph of 11 concepts/ })).toBeVisible();
  // Phones keep Fit and Tidy; zoom in and out are pinch gestures there (prototype).
  const phone = (page.viewportSize()?.width ?? 1024) < 768;
  for (const name of [...(phone ? [] : ["Zoom in", "Zoom out"]), "Fit the whole graph", "Tidy the layout"]) await graph.getByRole("button", { name }).click();
  if (!phone) {
    // With nothing selected the inspector summarises the graph and lists the most connected concepts.
    await expect(page.getByTestId("graph-stat")).toContainText(/\d+ concepts, \d+ links\. fCoSE layout in \d+ ms\./);
    await expect(inspector(page).getByRole("heading", { name: "Your knowledge" })).toBeVisible();
    const first = inspector(page).getByRole("button").first();
    const label = (await first.innerText()).trim();
    await first.click();
    await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText(label);
  }
  await pick(page, "rollback");
  await expect(inspector(page).getByRole("tab", { name: "Mentions" })).toHaveAttribute("aria-selected", "true");
  await expect(inspector(page).getByRole("group", { name: "Your mark for rollback" }).getByRole("button")).toHaveCount(3);
  await page.getByRole("tab", { name: "Concepts" }).click();
  await expect(page).toHaveURL(/view=concepts/);
  const rows = concepts(page).getByRole("list", { name: "Concepts", exact: true }).locator(":scope > li");
  await expect(rows).toHaveCount(MOCK_CONCEPTS.length);
  await expect(rows.first().getByRole("button")).toContainText("rollback");
});

test("a line of the map lists every saved source that mentions both concepts, with each exact text", async ({ page }) => {
  await page.goto("/knowledge");
  await ready(page, "ready");
  await pick(page, "query planner");
  await inspector(page).getByRole("tab", { name: "Linked" }).click();
  await inspector(page).getByRole("button", { name: /^Sources shared by query planner and / }).first().click();
  const evidence = page.getByTestId("pair-evidence");
  await expect(evidence.getByRole("heading", { level: 2 })).toContainText("query planner and ");
  await expect(evidence).toContainText(/A (strong|moderate|weak) link\./);
  await expect(evidence).toContainText(/\d+ saved sources? mentions? both/);
  const sources = evidence.getByRole("list", { name: "Shared sources" }).locator(":scope > li");
  expect(await sources.count()).toBeGreaterThan(0);
  for (const quote of await sources.locator("blockquote").allInnerTexts()) {
    expect(TEXTS.some((text) => text.replace(/\s+/g, " ").includes(quote.replace(/\s+/g, " ").trim())), `quote is exact saved text: ${quote}`).toBe(true);
  }
  await expect(sources.first().getByRole("link")).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);
  await evidence.getByRole("button", { name: "Close the connection" }).click();
  await expect(page.getByTestId("pair-evidence")).toHaveCount(0);
});

test("explanations are explicit and paid: nothing is asked on reading, the cost is measured, and a stored one is free", async ({ page }) => {
  await page.goto("/knowledge?view=concepts");
  await ready(page, "ready");
  await openConcept(page, "edge caching");
  const panel = detail(page).getByTestId("concept-explain");
  await expect(panel).toHaveAttribute("data-explanation-state", "none");
  await panel.getByRole("button", { name: "Explain this concept" }).click();
  await expect(panel.getByText("Sarvam is turned off on this server. Start it with Learn enabled. (learn_disabled)")).toBeVisible();
  await expect(panel.locator("[data-generated]")).toHaveCount(0);

  await page.goto("/knowledge?view=concepts&scenario=ai-ready");
  await ready(page, "ready");
  await openConcept(page, "edge caching");
  await detail(page).getByTestId("concept-explain").getByRole("button", { name: "Explain this concept" }).click();
  const explained = detail(page).getByTestId("concept-explanation");
  await expect(explained.getByText("Generated by sarvam-105b")).toBeVisible();
  await expect(explained.getByText("In your library")).toBeVisible();
  await expect(explained.getByRole("link", { name: /^S1: / })).toHaveAttribute("href", /^\/items\/[0-9a-f]{32}$/);
  await expect(detail(page).getByText("Done. This request cost ₹0.03.")).toBeVisible();
  // Reopening reads the stored explanation: no button to pay again.
  await openConcept(page, "rollback");
  await openConcept(page, "edge caching");
  const again = detail(page).getByTestId("concept-explain");
  await expect(again).toHaveAttribute("data-explanation-state", "stored");
  await expect(again.getByText("Stored explanation: reading it again is free.")).toBeVisible();
  await expect(again.getByRole("button", { name: /^Explain/ })).toHaveCount(0);

  // Two items: the pair explanation sits behind its own disclosure and asks only on the press.
  await page.getByRole("tab", { name: /^Discoveries/ }).click();
  const first = page.getByTestId("discoveries").getByRole("list", { name: "Discoveries" }).locator(":scope > li").first();
  await first.getByText("How these two items relate").click();
  await expect(first.getByTestId("pair-explain")).toHaveAttribute("data-explanation-state", "none");
  await first.getByRole("button", { name: "Explain how they relate" }).click();
  await expect(first.getByTestId("pair-explanation").getByText("Invented mock text: both posts discuss overlapping ideas.")).toBeVisible();
  await expect(first.getByText("Done. This request cost ₹0.03.")).toBeVisible();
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
  await expect(concepts(page).getByRole("list", { name: "Concepts", exact: true }).getByRole("button", { name: /^query planning/ })).toBeVisible();

  await detail(page).getByRole("button", { name: "Reject concept query planning" }).click();
  await expect(detail(page).getByText("Rejected by you")).toBeVisible();
  await expect(detail(page).getByText("Not in the graph: too rare, too common or rejected")).toBeVisible();
  await expect(page.getByTestId("graph-counts")).toContainText(`${MOCK_CONCEPTS.length - 1} concepts`);
  await detail(page).getByRole("button", { name: "Undo feedback" }).click();
  await expect(page.getByTestId("graph-counts")).toContainText(`${MOCK_CONCEPTS.length} concepts`);
  await expect(detail(page).getByRole("heading", { level: 3 })).toHaveText("query planner");
});

test("discoveries show both items with both exact quotes; responses remove them, and Home shows one", async ({ page }) => {
  await page.goto("/");
  await ready(page, "ready");
  const home = page.getByTestId("home-discovery");
  const homeList = home.getByRole("list", { name: "Discoveries" }).locator(":scope > li");
  await expect(homeList).toHaveCount(1);
  const first = homeList.first();
  await expect(first.getByRole("link")).toHaveCount(2);
  await expect(first.getByRole("list", { name: "Shared concepts" }).locator(":scope > li")).toHaveCount(1);
  await expect(first.locator("blockquote")).toHaveCount(0);   // the compact card leaves the quotes to Knowledge
  await first.getByRole("button", { name: "Useful", exact: true }).click();
  await expect(home.getByText("Marked useful: the connection is confirmed.")).toBeVisible();
  await expect(homeList).toHaveCount(1);   // the next open discovery takes its place (five are open)
  await page.getByTestId("home-knowledge").getByRole("link", { name: "Open the graph" }).click();
  await ready(page, "ready");
  await page.getByRole("tab", { name: /^Discoveries/ }).click();

  const list = page.getByTestId("discoveries").getByRole("list", { name: "Discoveries" }).locator(":scope > li");
  await expect(list).toHaveCount(4);   // the mock state is kept across client-side navigation
  // Knowledge shows every shared concept with the exact text in each item, side by side.
  const quotes = await list.first().getByRole("list", { name: "Shared concepts" }).locator("blockquote").allInnerTexts();
  expect(quotes.length).toBeGreaterThanOrEqual(4);   // at least two shared concepts, each quoted in both items
  for (const quote of quotes) expect(TEXTS.some((text) => text.includes(quote.trim()))).toBe(true);
  await list.first().getByRole("button", { name: "Not useful" }).click();
  await expect(page.getByText("Marked not useful: this connection will not be suggested again.")).toBeVisible();
  await list.first().getByRole("button", { name: "Dismiss" }).click();
  await expect(page.getByText("Dismissed. The items stay as they are.")).toBeVisible();
  await expect(list).toHaveCount(2);
  await expect(page.getByRole("tab", { name: /^Discoveries/ })).toHaveText("Discoveries2");   // the open count beside the view name
});

test("the learning path uses only explicit marks; corrections can be undone", async ({ page }) => {
  await page.goto("/knowledge?view=path");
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
  await page.getByRole("tab", { name: "Graph" }).click();
  await expect(page.getByTestId("concept-graph")).toHaveAttribute("data-graph-state", "ready");
  await pick(page, "rollback");
  // pick() expanded the bottom sheet: the tabs are on screen; collapsing returns to the graph with the head peeking.
  await expect(inspector(page).getByRole("tab", { name: "Mentions" })).toBeVisible();
  await inspector(page).getByRole("button", { name: "Collapse details and show the graph" }).click();
  await expect(inspector(page).getByRole("heading", { level: 3 })).toHaveText("rollback");
  expect(await overflowOffenders(page)).toEqual([]);
  expect(await axeViolations(page)).toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
});

test("an item lists its concepts with its own exact text, the owner's mark and Not about this post (undoable)", async ({ page }) => {
  await page.goto(`/items/${ITEMS.typical}#concepts`);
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
  await page.getByRole("tab", { name: "Path" }).click();
  await expect(page.getByTestId("learning-path").getByRole("list", { name: "Your marked concepts" })).toContainText("property-based testing");
});

test("a large graph (about 370 invented concepts) draws within the cap, lays out once in bounded time, and stays usable", async ({ page }) => {
  await page.goto("/knowledge?scenario=graph-large");
  await ready(page, "ready");
  const started = Date.now();
  const graph = page.getByTestId("concept-graph");
  await expect(graph).toHaveAttribute("data-graph-state", "ready", { timeout: 20_000 });
  const elapsed = Date.now() - started;
  expect(elapsed, `layout took ${elapsed} ms`).toBeLessThan(15_000);
  const drawn = Number(await graph.getAttribute("data-drawn"));
  expect(drawn).toBeGreaterThan(300);
  expect(drawn).toBeLessThanOrEqual(400);   // the safeguard cap
  await graph.getByRole("button", { name: "Fit the whole graph" }).click();
  await pick(page, "rollback");
});
