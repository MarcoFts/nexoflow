import { defineConfig, devices } from "@playwright/test";

function readEnv(key: string, fallback: string): string {
  const proc = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process;
  return proc?.env?.[key] || fallback;
}

const baseURL = readEnv("PLAYWRIGHT_BASE_URL", "http://localhost:5173");

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./node_modules/.cache/playwright-results",
  reporter: "list",
  timeout: 45_000,
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL,
    trace: "retain-on-failure",
    viewport: { width: 1366, height: 860 },
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
