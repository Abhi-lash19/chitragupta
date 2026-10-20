// Per-request Content-Security-Policy with a script nonce (plan section 10, D-55). Next.js 16 reads the nonce
// from the forwarded request CSP header and applies it to its framework and RSC scripts; the root layout
// renders dynamically so every HTML response carries a fresh nonce. /api is excluded: it is proxied to
// FastAPI, which sets its own headers, and a proxy match would buffer upload bodies.
import { NextResponse, type NextRequest } from "next/server";

const DEV = process.env.NODE_ENV === "development";
const IMAGE_SOURCES = (process.env.CHITRAGUPTA_IMAGE_HOSTS ?? "")
  .split(",").map((host) => host.trim()).filter(Boolean).map((host) => `https://${host}`);

function contentSecurityPolicy(nonce: string, host: string | null): string {
  const hmr = DEV && host && /^(127\.0\.0\.1|localhost):\d{2,5}$/.test(host) ? ` ws://${host}` : "";
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}'${DEV ? " 'unsafe-eval'" : ""}`,
    `style-src 'self'${DEV ? " 'unsafe-inline'" : ""}`,
    ["img-src 'self'", ...IMAGE_SOURCES].join(" "),
    "font-src 'self'",
    `connect-src 'self'${hmr}`,
    "media-src 'none'",
    "object-src 'none'",
    "frame-src 'none'",
    "worker-src 'none'",
    "manifest-src 'self'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

export function proxy(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const policy = contentSecurityPolicy(nonce, request.headers.get("host"));
  const headers = new Headers(request.headers);
  headers.set("content-security-policy", policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: [{
    source: "/((?!api/|_next/static|_next/image|favicon.ico).*)",
    missing: [{ type: "header", key: "next-router-prefetch" }, { type: "header", key: "purpose", value: "prefetch" }],
  }],
};
