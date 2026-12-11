#!/usr/bin/env bash
set -euo pipefail

TAG="${1:-}"
if [ -z "$TAG" ]; then
  TAG=$(gh release list --exclude-drafts --exclude-pre-releases --limit 1 --json tagName --jq '.[0].tagName // empty')
fi

if [ -z "$TAG" ]; then
  echo "ERROR: Could not determine GitHub Release tag. Pass it explicitly (e.g. v1.8.0)."
  exit 1
fi

CONTAINER_NAME="ha-kospel-release-smoke"
SIM_CONTAINER_NAME="kospel-release-smoke-sim"
NETWORK_NAME="kospel-release-smoke-net"
HOST_PORT="${HA_SMOKE_PORT:-18123}"
IMAGE="${HA_SMOKE_IMAGE:-ghcr.io/home-assistant/home-assistant:stable}"
TMP_DIR=$(mktemp -d /tmp/kospel-release-smoke.XXXXXX)
REPO_ROOT=$(git rev-parse --show-toplevel)

cleanup() {
  echo "Cleaning up containers '${CONTAINER_NAME}', '${SIM_CONTAINER_NAME}', network '${NETWORK_NAME}', and '${TMP_DIR}'..."
  docker exec "$CONTAINER_NAME" sh -c 'rm -rf /config/* /config/.[!.]* /config/..?*' >/dev/null 2>&1 || true
  docker rm -f "$CONTAINER_NAME" "$SIM_CONTAINER_NAME" >/dev/null 2>&1 || true
  docker network rm "$NETWORK_NAME" >/dev/null 2>&1 || true
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

echo "=== 1. Downloading GitHub Release archive for ${TAG} ==="
mkdir -p "${TMP_DIR}/config/custom_components"
TARBALL_URL="https://github.com/JanKrl/ha-kospel-cmi/archive/refs/tags/${TAG}.tar.gz"
curl -sfL "$TARBALL_URL" -o "${TMP_DIR}/release.tar.gz"

python3 - "${TMP_DIR}/release.tar.gz" "${TMP_DIR}/config/custom_components" <<'PY'
import pathlib, sys, tarfile

tar_path = pathlib.Path(sys.argv[1])
dest_cc = pathlib.Path(sys.argv[2])

with tarfile.open(tar_path, "r:gz") as tf:
    extracted = 0
    for member in tf.getmembers():
        parts = pathlib.PurePosixPath(member.name).parts
        if len(parts) >= 4 and parts[1] == "custom_components" and parts[2] == "kospel":
            rel = pathlib.PurePosixPath(*parts[2:])
            target = dest_cc / rel
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                with tf.extractfile(member) as src, open(target, "wb") as dst:
                    dst.write(src.read())
                extracted += 1
if extracted == 0:
    raise RuntimeError("No files found under custom_components/kospel in release tarball!")
print(f"Extracted {extracted} files into {dest_cc / 'kospel'}")
PY

cat > "${TMP_DIR}/config/configuration.yaml" <<'YAML'
default_config:

logger:
  default: info
  logs:
    custom_components.kospel: debug
YAML

echo "=== 2. Starting simulator and clean Home Assistant container (${IMAGE}) on port ${HOST_PORT} ==="
docker rm -f "$CONTAINER_NAME" "$SIM_CONTAINER_NAME" >/dev/null 2>&1 || true
docker network rm "$NETWORK_NAME" >/dev/null 2>&1 || true
docker network create "$NETWORK_NAME" >/dev/null

docker run -d \
  --name "$SIM_CONTAINER_NAME" \
  --network "$NETWORK_NAME" \
  -w /workspace \
  -v "${REPO_ROOT}:/workspace:ro" \
  --entrypoint python3 \
  "$IMAGE" \
  -m tools.simulator --device ekco_m3 --host 0.0.0.0 --port 8080 >/dev/null

docker run -d \
  --name "$CONTAINER_NAME" \
  --network "$NETWORK_NAME" \
  -p "127.0.0.1:${HOST_PORT}:8123" \
  -v "${TMP_DIR}/config:/config" \
  "$IMAGE" >/dev/null

echo "Waiting for Home Assistant to initialize (up to 120s)..."
READY=false
for i in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:${HOST_PORT}/manifest.json" >/dev/null 2>&1 && \
     grep -q "Home Assistant initialized" "${TMP_DIR}/config/home-assistant.log" 2>/dev/null; then
    echo "Home Assistant initialized in ${i}s."
    READY=true
    break
  fi
  sleep 1
done

if [ "$READY" != true ]; then
  echo "ERROR: Home Assistant did not initialize within 120s. Log tail:"
  tail -n 50 "${TMP_DIR}/config/home-assistant.log" 2>/dev/null || true
  exit 1
fi

if [ "$(docker inspect -f '{{.State.Running}}' "$SIM_CONTAINER_NAME" 2>/dev/null || echo false)" != "true" ]; then
  echo "ERROR: Simulator container is not running. Logs:"
  docker logs "$SIM_CONTAINER_NAME" || true
  exit 1
fi

echo "=== 3. Onboarding HA, installing Kospel HTTP entry, and verifying states ==="
python3 - "http://127.0.0.1:${HOST_PORT}" "${TMP_DIR}/config/custom_components/kospel/manifest.json" "${SIM_CONTAINER_NAME}:8080" <<'PY'
import json, sys, time, urllib.parse, urllib.request

ha_url = sys.argv[1]
manifest = json.load(open(sys.argv[2]))
sim_host = sys.argv[3]
print("Testing manifest:", manifest["version"], "requirements:", manifest["requirements"])

def req(path, data=None, form=None, token=None):
    headers = {}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    elif form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = urllib.request.Request(f"{ha_url}{path}", data=body, headers=headers)
    with urllib.request.urlopen(r, timeout=30) as resp:
        return json.loads(resp.read().decode())

# 1. Onboarding
client_id = f"{ha_url}/"
ob_user = req("/api/onboarding/users", data={
    "client_id": client_id,
    "name": "Smoke Test",
    "username": "admin",
    "password": "smoke-test-password",
    "language": "en",
})
token = req("/auth/token", form={
    "grant_type": "authorization_code",
    "code": ob_user["auth_code"],
    "client_id": client_id,
})["access_token"]

req("/api/onboarding/core_config", data={}, token=token)
req("/api/onboarding/analytics", data={}, token=token)
req("/api/onboarding/integration", data={"client_id": client_id, "redirect_uri": f"{ha_url}/"}, token=token)

# 2. Config flow for kospel (manual -> cmi -> simulator). Triggers PyPI install of requirements.
flow = req("/api/config/config_entries/flow", data={"handler": "kospel"}, token=token)
req(f"/api/config/config_entries/flow/{flow['flow_id']}", data={"connection_mode": "manual"}, token=token)
req(f"/api/config/config_entries/flow/{flow['flow_id']}", data={"connection_family": "cmi"}, token=token)
step = req(f"/api/config/config_entries/flow/{flow['flow_id']}", data={
    "heater_ip": sim_host,
    "device_id": 65,
    "device_type": "ekco_m3",
}, token=token)
assert step.get("type") == "create_entry", f"Unexpected flow result: {step}"
print("Config entry created:", step.get("title"))

entries = req("/api/config/config_entries/entry", token=token)
kospel_entries = [e for e in entries if e["domain"] == "kospel"]
assert len(kospel_entries) == 1 and kospel_entries[0]["state"] == "loaded", f"Bad kospel entries: {kospel_entries}"
entry_id = kospel_entries[0]["entry_id"]
print(f"Config entry {entry_id} state: {kospel_entries[0]['state']}")

kospel_entity_ids = set()
for _ in range(15):
    rendered = req("/api/template", data={"template": "{{ integration_entities('kospel') | tojson }}"}, token=token)
    if isinstance(rendered, list) and len(rendered) >= 10:
        kospel_entity_ids = set(rendered)
        break
    time.sleep(1)

states = req("/api/states", token=token)
kospel_states = [s for s in states if s["entity_id"] in kospel_entity_ids]
assert len(kospel_states) >= 10, (
    f"Too few kospel entities ({len(kospel_states)}), ids={sorted(kospel_entity_ids)}, "
    f"all_states={[s['entity_id'] for s in states]}"
)
bad = [s for s in kospel_states if s["state"] in ("unavailable", "unknown")]
assert not bad, f"Unexpected unavailable/unknown states: {bad}"
print(f"Entities verified: {len(kospel_states)} active kospel entities, 0 unavailable/unknown.")

diag = req(f"/api/diagnostics/config_entry/{entry_id}", token=token)
assert "kospel_cmi_library" in diag.get("data", {}), f"Unexpected diagnostics payload: {diag.keys()}"
print("Diagnostics OK:", list(diag["data"].keys()))
PY

echo "=== 4. Verifying PyPI-installed kospel-cmi-lib inside container ==="
EXPECTED_LIB=$(python3 -c "import json,re; m=json.load(open('${TMP_DIR}/config/custom_components/kospel/manifest.json')); print(next(re.search(r'kospel-cmi-lib==([^\s]+)', r).group(1) for r in m['requirements'] if 'kospel-cmi-lib==' in r))")
docker exec "$CONTAINER_NAME" python3 - "$EXPECTED_LIB" <<'PY'
import importlib.metadata, kospel_cmi, sys
expected = sys.argv[1]
actual = importlib.metadata.version("kospel-cmi-lib")
print(f"kospel_cmi.__file__ = {kospel_cmi.__file__}")
print(f"kospel-cmi-lib version = {actual} (expected {expected})")
assert actual == expected, f"Version mismatch: {actual} != {expected}"
assert not kospel_cmi.__file__.startswith("/kospel-cmi-lib"), "Loaded local mount instead of PyPI!"
PY

echo "=== 5. Checking home-assistant.log for kospel errors ==="
if grep -iE "(error|exception|traceback).*kospel|Requirements for kospel not found" "${TMP_DIR}/config/home-assistant.log"; then
  echo "ERROR: Found kospel error in home-assistant.log!"
  exit 1
fi
echo "Log check passed: zero kospel errors."
echo "SMOKE TEST PASSED FOR ${TAG}."
