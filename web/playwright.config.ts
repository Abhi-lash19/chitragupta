import { defineConfig, type Project } from "@playwright/test";

// Section 9.1 matrix viewports. Baselines come from the pinned Playwright Chromium on Windows only.
export const VIEWPORTS = [
  { name: "mobile-360", width: 360, height: 800, mobile: true },
  { name: "mobile-390", width: 390, height: 844, mobile: true },
  { name: "tablet-768", width: 768, height: 1024, mobile: false },
  { name: "desktop-1024", width: 1024, height: 768, mobile: false },
  { name: "desktop-1440", width: 1440, height: 900, mobile: false },
] as const;

// Keep automated runs separate from the owner's development server on port 3000.
const PORT = 3100;
const browserProjects: Project[] = VIEWPORTS.map((v) => ({
  name: v.name,
  testMatch: /ui\/.*\.spec\.ts/,
  use: {
    channel: "chromium",
    viewport: { width: v.width, height: v.height },
    isMobile: v.mobile,
    hasTouch: v.mobile,
  },
}));

export default defineConfig({
  testDir: "./tests",
  outputDir: "./test-results",
  snapshotPathTemplate: "{testDir}/__screenshots__/{projectName}/{arg}{ext}",
  fullyParallel: true,
  workers: 4,
  retries: 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  timeout: 60_000,
  expect: {
    timeout: 15_000,
    toHaveScreenshot: { maxDiffPixelRatio: 0.002, animations: "disabled", caret: "hide", scale: "css" },
  },
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    locale: "en-US",
    timezoneId: "UTC",
    colorScheme: "light",
    deviceScaleFactor: 1,
    serviceWorkers: "block",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "static", testMatch: /static\/.*\.spec\.ts/ },
    ...browserProjects,
  ],
  webServer: {
    // Own the server and refuse an occupied port instead of testing an unknown process.
    command: `node node_modules/next/dist/bin/next dev -H 127.0.0.1 -p ${PORT}`,
    url: `http://127.0.0.1:${PORT}/learning`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: { NEXT_TELEMETRY_DISABLED: "1", CHITRAGUPTA_E2E: "1" },
  },
});
