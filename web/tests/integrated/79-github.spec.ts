// GitHub Stars against the real stack: the real `serve` synced the harness's loopback GitHub stand-in (three
// invented repositories, an invented token) automatically at startup. Learn answers come from the loopback
// Sarvam stand-in; the source files a code question needs are read from the stand-in at its exact commit.
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

const COMMIT = "e2e0000000000000000000000000000000000e2e";

test("GitHub Stars: automatic and manual sync, topics, README page and repository Learn with file references", async ({ page }) => {
  test.setTimeout(240_000);
  // Synced automatically when the server started; Sync now runs again (incremental: nothing new to download).
  await page.goto("/import");
  const card = page.getByTestId("github-stars");
  await expect(card).toHaveAttribute("data-configured", "true");
  await expect(card.getByTestId("github-run")).toHaveAttribute("data-run-state", "done");
  await expect(card).toContainText("3 repositories");
  await card.getByRole("button", { name: "Sync now" }).click();
  await expect(card.getByTestId("github-run")).toContainText("3 starred repositories checked, 0 new, 0 updated, 0 READMEs saved", { timeout: 60_000 });

  // Organized like posts: the GitHub category holds every repository.
  await expect.poll(async () => {
    const status = await (await page.request.get("/api/v1/library-map/status")).json();
    return status.pending_items === 0 && !status.running;
  }, { timeout: 120_000, intervals: [1_000] }).toBe(true);
  const tree = await (await page.request.get("/api/v1/library-map")).json();
  expect(tree.categories.find((c: { name: string }) => c.name === "GitHub").item_count).toBeGreaterThanOrEqual(3);
  await page.goto("/");
  await ready(page, "ready");
  // v2 (D-81): Home's Topics tile lists the GitHub category (the category cards live under Saved > Everything).
  await expect(page.getByTestId("home-topics").getByRole("link", { name: /^GitHub\s*\d/ })).toBeVisible();
  await page.getByRole("searchbox", { name: "Search topics and posts" }).fill("planloop");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const repoCard = page.getByTestId("map-search-results").locator('a[data-source="github"]').filter({ hasText: "e2e-octo/planloop" });
  await expect(repoCard).toContainText("Python");
  await repoCard.click();

  // The repository page: original README, details, topics panel.
  await ready(page, "ready");
  await expect(page).toHaveURL(/\/github\/[0-9a-f]{32}$/);
  await expect(page.getByRole("heading", { level: 1, name: "e2e-octo/planloop" })).toBeVisible();
  const readme = page.getByRole("region", { name: "README" });
  await expect(readme).toHaveAttribute("data-readme-state", "present");
  await expect(readme).toContainText("An invented agent framework: a planner calls tools and retries failed steps.");
  await expect(page.getByRole("region", { name: "Topic map" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open on GitHub" })).toHaveAttribute("href", "https://github.com/e2e-octo/planloop");
  expect(await axeViolations(page), "repository page: axe WCAG A/AA").toEqual([]);
  expect(await targetOffenders(page), "repository page: target size").toEqual([]);

  // Repository Learn: a code question reads exactly the named file at the exact commit, and says so.
  const learn = page.getByRole("region", { name: "Learn", exact: true });
  await learn.getByRole("textbox", { name: "Your question" }).fill("How does src/planloop/planner.py split a goal?");
  await learn.getByRole("button", { name: "Ask", exact: true }).click();
  const sources = learn.getByTestId("learn-sources").last();
  await expect(sources).toContainText("README.md (saved README)", { timeout: 60_000 });
  await expect(sources.getByRole("link", { name: `src/planloop/planner.py @ ${COMMIT.slice(0, 7)}` }))
    .toHaveAttribute("href", `https://github.com/e2e-octo/planloop/blob/${COMMIT}/src/planloop/planner.py`);
  await expect(learn.locator('li[data-role="assistant"]').last()).toHaveAttribute("data-state", "complete");
  const itemId = /\/github\/([0-9a-f]{32})/.exec(page.url())![1];
  const saved = await (await page.request.get(`/api/v1/items/${itemId}/learn`)).json();
  const answer = saved.messages.at(-1);
  expect(answer.sources.map((s: { kind: string; path: string; ref: string }) => [s.kind, s.path, s.kind === "file" ? s.ref : "-"]))
    .toEqual([["readme", "README.md", "-"], ["file", "src/planloop/planner.py", COMMIT]]);
  // After a reload the conversation and its references are still there.
  await page.reload();
  await ready(page, "ready");
  await expect(page.getByRole("region", { name: "Learn", exact: true }).getByTestId("learn-sources").last()).toContainText("src/planloop/planner.py");

  // A repository without a README says so plainly.
  const map = await (await page.request.get("/api/v1/library-map/search?q=shipit")).json();
  const shipit = map.items.find((i: { item: { author_label: string } }) => i.item.author_label === "e2e-octo/shipit");
  await page.goto(`/github/${shipit.item.id}`);
  await ready(page, "ready");
  await expect(page.getByRole("region", { name: "README" })).toContainText("This repository has no README.");
});
