#!/usr/bin/env python3
"""Bootstrap a local Home Assistant container for Kospel frontend E2E tests.

- Waits for Home Assistant HTTP API on HA_URL (default: http://127.0.0.1:8123).
- Auto-completes first-run onboarding if running against a fresh container.
- Mints a fresh 1-hour owner access token into tests/frontend/.ha-token.
- Ensures an HTTP Kospel EKCO.M3 config entry pointing at the local simulator is configured.
- Ensures the `dashboard-kospel` Sections dashboard exists with both custom cards.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import subprocess
import time
from typing import Any

import aiohttp

HERE = Path(__file__).resolve().parent
TOKEN_FILE = HERE / ".ha-token"
HA_URL = os.environ.get("HA_URL", "http://127.0.0.1:8123").rstrip("/")
SIM_HOST = os.environ.get("KOSPEL_SIM_HOST", "kospel-sim:8080")
DASHBOARD_URL_PATH = "dashboard-kospel"

DASHBOARD_CONFIG: dict[str, Any] = {
    "views": [
        {
            "type": "sections",
            "title": "Kospel Schedules",
            "sections": [
                {
                    "type": "grid",
                    "cards": [
                        {
                            "type": "custom:kospel-program-card",
                            "title": "Kospel Program Editor",
                            "device_id": "",
                            "schedule_type": "ch",
                            "program_id": 1,
                            "sliding_precision": 5,
                        }
                    ],
                },
                {
                    "type": "grid",
                    "cards": [
                        {
                            "type": "custom:kospel-weekday-card",
                            "title": "Kospel Weekday Schedule",
                            "device_id": "",
                            "schedule_type": "ch",
                        }
                    ],
                },
            ],
        }
    ]
}


def _detect_container() -> str:
    if env_name := os.environ.get("HA_CONTAINER"):
        return env_name
    out = subprocess.check_output(
        ["docker", "ps", "--filter", "publish=8123", "--format", "{{.Names}}"],
        text=True,
    ).strip()
    if out:
        return out.splitlines()[0].strip()
    return "ha-kospel-dev"


def _mint_token_via_docker(container: str) -> str:
    code = (
        "import json, time, jwt\n"
        "auth = json.load(open('/config/.storage/auth'))\n"
        "users = {u['id'] for u in auth['data']['users'] "
        "if u.get('is_owner') or not u.get('system_generated')}\n"
        "rt = next(r for r in auth['data']['refresh_tokens'] "
        "if r['user_id'] in users and r.get('jwt_key'))\n"
        "now = int(time.time())\n"
        "print(jwt.encode({'iss': rt['id'], 'iat': now, 'exp': now + 3600}, "
        "rt['jwt_key'], algorithm='HS256'))\n"
    )
    return subprocess.check_output(
        ["docker", "exec", container, "python3", "-c", code], text=True
    ).strip()


async def _wait_for_http(session: aiohttp.ClientSession, timeout_s: int = 90) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            async with session.get(f"{HA_URL}/manifest.json", timeout=5) as resp:
                if resp.status < 500:
                    return
        except Exception:
            pass
        await asyncio.sleep(1.5)
    raise RuntimeError(f"Home Assistant at {HA_URL} did not become ready within {timeout_s}s")


async def _ensure_onboarded(session: aiohttp.ClientSession) -> str | None:
    async with session.get(f"{HA_URL}/api/onboarding") as resp:
        if resp.status != 200:
            return None
        steps = await resp.json()

    done_map = {s["step"]: s["done"] for s in steps}
    if done_map.get("user", True):
        return None

    client_id = f"{HA_URL}/"
    async with session.post(
        f"{HA_URL}/api/onboarding/users",
        json={
            "client_id": client_id,
            "name": "Dev Admin",
            "username": "admin",
            "password": "dev-password-local",
            "language": "en",
        },
    ) as resp:
        resp.raise_for_status()
        auth_code = (await resp.json())["auth_code"]

    async with session.post(
        f"{HA_URL}/auth/token",
        data={
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": client_id,
        },
    ) as resp:
        resp.raise_for_status()
        token = (await resp.json())["access_token"]

    headers = {"Authorization": f"Bearer {token}"}
    for step in ("core_config", "analytics"):
        if not done_map.get(step, True):
            await session.post(f"{HA_URL}/api/onboarding/{step}", headers=headers, json={})
    if not done_map.get("integration", True):
        await session.post(
            f"{HA_URL}/api/onboarding/integration",
            headers=headers,
            json={"client_id": client_id, "redirect_uri": f"{HA_URL}/"},
        )
    return token


async def _ensure_kospel_http_entry(
    session: aiohttp.ClientSession, headers: dict[str, str]
) -> None:
    async with session.get(
        f"{HA_URL}/api/config/config_entries/entry", headers=headers
    ) as resp:
        resp.raise_for_status()
        entries = await resp.json()

    if any(e.get("domain") == "kospel" for e in entries):
        return

    async with session.post(
        f"{HA_URL}/api/config/config_entries/flow",
        headers=headers,
        json={"handler": "kospel"},
    ) as resp:
        resp.raise_for_status()
        flow = await resp.json()

    flow_id = flow["flow_id"]
    # Step 1: manual connection mode; Step 2: C.MI family; Step 3: simulator host:port
    async with session.post(
        f"{HA_URL}/api/config/config_entries/flow/{flow_id}",
        headers=headers,
        json={"connection_mode": "manual"},
    ) as resp:
        resp.raise_for_status()

    async with session.post(
        f"{HA_URL}/api/config/config_entries/flow/{flow_id}",
        headers=headers,
        json={"connection_family": "cmi"},
    ) as resp:
        resp.raise_for_status()

    async with session.post(
        f"{HA_URL}/api/config/config_entries/flow/{flow_id}",
        headers=headers,
        json={
            "heater_ip": SIM_HOST,
            "device_id": 65,
            "device_type": "ekco_m3",
        },
    ) as resp:
        resp.raise_for_status()
        result = await resp.json()
        if result.get("type") != "create_entry":
            raise RuntimeError(f"Config flow did not create entry: {result}")


async def _ensure_kospel_dashboard(
    session: aiohttp.ClientSession, token: str
) -> None:
    ws_url = HA_URL.replace("http://", "ws://").replace("https://", "wss://") + "/api/websocket"
    async with session.ws_connect(ws_url) as ws:
        await ws.receive_json()  # auth_required
        await ws.send_json({"type": "auth", "access_token": token})
        auth_res = await ws.receive_json()
        if auth_res.get("type") != "auth_ok":
            raise RuntimeError(f"WS auth failed: {auth_res}")

        msg_id = 1

        async def call_ws(payload: dict[str, Any]) -> Any:
            nonlocal msg_id
            payload = {"id": msg_id, **payload}
            msg_id += 1
            await ws.send_json(payload)
            while True:
                msg = await ws.receive_json()
                if msg.get("id") == payload["id"]:
                    return msg

        dashboards_res = await call_ws({"type": "lovelace/dashboards/list"})
        dashboards = dashboards_res.get("result") or []
        if not any(d.get("url_path") == DASHBOARD_URL_PATH for d in dashboards):
            await call_ws(
                {
                    "type": "lovelace/dashboards/create",
                    "url_path": DASHBOARD_URL_PATH,
                    "title": "Kospel",
                    "icon": "mdi:water-boiler",
                    "show_in_sidebar": True,
                    "require_admin": False,
                }
            )

        await call_ws(
            {
                "type": "lovelace/config/save",
                "url_path": DASHBOARD_URL_PATH,
                "config": DASHBOARD_CONFIG,
            }
        )


async def main() -> None:
    container = _detect_container()
    async with aiohttp.ClientSession() as session:
        await _wait_for_http(session)
        token = await _ensure_onboarded(session)
        if not token:
            token = _mint_token_via_docker(container)

        headers = {"Authorization": f"Bearer {token}"}
        await _ensure_kospel_http_entry(session, headers)
        await _ensure_kospel_dashboard(session, token)

    TOKEN_FILE.write_text(token, encoding="utf-8")
    print(f"Ready: {HA_URL}/{DASHBOARD_URL_PATH}/0 (container={container}, token saved to {TOKEN_FILE.name})")


if __name__ == "__main__":
    asyncio.run(main())
