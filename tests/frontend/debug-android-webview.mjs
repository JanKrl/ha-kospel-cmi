#!/usr/bin/env node
/**
 * Attach to a live Home Assistant Android Companion App WebView over ADB + CDP.
 *
 * Prerequisites on your Android phone:
 * 1. Connect phone via USB (or wireless ADB) with USB debugging enabled.
 * 2. In Home Assistant Companion App:
 *    Settings -> Companion App -> Troubleshooting -> Enable "WebView Remote Debugging".
 * 3. Keep the Companion App open on screen.
 *
 * Usage:
 *   npm run debug:android
 *   npm run debug:android -- --clear-sw-cache
 */

import { execFileSync } from "node:child_process";
import { chromium } from "@playwright/test";

const CLEAR_CACHE = process.argv.includes("--clear-sw-cache");
const CDP_PORT = Number(process.env.CDP_PORT || 9222);

function runAdb(args) {
  return execFileSync("adb", args, { encoding: "utf-8" }).trim();
}

async function main() {
  const devices = runAdb(["devices"])
    .split("\n")
    .slice(1)
    .map((l) => l.trim())
    .filter((l) => l && l.endsWith("\tdevice"));

  if (devices.length === 0) {
    console.error(
      "No authorized Android device found via `adb devices`.\n" +
        "Plug in your phone with USB debugging enabled and enable WebView Remote Debugging in Companion App -> Troubleshooting."
    );
    process.exit(1);
  }

  const socketsRaw = runAdb([
    "shell",
    "grep -a webview_devtools_remote /proc/net/unix || true",
  ]);
  const socketMatch = socketsRaw.match(/@?(webview_devtools_remote_\d+)/);
  if (!socketMatch) {
    console.error(
      "No debuggable Android WebView socket found.\n" +
        "Open the Home Assistant Companion App and enable:\n" +
        "Settings -> Companion App -> Troubleshooting -> WebView Remote Debugging"
    );
    process.exit(1);
  }

  const socketName = socketMatch[1];
  runAdb(["forward", `tcp:${CDP_PORT}`, `localabstract:${socketName}`]);
  console.log(`Forwarded tcp:${CDP_PORT} -> localabstract:${socketName}`);

  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${CDP_PORT}`);
  const pages = browser.contexts().flatMap((c) => c.pages());
  if (pages.length === 0) {
    console.error("Connected to WebView CDP, but no active pages were found.");
    await browser.close();
    process.exit(1);
  }

  const page = pages[0];
  const report = await page.evaluate(async (shouldClearCache) => {
    const cacheKeys = "caches" in window ? await caches.keys() : [];
    if (shouldClearCache && "caches" in window) {
      await Promise.all(cacheKeys.map((k) => caches.delete(k)));
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map((r) => r.unregister()));
    }
    return {
      url: location.href,
      userAgent: navigator.userAgent,
      programCardDefined: Boolean(customElements.get("kospel-program-card")),
      weekdayCardDefined: Boolean(customElements.get("kospel-weekday-card")),
      customCards: window.customCards || [],
      serviceWorkerCaches: cacheKeys,
      clearedCaches: shouldClearCache,
    };
  }, CLEAR_CACHE);

  console.log(JSON.stringify(report, null, 2));
  if (CLEAR_CACHE) {
    console.log("Cleared Service Worker caches; reloading WebView...");
    await page.reload();
  }
  await browser.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
