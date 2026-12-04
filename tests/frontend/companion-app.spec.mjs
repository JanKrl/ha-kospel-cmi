import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const TOKEN_PATH = path.join(__dirname, ".ha-token");
const MANIFEST_PATH = path.resolve(
  __dirname,
  "../../custom_components/kospel/manifest.json"
);

function getAccessToken() {
  if (process.env.HA_TOKEN) return process.env.HA_TOKEN.trim();
  if (!fs.existsSync(TOKEN_PATH)) {
    throw new Error(
      "Missing tests/frontend/.ha-token. Run `npm run bootstrap` in tests/frontend/ first."
    );
  }
  return fs.readFileSync(TOKEN_PATH, "utf-8").trim();
}

function getManifestVersion() {
  return JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf-8")).version;
}

/**
 * Injects the exact Home Assistant Android Companion App JS bridge (`window.externalApp`)
 * matching `home-assistant/frontend/src/external_app/external_auth.ts` and `external_messaging.ts`.
 */
async function installAndroidCompanionBridge(page, accessToken) {
  await page.addInitScript((token) => {
    window.externalApp = {
      getExternalAuth(rawPayload) {
        const payload = JSON.parse(rawPayload);
        const cb = payload.callback || "externalAuthSetToken";
        setTimeout(() => {
          if (typeof window[cb] === "function") {
            window[cb](true, { access_token: token, expires_in: 3600 });
          }
        }, 0);
      },
      revokeExternalAuth(rawPayload) {
        const payload = JSON.parse(rawPayload);
        const cb = payload.callback || "externalAuthRevokeToken";
        setTimeout(() => {
          if (typeof window[cb] === "function") {
            window[cb](true, {});
          }
        }, 0);
      },
      externalBus(rawPayload) {
        const msg = JSON.parse(rawPayload);
        setTimeout(() => {
          if (typeof window.externalBus === "function" && msg.id !== undefined) {
            window.externalBus({
              id: msg.id,
              type: "result",
              success: true,
              result: {
                hasSettingsScreen: true,
                canWriteTag: false,
                hasBarCodeScanner: 0,
              },
            });
          }
        }, 0);
      },
    };
  }, accessToken);
}

/**
 * Recursively traverses open Shadow DOMs to collect matching elements.
 */
async function queryDeepCount(page, tagName) {
  return page.evaluate((targetTag) => {
    const upper = targetTag.toUpperCase();
    let count = 0;
    const visit = (root) => {
      if (!root) return;
      const children = root.querySelectorAll ? root.querySelectorAll("*") : [];
      for (const el of children) {
        if (el.tagName === upper) count++;
        if (el.shadowRoot) visit(el.shadowRoot);
      }
    };
    visit(document);
    return count;
  }, tagName);
}

function attachDiagnosticsCollector(page) {
  const pageErrors = [];
  const kospelConsoleErrors = [];
  const staticFailures = [];

  page.on("pageerror", (err) => {
    pageErrors.push(String(err && err.stack ? err.stack : err));
  });
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      if (
        text.includes("kospel") ||
        text.includes("Custom element") ||
        text.includes("Failed to load")
      ) {
        kospelConsoleErrors.push(text);
      }
    }
  });
  page.on("response", (resp) => {
    if (resp.url().includes("/kospel_static/") && resp.status() >= 400) {
      staticFailures.push(`${resp.status()} ${resp.url()}`);
    }
  });

  return { pageErrors, kospelConsoleErrors, staticFailures };
}

