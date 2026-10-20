// Integrated-run fixture (M5): the same V13 hygiene as the mock suite, but same-origin /api calls are the
// point of the test. Off-origin requests other than the locally answered test images are aborted and fail
// the test; so do 5xx API responses, console errors, unexpected storage keys and CSP violations.
import { test as base, expect, type APIRequestContext, type Page } from "@playwright/test";
import { IMAGE_PREFERENCE_KEY } from "../../src/lib/images";
import { isExpectedImageFailure, routeTestImages, type ImageRequest } from "../images";

export { axeViolations, overflowOffenders, targetOffenders, typography } from "../ui/support";

type Hygiene = { offOrigin: string[]; serverErrors: string[]; console: string[]; images: ImageRequest[]; api: number };

export const test = base.extend<{ hygiene: Hygiene; allowedConsole: RegExp[] }>({
  allowedConsole: [[], { option: true }],
  hygiene: [async ({ page, baseURL, allowedConsole }, use) => {
    const origin = new URL(baseURL!).origin;
    const hygiene: Hygiene = { offOrigin: [], serverErrors: [], console: [], images: [], api: 0 };
    await page.context().route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith(origin) || url.startsWith("data:") || url.startsWith("blob:")) return route.continue();
      hygiene.offOrigin.push(url);
      return route.abort();
    });
    await routeTestImages(page.context(), hygiene.images);
    page.on("response", (response) => {
      if (!response.url().startsWith(`${origin}/api/`)) return;
      hygiene.api += 1;
      if (response.status() >= 500) hygiene.serverErrors.push(`${response.status()} ${new URL(response.url()).pathname}`);
    });
    page.on("console", (message) => {
      if (isExpectedImageFailure(message.text(), message.location().url)) return;
      if (allowedConsole.some((pattern) => pattern.test(message.text()))) return;
      if (message.type() === "error" || message.type() === "warning") hygiene.console.push(message.text());
    });
    page.on("pageerror", (error) => hygiene.console.push(error.message));
    await page.addInitScript(() => {
      const w = window as unknown as { __storageWrites: string[]; __csp: string[] };
      w.__storageWrites = [];
      w.__csp = [];
      for (const store of [window.localStorage, window.sessionStorage]) {
        const original = store.setItem.bind(store);
        store.setItem = (key: string, value: string) => { w.__storageWrites.push(`${key}=${value}`); original(key, value); };
      }
      document.addEventListener("securitypolicyviolation", (event) => { w.__csp.push(`${event.violatedDirective} ${event.blockedURI}`); });
    });
    await use(hygiene);
    const counters = await page.evaluate((allowed) => {
      const w = window as unknown as { __storageWrites?: string[]; __csp?: string[] };
      return { storage: (w.__storageWrites ?? []).filter((write) => write !== `${allowed}=off`), csp: w.__csp ?? [] };
    }, IMAGE_PREFERENCE_KEY).catch(() => ({ storage: [], csp: [] }));
    expect(hygiene.offOrigin, "V13: requests leaving the page origin").toEqual([]);
    expect(hygiene.serverErrors, "no 5xx from the integrated API").toEqual([]);
    expect(hygiene.images.filter((r) => r.method !== "GET" || r.referer !== undefined || r.destination !== "image"),
      "D-55: image requests are plain GET image loads without a Referer").toEqual([]);
    expect(hygiene.console, "V13: console errors or warnings").toEqual([]);
    expect(counters, "V13: browser storage writes and CSP violations").toEqual({ storage: [], csp: [] });
  }, { auto: true }],
});
export { expect };

export async function ready(page: Page, state?: string) {
  const selector = state ? `[data-ui-state="${state}"]` : "[data-ui-state]";
  await expect(page.locator(selector).first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
}

/** CSRF token for direct API requests made with the browser context's session cookie. */
export async function csrf(request: APIRequestContext): Promise<string> {
  const response = await request.get("/api/v1/session");
  expect(response.status()).toBe(200);
  return (await response.json()).csrf_token as string;
}

/** Item ids are server-generated: locate fixture items by searching their known invented text. */
export async function findItem(request: APIRequestContext, q: string): Promise<string> {
  const response = await request.get(`/api/v1/search?${new URLSearchParams({ q, limit: "5" })}`);
  expect(response.status(), `search "${q}"`).toBe(200);
  const page = await response.json();
  expect(page.items.length, `search "${q}" finds the fixture item`).toBeGreaterThan(0);
  return page.items[0].id as string;
}

/** Invented markers planted by the flow and searched for by the privacy scans. */
export const NOTE_MARKER = "Integrated private note marker 7731";
export const TITLE_MARKER = "Integrated triage title";

export const ORIGIN_HEADERS =(baseURL: string) => ({ Origin: new URL(baseURL).origin, "Sec-Fetch-Site": "same-origin" });
