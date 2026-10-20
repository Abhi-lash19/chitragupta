// P2-05 / P2-06 integrated evidence: built-app headers and CSP nonce, API headers and CSRF/Origin/fetch
// metadata through the Next hop, routed and direct Host rebinding, upload bounds through both hops, V14
// timings, production bundle scans and a server-log privacy scan.
import { spawn } from "node:child_process";
import { request as httpRequest } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { API_PORT, NEXT_PORT } from "../../playwright.integrated.config";
import { E2E_ENV, LOG_DIR, NEXT_BIN, TOKEN_LINE, listening, waitFor } from "./global-setup";
import { NOTE_MARKER, ORIGIN_HEADERS, TITLE_MARKER, csrf, expect, findItem, test } from "./support";

const WEB = resolve(__dirname, "..", "..");
const MAX_UPLOAD = 10 * 1024 * 1024;

function directives(policy: string): Record<string, string> {
  return Object.fromEntries(policy.split(";").map((part) => part.trim()).filter(Boolean)
    .map((part) => { const [name, ...rest] = part.split(/\s+/); return [name!, rest.join(" ")]; }));
}

test("built HTML carries a strict per-request CSP nonce and security headers, and no private data", async ({ page }) => {
  const first = await page.request.get("/");
  const second = await page.request.get("/");
  const policy = first.headers()["content-security-policy"] ?? "";
  const d = directives(policy);
  const nonce = /'nonce-([A-Za-z0-9+/_=-]+)'/.exec(d["script-src"] ?? "")?.[1];
  expect(nonce, "script-src carries a nonce").toBeTruthy();
  expect(second.headers()["content-security-policy"]).not.toContain(nonce!);
  expect(d["script-src"]).toBe(`'self' 'nonce-${nonce}'`);
  expect(d).toMatchObject({
    "default-src": "'self'", "style-src": "'self'", "img-src": "'self' https://pbs.twimg.com https://media.example.net",
    "connect-src": "'self'", "object-src": "'none'", "base-uri": "'none'", "frame-ancestors": "'none'", "form-action": "'self'",
  });
  const html = await first.text();
  const scripts = [...html.matchAll(/<script\b([^>]*)>/g)].map((m) => m[1]!);
  expect(scripts.length).toBeGreaterThan(0);
  expect(scripts.filter((attrs) => !attrs.includes(`nonce="${nonce}"`)), "every script carries the nonce").toEqual([]);
  expect(first.headers()).toMatchObject({ "referrer-policy": "no-referrer", "x-content-type-options": "nosniff", "cross-origin-opener-policy": "same-origin" });
  expect(first.headers()["x-powered-by"]).toBeUndefined();
  const itemId = await findItem(page.request, TITLE_MARKER);
  const shell = await (await page.request.get(`/items/${itemId}`)).text();
  for (const secret of [TITLE_MARKER, NOTE_MARKER, "zephyrquill"]) expect(shell, "no private data is server-rendered").not.toContain(secret);
});

