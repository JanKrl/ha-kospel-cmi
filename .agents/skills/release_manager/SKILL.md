---
name: Release Manager
description: Orchestrates end-to-end releases for the ha-kospel-cmi monorepo using helper scripts: verifying release-please PRs and CI, merging via /merge, verifying PyPI and GitHub Releases, checking HACS readiness, and smoke-testing the published GitHub Release in a clean Home Assistant container.
---

# Release Manager Skill

Use this skill whenever the user wants to review, merge, verify, or smoke-test a release in the `ha-kospel-cmi` monorepo (`kospel-cmi-lib` on PyPI + `ha-kospel-cmi` on GitHub Releases / HACS).

All heavy lifting is delegated to deterministic helper scripts under `.agents/skills/release_manager/scripts/`. Your job is to **orchestrate** the phases, inspect outputs, enforce hard safety rules, and report results clearly.

> [!IMPORTANT]
> **Two Distinct Release Flows in This Monorepo:**
> - **Library (`kospel-cmi-lib` in `lib/`)** is **not** managed by `release-please`. To release a new library version, bump `version = "X.Y.Z"` in `lib/pyproject.toml` and add an entry to `lib/CHANGELOG.md` inside the library PR. Merging that PR to `master` automatically triggers `.github/workflows/release-please.yaml` (`publish-lib` job), which publishes `kospel-cmi-lib` to PyPI and pushes tag `lib-vX.Y.Z`.
> - **HA Integration (`ha-kospel-cmi` in `custom_components/kospel/`)** **is** managed by `release-please` (`vX.Y.Z` GitHub Releases / HACS). Use Phases 1–6 below for releasing the HA integration.
> - **Always release `lib/` BEFORE updating `custom_components/kospel/manifest.json`** so `kospel-cmi-lib==X.Y.Z` already exists on PyPI when `Hassfest` runs.

---

## Hard Rules

