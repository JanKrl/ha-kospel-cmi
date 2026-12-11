---
name: Release Manager
description: Orchestrates end-to-end releases for the ha-kospel-cmi monorepo: preparing release PRs, verifying CI, squash-merging to master, verifying PyPI and GitHub Releases, checking HACS readiness, and smoke-testing the published GitHub Release in a clean Home Assistant container.
---

# Release Manager Skill

Use this skill whenever the user wants to prepare, verify, publish, or smoke-test a release in the `ha-kospel-cmi` monorepo (`kospel-cmi-lib` on PyPI + `ha-kospel-cmi` on GitHub Releases / HACS).

> [!IMPORTANT]
> **Symmetric Version-Bump-on-Merge Flows (`.github/workflows/release.yaml`):**
> - **Library (`kospel-cmi-lib` in `lib/`)**: Bump `version = "X.Y.Z"` in `lib/pyproject.toml` and add an entry to `lib/CHANGELOG.md` inside the library PR. Squash-merging to `master` triggers `publish-lib` (PyPI via OIDC + `lib-vX.Y.Z` tag).
> - **HA Integration (`ha-kospel-cmi`)**: Open a release PR (e.g. `release/vX.Y.Z`) bumping `version` in both `custom_components/kospel/manifest.json` and `pyproject.toml`, and adding a `## [X.Y.Z]` section in `CHANGELOG.md`. Squash-merging to `master` triggers `publish-ha` (GitHub Release `vX.Y.Z` with Buy Me a Coffee footer → HACS).
> - **Always release `lib/` BEFORE updating `custom_components/kospel/manifest.json`** so `kospel-cmi-lib==X.Y.Z` already exists on PyPI when `Hassfest` runs.

---

## Hard Rules

1. **Never merge without explicit user approval.** Always present pre-merge checks and ask before merging.
2. **Use standard squash-merge** on `master` (no special merge-commit exception needed).
3. **Do not duplicate CI locally.** CI already enforces `HACS Validation`, `Hassfest Validation`, `Validate HA Version Sync`, `Lint with Ruff`, `Run Tests`, and `Run Library Tests`. Only run local Playwright frontend E2E (`tests/frontend`) when `custom_components/kospel/frontend/` changed.
4. **Never push directly to `master`** or bypass branch protection.
5. **If checking a live user Home Assistant instance**, follow the `homeassistant-mcp` skill protocol.

---

## Phase 1: Prepare & Verify the HA Release PR

1. Inspect commits since the previous stable `v*` tag:
   ```bash
   LAST_TAG=$(git describe --tags --abbrev=0 --match "v*" --exclude "*-*")
   git log --oneline "${LAST_TAG}..origin/master" -- ':!lib' ':!uv.lock'
   ```
2. If no release PR is open yet, create branch `release/vX.Y.Z` off `origin/master`, update:
   - `custom_components/kospel/manifest.json` (`"version": "X.Y.Z"`)
   - `pyproject.toml` (`version = "X.Y.Z"`)
   - `CHANGELOG.md` (`## [X.Y.Z](...) (YYYY-MM-DD)` summarizing user-facing changes, plus `Closes #...` in the PR body for any issues resolved by this release).
3. Run the verification script (auto-detects an open `release/*` PR or takes a PR number):
   ```bash
   .agents/skills/release_manager/scripts/check_release_pr.sh [PR_NUMBER]
   ```
4. If `custom_components/kospel/frontend/` changed since `$LAST_TAG`, run Playwright E2E (`cd tests/frontend && npm test`).
5. Present a concise summary (version bump, changelog, linked issues, CI checks) and **ask for explicit user approval** before merging.

---

## Phase 2: Squash-Merge the Release PR

Once the user approves and CI is green:

```bash
gh pr merge <PR_NUMBER> --squash --delete-branch
```

---

## Phase 3 & 4: Post-Merge Pipeline, PyPI, GitHub Release & HACS Verification

Run:

```bash
.agents/skills/release_manager/scripts/verify_release.sh [PR_NUMBER]
```

What this verifies:
- Watches the latest `.github/workflows/release.yaml` run on `master` until completion.
- Confirms `pyproject.toml` and `custom_components/kospel/manifest.json` versions match on `origin/master`.
- Verifies `https://pypi.org/pypi/kospel-cmi-lib/<HA_REQ_LIB>/json` returns HTTP 200 and git tag `lib-v<LIB_VER>` exists.
- Verifies GitHub Release `v<HA_VER>` exists (`isDraft == false`, `isPrerelease == false`), contains the `buycoffee.to` footer, and its tarball URL returns HTTP 200.
- If `PR_NUMBER` was passed, verifies every `Closes #N` / `Fixes #N` issue in the PR body is now `CLOSED`.

### Emergency Recovery (If `publish-ha` or `publish-lib` Did Not Trigger)

```bash
gh workflow run release.yaml -f publish_ha=true   # or -f publish_lib=true
```

---

## Phase 5: Clean GitHub Release Smoke Test (HACS-Equivalent)

Verify the published GitHub Release tarball in a **completely clean** Home Assistant container paired with `kospel-release-smoke-sim` (no `/kospel-cmi-lib` mount — installs `kospel-cmi-lib` live from PyPI just like HACS):

```bash
.agents/skills/release_manager/scripts/test_gh_release.sh [vX.Y.Z]
```

---

## Phase 6: Post-Release Local Workspace Sync

1. Update local `master`:
   ```bash
   git checkout master && git pull origin master
   ```
2. Present a final summary covering: released versions (`v<HA_VER>`, `lib-v<LIB_VER>`), PyPI status, GitHub Release & HACS readiness, closed issues, and clean smoke-test results.
