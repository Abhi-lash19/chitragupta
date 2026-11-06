import { defineConfig, type Project } from "@playwright/test";
import { VIEWPORTS } from "./playwright.config";

// M5 integrated browser run (plan section 11): production Next on 127.0.0.1:3200 forwards /api (D-57 transport proxy) to the real
// `chitragupta serve` on 127.0.0.1:8100 over a disposable, migrated SQLite database (global-setup.ts).
// Synthetic data only, loopback only, one session for the whole run (the launch token works once), so the
// projects form one ordered chain on a single worker.
export const NEXT_PORT = 3200;
export const API_PORT = 8100;
export const STATE = ".cache/integrated/state.json";

const base = { baseURL: `http://127.0.0.1:${NEXT_PORT}`, storageState: STATE, channel: "chromium" } as const;
const desktop = { ...base, viewport: { width: 1440, height: 900 } };

const matrix: Project[] = VIEWPORTS.map((v) => ({
  name: `integrated-${v.name}`,
  testMatch: /integrated\/40-matrix\.spec\.ts/,
  dependencies: ["integrated-keyboard"],
  use: { ...base, viewport: { width: v.width, height: v.height }, isMobile: v.mobile, hasTouch: v.mobile },
}));

export default defineConfig({
  testDir: "./tests",
  outputDir: "./test-results/integrated",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report/integrated" }]],
  timeout: 120_000,
  expect: { timeout: 20_000 },
  globalSetup: "./tests/integrated/global-setup.ts",
  use: {
    locale: "en-US",
    timezoneId: "UTC",
    colorScheme: "light",
    deviceScaleFactor: 1,
    serviceWorkers: "block",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "integrated-session", testMatch: /integrated\/10-session\.spec\.ts/, use: { ...desktop, storageState: undefined } },
    { name: "integrated-flow", testMatch: /integrated\/20-flow\.spec\.ts/, dependencies: ["integrated-session"], use: desktop },
    {
      name: "integrated-keyboard", testMatch: /integrated\/30-keyboard\.spec\.ts/, dependencies: ["integrated-flow"],
      use: { ...base, viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true },
    },
    ...matrix,
    // Phase 3A: after the unchanged Phase 2 matrix, before security/erasure (erasure must also remove learning data).
    { name: "integrated-learning", testMatch: /integrated\/70-learning\.spec\.ts/, dependencies: matrix.map((p) => p.name!), use: desktop },
    // Phase 3B: lessons, tutor and memory need the fake policy set by 70-learning.
    { name: "integrated-lessons", testMatch: /integrated\/80-lessons-memory\.spec\.ts/, dependencies: ["integrated-learning"], use: desktop },
    // Phase 3C: research, plus proof that the retired Plans/Brainstorms/Connections routes are gone.
    { name: "integrated-research", testMatch: /integrated\/90-research\.spec\.ts/, dependencies: ["integrated-lessons"], use: desktop },
    // Learn: real streamed answers from the harness's loopback model stand-in, before security/erasure.
    { name: "integrated-learn", testMatch: /integrated\/75-learn\.spec\.ts/, dependencies: ["integrated-research"], use: desktop },
    // Library map: organizing ran in the background since the import; Sarvam decisions come after Learn's exact
    // allowance checks, and erasure (60) must also remove the map.
    { name: "integrated-library-map", testMatch: /integrated\/78-library-map\.spec\.ts/, dependencies: ["integrated-learn"], use: desktop },
    // GitHub Stars: the server synced the loopback GitHub stand-in at startup; erasure (60) must also remove it.
    { name: "integrated-github", testMatch: /integrated\/79-github\.spec\.ts/, dependencies: ["integrated-library-map"], use: desktop },
    // Knowledge (D-78): the graph the server built from the import; feedback persists. Erasure (60) must also remove it.
    { name: "integrated-knowledge", testMatch: /integrated\/95-knowledge\.spec\.ts/, dependencies: ["integrated-github"], use: desktop },
    { name: "integrated-security", testMatch: /integrated\/50-security\.spec\.ts/, dependencies: ["integrated-knowledge"], use: desktop },
    { name: "integrated-erase", testMatch: /integrated\/60-erase\.spec\.ts/, dependencies: ["integrated-security"], use: desktop },
  ],
});