1. **Never merge without explicit user approval.** Always present Phase 1 findings and ask before running Phase 2.
2. **Always merge via `/merge` PR comment.** Never merge a `release-please` PR manually with squash or rebase — `.github/workflows/command-merge.yaml` waits for CI and applies `--merge` (merge commit) for `release-please--branches--*` branches so `release-please` and `check-lib-release` stay intact.
3. **Do not duplicate CI locally.** CI already enforces `HACS Validation`, `Hassfest Validation`, `Lint with Ruff`, `Run Tests`, `Run Library Tests`, and `Validate Manifest Requirements` on the PR. Only run local Playwright frontend E2E (`tests/frontend`) when frontend card files changed (since CI does not run them).
4. **Never push directly to `master`** or bypass branch protection.
5. **If checking a live user Home Assistant instance**, follow the `homeassistant-mcp` skill protocol (never run ad-hoc HA scripts against the user's production HA without asking).

---

## Phase 1: Pre-Merge Verification of the `release-please` PR

Run the verification script (pass a PR number optionally; otherwise it auto-detects the open `release-please--branches--master` PR):

```bash
.agents/skills/release_manager/scripts/check_release_pr.sh [PR_NUMBER]
```

What this checks:
- Open `release-please` PR metadata, mergeable status, and linked `Closes #...` issues (from `.github/workflows/link-issues-to-release.yaml`).
- Diff summary of `.release-please-manifest.json`, `custom_components/kospel/manifest.json`, `lib/pyproject.toml`, `CHANGELOG.md`, and `lib/CHANGELOG.md`.
- Whether `custom_components/kospel/frontend/` changed since the last stable `v*` tag.
- All GitHub Actions CI checks (`gh pr checks`).

**Decision gate:**
- If `check_release_pr.sh` reports changes in `custom_components/kospel/frontend/`, run the Android Companion App WebView E2E suite (not covered by GitHub Actions CI) against the local dev HA container:
  ```bash
  cd tests/frontend && npm test
  ```
- Inspect the printed changelog and `Closes #...` list:
  - Ensure no accidental `ci:`/`chore:` noise leaked into release notes.
  - Confirm `Validate Manifest Requirements` and `Hassfest Validation` passed (`manifest.json` pins a `kospel-cmi-lib==<ver>` that already exists on PyPI and matches `lib/pyproject.toml`).
  - Remember the **Monorepo Two-Step Release Protocol**: if `custom_components/kospel/` needs a new `lib/` version, the `lib/` PR (with bumped `lib/pyproject.toml` version) must be merged to `master` and published to PyPI **first** before updating `custom_components/kospel/manifest.json`.
- Present a concise summary to the user and **ask for explicit confirmation** before Phase 2.

---

## Phase 2: Merge via `/merge`

Once the user confirms, run:

```bash
.agents/skills/release_manager/scripts/merge_release_pr.sh <PR_NUMBER>
```

What this does:
- Verifies the PR head branch starts with `release-please--branches--`.
- Posts `/merge` as a PR comment to trigger `.github/workflows/command-merge.yaml`.
- Polls the PR until `state == "MERGED"` (or fails fast if the workflow comments `❌`).

---

## Phase 3 & 4: Post-Merge Pipeline, PyPI, GitHub Release & HACS Verification

Run:

```bash
.agents/skills/release_manager/scripts/verify_release.sh [PR_NUMBER]
```

What this verifies:
- Watches the latest `release-please.yaml` run on `master` until completion.
- Reads the released HA version from `origin/master:.release-please-manifest.json` and the library version from `origin/master:lib/pyproject.toml`.
- **For `kospel-cmi-lib` (`lib-v<LIB_VER>`):**
  - Verifies `https://pypi.org/pypi/kospel-cmi-lib/<HA_REQ_LIB>/json` returns HTTP 200 with published distributions.
  - Verifies git tag `lib-v<LIB_VER>` exists on `origin`.
- **For the HA integration (`v<HA_VER>`):**
  - Verifies GitHub Release `v<HA_VER>` exists with `isDraft == false` and `isPrerelease == false` (required by HACS).
  - Confirms the `buycoffee.to` footer was appended and the source tarball URL (`https://github.com/JanKrl/ha-kospel-cmi/archive/refs/tags/v<HA_VER>.tar.gz`) returns HTTP 200.
- **If `PR_NUMBER` was passed:** verifies every `Closes #N` issue in the PR body is now `CLOSED`.

### Emergency Recovery (If `publish-lib` Failed or Did Not Trigger)

If `verify_release.sh` reports `kospel-cmi-lib==<LIB_VER>` is missing on PyPI while `v<HA_VER>` was already released, immediately trigger the manual fallback in `.github/workflows/release-please.yaml`:

```bash
gh workflow run release-please.yaml -f publish_lib=true
```

Wait for that run to finish (`gh run watch`), then re-run `verify_release.sh`.

### HACS Visibility Check

- **If `homeassistant-mcp` is connected to the user's HA instance** (follow `homeassistant-mcp` rules): check `update.*kospel*` entity state or offer to inspect it after HACS refreshes.
- **For the user in HA UI:**
  1. Open **HACS → Integrations → Kospel Electric Heaters**.
  2. Click `⋮` → **Update information**.
  3. Confirm `v<HA_VER>` appears as the latest version.

---

## Phase 5: Clean GitHub Release Smoke Test (HACS-Equivalent)

Verify that the published GitHub Release tarball works in a **completely clean** Home Assistant container (no local `/kospel-cmi-lib` mount, downloading `kospel-cmi-lib` live from PyPI just like a real HACS installation):

```bash
.agents/skills/release_manager/scripts/test_gh_release.sh [vX.Y.Z]
```

What this verifies:
1. Downloads `https://github.com/JanKrl/ha-kospel-cmi/archive/refs/tags/<TAG>.tar.gz` (same archive source HACS downloads) and extracts `custom_components/kospel/`.
2. Boots an isolated container (`ha-kospel-release-smoke` on port `18123`) from `ghcr.io/home-assistant/home-assistant:stable` with only the extracted component mounted.
3. Completes HA onboarding and adds a `kospel` YAML (`ekco_m3`) config entry via the HA REST config flow API.
4. Confirms `kospel-cmi-lib` installed inside the container matches `manifest.json` and was fetched from PyPI (not a local dev path).
5. Confirms the `kospel` config entry is `loaded`, entities are populated (not `unavailable`), `/api/diagnostics/config_entry/<id>` returns HTTP 200, and `home-assistant.log` has zero `ERROR` / `Traceback` / `Requirements for kospel not found` lines for `kospel`.
6. Automatically cleans up the temporary container and temp directory on exit.

---

## Phase 6: Post-Release Local Workspace Sync

1. Update local `master`:
   ```bash
   git checkout master && git pull origin master
   ```
2. Remind the user if local dev overrides remain (e.g., uncommitted edits in `custom_components/kospel/data/state_*.yaml` or a manually patched `kospel-cmi-lib` inside `ha-local-dev`).
3. Present a final summary covering: released versions (`v<HA_VER>`, `lib-v<LIB_VER>`), PyPI status, GitHub Release & HACS readiness, closed issues, and clean smoke-test results.
