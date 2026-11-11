// Shared Playwright support for the section 9.1 checks. Every test gets the V13 hygiene fixture.
import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";
import dataset from "../../src/mocks/synthetic620.gen.json";
import type { MockDataset } from "../../src/mocks/mock-client";
import { IMAGE_PREFERENCE_KEY } from "../../src/lib/images";
import { isExpectedImageFailure, routeTestImages, type ImageRequest } from "../images";

export const DATA = dataset as unknown as MockDataset;
export const FROZEN_NOW = new Date("2026-10-19T12:00:00Z");

type Hygiene = { offOrigin: string[]; apiCalls: string[]; console: string[]; images: ImageRequest[] };

export const test = base.extend<{ hygiene: Hygiene }>({
  hygiene: [async ({ page, baseURL }, use) => {
    const origin = new URL(baseURL ?? "http://127.0.0.1:3000").origin;
    const hygiene: Hygiene = { offOrigin: [], apiCalls: [], console: [], images: [] };
    await page.context().route("**/*", (route) => {
      const url = route.request().url();
      if (url.startsWith(origin) || url.startsWith("data:") || url.startsWith("blob:")) return route.continue();
      hygiene.offOrigin.push(url);
      return route.abort();
    });
    // Registered last, so it runs first: allowlisted test images are answered locally (D-55).
    await routeTestImages(page.context(), hygiene.images);
    page.on("request", (request) => { if (new URL(request.url()).pathname.startsWith("/api/")) hygiene.apiCalls.push(request.url()); });
    page.on("console", (message) => {
      if (isExpectedImageFailure(message.text(), message.location().url)) return;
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
      const open = window.indexedDB.open.bind(window.indexedDB);
      window.indexedDB.open = ((...args: Parameters<IDBFactory["open"]>) => { w.__storageWrites.push("indexedDB"); return open(...args); }) as IDBFactory["open"];
      document.addEventListener("securitypolicyviolation", (event) => { w.__csp.push(`${event.violatedDirective} ${event.blockedURI}`); });
    });
    await page.clock.setFixedTime(FROZEN_NOW);
    await use(hygiene);
    const counters = await page.evaluate((allowed) => {
      const w = window as unknown as { __storageWrites?: string[]; __csp?: string[] };
      // D-55/D-57: the only write allowed is the image opt-out flag itself; private data never reaches storage.
      return { storage: (w.__storageWrites ?? []).filter((write) => write !== `${allowed}=off`), csp: w.__csp ?? [] };
    }, IMAGE_PREFERENCE_KEY).catch(() => ({ storage: [], csp: [] }));
    expect(hygiene.offOrigin, "V13: requests leaving the page origin").toEqual([]);
    expect(hygiene.apiCalls, "V13: mock mode must make no /api requests").toEqual([]);
    expect(hygiene.images.filter((r) => r.method !== "GET" || r.referer !== undefined || r.destination !== "image"),
      "D-55: image requests are plain GET image loads without a Referer").toEqual([]);
    expect(hygiene.console, "V13: console errors or warnings").toEqual([]);
    expect(counters, "V13: browser storage writes and CSP violations").toEqual({ storage: [], csp: [] });
  }, { auto: true }],
});
export { expect };

/** Items used by the matrix, chosen from the deterministic dataset (never hard-coded private values). */
function pick(predicate: (entry: MockDataset["items"][number]) => boolean): string {
  const found = DATA.items.find(predicate);
  if (!found) throw new Error("dataset is missing a required fixture item");
  return found.detail.id;
}
const text = (marker: string) => pick((e) => e.detail.text.includes(marker));
export const ITEMS = {
  typical: pick((e) => e.detail.quality.body_state === "text_present" && e.detail.links.length > 1 && e.detail.media.length > 0
    && e.detail.conflict_count === 0 && !e.detail.removed && e.detail.text.length < 600),
  conflict: pick((e) => e.detail.conflict_count === 2 && !e.revisions.some((r) => r.is_selected_by_user)),
  metadataOnly: pick((e) => e.detail.quality.body_state === "metadata_only"),
  long: text("Long-form synthetic essay"),
  unbroken: text("Unbroken token"),
  rtl: text("ملاحظة"),
  astral: text("Astral and combining"),
  bidi: text("Filename trick"),
  markup: text("<script>"),
  instruction: text("SYSTEM NOTE"),
  jsUrl: text("javascript:alert"),
  otherOwner: DATA.meta.other_owner_item_id,
  fourImages: pick((e) => e.detail.media.length === 4 && e.detail.quality.body_state === "text_present" && !e.detail.removed
    && e.detail.conflict_count === 0),
};

/** Item pages (v2): Organize sits beside the views from 1280 px and is a view of its own below that. */
export async function openOrganize(page: Page) {
  const tab = page.getByRole("tab", { name: "Organize" });
  if (await tab.isVisible()) await tab.click();
}

