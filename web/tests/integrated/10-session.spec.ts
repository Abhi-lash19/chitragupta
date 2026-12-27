// O1 through the browser: no implicit session, a refused wrong token, a one-time launch token exchange and
// the HTTP-loopback cookie exception (plan section 10), checked against the real FastAPI through Next.
import { STATE } from "../../playwright.integrated.config";
import { ORIGIN_HEADERS, expect, ready, test } from "./support";

test.use({ allowedConsole: [/status of 401/] });   // the deliberate unauthenticated requests below

test("unlock refuses a wrong token, exchanges the launch token once, and scopes the session cookie", async ({ page, context, baseURL }) => {
  const token = process.env.CHITRAGUPTA_E2E_LAUNCH_TOKEN;
  expect(token, "global setup read the one-time launch token").toBeTruthy();

  await page.goto("/");
  await ready(page, "error");
  await expect(page.getByRole("heading", { name: "Your session has ended" })).toBeVisible();
  await page.getByRole("link", { name: "Unlock" }).click();
  await ready(page, "ready");
  await expect(page.getByLabel("Passphrase", { exact: true })).toBeFocused();   // D-83: passphrase is the default
  await page.getByText("Use launch token", { exact: true }).click();   // the label: the radio itself is visually hidden
  const field = page.getByLabel("Launch token", { exact: true });
  await expect(field).toHaveAttribute("type", "password");
  await field.fill("x".repeat(43));
  await page.getByRole("button", { name: "Unlock" }).click();
  await expect(page.getByText("That token was not accepted.")).toBeVisible();

  await field.fill(token!);
  const [response] = await Promise.all([
    page.waitForResponse((r) => r.url().endsWith("/api/v1/session") && r.request().method() === "POST"),
    page.getByRole("button", { name: "Unlock" }).click(),
  ]);
  expect(response.status()).toBe(200);
  const setCookie = (await response.headerValue("set-cookie")) ?? "";
  expect(setCookie).toMatch(/^chitragupta_session=[A-Za-z0-9_-]{32,128};/);
  expect(setCookie).toMatch(/;\s*HttpOnly/i);
  expect(setCookie).toMatch(/;\s*SameSite=strict/i);
  expect(setCookie).toMatch(/;\s*Path=\/api(;|$)/i);
  expect(setCookie, "documented loopback exception: no Secure, no Domain").not.toMatch(/;\s*(Secure|Domain=)/i);
  await expect(page.getByRole("heading", { level: 1, name: "Home" })).toBeVisible();
  // The server synced the loopback GitHub stand-in at startup (three starred repositories), so Home has data
  // before any import: the bento, not the empty state.
  await ready(page, "ready");
  await expect(page.getByTestId("home-stars")).toContainText(/3\s*repositories/);

  const cookies = (await context.cookies()).filter((c) => c.name === "chitragupta_session");
  expect(cookies).toHaveLength(1);
  expect(cookies[0]).toMatchObject({ domain: "127.0.0.1", path: "/api", httpOnly: true, sameSite: "Strict", secure: false });
  expect(await page.evaluate(() => document.cookie), "the session cookie is invisible to scripts").toBe("");

  const reuse = await page.request.post("/api/v1/session", { data: { launch_token: token }, headers: ORIGIN_HEADERS(baseURL!) });
  expect(reuse.status(), "the launch token works once").toBe(401);
  expect(await reuse.json()).toEqual({ error: { code: "unauthenticated" } });

  await context.storageState({ path: STATE });
});