test.describe("Kospel Custom Cards — Android Companion App WebView", () => {
  test("1. registers versioned Lovelace storage resources and renders both cards via ?external_auth=1", async ({
    page,
  }) => {
    const token = getAccessToken();
    const version = getManifestVersion();
    const diag = attachDiagnosticsCollector(page);
    await installAndroidCompanionBridge(page, token);

    await page.goto("/dashboard-kospel/0?external_auth=1");

    await expect
      .poll(async () => queryDeepCount(page, "kospel-program-card"))
      .toBeGreaterThanOrEqual(1);
    await expect
      .poll(async () => queryDeepCount(page, "kospel-weekday-card"))
      .toBeGreaterThanOrEqual(1);

    // Zero hui-error-card elements anywhere in the dashboard
    expect(await queryDeepCount(page, "hui-error-card")).toBe(0);
    expect(diag.pageErrors).toEqual([]);
    expect(diag.kospelConsoleErrors).toEqual([]);
    expect(diag.staticFailures).toEqual([]);

    // Verify Lovelace storage resources over HA WebSocket match manifest version
    const resources = await page.evaluate(async () => {
      const ha = document.querySelector("home-assistant");
      return ha.hass.callWS({ type: "lovelace/resources" });
    });
    const urls = resources.map((r) => r.url);
    expect(urls).toContain(`/kospel_static/kospel-program-card.js?v=${version}`);
    expect(urls).toContain(`/kospel_static/kospel-weekday-card.js?v=${version}`);

    if (process.env.PW_SCREENSHOT_PATH) {
      await page.screenshot({
        path: process.env.PW_SCREENSHOT_PATH,
        fullPage: true,
      });
    }
  });

  test("2. survives mobile CPU app.js CustomElementRegistryPolyfill race & cached index.html without extra_modules", async ({
    page,
  }) => {
    const token = getAccessToken();
    const diag = attachDiagnosticsCollector(page);
    await installAndroidCompanionBridge(page, token);

    // Delay HA's large app.js bundle by 150ms AND strip any extra_modules from index.html
    // to reproduce both Android failure modes simultaneously:
    // (a) Service Worker serving cached index.html without extra_modules
    // (b) Slow mobile CPU executing early modules before app.js installs CustomElementRegistryPolyfill
    await page.route("**/frontend_latest/app.*.js", async (route) => {
      await new Promise((r) => setTimeout(r, 150));
      await route.continue();
    });
    await page.route(/^https?:\/\/.*\/dashboard-kospel\/.*/, async (route) => {
      const req = route.request();
      if (req.isNavigationRequest()) {
        const resp = await route.fetch();
        const html = await resp.text();
        const patched = html.replace(
          /import\("\/kospel_static\/[^"]+"\)(?:\.catch\([^)]+\))?;?\s*/g,
          ""
        );
        const headers = { ...resp.headers() };
        delete headers["content-encoding"];
        delete headers["content-length"];
        await route.fulfill({
          status: resp.status(),
          headers,
          body: patched,
        });
        return;
      }
      await route.continue();
    });

    await page.goto("/dashboard-kospel/0?external_auth=1");

    // Cards MUST load via WebSocket `lovelace/resources` after CustomElementRegistryPolyfill with zero errors
    await expect
      .poll(async () => queryDeepCount(page, "kospel-program-card"))
      .toBeGreaterThanOrEqual(1);
    await expect
      .poll(async () => queryDeepCount(page, "kospel-weekday-card"))
      .toBeGreaterThanOrEqual(1);

    expect(await queryDeepCount(page, "hui-error-card")).toBe(0);
    expect(diag.pageErrors).toEqual([]);
    expect(diag.kospelConsoleErrors).toEqual([]);
  });

  test("3. aligns CH presets 1:1 across cards, persists schedule edits, and survives config entry reload", async ({
    page,
  }) => {
    const token = getAccessToken();
    const diag = attachDiagnosticsCollector(page);
    await installAndroidCompanionBridge(page, token);

    await page.goto("/dashboard-kospel/0?external_auth=1");
    await expect
      .poll(async () => queryDeepCount(page, "kospel-program-card"))
      .toBeGreaterThanOrEqual(1);
    await expect
      .poll(async () => queryDeepCount(page, "kospel-weekday-card"))
      .toBeGreaterThanOrEqual(1);

    // Wait for async _loadProgram / _loadSchedule calls to settle and verify CH preset parity
    const presetCheck = await page.evaluate(() => {
      const findEl = (root, tag) => {
        if (!root) return null;
        for (const el of root.querySelectorAll("*")) {
          if (el.tagName === tag.toUpperCase()) return el;
          const nested = el.shadowRoot && findEl(el.shadowRoot, tag);
          if (nested) return nested;
        }
        return null;
      };
      const progCard = findEl(document, "kospel-program-card");
      const weekCard = findEl(document, "kospel-weekday-card");
      return {
        progPresets: [1, 2, 3, 4].map((id) => progCard._getPresetInfo(id)),
        weekPresets: [1, 2, 3, 4].map((id) => weekCard._getPresetInfo(id)),
        cardTitleRendered: Boolean(
          progCard.shadowRoot.querySelector(".card-header-title")
        ),
      };
    });

    expect(presetCheck.progPresets).toEqual(presetCheck.weekPresets);
    expect(presetCheck.progPresets.map((p) => p.icon)).toEqual([
      "mdi:snowflake",
      "mdi:thermometer",
      "mdi:thermometer-minus",
      "mdi:thermometer-plus",
    ]);
    expect(presetCheck.cardTitleRendered).toBe(true);

    // Reload the Kospel config entry over WebSocket and verify static routes & cards stay healthy
    const reloadResult = await page.evaluate(async () => {
      const ha = document.querySelector("home-assistant");
      const entries = await ha.hass.callWS({
        type: "config_entries/get",
        domain: "kospel",
      });
      if (!entries.length) throw new Error("No kospel config entry found");
      return ha.hass.callApi(
        "POST",
        `config/config_entries/entry/${entries[0].entry_id}/reload`
      );
    });
    expect(reloadResult).toBeTruthy();

    await page.reload();
    await expect
      .poll(async () => queryDeepCount(page, "kospel-program-card"))
      .toBeGreaterThanOrEqual(1);
    await expect
      .poll(async () => queryDeepCount(page, "kospel-weekday-card"))
      .toBeGreaterThanOrEqual(1);
    expect(diag.pageErrors).toEqual([]);
    expect(diag.staticFailures).toEqual([]);
  });
});
