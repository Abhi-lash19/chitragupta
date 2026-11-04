// Phase 3 M5/M6 research sessions in mock mode (UI evidence only; backend evidence lives in the Python suites
// and the integrated run). Permissions are granted exactly as reviewed, gated actions say what they need, a
// disabled fetcher is reported with its fixed code, and model drafts are labelled and adopted only explicitly.
import type { Page } from "@playwright/test";
import { hexId } from "../../src/mocks/mock-knowledge";
import { axeViolations, expect, ready, targetOffenders, test } from "./support";

test.beforeEach(({}, info) => {
  test.skip(!["mobile-360", "desktop-1024"].includes(info.project.name), "research flows run at 360 and 1024 px");
});

const SEEDED = `/research/${hexId("research", "seed-1")}`;
const region = (page: Page, name: string) => page.getByRole("region", { name, exact: true });
const resource = (page: Page, n: number) => region(page, "Addresses").locator(`[data-resource="${n}"]`);

test("starting research records only the question; fetching waits for an exact, reviewed grant", async ({ page }) => {
  await page.goto("/research");
  await ready(page, "ready");
  await expect(page.getByRole("list", { name: "Research sessions" }).getByRole("link")).toHaveCount(2);
  await page.getByRole("textbox", { name: "Research question" }).fill("What do synthetic posts say about caching?");
  await page.getByRole("button", { name: "Start research" }).click();
  await expect(page).toHaveURL(/\/research\/[0-9a-f]{32}$/);
  await ready(page, "ready");
  await expect(page.getByRole("heading", { level: 1, name: "What do synthetic posts say about caching?" })).toBeVisible();
  await expect(region(page, "Permissions").getByText("Nothing has been allowed.")).toBeVisible();

  await region(page, "Addresses").getByRole("textbox", { name: "Address to research" }).fill("https://example.org/synthetic/caching");
  await region(page, "Addresses").getByRole("button", { name: "Add address" }).click();
  await expect(region(page, "Addresses").getByText("Address added. Nothing is fetched until you allow it.")).toBeVisible();
  await expect(resource(page, 1).getByRole("button", { name: "Fetch address 1" })).toBeDisabled();
  await expect(resource(page, 1).getByText("Needs “Fetch this exact URL” for this address.")).toBeVisible();

  const permissions = region(page, "Permissions");
  await permissions.getByRole("group", { name: /^Address 1:/ }).getByRole("checkbox", { name: "Fetch this exact URL" }).check();
  await expect(permissions.getByTestId("grant-count")).toHaveText("1 selected to grant");
  await permissions.getByRole("button", { name: "Review and grant…" }).click();
  const review = page.getByRole("dialog", { name: "Grant exactly these?" });
  await expect(review.getByTestId("grant-review").locator("li")).toHaveText(["Fetch this exact URL — Address 1"]);
  expect(await axeViolations(page), "axe on the grant review dialog").toEqual([]);
  expect(await targetOffenders(page)).toEqual([]);
  await review.getByRole("button", { name: "Grant exactly these" }).click();
  await expect(permissions.getByText("Granted 1 permission.")).toBeVisible();
  await expect(permissions.getByRole("list", { name: "Permission ledger" }).locator("[data-permission-active=true]")).toHaveCount(1);

  await resource(page, 1).getByRole("button", { name: "Fetch address 1" }).click();
  // Fetch allowed, saving text not: the page is requested, nothing becomes evidence.
  await expect(resource(page, 1).getByTestId("fetch-result")).toContainText("Last fetch: Fetched (save_not_permitted)");
  await expect(region(page, "Evidence").getByText("No evidence saved.")).toBeVisible();
});

