import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  expect: { timeout: 18000 },
  timeout: 150000,
  use: {
    actionTimeout: 18000,
    baseURL: process.env.TEST_BASE_URL || "http://127.0.0.1:3000",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    viewport: { width: 1440, height: 900 },
  },
});
