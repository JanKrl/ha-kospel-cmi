import fs from "node:fs";
import { defineConfig } from "@playwright/test";

const SYSTEM_CHROMIUM_CANDIDATES = [
  process.env.CHROMIUM_PATH,
  "/snap/bin/chromium",
  "/usr/bin/chromium",
  "/usr/bin/chromium-browser",
  "/usr/bin/google-chrome",
].filter(Boolean);

const executablePath =
  process.env.PW_BUNDLED_BROWSER === "1"
    ? undefined
    : SYSTEM_CHROMIUM_CANDIDATES.find((p) => fs.existsSync(p));

export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.mjs",
  timeout: 45_000,
  expect: {
    timeout: 15_000,
  },
  workers: 1,
  reporter: "list",
  projects: [
    {
      name: "android-webview-modern",
      use: {
        userAgent:
          "Mozilla/5.0 (Linux; Android 15; Pixel 8 Build/AP4A.250205.002; wv) " +
          "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/140.0.0.0 Mobile Safari/537.36 " +
          "HomeAssistant/2026.7.0-full io.homeassistant.companion.android",
      },
    },
    {
      name: "android-webview-legacy-es5",
      use: {
        userAgent:
          "Mozilla/5.0 (Linux; Android 12; SM-G991B Build/SP1A.210812.016; wv) " +
          "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0.0.0 Mobile Safari/537.36 " +
          "HomeAssistant/2026.7.0-full io.homeassistant.companion.android",
      },
    },
  ],
  use: {
    baseURL: process.env.HA_URL || "http://127.0.0.1:8123",
    viewport: { width: 412, height: 915 },
    deviceScaleFactor: 2.625,
    isMobile: true,
    hasTouch: true,
    serviceWorkers: "allow",
    launchOptions: {
      executablePath,
      args: [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-features=LocalNetworkAccessChecks",
      ],
    },
  },
});
