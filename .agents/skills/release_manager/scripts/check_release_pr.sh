#!/usr/bin/env bash
set -euo pipefail

PR_NUMBER="${1:-}"
if [ -z "$PR_NUMBER" ]; then
  PR_NUMBER=$(gh pr list --state open --json number,headRefName --jq '[.[] | select(.headRefName | startswith("release/"))][0].number // empty')
fi

if [ -z "$PR_NUMBER" ]; then
  echo "No open release PR found (pass PR_NUMBER explicitly or use a 'release/*' branch)."
  exit 1
fi

echo "=== Release PR #${PR_NUMBER} ==="
gh pr view "$PR_NUMBER" --json number,title,url,headRefName,baseRefName,mergeable,mergeStateStatus \
  --template 'Title: {{.title}}
URL: {{.url}}
Branch: {{.headRefName}} -> {{.baseRefName}}
Mergeable: {{.mergeable}} ({{.mergeStateStatus}})
'

echo ""
echo "=== Linked Issues in PR Body ==="
BODY=$(gh pr view "$PR_NUMBER" --json body --jq '.body')
if echo "$BODY" | grep -qE "(Closes|Fixes) #[0-9]+"; then
  echo "$BODY" | grep -E "(Closes|Fixes) #[0-9]+"
else
  echo "(none found in PR body)"
fi

echo ""
echo "=== Version & Changelog Diff ==="
gh pr view "$PR_NUMBER" --json files --jq '.files[].path' | sed 's/^/  changed: /'
echo ""
gh pr diff "$PR_NUMBER" | python3 -c '
import sys
targets = {
    "custom_components/kospel/manifest.json",
    "pyproject.toml",
    "lib/pyproject.toml",
    "CHANGELOG.md",
    "lib/CHANGELOG.md",
}
keep = False
for line in sys.stdin:
    if line.startswith("diff --git "):
        parts = line.strip().split(" b/", 1)
        path = parts[1] if len(parts) == 2 else ""
        keep = path in targets
    if keep:
        sys.stdout.write(line)
'

echo ""
echo "=== Frontend Change Check ==="
git fetch origin master --tags >/dev/null 2>&1 || true
LAST_TAG=$(git describe --tags --abbrev=0 --match "v*" --exclude "*-*" origin/master 2>/dev/null || echo "")
if [ -n "$LAST_TAG" ]; then
  FRONTEND_CHANGES=$(git diff --name-only "${LAST_TAG}..origin/master" -- custom_components/kospel/frontend/ 2>/dev/null || true)
  if [ -n "$FRONTEND_CHANGES" ]; then
    echo "ACTION REQUIRED: Frontend files changed since ${LAST_TAG}:"
    echo "$FRONTEND_CHANGES"
    echo "Run Playwright E2E tests before merging: cd tests/frontend && npm test"
  else
    echo "No changes in custom_components/kospel/frontend/ since ${LAST_TAG}."
  fi
else
  echo "Could not determine previous stable v* tag."
fi

echo ""
echo "=== CI Checks ==="
gh pr checks "$PR_NUMBER"
