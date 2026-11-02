import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";
import { isLoopbackOrigin } from "./src/lib/api-origin";

// Automated runs: CHITRAGUPTA_E2E=1. They use their own build directories (separate compiler state and
// lock from an owner's server) and one extra reserved-domain image host that is never in a normal build.
const E2E = process.env.CHITRAGUPTA_E2E === "1";

// D-55: the browser may display saved-post images only from these exact HTTPS hosts. The same list
// feeds the CSP img-src directive (src/proxy.ts) and the client eligibility check (src/lib/images.ts).
const IMAGE_HOSTS = ["pbs.twimg.com", ...(E2E ? ["media.example.net"] : [])];

// O3: src/app/api/[...path]/route.ts forwards /api to the loopback FastAPI service (D-57: no rewrite, so
// an unreachable API can never log a request URL). Only a canonical 127.0.0.1 origin is accepted, so the
// proxy always connects from 127.0.0.1 as FastAPI requires; a wrong value fails the build and start.
const API_ORIGIN = process.env.CHITRAGUPTA_API_ORIGIN ?? "http://127.0.0.1:8000";
if (!isLoopbackOrigin(API_ORIGIN)) throw new Error("CHITRAGUPTA_API_ORIGIN must be http://127.0.0.1:<port 1-65535>");

const SECURITY_HEADERS = [
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Cross-Origin-Resource-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()" },
];

export default function config(phase: string): NextConfig {
  const dev = phase === PHASE_DEVELOPMENT_SERVER;
  return {
    distDir: E2E ? (dev ? ".next/e2e" : ".next/e2e-prod") : ".next",
    // Container image builds only (docker/frontend.Dockerfile): a self-contained server bundle. The owner's
    // `npm run build` / `npm start` and the test builds are unchanged.
    output: process.env.CHITRAGUPTA_STANDALONE === "1" ? "standalone" : undefined,
    devIndicators: false,
    // The repository AGENTS.md is the only agent instruction source; do not generate web/AGENTS.md.
    agentRules: false,
    poweredByHeader: false,
    reactStrictMode: true,
    // The image optimizer stays unused: post images load directly in the browser, never through a server.
    images: { unoptimized: true },
    env: { CHITRAGUPTA_IMAGE_HOSTS: IMAGE_HOSTS.join(",") },
    async headers() {
      return [{ source: "/:path*", headers: SECURITY_HEADERS }];
    },
  };
}
