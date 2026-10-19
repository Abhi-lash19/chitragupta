import type { NextConfig } from "next";

const config: NextConfig = {
  devIndicators: false,
  // The repository AGENTS.md is the only agent instruction source; do not generate web/AGENTS.md.
  agentRules: false,
  poweredByHeader: false,
  reactStrictMode: true,
  // Local assets only; the image optimizer stays unused (no remote images, smaller attack surface).
  images: { unoptimized: true },
};

export default config;
