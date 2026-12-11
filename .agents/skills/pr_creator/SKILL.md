---
name: PR Creator
description: Instructs the agent on how to correctly format and create a Pull Request for this monorepo, ensuring compatibility with the Conventional Commit history and version-bump release workflow.
---

# PR Creator Skill

When you are asked to create a pull request (or prepare the contents for one) in this repository, follow these steps to match project conventions and release automation.

## 1. Use the PR Template
You MUST read the contents of `.github/pull_request_template.md` and use it as the exact boilerplate for your Pull Request body. Do not invent your own structure.

## 2. Strict PR Naming (Conventional Commits)
Because the repository squash-merges PRs, the PR title becomes the commit message on `master`.
- Format the PR title as a [Conventional Commit](https://www.conventionalcommits.org/).
- Include the appropriate scope:
  - `(lib)` for changes in `lib/` (e.g., `feat(lib): add EkcoM4 device support`)
  - `(ha)` for changes in `custom_components/kospel/` (e.g., `fix(ha): debounce connectivity sensor`, `chore(ha): release v1.8.0`)
  - `(ci)` or `chore:` / `docs:` for CI, tooling, or documentation updates
- **NEVER** mix `lib/` and `custom_components/kospel/` changes in the same PR.

## 3. Issue Linking
- On intermediate feature/fix PRs, use `Relates to #123` if you want the issue to stay open until the release PR is published.
- On release PRs (or single-PR fixes meant to close immediately on merge), use `Closes #123` or `Fixes #123`.

## 4. Breaking Changes
If the PR introduces a breaking change, add `BREAKING CHANGE: <description>` as a footer at the bottom of the PR description body and document it in the corresponding package's `CHANGELOG.md` when releasing.

## 5. Fill the Checklist
Check (`- [x]`) only items that apply and were verified:
- Package boundary respected
- Documentation updated (if user-facing or developer docs changed)
- Translation keys updated (`strings.json` and `translations/pl.json`, if UI strings changed)
- Automated tests pass
- Code conventions followed
