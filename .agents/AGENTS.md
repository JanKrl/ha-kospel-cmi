# AGENTS.md — AI Agent Context for ha-kospel-cmi

This file provides structured context for Antigravity and similar AI coding agents working on this repository.

For human-readable documentation, start with [README.md](README.md).

---

## Project Identity

- **Name**: ha-kospel-cmi
- **Type**: Home Assistant custom integration (HACS-compatible) + monorepo for `kospel-cmi-lib`
- **Purpose**: Control and monitor Kospel electric heaters via local network (HTTP API)
- **Supported devices**: EKCO.M3 (device support is defined in the library)
- **License**: Apache 2.0
- **Owner**: @JanKrl
- **Repository**: https://github.com/JanKrl/ha-kospel-cmi

## Monorepo Structure

This repository is a **uv workspace monorepo** containing two packages:

| Package | Path | Distributed via |
|---------|------|-----------------|
| `kospel-cmi-lib` | `lib/` | [PyPI](https://pypi.org/project/kospel-cmi-lib/) |
| `ha-kospel-cmi` (HA integration) | root (`custom_components/kospel/`) | [HACS](https://hacs.xyz/) |

### Package Boundaries

- **`lib/`** (`kospel-cmi-lib`): All heater communication logic — HTTP transport, register decoding/encoding, device models, simulator. Changes here affect the library PyPI package.
- **Root** (`custom_components/kospel/`): HA integration layer only — entities, coordinator, config flow. This is a thin adapter over the library. No heater communication logic belongs here.
- **`tests/`** (root): HA integration tests.
- **`lib/tests/`**: Library unit tests.

### Commit Message Convention (Mandatory)

This repo uses **squash merges** for regular PRs. The **PR title** becomes the commit on `master` — write it as a [Conventional Commit](https://www.conventionalcommits.org/):

```
feat(lib): add EkcoM4 device support       → lib change (bump version in lib/pyproject.toml to release to PyPI)
fix(ha): debounce connectivity sensor      → HA patch release (managed by release-please)
chore(ci): update uv version              → no release
docs: update README                        → no release
```

`release-please` manages **only** the root HA integration (`ha-kospel-cmi`). It excludes `lib/` and reads file paths (not scopes) to decide what belongs in the HA release PR, though scopes (`lib`/`ha`) are strongly recommended for clarity. Individual branch commits do not matter — only the PR title.

> **Exception:** `release-please` PRs MUST be **merge committed** (Create a merge commit). Do not squash-merge release PRs, as this breaks the automated release tracking.

> [!IMPORTANT]
> **Releasing `lib/` (`kospel-cmi-lib`)**: Because `lib/` is intentionally excluded from `release-please` (using `skip-github-release: true` in `release-please` causes phantom baseline resets), library versions are bumped **explicitly** in `lib/pyproject.toml` (and documented in `lib/CHANGELOG.md`) inside the library PR. Merging any commit to `master` that changes `version = "..."` in `lib/pyproject.toml` automatically triggers `.github/workflows/release-please.yaml` (`publish-lib`) to build, publish to PyPI, and push tag `lib-v<version>`.

> [!WARNING]
> **Avoid `fix(ci)` or `feat(ci)`:** Because `release-please` triggers on the `fix` and `feat` types, using them for CI changes will accidentally include internal workflows in the user-facing changelog. ALWAYS use the `ci:` or `chore:` type (e.g., `ci: update checkout step`) for pipeline updates so they are correctly ignored.

> [!CAUTION]
> **Monorepo Breaking Changes**: If a PR contains a breaking change that only applies to one package (e.g., `lib/` or the root integration), DO NOT modify files in both packages in the same PR. `release-please` applies the `BREAKING CHANGE` footer to **all components** whose files were touched by the commit. Separate the changes into two distinct PRs to avoid accidentally bumping the major version of the unaffected package.

**Breaking changes**: add `BREAKING CHANGE: <description>` as a footer in the PR description body.

### Pull Request & Issue Workflow

- In feature/fix PRs, use **`Relates to #123`** instead of `Fixes #123`. This prevents GitHub from closing the issue prematurely when the PR lands on `master`.
- An automated workflow (`link-issues-to-release.yaml`) will collect these references and append `Closes #123` to the `release-please` PR, ensuring issues are closed exactly when the release is published.

## Architecture Overview

This integration is a **thin Home Assistant layer** on top of the external [kospel-cmi-lib](https://pypi.org/project/kospel-cmi-lib/) library.

```
┌─────────────────────────────────────────────────────┐
│  Home Assistant                                      │
│  ┌───────────────────────────────────────────────┐  │
│  │  custom_components/kospel/ (this repo)        │  │
│  │  ┌──────────┐  ┌────────────────────────────┐ │  │
│  │  │config_flow│  │ Entities:                  │ │  │
│  │  │          │  │  climate.py                 │ │  │
│  │  └──────────┘  │  water_heater.py            │ │  │
│  │       │        │  sensor.py                  │ │  │
│  │       ▼        │  binary_sensor.py           │ │  │
│  │  ┌──────────┐  │  number.py                  │ │  │
│  │  │coordinator│──│  select.py                  │ │  │
│  │  └──────────┘  └────────────────────────────┘ │  │
│  └───────────┬───────────────────────────────────┘  │
│              │                                       │
│  ┌───────────▼───────────────────────────────────┐  │
│  │  kospel-cmi-lib (installed via manifest.json)  │  │
│  │  EkcoM3 controller → Backend → Registers       │  │
│  └───────────┬───────────────────────────────────┘  │
│              │                                       │
│  ┌───────────▼──────┐                                │
│  │  Heater HTTP API  │  (local network)              │
│  └──────────────────┘                                │
└─────────────────────────────────────────────────────┘
```

**Key separation**: All heater communication logic (transport, register decoding/encoding, device models) lives in `kospel-cmi-lib`. This repo only contains the Home Assistant integration layer.

## File Map

### Integration Source (`custom_components/kospel/`)

| File | Purpose |
|------|---------|
| `__init__.py` | Integration entry point. Sets up HTTP backend, creates `EkcoM3`/`Ppe4` controller, initializes coordinator. |
| `manifest.json` | HA integration manifest. Declares domain `kospel`, requirements (`aiohttp`, `kospel-cmi-lib`), dependencies (`http`, `network`). |
| `const.py` | Constants, configuration keys, helper functions (`get_device_info`, `get_device_identifier`, `get_refresh_delay_after_set`). |
| `coordinator.py` | `KospelDataUpdateCoordinator` — polls heater via `EkcoM3.refresh()`, tracks communication failures with debounce threshold. |
| `config_flow.py` | Config flow: network scan discovery, manual IP entry (C.MI / ModBus). Options flow for refresh delay. Includes V2→V3 migration. |
| `climate.py` | Main climate entity. HVAC modes: off/heat/auto. Presets: winter/summer/party/vacation. Target temp writable only in heat (manual) mode. |
| `water_heater.py` | DHW/CWU entity. **Read-only for writes** — displays current/target water temperature and operation mode, but write actions are intentionally no-ops. |
| `sensor.py` | Temperature sensors (CH, DHW, outside, setpoints), pressure, power (kW→W conversion), valve position, heating mode, max power limit. Contains deprecated `KospelHeatingStatusSensor` (to be removed in v1.0.0). |
| `binary_sensor.py` | Connectivity binary sensor (debounced communication status). |
| `number.py` | Room preset temperatures (economy/comfort/comfort+/comfort−), DHW preset temperatures (eco/comfort), outside temperature switch-off threshold. EntityCategory.CONFIG. |
| `select.py` | Boiler max power step selector (2/4/6/8 kW for EKCO.M3). EntityCategory.CONFIG. |
| `strings.json` | English UI strings and entity names. |
| `translations/pl.json` | Polish translations. |
| `brand/` | Brand images (icon.png, logo.png, dark variants) for HA 2026.3+. |

### Tests (`tests/`)

| File | Purpose |
|------|---------|
| `conftest.py` | Shared fixtures: mock sessions, sample registers, EkcoM3 controller instances. |
| `test_climate_entity.py` | Climate entity unit tests (HVAC modes, presets, temperature writes). |
| `test_config_flow.py` | Config flow tests (all steps, validation, migration, options). |
| `test_sensor_entity.py` | Sensor entity tests (temperatures, pressure, power, heating status). |
| `test_number_entity.py` | Number entity tests (preset temperature read/write). |
| `test_select_entity.py` | Select entity tests (boiler max power). |
| `test_water_heater_entity.py` | Water heater entity tests. |
| `test_kospel_library_contract.py` | Verifies expected imports from kospel-cmi-lib work. |
| `integration/test_api_communication.py` | HTTP backend integration tests. |
| `integration/test_simulator.py` | Local HTTP simulator end-to-end integration tests. |
| `integration/test_water_heater_registers.py` | Water heater register-level tests. |

### Project Config

| File | Purpose |
|------|---------|
| `pyproject.toml` | Project metadata, dependency groups (dev), pytest/coverage config. |
| `hacs.json` | HACS metadata (name, HA minimum version, persistent directory). |
| `.python-version` | Python version pin. |
| `uv.lock` | Dependency lockfile (managed by `uv`). |

## Key Conventions

### Import Rules

```python
# External library: absolute imports from kospel-cmi-lib
from kospel_cmi.controller.device import EkcoM3
from kospel_cmi.kospel.backend import HttpCmiBackend, HttpModbusBackend
from kospel_cmi.registers.enums import HeaterMode, HeatingStatus

# Within integration: relative imports
from .const import DOMAIN
from .coordinator import KospelDataUpdateCoordinator
```

### Naming Convention

- **Code identifiers** (entity translation keys, variable names, comments, tests): **English** terminology
  - Use `CH` (central heating) not `CO` in code
  - Use `DHW` (domestic hot water) not `CWU` in code
- **Library compatibility fields**: Keep library naming where required
  - `ch_heating_status`, `dhw_heating_status`, `cwu_mode` — these are `kospel-cmi-lib` property names
  - Map them to English translation keys in integration code
- **User-facing labels**: Localized in `strings.json` (English) and `translations/pl.json` (Polish)

### Entity Patterns

All entities follow this pattern:
1. Extend `CoordinatorEntity[KospelDataUpdateCoordinator]` + the relevant HA entity class
2. Set `_attr_has_entity_name = True`
3. Use `_attr_translation_key` for naming (not hardcoded `_attr_name`)
4. Get device info via `get_device_info(entry)` from `const.py`
5. Build unique_id via `get_device_identifier(entry)` + suffix
6. Check availability via `self.coordinator.communication_ok` (debounced)
7. Read state from `self.coordinator.data` (returns `EkcoM3` instance)
8. For write operations: call async setter on controller → `async_write_ha_state()` → sleep `get_refresh_delay_after_set()` → `coordinator.async_request_refresh()`

### Write Operation Pattern

Every write operation follows this exact sequence:

```python
async def async_set_something(self, value) -> None:
    controller: EkcoM3 = self.coordinator.data
    try:
        await controller.set_something(value)
    except KospelError as err:
        _LOGGER.error("Failed to set something: %s", err)
        raise HomeAssistantError(f"Failed to set something: {err}") from err
    self.async_write_ha_state()
    await asyncio.sleep(get_refresh_delay_after_set(self.coordinator.entry))
    await self.coordinator.async_request_refresh()
```

## Entity Model — Constraints and Gotchas

### Climate Entity
- **Target temperature is writable only in `heat` (manual) HVAC mode**. Attempting to set temperature in `off` or `auto` raises `HomeAssistantError`.
- `auto` mode defaults to `HeaterMode.WINTER` when set without a preset.
- `async_turn_on()` activates AUTO mode (winter program).

### Water Heater Entity
- **Intentionally read-only for writes**. `async_set_temperature()` and `async_set_operation_mode()` are no-ops that log debug messages.
- DHW behavior is driven by the heater device and the climate entity's HVAC/preset modes.
- `target_temperature` reads the live CWU supply setpoint from register `0b2f` (firmware output), not the static preset registers.

### Sensor Entities
- Power sensor converts from kW (library) to W (HA) by multiplying × 1000.
- Max power limit sensor also converts kW→W and uses `EntityCategory.DIAGNOSTIC`.
- `KospelHeatingStatusSensor` (ch_heating, dhw_heating) is **deprecated** — will be removed in v1.0.0. Use `KospelHeatingModeSensor` instead.
- `KospelHeatingModeSensor` combines CH and DHW status into a single state (off/idle/ch/dwh) since they never run simultaneously.

### Number Entities
- Room presets: 10.0–25.0°C, step 0.1
- DHW presets: 30.0–80.0°C, step 0.1
- Outside temperature threshold: 0–30°C, step 0.1

### Select Entity
- Boiler max power options are device-specific. EKCO.M3 uses 2/4/6/8 kW steps.
- Options are mapped via `BoilerMaxPowerIndex` enum from the library.

## Config Flow

### Setup Paths
1. **Network scan** (`network_scan`): Scans all IPv4 subnets from enabled adapters. Max 1024 hosts per subnet.
2. **Manual entry** (`manual`): User selects C.MI or ModBus and provides heater IP/host:port (+ device ID for C.MI, default 65).

### Disabled: DHCP Auto-Discovery
MAC-based auto-discovery via DHCP is **implemented but intentionally hidden** from the UI. The expected Kospel OUI prefix (`70b3d5249`) did not match on a real device. Code is preserved for future re-enabling once OUI matching is verified.

### Config Entry Migration
V2→V3 migration strips deprecated `backend_type` from HTTP entries and rejects discontinued YAML entries.

### Options Flow
Single option: `refresh_delay_after_set` (0.5–5.0 seconds, default 1.0).

## Local Development Simulator

For heater-free local development and scenario testing, run `tools/simulator` (one device mode per process):
- `uv run python -m tools.simulator --device ekco_m3 --host 0.0.0.0 --port 8080`
- `uv run python -m tools.simulator --device ppe4 --host 0.0.0.0 --port 8081`
- Exposes `/_sim/state`, `/_sim/registers`, `/_sim/fault`, and `/_sim/reset`.
- `tests/frontend/docker-compose.yml` runs `kospel-sim` (`ekco_m3`) alongside Home Assistant automatically.

## Communication & Availability

- Coordinator polls every **15 seconds** (`SCAN_INTERVAL`).
- Entities report **unavailable** after `COMMUNICATION_FAILURE_THRESHOLD` consecutive failures (~90 seconds at default scan interval).
- `strict_refresh=True` on `EkcoM3`: incomplete register batches raise `IncompleteRegisterRefreshError` without mutating the cache.
- Errors are caught and re-raised as `UpdateFailed` with appropriate logging.

## Development Commands

```bash
# Install all dependencies for both packages (including dev groups)
uv sync --all-groups

# Run HA integration tests
uv run python -m pytest tests/ -v

# Run HA integration tests with coverage
uv run python -m pytest tests/ -v --cov=. --cov-report=term-missing

# Run library (kospel-cmi-lib) tests
# (from repo root)
uv run python -m pytest lib/tests/ -v
# or equivalently, from lib/ directory:
uv run python -m pytest tests/ -v  # (working-directory: lib)

# Lint all packages from workspace root
uv run ruff check .

# Run Android Companion App WebView frontend E2E tests against local HA container (:8123)
cd tests/frontend && npm install && npm test
```

## Release Process

Releases are orchestrated via `.github/workflows/release-please.yaml` with two independent mechanisms:

- **Library (`kospel-cmi-lib`, `lib-v*` tags)**: Triggered automatically whenever `version = "..."` in `lib/pyproject.toml` changes on `master` (bump `lib/pyproject.toml` and update `lib/CHANGELOG.md` in the library PR, squash-merge to `master` → PyPI publish via OIDC + `lib-v*` git tag created). Also supports manual fallback via `workflow_dispatch` (`publish_lib=true`).
- **HA integration (`ha-kospel-cmi`, `v*` tags)**: Managed by [release-please](https://github.com/googleapis/release-please). Merge the release-please Release PR using `/merge` (which applies a **merge commit**) → published directly as GitHub Release → workflow automatically appends the sponsorship footer → HACS notifies users.

For the full release workflow and commit conventions, see [CONTRIBUTING.md](CONTRIBUTING.md).

## Common Pitfalls

1. **Don't import from `kospel_cmi` using relative paths** — it's an installed package, use absolute imports.
2. **Don't make the water heater entity writable** — the read-only design is intentional. DHW is controlled via device firmware and climate entity.
3. **Don't forget the refresh delay** after write operations — the heater needs time to persist register changes.
4. **Don't remove DHCP discovery code** — it's intentionally kept for future use even though it's hidden from the UI.
5. **Don't use `_attr_name` for entity naming** — use `_attr_translation_key` and `strings.json` for all user-facing names.
6. **Don't use `CO`/`CWU` in new code identifiers** — use `CH`/`DHW` in English. The library API now uses English names (`ch_heating_status`, `dhw_heating_status`, `is_ch_heating_active`, `is_dhw_heating_active`).
7. **Power values**: The library reports kW but HA expects W. Always multiply by 1000 when creating power sensors.
8. **Config flow VERSION is 3** — any structural changes to config entry data require a new migration step.
9. **Entity unique_ids**: Changing a setting name in the controller or integration is a breaking change for existing Home Assistant installations because entities will get recreated with new `unique_id`s. When refactoring or renaming settings, you MUST use or add an optional `unique_id_suffix` override (or similar mechanism) in the entity setup to ensure that the entity's `unique_id` remains the same as it was historically. This preserves the existing HA entity registry entries.
10. **Never set `"draft": true` or add `"lib"` back into `release-please-config.json`**: Release Please ignores draft releases and packages with `"skip-github-release": true` when determining the latest released baseline. Either setting causes it to fall back to `bootstrap-sha` and repeatedly open phantom major-version release PRs with historical commits.
11. **Do not add `lib` back to `release-please-config.json`**: `lib/` publishes directly from `lib/pyproject.toml` version bumps via `check-lib-release` / `publish-lib` in `.github/workflows/release-please.yaml`.
12. **Monorepo Two-Phase Release Protocol**: When adding a feature touching both `lib/` and the HA integration, changes MUST be released in two phases:
    - Phase 1: In the `lib/` PR, bump `version` in `lib/pyproject.toml` and update `lib/CHANGELOG.md` → merge PR to `master` → wait for `publish-lib` to publish to PyPI (`lib-v*`).
    - Phase 2: Open HA PR updating `custom_components/kospel/manifest.json` requirements to the published PyPI version → merge integration PR → merge the resulting `release-please` PR via `/merge`.
    *Never* point `manifest.json` on `master` to an unreleased PyPI package, as `Validate Manifest Requirements` (`hassfest`) checks against live PyPI.
13. **Frontend Custom Card Registration, Cache-Busting & WebView Compatibility**:
    - **Use `lovelace.resources` in storage mode; do NOT call `add_extra_js_url()` alongside storage resources**: Register `/kospel_static` via `hass.http.async_register_static_paths` (`cache_headers=False`) in `async_setup`, and sync versioned URLs (`?v={version}`) into `ResourceStorageCollection` (`await resources.async_load()` then `resources.async_items()` — *not* `async_get_items`, which does not exist in HA Core). Only fall back to `add_extra_js_url()` when Lovelace is in YAML resource mode: in HA 2026.x, `extra_modules` in `index.html` can execute on mobile CPUs *before* `app.js` installs `CustomElementRegistryPolyfill` (replacing `window.customElements`), wiping out early `customElements.define()` calls while preventing ES module re-evaluation. Always wrap `customElements.define()` in `registerWhenHaReady()` as defense-in-depth.
    - **Avoid un-transpiled top-level `?.` optional chaining & `location-changed` hacks**: Older Android System WebViews throw a top-level `SyntaxError` on `?.`, and firing synthetic `location-changed` events fights HA's native `hui-card` `customElements.whenDefined()` upgrade lifecycle.

## AI Agent Behavioral Guidelines

1. **Commit and Push Approval**: NEVER push commits to an upstream remote branch (e.g. `origin`) without explicit prior approval from the user.
2. **Force Pushing**: NEVER use force pushes (`--force` or `-f`) without explicit prior approval from the user. When asking for approval, you MUST provide a clear and detailed explanation of exactly why a force push is necessary (e.g., rewriting history, fixing a broken rebase) and what it will overwrite.
3. **Strict Task Separation (Monorepo)**: The `release-please` workflow relies on a clean separation between the library (`lib/`) and the HA integration (`custom_components/kospel/`). You MUST NEVER mix changes for both in a single PR, task, or commit. Always split tasks into two distinct phases/PRs if changes in both components are required.
4. **Proactive Documentation Updates**: After making any functional changes, adding features, or modifying configuration options, you MUST automatically update the main `README.md` (and `lib/README.md` if the library changed) to accurately reflect the current state of the project. Do not wait for the user to ask you to update the documentation.
5. **Self-Healing Local Validation**: Before proposing a PR or asking for commit approval, you MUST run tests (`uv run python -m pytest tests/ -v` and `uv run python -m pytest lib/tests/ -v`) and linting (`uv run ruff check . --fix`) locally. If they fail, fix the issues yourself. Do not rely on CI to catch basic errors.
6. **Proactive Simulator Fixtures**: Whenever you add a new entity or feature, update `tools/simulator/fixtures/state_ekcom3.yaml` or `state_ppe4.yaml` (and `reactions.py` if applicable) so the local HTTP simulator immediately supports testing UI changes without physical hardware.

## Ponytail (Lazy Senior Dev Mode)

This repository includes the [Ponytail](https://github.com/DietrichGebert/ponytail) restraint rules in [`.agents/rules/ponytail.md`](file:///home/jan/code/ha-kospel-cmi/.agents/rules/ponytail.md) and skills in [`.agents/skills/ponytail/`](file:///home/jan/code/ha-kospel-cmi/.agents/skills/ponytail/).
Antigravity automatically enforces the Ponytail decision ladder:
1. **YAGNI** (Does this need to exist at all?)
2. **Reuse** (Already in this codebase?)
3. **Stdlib** (Standard library does it?)
4. **Native platform** (Home Assistant native entity / feature handles it?)
5. **Installed dependency** (Existing library covers it?)
6. **One line** (Can it be written in one line?)
7. **Minimum working code**

## References

- [README.md](README.md) — User-facing documentation
- [CONTRIBUTING.md](CONTRIBUTING.md) — Developer guide: setup, commit conventions, release process
- [docs/architecture.md](docs/architecture.md) — Architecture diagram
- [docs/technical.md](docs/technical.md) — Technical specification
- [docs/advanced-usage.md](docs/advanced-usage.md) — Advanced usage notes
- [lib/README.md](lib/README.md) — Library (kospel-cmi-lib) documentation
- [Home Assistant Developer Docs](https://developers.home-assistant.io/docs/development_index/) — HA integration development reference
- [kospel-cmi-lib on PyPI](https://pypi.org/project/kospel-cmi-lib/) — Library PyPI page
