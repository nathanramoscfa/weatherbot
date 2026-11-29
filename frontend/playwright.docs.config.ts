// frontend/playwright.docs.config.ts
import { defineConfig } from "@playwright/test";

const port = 8806;
const baseURL = `http://127.0.0.1:${String(port)}`;
const clearedSettings = Object.fromEntries(
  Object.keys(process.env)
    .filter((name) => name.toUpperCase().startsWith("WEATHERBOT_"))
    .map((name) => [name, ""]),
);

export default defineConfig({
  testDir: "./docs-capture",
  workers: 1,
  timeout: 120_000,
  reporter: "list",
  use: {
    baseURL,
    browserName: "chromium",
    viewport: { width: 1280, height: 800 },
    reducedMotion: "reduce",
    timezoneId: "UTC",
    userAgent: "Weatherbot documentation capture (https://github.com/nathanramoscfa/weatherbot)",
  },
  webServer: {
    command: `uv run python ../scripts/serve_demo.py --port ${String(port)} --scenario landfall`,
    url: `${baseURL}/api/health`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      ...clearedSettings,
      WEATHERBOT_WEB_HOST: "127.0.0.1",
      WEATHERBOT_NOTIFICATIONS_NTFY: "false",
    },
    stdout: "ignore",
    stderr: "ignore",
  },
});