test("revoking takes effect immediately and editing the question ends permissions for the old wording", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  const ledger = region(page, "Permissions").getByRole("list", { name: "Permission ledger" });
  await expect(ledger.locator("[data-permission-active=true]")).toHaveCount(3);
  await expect(resource(page, 1).getByRole("button", { name: "Fetch address 1" })).toBeEnabled();
  await ledger.getByRole("button", { name: "Revoke: Fetch this exact URL — Address 1" }).click();
  await expect(region(page, "Permissions").getByText("Revoked: Fetch this exact URL — Address 1.")).toBeVisible();
  await expect(ledger.locator("[data-permission-active=true]")).toHaveCount(2);
  await expect(resource(page, 1).getByRole("button", { name: "Fetch address 1" })).toBeDisabled();

  await page.getByRole("button", { name: "Edit question" }).click();
  await page.getByRole("textbox", { name: "Research question" }).fill("A reworded synthetic question about indexes.");
  await page.getByRole("button", { name: "Save question" }).click();
  await expect(page.getByText("Saved as question version 2.", { exact: false })).toBeVisible();
  await expect(ledger.locator("[data-permission-active=true]")).toHaveCount(0);
  await expect(page.getByText("Question version 2", { exact: true })).toBeVisible();
});

test("a server without research fetching reports its fixed code and nothing is fetched", async ({ page }) => {
  await page.goto(`${SEEDED}?scenario=research-fetch-off`);
  await ready(page, "ready");
  await expect(resource(page, 1).getByTestId("fetch-result")).toContainText("Last fetch: Fetched (ok)");
  await resource(page, 1).getByRole("button", { name: "Fetch address 1" }).click();
  await expect(region(page, "Addresses").getByText("Fetching is turned off on this server. Nothing was fetched. (research_fetch_disabled)")).toBeVisible();
  await expect(region(page, "Evidence").getByRole("list", { name: "Saved evidence" }).locator(":scope > li")).toHaveCount(1);
});

test("assessments need exact quotes from saved evidence; deleting evidence weakens them", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  const card = region(page, "Assessments");
  await region(page, "Evidence").getByRole("button", { name: "Show text of evidence 1" }).click();
  const text = page.getByRole("dialog", { name: "Evidence text" });
  await expect(text.getByTestId("evidence-text")).toContainText("Invented mock page text.");
  await text.getByRole("button", { name: "Close" }).last().click();

  await card.getByRole("textbox", { name: "Claim" }).fill("Indexes cost extra writes.");
  await card.getByRole("textbox", { name: "Quote, copied exactly" }).fill("They cost extra writes and STORAGE.");
  await card.getByRole("button", { name: "Save assessment" }).click();
  await expect(card.getByText("Quote 1 does not appear exactly in the chosen evidence.", { exact: false })).toBeVisible();
  await card.getByRole("textbox", { name: "Quote, copied exactly" }).fill("They cost extra writes and storage.");
  await card.getByRole("button", { name: "Save assessment" }).click();
  await expect(card.getByText("Assessment saved.")).toBeVisible();
  const list = card.getByRole("list", { name: "Assessments" }).locator(":scope > li");
  await expect(list).toHaveCount(2);
  await expect(list.last()).toContainText("1 exact quote from 1 independent extract");

  await card.getByRole("textbox", { name: "Claim" }).fill("Whether indexes always help is unknown.");
  await card.getByRole("combobox", { name: "Label" }).selectOption("insufficient");
  await card.getByRole("button", { name: "Save assessment" }).click();
  await expect(list).toHaveCount(3);

  await region(page, "Evidence").getByRole("button", { name: "Delete evidence 1" }).click();
  await page.getByRole("dialog", { name: "Delete this evidence?" }).getByRole("button", { name: "Delete evidence" }).click();
  await expect(region(page, "Evidence").getByText("No evidence saved.")).toBeVisible();
  await expect(card.getByText("Cited evidence was deleted")).toHaveCount(2);
});

test("report versions need the save permission and are reviewed only by the person", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  const report = region(page, "Report");
  await expect(report.getByText("No report yet.")).toBeVisible();
  await expect(report.getByTestId("report-permission")).toHaveText("Saving needs “Save report versions”.");
  await expect(report.getByRole("button", { name: "Save as version 1" })).toBeDisabled();

  const permissions = region(page, "Permissions");
  await permissions.getByRole("group", { name: "This question" }).getByRole("checkbox", { name: "Save report versions" }).check();
  await permissions.getByRole("button", { name: "Review and grant…" }).click();
  await page.getByRole("dialog", { name: "Grant exactly these?" }).getByRole("button", { name: "Grant exactly these" }).click();
  await expect(report.getByRole("button", { name: "Save as version 1" })).toBeEnabled();
  await report.getByRole("textbox", { name: "New report version" }).fill("My synthetic summary: indexes trade write cost for faster reads.");
  await report.getByRole("button", { name: "Save as version 1" }).click();
  await expect(report.getByText("Saved as report version 1. Earlier versions are kept.")).toBeVisible();
  await expect(report.getByText("Your text", { exact: true })).toBeVisible();
  await report.getByRole("button", { name: "Accept version 1" }).click();
  await expect(report.getByText("Accepted by you")).toBeVisible();
  await expect(report.getByRole("button", { name: "Accept version 1" })).toHaveCount(0);
});

