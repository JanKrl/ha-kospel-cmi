#!/usr/bin/env bash
set -euo pipefail

PR_NUMBER="${1:-}"

echo "=== Fetching origin master & tags ==="
git fetch origin master --tags

echo ""
echo "=== Waiting for Release workflow on master ==="
HEAD_SHA=$(git rev-parse origin/master)
RUN_ID=""
for _ in $(seq 1 15); do
  RUN_ID=$(gh run list --workflow release.yaml --commit "$HEAD_SHA" --limit 1 --json databaseId --jq '.[0].databaseId // empty')
  if [ -n "$RUN_ID" ]; then
    break
  fi
  sleep 2
done
if [ -z "$RUN_ID" ]; then
  echo "ERROR: No release.yaml workflow run found for commit ${HEAD_SHA}."
  exit 1
fi
echo "Watching workflow run #${RUN_ID}..."
gh run watch "$RUN_ID" --exit-status

echo ""
echo "=== Reading versions from origin/master ==="
read_toml_ver() {
  python3 -c 'import tomllib, sys; print(tomllib.loads(sys.stdin.read())["project"]["version"])'
}
HA_MANIFEST_JSON=$(git show origin/master:custom_components/kospel/manifest.json)
HA_PYPROJECT_VER=$(git show origin/master:pyproject.toml | read_toml_ver)
LIB_VER=$(git show origin/master:lib/pyproject.toml | read_toml_ver)
HA_REQ_LIB=$(echo "$HA_MANIFEST_JSON" | python3 -c "import json,re,sys; reqs=json.load(sys.stdin).get('requirements',[]); m=[re.search(r'kospel-cmi-lib==([^\s]+)', r) for r in reqs]; print(next((x.group(1) for x in m if x), ''))")
HA_VER=$(echo "$HA_MANIFEST_JSON" | python3 -c "import json,sys; print(json.load(sys.stdin)['version'])")

echo "Versions -> HA: ${HA_VER} (pyproject.toml: ${HA_PYPROJECT_VER}), lib: ${LIB_VER}, HA requires lib==${HA_REQ_LIB}"

if [ "$HA_VER" != "$HA_PYPROJECT_VER" ]; then
  echo "ERROR: pyproject.toml (${HA_PYPROJECT_VER}) != manifest.json (${HA_VER})"
  exit 1
fi

echo ""
echo "=== Checking PyPI for kospel-cmi-lib==${HA_REQ_LIB} ==="
PYPI_URL="https://pypi.org/pypi/kospel-cmi-lib/${HA_REQ_LIB}/json"
if curl -sf "$PYPI_URL" >/dev/null; then
  echo "PyPI OK: ${PYPI_URL} (200)"
else
  echo "ERROR: kospel-cmi-lib==${HA_REQ_LIB} is NOT available on PyPI (${PYPI_URL})!"
  echo "Recovery: run 'gh workflow run release.yaml -f publish_lib=true' and re-run this check."
  exit 1
fi

if git ls-remote --exit-code --tags origin "refs/tags/lib-v${LIB_VER}" >/dev/null 2>&1; then
  echo "Git tag OK: lib-v${LIB_VER}"
else
  echo "WARNING: Git tag lib-v${LIB_VER} not found on origin (check publish-lib job)."
fi

echo ""
echo "=== Checking GitHub Release v${HA_VER} (HACS source) ==="
REL_JSON=$(gh release view "v${HA_VER}" --json tagName,isDraft,isPrerelease,publishedAt,body)
python3 - "$REL_JSON" "$HA_VER" <<'PY'
import json, sys
rel = json.loads(sys.argv[1])
ha_ver = sys.argv[2]
print(f"Tag: {rel['tagName']}, Published: {rel['publishedAt']}, Draft: {rel['isDraft']}, Prerelease: {rel['isPrerelease']}")
assert rel["tagName"] == f"v{ha_ver}", f"Unexpected tag: {rel['tagName']}"
assert rel["isDraft"] is False, "GitHub Release is a draft — HACS will ignore it!"
assert rel["isPrerelease"] is False, "GitHub Release is a prerelease!"
if "buycoffee.to" in (rel.get("body") or ""):
    print("Footer OK: buycoffee.to present.")
else:
    print("WARNING: buycoffee.to footer not found in release notes.")
PY

TARBALL_URL="https://github.com/JanKrl/ha-kospel-cmi/archive/refs/tags/v${HA_VER}.tar.gz"
if curl -sfI -L "$TARBALL_URL" >/dev/null; then
  echo "Release tarball OK: ${TARBALL_URL}"
else
  echo "ERROR: Release tarball not reachable at ${TARBALL_URL}"
  exit 1
fi

if [ -n "$PR_NUMBER" ]; then
  echo ""
  echo "=== Checking Linked Issues from PR #${PR_NUMBER} ==="
  ISSUES=$(gh pr view "$PR_NUMBER" --json body --jq '.body' | grep -oP '(?<=(Closes|Fixes) #)\d+' | sort -u || true)
  if [ -z "$ISSUES" ]; then
    echo "(no 'Closes #' / 'Fixes #' issues found in PR #${PR_NUMBER})"
  else
    for issue_num in $ISSUES; do
      STATE=$(gh issue view "$issue_num" --json state --jq '.state')
      echo "  Issue #${issue_num}: ${STATE}"
      if [ "$STATE" != "CLOSED" ]; then
        echo "  WARNING: Issue #${issue_num} is still ${STATE}!"
      fi
    done
  fi
fi

echo ""
echo "ALL RELEASE ARTIFACT CHECKS PASSED."