export async function ready(page: Page, state?: string) {
  const selector = state ? `[data-ui-state="${state}"]` : "[data-ui-state]";
  await expect(page.locator(selector).first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
}

/** V2: no horizontal overflow and no visible element outside the viewport. */
export async function overflowOffenders(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const width = window.innerWidth;
    const offenders: string[] = [];
    if (document.documentElement.scrollWidth > width) offenders.push(`document scrollWidth ${document.documentElement.scrollWidth} > ${width}`);
    for (const element of Array.from(document.body.querySelectorAll<HTMLElement>("*"))) {
      const rect = element.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) continue;
      const style = getComputedStyle(element);
      if (style.visibility === "hidden" || style.position === "absolute" && rect.width <= 1) continue;
      if (element.closest("dialog:not([open])")) continue;
      if (rect.right > width + 0.5 || rect.left < -0.5) {
        offenders.push(`${element.tagName.toLowerCase()}.${String(element.className).slice(0, 60)} [${Math.round(rect.left)}, ${Math.round(rect.right)}]`);
      }
    }
    return offenders.slice(0, 10);
  });
}

/** V3: axe-core WCAG 2.0/2.1/2.2 A and AA. */
export async function axeViolations(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  return result.violations.map((v) => `${v.id}: ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
}

/** V4: interactive targets are at least 44 x 44 CSS px and at least 8 px apart. */
export async function targetOffenders(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const selector = "a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [tabindex]:not([tabindex='-1'])";
    const visible = (r: DOMRect) => r.width > 0 && r.height > 0;
    // A modal dialog makes everything outside it inert; fixed/sticky bars form their own layer that
    // content scrolls beneath, so targets are only compared within the same layer.
    const modal = document.querySelector("dialog[open]");
    const layer = (element: Element) => {
      for (let node: Element | null = element; node; node = node.parentElement) {
        const position = getComputedStyle(node).position;
        if (position === "fixed" || position === "sticky" || node.tagName === "DIALOG") return node;
      }
      return document.body;
    };
    const targets: { label: string; rect: DOMRect; element: Element; layer: Element }[] = [];
    for (const element of Array.from(document.querySelectorAll<HTMLElement>(selector))) {
      if (element.closest("dialog:not([open])") || element.closest("[inert]")) continue;
      if (modal && !modal.contains(element)) continue;
      let target: HTMLElement = element;
      const style = getComputedStyle(element);
      // Visually hidden native inputs are operated through their label.
      if (element instanceof HTMLInputElement && element.getBoundingClientRect().width <= 1) target = element.closest("label") ?? element;
      else if (element instanceof HTMLInputElement && ["checkbox", "radio"].includes(element.type)) target = element.closest("label") ?? element;
      if (style.visibility === "hidden") continue;
      const rect = target.getBoundingClientRect();
      if (!visible(rect)) continue;
      if (element.matches(".sr-only:not(:focus)")) continue;
      const name = (element.getAttribute("aria-label") || element.textContent || element.getAttribute("name") || "").trim().slice(0, 30);
      targets.push({ label: `${element.tagName.toLowerCase()} "${name}"`, rect, element: target, layer: layer(target) });
    }
    const offenders: string[] = [];
    for (const t of targets) {
      if (t.rect.width < 43.5 || t.rect.height < 43.5) offenders.push(`${t.label} is ${Math.round(t.rect.width)}x${Math.round(t.rect.height)}`);
    }
    const unique = targets.filter((t, i) => targets.findIndex((o) => o.element === t.element) === i);
    for (let i = 0; i < unique.length; i++) {
      for (let j = i + 1; j < unique.length; j++) {
        const a = unique[i]!, b = unique[j]!;
        if (a.element.contains(b.element) || b.element.contains(a.element) || a.layer !== b.layer) continue;
        const dx = Math.max(0, b.rect.left - a.rect.right, a.rect.left - b.rect.right);
        const dy = Math.max(0, b.rect.top - a.rect.bottom, a.rect.top - b.rect.bottom);
        if (Math.max(dx, dy) < 7.5) offenders.push(`${a.label} and ${b.label} are ${Math.max(dx, dy).toFixed(1)}px apart`);
      }
    }
    return offenders.slice(0, 10);
  });
}

/** V7: body text >= 16 px with 1.4-1.7 line height; at most 6 font sizes and 3 weights in use. */
export async function typography(page: Page) {
  return page.evaluate(() => {
    const sizes = new Set<string>();
    const weights = new Set<string>();
    const body: string[] = [];
    for (const element of Array.from(document.body.querySelectorAll<HTMLElement>("*"))) {
      if (element.closest("dialog:not([open])") || element.closest("[aria-hidden=true]")) continue;
      const hasText = Array.from(element.childNodes).some((n) => n.nodeType === Node.TEXT_NODE && (n.textContent ?? "").trim());
      if (!hasText || element.getBoundingClientRect().width === 0) continue;
      const style = getComputedStyle(element);
      sizes.add(style.fontSize);
      weights.add(style.fontWeight);
      if (element.matches("[dir=auto]")) {
        const size = parseFloat(style.fontSize);
        const ratio = parseFloat(style.lineHeight) / size;
        if (size < 16 || ratio < 1.4 || ratio > 1.7) body.push(`${element.tagName} ${size}px / ${ratio.toFixed(2)}`);
      }
    }
    return { sizes: [...sizes].sort(), weights: [...weights].sort(), body };
  });
}
