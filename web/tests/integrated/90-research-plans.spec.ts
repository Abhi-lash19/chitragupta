// Phase 3 M5-M7 against the real loopback FastAPI through the production proxy, after 70-learning set the
// explicit offline-fake policy. The integrated server runs without research fetching and without any worker:
// a fetch is honestly refused with its fixed code, and a model draft stays queued until cancelled (proposals
// are made only by the owner's `learning-run --work drafts`, which this run never starts). Everything the UI
// claims is checked against the real backend.
import { ORIGIN_HEADERS, csrf, expect, ready, test } from "./support";

test.use({ allowedConsole: [/status of 4(09|12)/] });   // the deliberate refusals below

test("research: exact grants, an honestly refused fetch, report review, revocation and deletion", async ({ page, baseURL }) => {
  await page.goto("/research");
  await ready(page, "empty");
  await page.getByRole("textbox", { name: "Research question" }).fill("Integrated synthetic research question");
  await page.getByRole("button", { name: "Start research" }).click();
  await expect(page).toHaveURL(/\/research\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  const id = new URL(page.url()).pathname.split("/").pop()!;
  const session = async () => (await page.request.get(`/api/v1/research/${id}`)).json();
  expect((await session()).permissions).toEqual([]);

  const addresses = page.getByRole("region", { name: "Addresses", exact: true });
  await addresses.getByRole("textbox", { name: "Address to research" }).fill("https://example.org/synthetic/integrated");
  await addresses.getByRole("button", { name: "Add address" }).click();
  await expect(addresses.getByRole("button", { name: "Fetch address 1" })).toBeDisabled();

  const permissions = page.getByRole("region", { name: "Permissions", exact: true });
  await permissions.getByRole("group", { name: /^Address 1:/ }).getByRole("checkbox", { name: "Fetch this exact URL" }).check();
  await permissions.getByRole("button", { name: "Review and grant…" }).click();
  const review = page.getByRole("dialog", { name: "Grant exactly these?" });
  await expect(review.getByTestId("grant-review").locator("li")).toHaveText(["Fetch this exact URL — Address 1"]);
  await review.getByRole("button", { name: "Grant exactly these" }).click();
  await expect(permissions.getByText("Granted 1 permission.")).toBeVisible();
  const granted = await session();
  expect(granted.permissions.map((p: { action: string; active: boolean; resource_id: string }) => [p.action, p.active, p.resource_id]))
    .toEqual([["fetch_exact_url", true, granted.resources[0].id]]);

  // The integrated server starts without research fetching: the refusal and its code are shown, nothing is recorded.
  await addresses.getByRole("button", { name: "Fetch address 1" }).click();
  await expect(addresses.getByText("Fetching is turned off on this server. Nothing was fetched. (research_fetch_disabled)")).toBeVisible();
  expect((await session()).fetches).toEqual([]);

  const report = page.getByRole("region", { name: "Report", exact: true });
  await expect(report.getByRole("button", { name: "Save as version 1" })).toBeDisabled();
  await permissions.getByRole("group", { name: "This question" }).getByRole("checkbox", { name: "Save report versions" }).check();
  await permissions.getByRole("button", { name: "Review and grant…" }).click();
  await review.getByRole("button", { name: "Grant exactly these" }).click();
  await expect(review).toBeHidden();
  await expect(report.getByRole("button", { name: "Save as version 1" })).toBeEnabled();
  await report.getByRole("textbox", { name: "New report version" }).fill("Integrated synthetic report text.");
  await report.getByRole("button", { name: "Save as version 1" }).click();
  await expect(report.getByText("Saved as report version 1. Earlier versions are kept.")).toBeVisible();
  await report.getByRole("button", { name: "Accept version 1" }).click();
  await expect(report.getByText("Accepted by you")).toBeVisible();
  const saved = await (await page.request.get(`/api/v1/research/${id}/report`)).json();
  expect(saved.versions.map((v: { number: number; author: string; fake: boolean; review: { decision: string } }) => [v.number, v.author, v.fake, v.review.decision]))
    .toEqual([[1, "user", false, "accepted"]]);

  const assessments = page.getByRole("region", { name: "Assessments", exact: true });
  await assessments.getByRole("textbox", { name: "Claim" }).fill("The integrated session has no evidence yet.");
  await assessments.getByRole("combobox", { name: "Label" }).selectOption("insufficient");
  await assessments.getByRole("button", { name: "Save assessment" }).click();
  await expect(assessments.getByText("Assessment saved.")).toBeVisible();
  expect((await (await page.request.get(`/api/v1/research/${id}/assessments`)).json()).assessments
    .map((a: { label: string; author: string }) => [a.label, a.author])).toEqual([["insufficient", "user"]]);

  // A report would disclose evidence: with none permitted, asking is blocked here and refused by the API.
  await expect(page.getByTestId("sarvam-research").getByRole("button", { name: "Write report with Sarvam" })).toBeDisabled();
  const headers = { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": await csrf(page.request) };
  const sarvam = await page.request.post(`/api/v1/research/${id}/report/sarvam`, { headers });
  expect(sarvam.status()).toBe(403);
  expect((await sarvam.json()).error.code).toBe("permission_required");
  const refused = await page.request.post("/api/v1/drafts", { headers, data: { kind: "research_draft", parent_id: id, client_operation_id: "integrated-research-draft" } });
  expect(refused.status()).toBe(403);
  expect((await refused.json()).error.code).toBe("permission_required");

  await permissions.getByRole("button", { name: "Revoke: Fetch this exact URL — Address 1" }).click();
  await expect(addresses.getByRole("button", { name: "Fetch address 1" })).toBeDisabled();
  const after = await session();
  expect(after.permissions.find((p: { action: string }) => p.action === "fetch_exact_url").active).toBe(false);

  await page.getByRole("button", { name: "Delete research…" }).click();
  await page.getByRole("dialog", { name: "Delete this research?" }).getByRole("button", { name: "Delete research" }).click();
  await ready(page, "deleted");
  expect((await page.request.get(`/api/v1/research/${id}`)).status()).toBe(404);
});

test("plans and brainstorms: tracked steps with stable IDs, a refused stale edit, queued and cancelled drafts", async ({ page, baseURL }) => {
  await page.goto("/plans");
  await ready(page, "empty");
  await page.getByRole("button", { name: "New plan…" }).click();
  const create = page.getByRole("dialog", { name: "New plan" });
  await create.getByRole("textbox", { name: "Goal" }).fill("Integrated synthetic plan");
  await create.getByRole("textbox", { name: "Step 1 title" }).fill("First step");
  await create.getByRole("button", { name: "Add step" }).click();
  await create.getByRole("textbox", { name: "Step 2 title" }).fill("Second step");
  await create.getByRole("button", { name: "Create plan" }).click();
  await expect(page).toHaveURL(/\/plans\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  const id = new URL(page.url()).pathname.split("/").pop()!;
  const plan = async () => (await page.request.get(`/api/v1/plans/${id}`)).json();
  const created = await plan();
  const ids = created.body.steps.map((s: { id: string }) => s.id);
  expect(created.body.steps.map((s: { title: string; status: string }) => [s.title, s.status])).toEqual([["First step", "todo"], ["Second step", "todo"]]);
  await expect(page.getByRole("button", { name: /perform|execute|run step|start step/i })).toHaveCount(0);

  await page.getByRole("combobox", { name: "Status of step 1" }).selectOption("doing");
  await expect(page.getByText("Step 1 marked “Doing”.")).toBeVisible();
  await page.getByRole("button", { name: "Edit plan…" }).click();
  const edit = page.getByRole("dialog", { name: "Edit plan" });
  await edit.getByRole("button", { name: "Move step 2 up" }).click();
  await edit.getByRole("button", { name: "Save as new version" }).click();
  await expect(page.getByText("Saved as a new version. Earlier versions are kept.")).toBeVisible();
  const edited = await plan();
  expect(edited.body.steps.map((s: { id: string; status: string }) => [s.id, s.status])).toEqual([[ids[1], "todo"], [ids[0], "doing"]]);
  expect(edited.versions.map((v: { author: string }) => v.author)).toEqual(["user", "user", "user"]);

  // A change made elsewhere (here: directly through the API) makes the page's version stale: the edit is refused.
  const headers = { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": await csrf(page.request) };
  const elsewhere = await page.request.put(`/api/v1/plans/${id}/steps/${ids[1]}`, { headers: { ...headers, "If-Match": String(edited.version) }, data: { status: "done" } });
  expect(elsewhere.status()).toBe(200);
  await page.getByRole("button", { name: "Edit plan…" }).click();
  await edit.getByRole("textbox", { name: "Goal" }).fill("This edit must not overwrite");
  await edit.getByRole("button", { name: "Save as new version" }).click();
  await expect(edit.getByText("This changed since you looked — review and retry. Nothing was overwritten.")).toBeVisible();
  expect((await plan()).body.goal).toBe("Integrated synthetic plan");
  await edit.getByRole("button", { name: "Close and reload the plan" }).click();
  await expect(page.locator("[data-step-status=done]")).toHaveCount(1);

  const drafts = page.getByTestId("drafts-panel");
  await drafts.getByRole("button", { name: "Ask for a model draft" }).click();
  await expect(drafts.getByText(/^Asked for a model draft\. Queued\. It is made only when you run/)).toBeVisible();
  const queued = drafts.getByRole("list", { name: "Drafts" }).locator(":scope > li").first();
  await expect(queued).toHaveAttribute("data-draft-state", "queued");
  await page.reload();
  await ready(page, "ready");
  await expect(queued).toHaveAttribute("data-draft-state", "queued");   // no worker runs: still honestly queued
  await queued.getByRole("button", { name: "Cancel request" }).click();
  await expect(queued).toHaveAttribute("data-draft-state", "cancelled");
  const listed = await (await page.request.get(`/api/v1/drafts?kind=plan&parent_id=${id}`)).json();
  expect(listed.drafts.map((d: { state: string; proposal: unknown }) => [d.state, d.proposal])).toEqual([["cancelled", null]]);

  await page.getByRole("button", { name: "Pause plan" }).click();
  await expect(page.getByRole("button", { name: "Resume plan" })).toBeVisible();
  await page.getByRole("button", { name: "Abandon…" }).click();
  await page.getByRole("dialog", { name: "Abandon this plan?" }).getByRole("button", { name: "Abandon plan" }).click();
  await expect(page.getByRole("combobox", { name: "Status of step 1" })).toBeDisabled();
  expect((await plan()).state).toBe("abandoned");

  await page.goto("/plans");
  await ready(page, "ready");
  await page.getByRole("button", { name: "New brainstorm…" }).click();
  const selector = page.getByRole("dialog", { name: "New brainstorm" });
  await selector.getByRole("textbox", { name: "What do you want to brainstorm?" }).fill("Integrated synthetic brainstorm");
  await selector.getByRole("checkbox").nth(0).check();
  await selector.getByRole("checkbox").nth(1).check();
  await selector.getByRole("button", { name: "Create brainstorm" }).click();
  await expect(page).toHaveURL(/\/brainstorms\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  const brainstormId = new URL(page.url()).pathname.split("/").pop()!;
  await expect(page.getByText("Speculative", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Write a new version…" }).click();
  const version = page.getByRole("dialog", { name: "New brainstorm version" });
  await version.getByRole("textbox", { name: "Uses" }).fill("An integrated idea");
  await version.getByRole("button", { name: "Save as new version" }).click();
  await expect(page.getByRole("region", { name: "Ideas, version 1" }).getByText("An integrated idea")).toBeVisible();
  const brainstorm = await (await page.request.get(`/api/v1/brainstorms/${brainstormId}`)).json();
  expect(brainstorm.speculative).toBe(true);
  expect(brainstorm.items).toHaveLength(2);
  expect(brainstorm.versions.map((v: { author: string; uses: string[] }) => [v.author, v.uses])).toEqual([["user", ["An integrated idea"]]]);

  await page.getByRole("button", { name: "Delete brainstorm…" }).click();
  await page.getByRole("dialog", { name: "Delete this brainstorm?" }).getByRole("button", { name: "Delete brainstorm" }).click();
  await ready(page, "deleted");
  expect((await page.request.get(`/api/v1/brainstorms/${brainstormId}`)).status()).toBe(404);

  await page.goto("/connections");
  await ready(page);
  type Pair = { item_a: string; item_b: string };
  const pairs = async (): Promise<Pair[]> => (await (await page.request.get("/api/v1/connections")).json()).connections;
  const before = await pairs();
  if (before.length) {
    // The list is bounded, so another pair may take the dismissed one's place: check that exact pair is gone.
    const first = before[0]!;
    await page.getByRole("button", { name: "Dismiss connection 1", exact: true }).click();
    await expect(page.getByText("Connection 1 dismissed.", { exact: false })).toBeVisible();
    expect((await pairs()).some((p) => p.item_a === first.item_a && p.item_b === first.item_b)).toBe(false);
  } else {
    await ready(page, "empty");
  }
});
