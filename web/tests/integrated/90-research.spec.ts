// Phase 3 M5/M6 research against the real loopback FastAPI through the production proxy, after 70-learning
// set the explicit offline-fake policy. The integrated server runs without research fetching and without any
// worker: a fetch is honestly refused with its fixed code. Everything the UI claims is checked against the real
// backend. Plans, Brainstorms and the library-wide /connections page were retired (2026-11-05): their pages and
// API routes must be gone; item-level connections stay on item pages.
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

test.describe("retired routes", () => {
  test.use({ allowedConsole: [/status of 404/] });   // the retired pages answer 404 by design

  test("retired Plans, Brainstorms and library-wide Connections have no pages or API routes", async ({ page, baseURL }) => {
    for (const path of ["/plans", `/plans/${"a".repeat(32)}`, `/brainstorms/${"b".repeat(32)}`, "/connections"]) {
      const response = await page.goto(path);
      expect(response?.status(), path).toBe(404);
      await ready(page, "not-found");
    }
    const headers = { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": await csrf(page.request) };
    for (const path of ["/api/v1/plans", "/api/v1/brainstorms", "/api/v1/connections"]) {
      expect((await page.request.get(path)).status(), path).toBe(404);
    }
    const create = await page.request.post("/api/v1/plans", { headers, data: { body: { goal: "x" }, client_operation_id: "retired-plan-0001" } });
    expect(create.status()).toBe(413);   // an unknown write route accepts no body: refused before any handler
    const draft = await page.request.post("/api/v1/drafts", { headers, data: { kind: "plan", parent_id: "c".repeat(32), client_operation_id: "retired-draft-0001" } });
    expect(draft.status()).toBe(400);
    expect((await draft.json()).error.code).toBe("invalid_request");
  });
});
