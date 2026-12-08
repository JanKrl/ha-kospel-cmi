# Contributing to ha-kospel-cmi

Thanks for your interest in contributing!

This repository is a **monorepo** containing two packages:

| Package | Path | Distributed via |
|---------|------|-----------------|
| `kospel-cmi-lib` | `lib/` | [PyPI](https://pypi.org/project/kospel-cmi-lib/) |
| `ha-kospel-cmi` (HA integration) | root (`custom_components/kospel/`) | [HACS](https://hacs.xyz/) |

---

## Development Setup

This project uses [`uv`](https://docs.astral.sh/uv/) for dependency management as a **workspace** — both packages share a single lock file at the repo root.

```bash
# Clone the repository
git clone https://github.com/JanKrl/ha-kospel-cmi.git
cd ha-kospel-cmi

# Install all dependencies for both packages (including dev groups)
uv sync --all-groups
```

---

## Running Tests

```bash
# HA integration tests
uv run python -m pytest tests/ -v

# HA integration tests with coverage
uv run python -m pytest tests/ -v --cov=. --cov-report=term-missing

# Library (kospel-cmi-lib) tests
uv run python -m pytest tests/ -v
# (run from lib/ directory, or use working-directory: lib in scripts)

# Lint both packages (Ruff covers entire workspace from root)
uv run ruff check .
```

---

## Testing Unreleased Library Changes in Home Assistant

If you make changes to `lib/` (the library) and want to test them in a real Home Assistant instance **before** they are published to PyPI, do not merge to `master` yet. Instead, update your Home Assistant instance to pull the library directly from your development branch.

1. Open `custom_components/kospel/manifest.json` on your Home Assistant instance.
2. Locate the `requirements` array.
3. Change the `kospel-cmi-lib` entry to point to your branch using pip's git support. For example:

```json
  "requirements": [
    "aiohttp>=3.13.3",
    "kospel-cmi-lib @ git+https://github.com/JanKrl/ha-kospel-cmi.git@your-branch-name#subdirectory=lib"
  ],
```

4. Restart Home Assistant. It will download the exact code from your branch.
5. **Important:** Remember to revert this change in your `manifest.json` after testing, or let HACS overwrite it when the official release is ready.

---

## Code Style

- **Linter**: [Ruff](https://docs.astral.sh/ruff/) — `uv run ruff check .`
- **Type hints**: Required for all public methods (Home Assistant convention)
- **Docstrings**: Required for all public classes and methods
- **Style**: PEP 8

---

## Commit Messages — Conventional Commits (Required)

This project uses [Conventional Commits](https://www.conventionalcommits.org/) to drive automated versioning via [release-please](https://github.com/googleapis/release-please).

> [!IMPORTANT]
> **The repository uses squash merges for regular PRs.** This means the **PR title** is the commit message that ends up on `master`. Individual commits on your feature branch don't matter — write the PR title carefully.
>
> **Exception:** `release-please` PRs MUST be **merge committed** (Create a merge commit). Do not squash-merge release PRs, as this breaks the automated release tracking.

### Format

```
<type>(<optional-scope>): <short description>
```

### Types and Their Effect on Versioning

| Type | Version bump | When to use |
|------|-------------|-------------|
| `fix` | patch | Bug fix |
| `feat` | minor | New feature (backward-compatible) |
| `BREAKING CHANGE` (in PR body) | major | Removes or changes existing behavior |
| `chore` | none | Maintenance, tooling, dependencies |
| `docs` | none | Documentation only |
| `refactor` | none | Code restructure, no behavior change |
| `test` | none | Adding or fixing tests |
| `ci` | none | CI/CD changes |
| `perf` | none | Performance improvement |
| `style` | none | Formatting, whitespace |

> [!IMPORTANT]
> **Breaking changes**: Add `BREAKING CHANGE: <description>` as a footer line in the **PR description body** (not in the title). GitHub includes the PR body in the squash commit message, so release-please will detect it.
>
> Example PR description:
> ```
> This PR redesigns the HeaterController connection API.
>
> BREAKING CHANGE: HeaterController.connect() is now an async context manager.
> The old .start()/.stop() API is removed.
> ```

> [!WARNING]
> **Avoid `fix(ci)` or `feat(ci)`:** Because `release-please` triggers on the `fix` and `feat` types, using them for CI changes will accidentally include internal workflows in the user-facing changelog. ALWAYS use the `ci:` or `chore:` type (e.g., `ci: update checkout step`) for pipeline updates so they are correctly ignored.


### Scopes (Recommended)

Using a scope in the PR title makes it immediately clear which package is affected:

| Scope | Meaning |
|-------|---------|
| `lib` | Change in `lib/` — affects `kospel-cmi-lib` |
| `ha` | Change in HA integration — affects `custom_components/kospel/` |
| *(none)* | Root-level change (CI, docs, monorepo config) — no release |

Scopes are **optional** for the automation (release-please uses file paths to detect which package a commit affects), but strongly recommended for human readability.

### PR Title Examples

```bash
# Library — patch release
fix(lib): correct temperature register decoding for EKCO.M3

# Library — minor release
feat(lib): add support for EkcoM4 device type

# Library — major release (BREAKING CHANGE in PR body)
feat(lib): redesign HeaterController async interface

# HA integration — minor release
feat(ha): expose outside temperature threshold as number entity

# HA integration — patch release
fix(ha): debounce connectivity binary sensor to avoid false offline events

# No release triggered (chore/docs/refactor/test/ci)
chore(ci): pin uv to v0.5.x in all workflows
docs: add monorepo structure to README
test(lib): add register decoding edge case coverage
refactor(ha): extract shared entity base class
```

---

## Branch Naming (Recommended, Not Enforced)

```
feat/lib/<short-description>    # e.g. feat/lib/ekco-m4-support
fix/lib/<short-description>     # e.g. fix/lib/temperature-decoding
feat/ha/<short-description>     # e.g. feat/ha/outside-temp-entity
fix/ha/<short-description>      # e.g. fix/ha/binary-sensor-debounce
chore/<short-description>       # e.g. chore/update-ci-uv-version
```

---

## Pull Request Guidelines

1. Branch off from `master`.
2. Use the branch naming convention above.
3. Write or update tests for your changes.
4. Ensure all tests and lint pass locally before submitting.
5. Keep PRs focused — one feature or fix per PR.
6. **Write the PR title as a conventional commit message** — this becomes the commit on `master`.
7. **Link related issues using `Relates to #<issue>`**. Do *not* use `Fixes #<issue>` or `Closes #<issue>`, as we want issues to remain open until the actual release is published. Our automated workflows will correctly assign the `Closes #<issue>` keyword to the `release-please` PR.
8. Update documentation if your change affects user-facing behavior or developer patterns.

---

## Release Process

### How It Works

Releases are handled by `.github/workflows/release-please.yaml` with separate flows for the two packages:

1. **HA Integration (`ha-kospel-cmi`, managed by [release-please](https://github.com/googleapis/release-please))**:
   - Merge PRs touching `custom_components/kospel/` to `master` with conventional commit titles.
   - `release-please` opens/updates a **Release PR**, accumulating unreleased changes in `CHANGELOG.md` and `custom_components/kospel/manifest.json`.
   - Merge the Release PR via `/merge` (which uses a **merge commit**) when ready to ship → publishes a GitHub Release (`v*` tag with the Buy Me a Coffee footer) and triggers HACS notifications.
2. **Library (`kospel-cmi-lib`, `lib/`)**:
   - `lib/` is **not** managed by `release-please` (so `lib-v*` releases don't interfere with HACS or `release-please` baselines).
   - To release a new library version, bump `version` in `lib/pyproject.toml` and add an entry to `lib/CHANGELOG.md` inside your `(lib)` PR.
   - Merging that PR to `master` automatically triggers `publish-lib`, which builds the package, publishes it to PyPI via OIDC, and pushes the `lib-v*` git tag.

### Batching Multiple HA PRs into One Release

You don't have to merge the `release-please` Release PR after every single HA PR. Let it accumulate:

- Merge 5 PRs → Release PR shows all 5 changes with a single version bump
- When you're happy with the batch, comment `/merge` on the Release PR
- Everything ships in one version

### Monorepo Two-Step Release Protocol (When Library Changes)

Because `ha-kospel-cmi` depends on `kospel-cmi-lib` from PyPI, changes spanning both packages **must be released in two consecutive steps**:

1. **Step 1 — Library PR**: Bump `version` in `lib/pyproject.toml` and update `lib/CHANGELOG.md` in your `feat(lib): ...` / `fix(lib): ...` PR. Merge to `master` and wait for `publish-lib` to publish the new version to PyPI.
2. **Step 2 — Integration PR**: Open a separate PR updating `custom_components/kospel/manifest.json` requirements to the newly published PyPI version, then merge it and release via `release-please`.

> [!WARNING]
> CI runs `Validate Manifest Requirements` (`hassfest`), which strictly validates that the version specified in `manifest.json` exists on PyPI. Updating `manifest.json` before the library package is published on PyPI will break master CI.

---

## Adding a New HA Entity

1. Create a new entity module in `custom_components/kospel/` (e.g., `switch.py`).
2. Follow the entity pattern documented in [AGENTS.md](.agents/AGENTS.md#entity-patterns).
3. Register the platform in `PLATFORMS` list in `__init__.py`.
4. Add translation keys in `strings.json` and `translations/pl.json`.
5. Write tests covering the entity's read properties and write operations.

## Adding Support for a New Kospel Device

All device communication logic lives in the **library** (`lib/`), not the HA integration. To add a new device:

1. Add device support in `lib/src/kospel_cmi/` (new controller class, registers, device model).
2. Add library tests in `lib/tests/`.
3. Update the HA integration to expose new device-specific entities if needed.
4. Use a `feat(lib): add support for <device>` PR title for a proper minor version bump.

---

## Reporting Issues

Use the [GitHub issue templates](https://github.com/JanKrl/ha-kospel-cmi/issues/new/choose) for bug reports and feature requests.

> [!NOTE]
> GitHub issues can be created in either **Polish** or **English**.

When reporting bugs, include:
- Home Assistant logs from `custom_components.kospel`
- Whether the bug is in the HA integration layer or the communication library
- Device model and firmware version if relevant

