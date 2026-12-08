#!/usr/bin/env bash
set -euo pipefail

PR_NUMBER="${1:-}"
if [ -z "$PR_NUMBER" ]; then
  echo "Usage: $0 <PR_NUMBER>"
  exit 1
fi

HEAD_REF=$(gh pr view "$PR_NUMBER" --json headRefName --jq '.headRefName')
if [[ "$HEAD_REF" != release-please--branches--* ]]; then
  echo "ERROR: PR #${PR_NUMBER} head branch '${HEAD_REF}' does not start with 'release-please--branches--'."
  exit 1
fi

STATE=$(gh pr view "$PR_NUMBER" --json state --jq '.state')
if [ "$STATE" = "MERGED" ]; then
  echo "PR #${PR_NUMBER} is already MERGED."
  exit 0
fi

echo "Posting '/merge' comment on PR #${PR_NUMBER}..."
gh pr comment "$PR_NUMBER" --body "/merge"

TIMEOUT_S=300
INTERVAL_S=10
ELAPSED=0

echo "Waiting for command-merge workflow to merge PR #${PR_NUMBER} (timeout ${TIMEOUT_S}s)..."
while [ "$ELAPSED" -lt "$TIMEOUT_S" ]; do
  sleep "$INTERVAL_S"
  ELAPSED=$((ELAPSED + INTERVAL_S))

  PR_JSON=$(gh pr view "$PR_NUMBER" --json state,mergedAt,mergeCommit)
  STATE=$(echo "$PR_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['state'])")

  if [ "$STATE" = "MERGED" ]; then
    MERGED_AT=$(echo "$PR_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['mergedAt'])")
    MERGE_SHA=$(echo "$PR_JSON" | python3 -c "import json,sys; print((json.load(sys.stdin).get('mergeCommit') or {}).get('oid',''))")
    echo "PR #${PR_NUMBER} MERGED at ${MERGED_AT} (commit ${MERGE_SHA})."
    exit 0
  fi

  LAST_BOT_ERR=$(gh pr view "$PR_NUMBER" --json comments --jq '.comments | last | .body // ""')
  if [[ "$LAST_BOT_ERR" == *"❌"* ]]; then
    echo "ERROR from command-merge workflow: ${LAST_BOT_ERR}"
    exit 1
  fi

  echo "  [${ELAPSED}s/${TIMEOUT_S}s] PR state: ${STATE}"
done

echo "Timed out waiting for PR #${PR_NUMBER} to merge."
exit 1
