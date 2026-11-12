// Topic-first Home against the real stack: the import (20-flow) queued organizing in the server process, which
// embedded the invented synthetic-620 posts with the real pinned local model. The only stand-in is Sarvam:
// tests/integrated_server.py answers decision requests on loopback with each post's first offered topic.
import type { APIRequestContext } from "@playwright/test";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

type Node = { id: string; name: string; item_count: number; github: boolean; children: Node[] };

async function organized(request: APIRequestContext) {
  // Reading the status also resumes any queued work; organizing 620 posts on a laptop CPU takes about a minute.
  await expect.poll(async () => {
    const status = await (await request.get("/api/v1/library-map/status")).json();
    return status.job && !["queued", "running"].includes(status.job.state) && status.pending_items === 0 ? status.job.state : "busy";
  }, { timeout: 300_000, intervals: [2_000] }).toBe("done");
}

test("library map: automatic topics, browse, correct, review, Sarvam decisions, search and editing", async ({ page }) => {
  test.setTimeout(420_000);
  await organized(page.request);
  const learnRequests = (await (await page.request.get("/api/v1/library-map/status")).json()).budget.requests;
  const map = await (await page.request.get("/api/v1/library-map")).json();
  expect(map.seeded).toBe(true);
  expect(map.organized_items).toBe(map.total_items);
  const topics = (map.categories as Node[]).filter((c) => !c.github).flatMap((c) => c.children.map((t) => ({ ...t, category: c.name })));
  const biggest = topics.sort((a, b) => b.item_count - a.item_count)[0]!;
  expect(biggest.item_count).toBeGreaterThan(0);

  // v2 (D-81): Home is the bento landing page (the old /home address redirects). Its Topics tile reads the map,
  // organizing needed no button, and the navigation is Home, Knowledge, Ask, Research, Import and Data (Saved is
  // reached from Home). Browse by topic lives under Saved > Everything.
  await page.goto("/home");
  await expect(page).toHaveURL(/\/$/);
  await ready(page, "ready");
  await expect(page.getByRole("button", { name: /organize/i })).toHaveCount(0);
  const nav = page.getByRole("navigation", { name: "Primary" });
  await expect(nav.getByRole("link")).toHaveText(["Home", "Knowledge", "Ask", "Research", "Import", "Data"]);
  await expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("link", { name: "Learning", exact: true })).toHaveCount(0);
  await expect(page.getByTestId("home-topics")).toContainText(`Browse all ${map.total_items.toLocaleString("en-US")}`);
  await expect(page.locator("[data-shelf='shelf-recent']")).toBeVisible();   // supporting section below the bento
  expect(await axeViolations(page), "Home: axe WCAG A/AA").toEqual([]);
  expect(await targetOffenders(page), "Home: target size").toEqual([]);
  await page.goto("/library?view=everything");
  await ready(page, "ready");
  await expect(page.getByTestId("library-map")).toHaveAttribute("data-map-state", "seeded");
  await expect(page.getByTestId("map-job")).toHaveCount(0);           // nothing left to sort, nothing to say
  await expect(page.getByTestId("category-cards").locator("article")).toHaveCount(map.categories.length);
  const card = page.locator(`article[data-category="${biggest.category}"]`);
  await expect(card.getByRole("link", { name: new RegExp(`^${biggest.name.replace(/[.*+?^${}()|[\]\\&]/g, "\\$&")} ${biggest.item_count}$`) })).toBeVisible();
  expect(await axeViolations(page), "Saved: axe WCAG A/AA").toEqual([]);
  expect(await targetOffenders(page), "Saved: target size").toEqual([]);

  // Nested browsing: a topic page lists its posts with the reason each one is there, sortable.
  await card.getByRole("link", { name: new RegExp(`^${biggest.name.replace(/[.*+?^${}()|[\]\\&]/g, "\\$&")} `) }).click();
  await ready(page, "ready");
  await expect(page.getByRole("heading", { level: 1, name: biggest.name })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(biggest.category);
  // Alphabetical sorts follow the server's order (card heading, then text), in both directions.
  for (const sort of ["a_z", "z_a"]) {
    const expected = await (await page.request.get(`/api/v1/library-map/nodes/${biggest.id}?sort=${sort}`)).json();
    await page.getByRole("combobox", { name: "Sort posts" }).selectOption(sort);
    await expect(page.locator("main a[href^='/items/']:not([href$='#learn'])").first())
      .toHaveAttribute("href", `/items/${expected.items[0].item.id}`);
  }
  await page.getByRole("combobox", { name: "Sort posts" }).selectOption("best_match");
  await expect(page.getByTestId("placement-reason").first()).toContainText(/Auto \((keyword and meaning|clear meaning|keyword)\)/);
  expect(await axeViolations(page), "topic page: axe WCAG A/AA").toEqual([]);
  expect(await targetOffenders(page), "topic page: target size").toEqual([]);
  const topicUrl = page.url();

  // From a post to Learn, and an owner correction that is remembered.
  await page.getByRole("link", { name: "Learn", exact: true }).first().click();
  await ready(page, "ready");
  await expect(page).toHaveURL(/\/items\/[0-9a-f]{32}#learn$/);
  await expect(page.getByRole("region", { name: "Learn", exact: true })).toBeVisible();
  const placements = page.getByRole("region", { name: "Topic map" });
  await expect(placements).toHaveAttribute("data-status", "placed");
  const remove = placements.getByRole("button", { name: new RegExp(`^Remove from .*${biggest.name.replace(/[.*+?^${}()|[\]\\&]/g, "\\$&")}$`) });
  await remove.click();
  await expect(placements.getByRole("status")).toContainText("It will not be placed there again automatically.");
  await expect(placements).toContainText(`Kept out of: ${biggest.category} › ${biggest.name}.`);
  const itemId = /\/items\/([0-9a-f]{32})/.exec(page.url())?.[1];
  const view = await (await page.request.get(`/api/v1/items/${itemId}/placements`)).json();
  expect(view.rejected.map((p: { node_id: string }) => p.node_id)).toContain(biggest.id);

  // Review inbox (v2: Saved > Review; the old /home/review address redirects): accept a suggestion; the choice is
  // the owner's from now on.
  await page.goto("/home/review");
  await expect(page).toHaveURL(/\/library\?view=review/);
  await expect(page.locator('[data-ui-state="ready"], [data-ui-state="empty"]').first()).toBeVisible();
  const entries = page.locator("[data-review-item]");
  if (await entries.count()) {
    const first = entries.first();
    const reviewed = await first.getAttribute("data-review-item");
    await first.getByRole("button", { name: /^Put in / }).first().click();
    await expect(page.getByRole("status").filter({ hasText: /^Placed in / })).toBeVisible();
    const after = await (await page.request.get(`/api/v1/items/${reviewed}/placements`)).json();
    expect([after.status, after.decided_by, after.placed[0].origin]).toEqual(["placed", "owner", "manual"]);
  }

  // Optional, collapsed at the bottom and never automatic: Sarvam decides a few review posts within a cap; the
  // cost lands on the shared allowance.
  const before = await (await page.request.get("/api/v1/library-map/status")).json();
  expect(before.budget.requests, "nothing was sent to Sarvam without the owner starting it").toBe(learnRequests);
  if (before.review_count > 0) {
    const n = Math.min(8, before.review_count);
    // Known limitation (found 2026-11-12, D-81 repair verification; pre-existing since D-78): the organizer's one
    // thread finishes a whole index pass (passages, then the knowledge graph) before it claims a newly queued job,
    // so on 620 posts a decision can wait minutes. This spec waits for that pass, then checks the decision itself.
    await expect.poll(async () => (await (await page.request.get("/api/v1/knowledge")).json()).pending,
      { timeout: 300_000, intervals: [2_000] }).toBe(false);
    await expect.poll(async () => (await (await page.request.get("/api/v1/library-map/status")).json()).running,
      { timeout: 300_000, intervals: [2_000] }).toBe(false);
    const panel = page.getByTestId("sarvam-panel");
    await expect(panel.getByRole("spinbutton", { name: "Posts to decide" })).toBeHidden();
    await panel.getByText("Optional: let Sarvam pick topics for you").click();
    await panel.getByRole("spinbutton", { name: "Posts to decide" }).fill(String(n));
    await panel.getByRole("button", { name: new RegExp(`^Decide ${n} posts?`) }).click();
    await expect(panel.getByTestId("decide-result")).toContainText(`Sarvam decided ${n} post${n === 1 ? "" : "s"}: ${n} placed, 0 fit nothing.`, { timeout: 60_000 });
    const after = await (await page.request.get("/api/v1/library-map/status")).json();
    expect(after.budget.requests).toBe(before.budget.requests + 1);
    expect(after.budget.spent_micros).toBeGreaterThan(before.budget.spent_micros);
    expect(after.review_count).toBe(before.review_count - n);
    expect(await axeViolations(page), "review page: axe WCAG A/AA").toEqual([]);
    expect(await targetOffenders(page), "review page: target size").toEqual([]);
  }

  // Every saved post stays reachable under Saved > Posts.
  await page.getByRole("tab", { name: "Posts", exact: true }).click();
  await expect(page).toHaveURL(/\/library\?view=posts/);
  await expect(page.getByRole("heading", { level: 1, name: "Saved" })).toBeVisible();
  const posts = (await (await page.request.get("/api/v1/items")).json()).total;   // the map also counts starred repositories
  await expect(page.getByRole("status").filter({ hasText: `Showing 25 of ${posts} items` })).toBeVisible();

  // Search on Home fuses exact words (FTS5) with meaning (local vectors).
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Home" }).click();
  await ready(page, "ready");
  await page.getByRole("searchbox", { name: "Search topics and posts" }).fill("Postgres logical replication");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const results = page.getByTestId("map-search-results");
  await expect(results.getByRole("heading", { name: "Results for “Postgres logical replication”" })).toBeVisible();
  await expect(results.locator("li a[href^='/items/']").first()).toBeVisible();

  // Editing: a new subtopic under the topic; it starts empty and appears in the tree.
  await page.goto(topicUrl);
  await ready(page, "ready");
  await page.getByRole("textbox", { name: `New subtopic inside ${biggest.name}` }).fill("Integrated subtopic");
  await page.getByRole("button", { name: "Add subtopic" }).click();
  await ready(page, "empty");
  await expect(page.getByRole("heading", { level: 1, name: "Integrated subtopic" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(biggest.name);
});