test("API responses through Next keep private no-store headers and no CORS; mutations need CSRF, Origin and same-site", async ({ page, baseURL }) => {
  const list = await page.request.get("/api/v1/items?limit=1");
  expect(list.status()).toBe(200);
  expect(list.headers()).toMatchObject({
    "cache-control": "private, no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
  });
  expect(Object.keys(list.headers()).filter((h) => h.startsWith("access-control-"))).toEqual([]);
  const preflight = await page.request.fetch("/api/v1/items", { method: "OPTIONS", headers: { Origin: "http://attacker.invalid", "Access-Control-Request-Method": "PUT" } });
  expect(preflight.status()).toBe(400);
  expect(preflight.headers()["access-control-allow-origin"]).toBeUndefined();

  const id = (await list.json()).items[0].id as string;
  const token = await csrf(page.request);
  const removal = (headers: Record<string, string>) => page.request.post(`/api/v1/items/${id}/removal`, { headers });
  const refused = async (headers: Record<string, string>, status: number, code: string) => {
    const response = await removal(headers);
    expect(response.status(), code).toBe(status);
    expect(await response.json()).toEqual({ error: { code } });
  };
  await refused({ ...ORIGIN_HEADERS(baseURL!) }, 403, "csrf_failed");
  await refused({ ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": "x".repeat(43) }, 403, "csrf_failed");
  await refused({ Origin: "http://attacker.invalid", "X-CSRF-Token": token }, 403, "origin_rejected");
  await refused({ "X-CSRF-Token": token }, 403, "origin_rejected");
  await refused({ ...ORIGIN_HEADERS(baseURL!), "Sec-Fetch-Site": "cross-site", "X-CSRF-Token": token }, 403, "origin_rejected");
  const allowed = await removal({ ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": token });
  expect(allowed.status()).toBe(200);
  expect((await page.request.delete(`/api/v1/items/${id}/removal`, { headers: { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": token } })).status()).toBe(200);
});

function rawGet(port: number, host: string, path = "/api/v1/health"): Promise<{ status: number; body: string }> {
  return new Promise((done, fail) => {
    const call = httpRequest({ host: "127.0.0.1", port, path, headers: { Host: host } }, (response) => {
      let body = "";
      response.on("data", (chunk) => { body += chunk; });
      response.on("end", () => done({ status: response.statusCode ?? 0, body }));
    });
    call.on("error", fail);
    call.end();
  });
}

test("DNS-rebinding Host values are refused directly and through the Next transport proxy", async () => {
  expect((await rawGet(NEXT_PORT, `127.0.0.1:${NEXT_PORT}`)).status).toBe(200);
  expect((await rawGet(NEXT_PORT, `localhost:${NEXT_PORT}`)).status).toBe(200);
  for (const host of [`attacker.invalid:${NEXT_PORT}`, "attacker.invalid", `127.0.0.1:${NEXT_PORT}.attacker.invalid`]) {
    const routed = await rawGet(NEXT_PORT, host);
    expect(routed.status, `routed ${host}`).toBe(421);
    expect(JSON.parse(routed.body)).toEqual({ error: { code: "host_rejected" } });
    expect((await rawGet(API_PORT, host)).status, `direct ${host}`).toBe(421);
  }
});

test("upload bounds hold at exactly 10 MiB and one byte over, through Next and directly", async ({ page, baseURL }) => {
  const token = await csrf(page.request);
  const body = (size: number) => Buffer.concat([Buffer.from('{"pad":"'), Buffer.alloc(size - 10, 0x61), Buffer.from('"}')]);
  const headers = { ...ORIGIN_HEADERS(baseURL!), "X-CSRF-Token": token, "Content-Type": "application/json" };
  for (const target of [`${baseURL}/api/v1/imports/preview`, `http://127.0.0.1:${API_PORT}/api/v1/imports/preview`]) {
    const exact = await page.request.post(target, { headers, data: body(MAX_UPLOAD) });
    expect(exact.status(), `${target}: exactly 10 MiB passes the size bound`).toBe(422);
    const over = await page.request.post(target, { headers, data: body(MAX_UPLOAD + 1) });
    expect(over.status(), `${target}: one byte over`).toBe(413);
    expect(await over.json()).toEqual({ error: { code: "payload_too_large" } });
  }
});

test("V14: list and search API p95 through Next on the 620-item database, and first-load JS", async ({ page }, info) => {
  const quantile = (values: number[], q: number) => [...values].sort((a, b) => a - b)[Math.ceil(values.length * q) - 1]!;
  const p95 = (values: number[]) => quantile(values, 0.95);
  const time = async (path: string) => {
    const started = performance.now();
    const response = await page.request.get(path);
    expect(response.status()).toBe(200);
    await response.body();
    return performance.now() - started;
  };
  const list: number[] = [];
  const search: number[] = [];
  for (let i = 0; i < 40; i++) {
    list.push(await time(`/api/v1/items?limit=25&sort=${i % 2 ? "published_desc" : "imported_desc"}`));
    search.push(await time(`/api/v1/search?q=${i % 2 ? "sqlite" : "synthetic"}&limit=25`));
  }
  const scripts: { url: string; encoded: number; decoded: number }[] = [];
  page.on("response", async (response) => {
    if (response.request().resourceType() !== "script") return;
    const sizes = await response.request().sizes();
    scripts.push({ url: new URL(response.url()).pathname, encoded: sizes.responseBodySize, decoded: (await response.body()).length });
  });
  await page.goto("/");
  await expect(page.locator("[data-ui-state=ready]")).toBeVisible();
  await page.waitForLoadState("networkidle");
  const result = {
    list_ms: { p50: Math.round(quantile(list, 0.5)), p95: Math.round(p95(list)), max: Math.round(Math.max(...list)), n: list.length },
    search_ms: { p50: Math.round(quantile(search, 0.5)), p95: Math.round(p95(search)), max: Math.round(Math.max(...search)), n: search.length },
    first_load_js: {
      files: scripts.length,
      transfer_kib: Math.round(scripts.reduce((sum, s) => sum + s.encoded, 0) / 102.4) / 10,
      decoded_kib: Math.round(scripts.reduce((sum, s) => sum + s.decoded, 0) / 102.4) / 10,
    },
  };
  console.log(`V14 ${JSON.stringify(result)}`);
  await info.attach("v14.json", { body: JSON.stringify(result, null, 2), contentType: "application/json" });
  expect(result.list_ms.p95, "list p95 < 300 ms").toBeLessThan(300);
  expect(result.search_ms.p95, "search p95 < 300 ms").toBeLessThan(300);
  // D-57 budget: first-load JavaScript at most 180 KiB compressed transfer on the production build.
  expect(result.first_load_js.files, "first-load scripts were measured").toBeGreaterThan(0);
  expect(result.first_load_js.transfer_kib, "first-load JS <= 180 KiB compressed").toBeLessThanOrEqual(180);
});

test("SEC-1: with the API down, the Next transport returns one fixed error and logs no request URL or query", async () => {
  // A second production server on the same e2e build, pointed at a loopback port where nothing listens.
  const port = NEXT_PORT + 1;
  const dead = API_PORT + 99;
  expect(await listening(port), `port ${port} is free`).toBe(false);
  expect(await listening(dead), `port ${dead} is free`).toBe(false);
  const child = spawn(process.execPath, [NEXT_BIN, "start", "-H", "127.0.0.1", "-p", String(port)], {
    cwd: WEB, env: { ...E2E_ENV, CHITRAGUPTA_API_ORIGIN: `http://127.0.0.1:${dead}` },
  });
  let output = "";
  child.stdout?.on("data", (chunk: Buffer) => { output += chunk.toString("utf8"); });
  child.stderr?.on("data", (chunk: Buffer) => { output += chunk.toString("utf8"); });
  const closed = new Promise((done) => child.once("close", done));
  const marker = "sec1apidowninventedmarker";
  try {
    await waitFor(`http://127.0.0.1:${port}/learning`, child, "next start (API down)");
    const base = `http://127.0.0.1:${port}`;
    const responses = [
      await fetch(`${base}/api/v1/search?q=${marker}&limit=25`),
      await fetch(`${base}/api/v1/items/${marker}`),
      await fetch(`${base}/api/v1/session`, { method: "POST", headers: { "Content-Type": "application/json", Origin: base }, body: JSON.stringify({ token: marker }) }),
    ];
    for (const response of responses) {
      expect(response.status).toBe(503);
      expect(response.headers.get("cache-control")).toBe("private, no-store");
      expect(await response.json()).toEqual({ error: { code: "database_unavailable" } });
    }
  } finally {
    child.kill();
    await closed;
  }
  for (const secret of [marker, "Failed to proxy", "/api/v1/", String(dead)]) expect(output, `next output contains ${secret}`).not.toContain(secret);
});

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

test("production bundles carry no mock client, fixture sentinel or launch token, and only real image hosts", () => {
  const scan = (dir: string, forbidden: string[]) => {
    expect(existsSync(dir), `${dir} exists (run the production build first)`).toBe(true);
    const offenders: string[] = [];
    for (const file of files(dir).filter((f) => /\.(js|html|css|json|txt|rsc)$/.test(f))) {
      const text = readFileSync(file, "utf8");
      for (const token of forbidden) if (text.includes(token)) offenders.push(`${file.slice(WEB.length + 1)}: ${token}`);
    }
    return offenders;
  };
  const mock = ["CG-SYNTHETIC-620-SENTINEL", "MockApiClient", "mock-csrf-token", "synthetic-launch-token-not-a-secret", "NEXT_PUBLIC_"];
  expect(scan(join(WEB, ".next", "e2e-prod", "static"), [...mock, process.env.CHITRAGUPTA_E2E_LAUNCH_TOKEN!])).toEqual([]);
  // The normal build (rebuilt by global setup without CHITRAGUPTA_E2E): no reserved e2e image host there.
  expect(scan(join(WEB, ".next", "static"), [...mock, "media.example.net"])).toEqual([]);
  expect(scan(join(WEB, ".next", "server"), ["media.example.net"])).toEqual([]);
});

test("server logs carry no request paths, queries, notes, titles or item text", () => {
  const api = readFileSync(join(LOG_DIR, "api.log"), "utf8");
  const next = readFileSync(join(LOG_DIR, "next.log"), "utf8");
  for (const [name, log] of [["api", api], ["next", next]] as const) {
    for (const secret of [NOTE_MARKER, TITLE_MARKER, "zephyrquill", "quillmarker", "Edited after export", "/api/v1/", "Traceback", "Internal Server Error"]) {
      expect(log.includes(secret), `${name}.log contains ${secret}`).toBe(false);
    }
  }
  const token = process.env.CHITRAGUPTA_E2E_LAUNCH_TOKEN!;
  expect(api.split(`${TOKEN_LINE}<redacted>`).length - 1, "serve printed the token line exactly once").toBe(1);
  expect(api.includes(token) || next.includes(token), "the token itself is never written to a log").toBe(false);
});
