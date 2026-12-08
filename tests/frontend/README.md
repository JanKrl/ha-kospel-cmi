# Frontend & Android Companion App Testing Setup

This directory provides a reusable, zero-touch local Home Assistant + Android Companion App WebView testing and debugging harness for Kospel's custom Lovelace cards (`kospel-program-card` and `kospel-weekday-card`).

---

## 1. Quickstart — Automated Headless Companion App E2E Tests

From `tests/frontend/`:

```bash
# 1. Install Playwright test runner (uses local system Chromium automatically if installed)
npm install

# 2. Start local Home Assistant container (skip if you already have a container on :8123)
npm run ha:up

# 3. Bootstrap HA (onboarding, HTTP Kospel entry via kospel-sim, dashboard-kospel, auth token) & run E2E suite
npm test
```

> **Note**: If your system does not have `chromium` or `google-chrome` installed locally, run `PW_BUNDLED_BROWSER=1 npx playwright install chromium` and run `PW_BUNDLED_BROWSER=1 npm test`.

### What `npm test` Verifies
1. **Companion App Auth Bridge (`?external_auth=1`)**: Injects the real `window.externalApp` JavaScript bridge (`getExternalAuth`, `revokeExternalAuth`, `externalBus`) with an Android 14 WebView User-Agent, touch events, and Service Worker enabled.
2. **Lovelace Storage Resource Sync**: Confirms `/kospel_static/kospel-program-card.js?v=<version>` and `/kospel_static/kospel-weekday-card.js?v=<version>` are registered in `.storage/lovelace_resources` via `lovelace/resources` WebSocket API.
3. **Service Worker Cached `index.html` Regression Test**: Strips `window.__haLoadExtraModules` imports from `index.html` in transit to simulate the Android Companion App serving a cached `index.html` shell from `navigation-cache`, verifying both cards still load cleanly via `lovelace/resources` with zero `Custom element doesn't exist` errors.
4. **Preset Parity & Config Entry Reload**: Verifies 1:1 `ChPreset` mapping parity across both cards and confirms `config_entries/reload` does not break `/kospel_static/*` routes.

---

## 2. Live Physical Android Phone Debugging via `adb`

When investigating an issue on a physical Android device running the official **Home Assistant Companion App**:

1. Connect your Android phone via USB (or wireless `adb`) with **USB debugging** enabled.
2. Open the **Home Assistant Companion App** on the phone and enable:
   **Settings → Companion App → Troubleshooting → WebView Remote Debugging**.
3. Keep the Companion App open on screen and run from `tests/frontend/`:

```bash
# Inspect live WebView URL, customElements registry, window.customCards, and SW caches
npm run debug:android

# Optional: purge stale Service Worker caches & unregister SW directly on the phone's WebView
npm run debug:android -- --clear-sw-cache
```

This forwards `tcp:9222` to the phone's `localabstract:webview_devtools_remote_<pid>` socket and attaches Playwright over Chrome DevTools Protocol (`connectOverCDP`). You can also open `chrome://inspect/#devices` in desktop Chromium/Chrome while forwarded.
