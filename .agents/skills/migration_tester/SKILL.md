---
name: Migration Tester
description: Verifies Home Assistant config entry migrations (e.g. V2 to V3) end-to-end inside an isolated Docker Home Assistant container paired with the local HTTP simulator, upgrading from a baseline git ref to the current development branch.
---

# Migration Tester Skill

Use this skill whenever `KospelConfigFlowHandler.VERSION` or config entry schemas change (`async_migrate_entry`), to prove that real Home Assistant Core upgrades existing entries cleanly without touching the user's running dev container or git working tree.

## Prerequisites & Safety Rules

1. **Do NOT touch existing dev containers or `:8123`**: Run `docker ps -a` first and use an isolated port (`18123`), network (`kospel-mig-net`), container names (`ha-kospel-mig`, `kospel-mig-sim`), and temp directory (`/tmp/ha-kospel-mig-test/`).
2. **Do NOT check out old branches in the working tree**: Extract the baseline integration via `git archive` instead.

## Step-by-Step Procedure

### 1. Prepare Baseline & Network

Always use the latest released integration tag (`v*`, excluding pre-release tags like `v1.7.0-pr*` and library tags `lib-v*`) rather than `master`, since `master` may contain unreleased changes:

```bash
git fetch --tags origin
BASE_TAG=$(git tag --list 'v*' --sort=-v:refname | grep -v '-' | head -n 1)
echo "Testing migration from baseline tag: $BASE_TAG"

mkdir -p /tmp/ha-kospel-mig-test/ha-config /tmp/ha-kospel-mig-test/baseline
git archive "$BASE_TAG" custom_components/kospel | tar -x -C /tmp/ha-kospel-mig-test/baseline
docker network create kospel-mig-net
```

### 2. Start the Local HTTP Simulator (`kospel-mig-sim`)

Start the simulator in either `ekco_m3` or `ppe4` mode (matching the entries being tested) and verify `/api/dev` (or `/`):

```bash
docker run -d --name kospel-mig-sim --network kospel-mig-net \
  -w /workspace -v "$PWD:/workspace:ro" \
  --entrypoint python3 ghcr.io/home-assistant/home-assistant:stable \
  -m tools.simulator --device ekco_m3 --host 0.0.0.0 --port 8080

docker exec kospel-mig-sim python3 -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/api/dev').read().decode())"
```

### 3. Start Baseline Home Assistant (`ha-kospel-mig`)

```bash
docker run -d --name ha-kospel-mig --network kospel-mig-net -p 18123:8123 \
  -e TZ=Europe/Warsaw -e PYTHONPATH=/kospel-cmi-lib/src \
  -v /tmp/ha-kospel-mig-test/ha-config:/config \
  -v /tmp/ha-kospel-mig-test/baseline/custom_components/kospel:/config/custom_components/kospel \
  -v "$PWD/lib:/kospel-cmi-lib:ro" \
  ghcr.io/home-assistant/home-assistant:stable
```

### 4. Onboard & Create Baseline Config Entries

1. Wait for `http://127.0.0.1:18123/manifest.json` (`status < 500`).
2. Complete onboarding via `POST /api/onboarding/users` → `POST /auth/token` → `core_config`, `analytics`, `integration`. Save the `access_token`.
3. Create all target baseline config entries via `POST /api/config/config_entries/flow` (e.g., an HTTP `ekco_m3` entry pointing to `kospel-mig-sim:8080`, plus any deprecated/edge-case entries you expect migration to transform or reject).
4. Verify entries show `"state": "loaded"` via `GET /api/config/config_entries/entry`.

### 5. Flush Storage & Verify Baseline Persistence

Home Assistant debounces writes to `/config/.storage/core.config_entries`. **Always run `docker stop`** (not `docker rm -f`) so HA flushes `.storage/core.config_entries` cleanly before upgrading:

```bash
docker stop ha-kospel-mig && docker rm ha-kospel-mig
python3 -c '
import json
d = json.load(open("/tmp/ha-kospel-mig-test/ha-config/.storage/core.config_entries"))
print(json.dumps([e for e in d["data"]["entries"] if e["domain"] == "kospel"], indent=2))
'
```

Confirm each baseline entry has the expected old `version`, `data`, and `unique_id`.

### 6. Upgrade to Development Branch & Verify Migration

Start `ha-kospel-mig` again over the same `/config` volume, now mounting the workspace `custom_components/kospel`:

```bash
docker run -d --name ha-kospel-mig --network kospel-mig-net -p 18123:8123 \
  -e TZ=Europe/Warsaw -e PYTHONPATH=/kospel-cmi-lib/src \
  -v /tmp/ha-kospel-mig-test/ha-config:/config \
  -v "$PWD/custom_components/kospel:/config/custom_components/kospel:ro" \
  -v "$PWD/lib:/kospel-cmi-lib:ro" \
  ghcr.io/home-assistant/home-assistant:stable
```

Wait for `GET /api/` (`200 OK`) plus ~3 seconds for setup, then verify:
1. **Runtime states**: `GET /api/config/config_entries/entry` and `GET /api/states`:
   - Supported entries have `"state": "loaded"` and live entity states from `kospel-mig-sim`.
   - Intentionally discontinued entries have `"state": "migration_error"`.
2. **Persisted storage**: `docker stop ha-kospel-mig` and inspect `/tmp/ha-kospel-mig-test/ha-config/.storage/core.config_entries`:
   - Supported entries reflect the new `version`, updated `data` keys, and unchanged `unique_id`.
3. **Logs**: `docker logs ha-kospel-mig 2>&1 | grep -i -E "kospel|migrat|traceback|error"` — verify clear messages and zero unhandled tracebacks.

### 7. Clean Up

```bash
docker rm -f ha-kospel-mig kospel-mig-sim
docker network rm kospel-mig-net
docker run --rm --entrypoint sh -v /tmp/ha-kospel-mig-test:/cleanup \
  ghcr.io/home-assistant/home-assistant:stable -c "rm -rf /cleanup/*"
rm -rf /tmp/ha-kospel-mig-test
```

## Common Pitfalls

- **`async_migrate_entry` must live at module level in `custom_components/kospel/__init__.py`**, NOT as a method on `KospelConfigFlowHandler` — HA Core ignores migration methods on `ConfigFlow` and fails with `"Migration handler not found"`.
- **Always use `docker stop`** before inspecting `.storage/core.config_entries`, otherwise recent config entry changes may still be buffered in memory.
- **`tools/__init__.py` must exist** so `python3 -m tools.simulator` inside `ghcr.io/home-assistant/home-assistant:stable` is not shadowed by `site-packages/tools` in the image.
- **Always start from the latest released `v*` tag, not `master`**, because `master` may already contain unreleased schema/version changes.
- **If `$BASE_TAG` and current branch require different `kospel-cmi-lib` versions**, extract `"$BASE_TAG":lib` alongside `baseline` and mount that into the baseline container instead of `$PWD/lib`.
