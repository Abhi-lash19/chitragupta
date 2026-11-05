// Phase 3 M3/M4 against the real loopback FastAPI through the production proxy, after 70-learning set the
// explicit offline-fake policy. HTTP never runs the worker, so a lesson honestly stays without a generated
// version and tutor questions stay queued; everything persisted here is checked against the real backend.
import { ORIGIN_HEADERS, csrf, expect, ready, test } from "./support";

test("a lesson from an explicitly selected item: authored version, persisted progress, queued regeneration, tutor history and deletion", async ({ page, baseURL }) => {
  const list = await (await page.request.get("/api/v1/items?body_state=text_present&limit=1")).json();
  const item = await (await page.request.get(`/api/v1/items/${list.items[0].id}`)).json();
  await page.goto("/lessons");
  await ready(page, "empty");

  // D-72 retired the "Teach me" entry points on items and topics (the mock spec dropped them too); existing lessons
  // stay usable, so the lesson is made through the real API with the body the old dialog sent, then used in the UI.
  const headers = { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": await csrf(page.request) };
  const made = await page.request.post("/api/v1/lessons", { headers, data: {
    title: "Integrated synthetic lesson", objective: "The main idea of one synthetic post.", depth: "standard",
    sources: [{ item_id: item.id, revision_id: item.current_revision_id }], client_operation_id: "integrated-lesson-1",
  } });
  expect(made.status()).toBe(200);
  const id = (await made.json()).id as string;
  await page.goto(`/lessons/${id}`);
  await ready(page, "ready");
  await expect(page.getByTestId("lesson-pending")).toContainText("No version yet.");
  const created = await (await page.request.get(`/api/v1/lessons/${id}`)).json();
  expect(created.sources).toEqual([{ ordinal: 1, item_id: item.id, revision_id: item.current_revision_id, stale: false }]);
  expect(created.current_version_id).toBeNull();

  const content = page.getByRole("region", { name: /^(Lesson|Version \d+)$/ });
  await content.getByRole("button", { name: "Edit as a new version…" }).click();
  const edit = page.getByRole("dialog", { name: "Edit as a new version" });
  await edit.getByRole("textbox", { name: "Title" }).fill("My own overview");
  await edit.getByRole("textbox", { name: "Text" }).fill("In my words, the post shares one synthetic idea.");
  await edit.getByRole("button", { name: "Save as new version" }).click();
  await expect(edit).toBeHidden();
  const version = page.getByRole("region", { name: "Version 1" });
  await expect(version.getByText("Your edit", { exact: true })).toBeVisible();
  await expect(version.locator("[data-section-label=user_interpretation]")).toHaveCount(1);
  await version.getByRole("combobox", { name: "Your progress on section 1" }).selectOption("in_progress");
  await expect(version.getByText("Section 1 marked “In progress”.")).toBeVisible();

  await page.reload();
  await ready(page, "ready");
  await expect(page.getByRole("region", { name: "Version 1" }).getByRole("combobox", { name: "Your progress on section 1" })).toHaveValue("in_progress");
  await page.getByRole("button", { name: "Regenerate lesson" }).click();
  await expect(page.getByText(/^New version: Queued\. .*a generated version never replaces your edit\.$/)).toBeVisible();
  const after = await (await page.request.get(`/api/v1/lessons/${id}`)).json();
  expect(after.versions.map((v: { author: string }) => v.author)).toEqual(["user"]);

  const tutor = page.getByRole("region", { name: "Tutor" });
  await tutor.getByRole("textbox", { name: "Your question" }).fill("What is the main idea?");
  await tutor.getByRole("button", { name: "Ask" }).click();
  await expect(tutor.getByText("Sent. Queued. It is made only while the learning worker is running.")).toBeVisible();
  await page.reload();
  await ready(page, "ready");
  const turns = page.getByRole("list", { name: "Conversation" }).locator(":scope > li");
  await expect(turns).toHaveCount(1);
  await expect(turns.first().getByTestId("turn-state")).toHaveText("Waiting for an answer. Answers are made only while the learning worker is running.");
  await tutor.getByRole("button", { name: "Edit question 1" }).click();
  await tutor.getByRole("textbox", { name: "Edit question 1" }).fill("What is the single main idea?");
  await tutor.getByRole("button", { name: "Save edit" }).click();
  await expect(turns).toHaveCount(1);
  await expect(turns.first()).toContainText("What is the single main idea?");
  await tutor.getByRole("button", { name: "Delete question 1" }).click();
  await page.getByRole("dialog", { name: "Delete this question?" }).getByRole("button", { name: "Delete question" }).click();
  await expect(tutor.getByText("No questions yet.")).toBeVisible();
  await tutor.getByRole("button", { name: "Explain simply" }).click();
  await expect(turns).toHaveCount(1);
  await tutor.getByRole("button", { name: "Clear history…" }).click();
  await page.getByRole("dialog", { name: "Clear the tutor history?" }).getByRole("button", { name: "Clear history" }).click();
  await expect(tutor.getByText("No questions yet.")).toBeVisible();
  expect((await (await page.request.get(`/api/v1/lessons/${id}/messages`)).json()).messages).toEqual([]);

  await page.getByRole("button", { name: "Delete lesson…" }).click();
  await page.getByRole("dialog", { name: "Delete this lesson?" }).getByRole("button", { name: "Delete lesson" }).click();
  await ready(page, "deleted");
  expect((await page.request.get(`/api/v1/lessons/${id}`)).status()).toBe(404);
});

test.describe("memory", () => {
test.use({ allowedConsole: [/status of 412/] });   // the deliberately stale settings save below

test("memory settings are independent and persisted; clearing needs the exact phrase", async ({ page, baseURL }) => {
  await page.goto("/memory");
  await ready(page, "empty");
  const settings = page.getByRole("region", { name: "Memory settings" });
  for (const box of await settings.getByRole("checkbox").all()) await expect(box).not.toBeChecked();
  await settings.getByRole("checkbox", { name: "Keep suggested memories" }).check();
  await settings.getByRole("checkbox", { name: "Use memories in answers" }).check();
  await settings.getByRole("button", { name: "Save settings" }).click();
  await expect(settings.getByText("Settings saved.")).toBeVisible();
  await page.reload();
  await ready(page, "empty");
  await expect(settings.getByRole("checkbox", { name: "Keep suggested memories" })).toBeChecked();
  await expect(settings.getByRole("checkbox", { name: "Suggest memories automatically" })).not.toBeChecked();
  const stored = await (await page.request.get("/api/v1/memory/settings")).json();
  expect(stored).toMatchObject({ extraction: false, storage: true, use_in_context: true, disclosure: false });

  const headers = { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": await csrf(page.request) };
  expect((await page.request.post("/api/v1/memory/clear", { headers, data: { confirmation: "clear my memor" } })).status()).toBe(422);
  expect((await page.request.post("/api/v1/memory/clear", { headers, data: { confirmation: "clear my memory" } })).status()).toBe(204);
  const cleared = await (await page.request.get("/api/v1/memory/settings")).json();
  expect(cleared.generation).toBe(stored.generation + 1);
  expect(cleared).toMatchObject({ storage: true, use_in_context: true });   // clearing is separate from the settings

  // The page still holds the pre-clear settings version: the stale save is refused, then a reload saves.
  await settings.getByRole("checkbox", { name: "Use memories in answers" }).uncheck();
  await settings.getByRole("button", { name: "Save settings" }).click();
  await expect(settings.getByText("This changed elsewhere. Reload to see the latest before trying again.")).toBeVisible();
  await page.reload();
  await ready(page, "empty");
  await settings.getByRole("checkbox", { name: "Use memories in answers" }).uncheck();
  await settings.getByRole("button", { name: "Save settings" }).click();
  await expect(settings.getByText("Settings saved.")).toBeVisible();
  expect((await (await page.request.get("/api/v1/memory/settings")).json()).use_in_context).toBe(false);
});
});
