// Browser-free checks: V5 contrast over the token pairs in use, V8 token discipline, and the M1
// mock client's zero-network, deterministic behavior against the Python search oracle.
import { expect, test } from "@playwright/test";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import dataset from "../../src/mocks/synthetic620.gen.json";
import { MockApiClient, type MockDataset } from "../../src/mocks/mock-client";
import { SCENARIOS } from "../../src/mocks/scenarios";
import { eligibleImage } from "../../src/lib/images";
import { kindLabel } from "../../src/components/post-images";
import { isLoopbackOrigin } from "../../src/lib/api-origin";

const ROOT = join(__dirname, "..", "..");
const TOKENS = readFileSync(join(ROOT, "src", "app", "globals.css"), "utf8");
const DATA = dataset as unknown as MockDataset;

type Theme = "day" | "night";

/** Each color token is one light-dark(#day, #night) pair (the approved Ledger themes). */
function color(name: string, theme: Theme): number[] {
  const match = TOKENS.match(new RegExp(`--color-${name}:\\s*light-dark\\(#([0-9a-f]{6}),\\s*#([0-9a-f]{6})\\);`, "i"));
  const hex = match?.[theme === "day" ? 1 : 2];
  if (!hex) throw new Error(`missing token ${name}`);
  return [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
}

function luminance([r, g, b]: number[]): number {
  const channel = (v: number) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * channel(r!) + 0.7152 * channel(g!) + 0.0722 * channel(b!);
}

function contrast(a: string, b: string, theme: Theme): number {
  const [x, y] = [luminance(color(a, theme)), luminance(color(b, theme))].sort((p, q) => q - p) as [number, number];
  return (x + 0.05) / (y + 0.05);
}

test("D-55: image eligibility admits only exact allowlisted HTTPS hosts", () => {
  const hosts = ["pbs.twimg.com"];
  expect(eligibleImage("https://pbs.twimg.com/media/abc.jpg", hosts)).toBe("https://pbs.twimg.com/media/abc.jpg");
  expect(eligibleImage("https://pbs.twimg.com/media/abc?format=jpg&name=small", hosts)).toBe("https://pbs.twimg.com/media/abc?format=jpg&name=small");
  for (const url of [
    "http://pbs.twimg.com/media/abc.jpg", "https://pbs.twimg.com.attacker.invalid/a.jpg", "https://attacker.invalid/pbs.twimg.com/a.jpg",
    "https://evil.pbs.twimg.com/a.jpg", "https://user:pass@pbs.twimg.com/a.jpg", "https://pbs.twimg.com:8443/a.jpg",
    "javascript:alert(1)", "data:image/png;base64,AAAA", "//pbs.twimg.com/a.jpg", "https://video.twimg.com/a.mp4", "not a url",
    `https://pbs.twimg.com/${"a".repeat(2100)}`,
  ]) expect(eligibleImage(url, hosts), url).toBeNull();
  expect(eligibleImage("https://pbs.twimg.com/a.jpg", []), "no hosts, no images").toBeNull();
});

test("D-55: untrusted media kinds never resolve through the object prototype", () => {
  expect(kindLabel("video")).toBe("Video");
  expect(kindLabel("animated_gif")).toBe("GIF");
  for (const kind of ["constructor", "toString", "__proto__", "hasOwnProperty", "valueOf", "photo", ""]) {
    expect(kindLabel(kind), kind).toBeUndefined();
  }
  expect(kindLabel(null)).toBeUndefined();
});

test("D-57: the API transport accepts only a canonical loopback origin", () => {
  for (const origin of ["http://127.0.0.1:8000", "http://127.0.0.1:8100", "http://127.0.0.1:1", "http://127.0.0.1:65535"]) {
    expect(isLoopbackOrigin(origin), origin).toBe(true);
  }
  for (const origin of [
    "http://127.0.0.1:65536", "http://127.0.0.1:81000", "http://127.0.0.1:08100", "http://127.0.0.1", "http://127.0.0.1:80",
    "http://127.0.0.1:8000/", "http://127.0.0.1:8000/api", "https://127.0.0.1:8000", "http://localhost:8000",
    "http://127.0.0.2:8000", "http://user@127.0.0.1:8000", "http://[::1]:8000", "", "127.0.0.1:8000",
  ]) expect(isLoopbackOrigin(origin), origin).toBe(false);
});

test("V5: every text and UI token pair in use meets WCAG 2.2 AA in both themes", () => {
  const text: [string, string][] = [
    ["ink", "surface"], ["ink", "canvas"], ["ink-2", "surface"], ["ink-2", "canvas"], ["ink-2", "subtle"],
    ["ink-3", "surface"], ["ink-3", "canvas"], ["ink-3", "subtle"], ["accent", "surface"], ["accent-strong", "accent-soft"],
    ["accent-strong", "surface"], ["on-accent", "accent"], ["on-accent", "accent-strong"], ["on-accent", "danger"],
    ["on-accent", "ink"], ["warn", "warn-soft"], ["danger", "danger-soft"], ["danger", "surface"], ["success", "success-soft"],
    ["ink", "danger-soft"],
    // Ledger: inverse tiles, the Ask block, the Review block, cost marks and text on the graph canvas.
    ["on-inverse", "inverse"], ["on-block", "block"], ["on-review", "review"], ["on-gold", "gold"], ["ink", "graph"], ["ink-2", "graph"],
    ["ink", "accent-soft"], ["ink-2", "accent-soft"], ["warn", "surface"], ["success", "surface"], ["ink", "warn-soft"],
    // S1 code highlighting on the subtle code background (globals.css hljs-* rules).
    ["accent-strong", "subtle"], ["success", "subtle"], ["warn", "subtle"], ["danger", "subtle"],
  ];
  // Selected segments (workflow view, triage workflow) are accent fills on the subtle track (A11Y-1).
  const ui: [string, string][] = [["control", "surface"], ["control", "canvas"], ["focus", "surface"], ["focus", "canvas"], ["accent", "accent-soft"],
    ["accent", "subtle"], ["focus", "subtle"], ["edge", "surface"], ["edge", "canvas"], ["node", "graph"]];
  for (const theme of ["day", "night"] as const) {
    for (const [fg, bg] of text) expect(contrast(fg, bg, theme), `${theme}: ${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5);
    for (const [fg, bg] of ui) expect(contrast(fg, bg, theme), `${theme}: ${fg} against ${bg}`).toBeGreaterThanOrEqual(3);
  }
});

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? sources(path) : /\.(tsx?|css)$/.test(name) ? [path] : [];
  });
}

test("V8: raw colors, arbitrary values and unsafe HTML appear nowhere outside the token file", () => {
  const offenders: string[] = [];
  for (const file of sources(join(ROOT, "src"))) {
    const rel = relative(ROOT, file).replaceAll("\\", "/");
    if (rel === "src/app/globals.css" || rel === "src/lib/api/schema.gen.ts") continue;
    const source = readFileSync(file, "utf8");
    const checks: [RegExp, string][] = [
      [/#[0-9a-fA-F]{3,8}\b/, "raw hex color"], [/\b(?:rgb|rgba|hsl|hsla|oklch)\(/, "raw color function"],
      [/\b[a-z][\w:-]*-\[[^\]]+\]/, "arbitrary Tailwind value"], [/dangerouslySetInnerHTML/, "dangerouslySetInnerHTML"],
      [/NEXT_PUBLIC_/, "NEXT_PUBLIC_ variable"], [/\b(?:localStorage|sessionStorage|indexedDB)\b/, "browser storage"],
    ];
    for (const [pattern, label] of checks) {
      // D-55: the non-private image opt-out is the single permitted browser-storage use.
      if (label === "browser storage" && rel === "src/lib/images.ts") continue;
      if (pattern.test(source)) offenders.push(`${rel}: ${label}`);
    }
  }
  expect(offenders).toEqual([]);
  expect(TOKENS.match(/--shadow-(?:sm|md|lg):/g)?.length, "at most three elevation levels").toBe(3);
  expect(TOKENS).not.toMatch(/--spacing:/);   // Tailwind's 0.25 rem (4 px) spacing grid is kept
  expect(TOKENS.match(/--color-accent[\w-]*:/g)?.length, "one accent hue (base, strong, soft)").toBe(3);
});

test("M1: the mock client never touches the network and answers deterministically", async () => {
  const blocked = () => { throw new Error("network access in mock mode"); };
  const original = globalThis.fetch;
  globalThis.fetch = blocked as typeof fetch;
  try {
    const first = new MockApiClient(DATA);
    const second = new MockApiClient(DATA);
    const page = await first.listItems({ limit: 25 });
    expect(page.items).toHaveLength(25);
    expect(page.total).toBe(612);   // 620 minus 8 removed items
    expect(await second.listItems({ limit: 25 })).toEqual(page);
    const next = await first.listItems({ limit: 25, cursor: page.next_cursor ?? undefined });
    expect(next.items[0]?.id).not.toBe(page.items[0]?.id);
    for (const example of DATA.search_examples) {
      const result = await first.searchItems({ q: example.q, limit: 50 });
      expect(result.total, `search "${example.q}" matches the Python oracle`).toBe(example.expected_ids.length);
    }
    const metadataOnly = await first.listItems({ body_state: "metadata_only", limit: 50 });
    expect(metadataOnly.total).toBe(2);
    const detail = await first.getItem(page.items[0]!.id);
    await first.updateAnnotation(detail.id, { intent_override_set: false, topics_override_set: false, note: "", workflow_state: "archived" }, detail.annotation.version);
    const stale = { intent_override_set: false, topics_override_set: false, note: "", workflow_state: "inbox" as const };
    await expect(first.updateAnnotation(detail.id, stale, detail.annotation.version)).rejects.toMatchObject({ code: "version_mismatch" });
    await expect(first.getItem(DATA.meta.other_owner_item_id)).rejects.toMatchObject({ code: "not_found" });
    const run = await first.commitImport(new Blob(["{}"]), (await first.previewImport(new Blob(["{}"]))).file_digest, false);
    const states = [(await first.getImport(run.id)).run.status, (await first.getImport(run.id)).run.status];
    expect(states).toEqual(["committing", "completed"]);
    for (const scenario of SCENARIOS) new MockApiClient(DATA, scenario);   // every scenario constructs
    await expect(new MockApiClient(DATA, "unavailable").listItems({})).rejects.toMatchObject({ code: "database_unavailable", status: 503 });
    expect((await new MockApiClient(DATA, "empty").listItems({})).total).toBe(0);
  } finally {
    globalThis.fetch = original;
  }
});
