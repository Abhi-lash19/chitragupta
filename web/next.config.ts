import type { NextConfig } from "next";

const config: NextConfig = {
  // Separate compiler state and lock from an already-running manual dev server.
  distDir: process.env.CHITRAGUPTA_E2E === "1" ? ".next/e2e" : ".next",
  devIndicators: false,
  // The repository AGENTS.md is the only agent instruction source; do not generate web/AGENTS.md.
  agentRules: false,
  poweredByHeader: false,
  reactStrictMode: true,
  // Local assets only; the image optimizer stays unused (no remote images, smaller attack surface).
  images: { unoptimized: true },
};

export default config;