test("Sarvam proposes sources only as addresses to add, and a report needs every permission first", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  const sarvam = page.getByTestId("sarvam-research");
  await expect(sarvam.getByText("Sarvam sees nothing yet: sharing the question is off.")).toBeVisible();
  await expect(sarvam.getByRole("button", { name: "Write report with Sarvam" })).toBeDisabled();

  // Not shared: Sarvam is not asked at all.
  await sarvam.getByRole("button", { name: "Suggest sources" }).click();
  const steps = sarvam.getByRole("list", { name: "Sarvam steps" }).locator(":scope > li");
  await expect(steps.first()).toHaveAttribute("data-run-state", "done");
  await expect(steps.first().getByText(/Sarvam was not asked: sharing the question is off\./)).toBeVisible();

  const permissions = region(page, "Permissions");
  const question = permissions.getByRole("group", { name: "This question" });
  await question.getByRole("checkbox", { name: "Share the question and its saved item with Sarvam" }).check();
  await question.getByRole("checkbox", { name: "Save report versions" }).check();
  await permissions.getByRole("button", { name: "Review and grant…" }).click();
  await page.getByRole("dialog", { name: "Grant exactly these?" }).getByRole("button", { name: "Grant exactly these" }).click();
  await expect(page.getByRole("dialog", { name: "Grant exactly these?" })).toBeHidden();

  // Shared: a proposed page is listed, labelled, and only becomes an unfetched address when added.
  await sarvam.getByRole("button", { name: "Suggest sources" }).click();
  const suggestions = page.getByRole("list", { name: "Suggested sources" }).locator(":scope > li");
  await expect(suggestions).toHaveCount(1);
  await expect(suggestions.first().getByText("Proposed by Sarvam", { exact: true })).toBeVisible();
  await suggestions.first().getByRole("button", { name: /^Add / }).click();
  await expect(suggestions.first().getByText("Added", { exact: true })).toBeVisible();
  await expect(region(page, "Addresses").getByTestId("resource-url").last()).toHaveText("https://example.org/synthetic/suggested-page");
  await expect(region(page, "Addresses").getByRole("button", { name: "Fetch address 3" })).toBeDisabled();

  // Everything is allowed now; this mock server has no Sarvam, so the refusal is shown and nothing is saved.
  await sarvam.getByRole("button", { name: "Write report with Sarvam" }).click();
  await expect(sarvam.getByText("Sarvam is turned off on this server. Start it with Learn enabled. (learn_disabled)")).toBeVisible();
  await expect(region(page, "Report").getByText("No report yet.")).toBeVisible();
});

test("closing a session ends every permission and hides actions; deleting asks first", async ({ page }) => {
  await page.goto(SEEDED);
  await ready(page, "ready");
  await page.getByRole("button", { name: "Close session…" }).click();
  await page.getByRole("dialog", { name: "Close this session?" }).getByRole("button", { name: "Close session" }).click();
  await expect(page.getByText("Closed. Every permission stopped applying; what was saved is kept.")).toBeVisible();
  await expect(region(page, "Permissions").locator("[data-permission-active=true]")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Fetch address/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Suggest sources" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Write report with Sarvam" })).toHaveCount(0);

  await page.getByRole("button", { name: "Delete research…" }).click();
  await page.getByRole("dialog", { name: "Delete this research?" }).getByRole("button", { name: "Delete research" }).click();
  await ready(page, "deleted");
  await page.getByRole("link", { name: "Back to research" }).click();
  await ready(page, "ready");
  await expect(page.getByRole("list", { name: "Research sessions" }).getByRole("link")).toHaveCount(1);
});
