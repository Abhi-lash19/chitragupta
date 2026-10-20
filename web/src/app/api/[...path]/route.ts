// O3 transport (D-57, replacing the next.config rewrite whose upstream failures logged the full request
// URL, including private search text). A fixed-target, loopback-only proxy from /api/* to the FastAPI
// service: it forwards an allowlist of request headers, the browser's Host as X-Forwarded-Host and the
// exact body, and returns FastAPI's response unchanged. Every authentication, CSRF, Origin, Host and size
// decision stays in FastAPI. This handler never logs, and an unreachable API yields one fixed error.
import type { NextRequest } from "next/server";
import { isLoopbackOrigin } from "@/lib/api-origin";

export const dynamic = "force-dynamic";

const ORIGIN = process.env.CHITRAGUPTA_API_ORIGIN ?? "http://127.0.0.1:8000";
const LOOPBACK = isLoopbackOrigin(ORIGIN);
// Transport bound only: FastAPI enforces the exact 10 MiB upload limit with its own 413.
const MAX_BODY = 11 * 1024 * 1024;
const TIMEOUT_MS = 120_000;
const REQUEST_HEADERS = ["accept", "content-type", "content-encoding", "cookie", "origin", "sec-fetch-site", "x-csrf-token", "if-match"];
// fetch already decoded the body and recomputes framing; cookies are copied one by one below.
const DROPPED = new Set(["connection", "keep-alive", "transfer-encoding", "content-encoding", "content-length", "set-cookie"]);

function failure(code: "payload_too_large" | "database_unavailable", status: number) {
  return Response.json({ error: { code } }, {
    status,
    headers: { "cache-control": "private, no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer" },
  });
}

async function readBody(request: NextRequest): Promise<Uint8Array<ArrayBuffer> | null> {
  const chunks: Uint8Array[] = [];
  let size = 0;
  const reader = request.body!.getReader();
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
  const body = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body;
}

async function forward(request: NextRequest): Promise<Response> {
  if (!LOOPBACK) return failure("database_unavailable", 503);
  let target: URL;
  try {   // a thrown URL error would carry the request path and query into Next's error log
    target = new URL(request.nextUrl.pathname + request.nextUrl.search, ORIGIN);
  } catch {
    return failure("database_unavailable", 503);
  }
  if (target.origin !== ORIGIN || !target.pathname.startsWith("/api/")) return failure("database_unavailable", 503);

  const headers = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  // FastAPI checks the browser's Host here; a missing Host is sent empty so it is refused, never trusted.
  headers.set("x-forwarded-host", request.headers.get("host") ?? "");

  const method = request.method;
  let body: Uint8Array<ArrayBuffer> | undefined;
  if (method !== "GET" && method !== "HEAD" && request.body) {
    const read = await readBody(request);
    if (read === null) return failure("payload_too_large", 413);
    body = read;
  }

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method, headers, body, redirect: "manual", cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(TIMEOUT_MS)]),
    });
  } catch {
    return failure("database_unavailable", 503);
  }
  const out = new Headers();
  upstream.headers.forEach((value, name) => {
    if (!DROPPED.has(name)) out.set(name, value);
  });
  for (const cookie of upstream.headers.getSetCookie()) out.append("set-cookie", cookie);
  const empty = method === "HEAD" || upstream.status === 204 || upstream.status === 304;
  return new Response(empty ? null : upstream.body, { status: upstream.status, headers: out });
}

export const GET = forward;
export const HEAD = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
export const OPTIONS = forward;
