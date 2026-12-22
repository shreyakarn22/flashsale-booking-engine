import { defineConfig, devices } from "@playwright/test";

// Default: every API group is a mock, so the tests need no backend and are
// stable in CI. E2E_LIVE=1 runs the live smoke test against the real backend
// (start it first: docker compose up -d, uvicorn on :8000).
const live = process.env.E2E_LIVE === "1";
const PORT = 3100;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  timeout: 60_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
    // The animations are not under test.
    contextOptions: { reducedMotion: "reduce" },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npx next dev -p ${PORT}`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      NEXT_DIST_DIR: ".next-e2e",
      NEXT_PUBLIC_E2E: "1",
      // Set but empty means "all mocked" (see live-groups.ts).
      NEXT_PUBLIC_LIVE_GROUPS: live ? "shows,queue-stats,queue,seats,holds,payments,bookings" : "",
    },
  },
});
