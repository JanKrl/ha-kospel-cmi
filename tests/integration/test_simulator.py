"""Integration tests for the local HTTP device simulator (tools/simulator)."""

from __future__ import annotations

import aiohttp
from aiohttp.test_utils import TestServer
import pytest

from kospel_cmi import (
    EkcoM3,
    HttpCmiBackend,
    HttpModbusBackend,
    IncompleteRegisterRefreshError,
    KospelConnectionError,
    KospelWriteError,
    Ppe4,
    probe_cmi_device,
    probe_modbus_device,
)
from kospel_cmi.registers.enums import HeaterMode
from tools.simulator import create_app


class TestSimulatorModeIsolation:
    """Each simulator server exposes only its selected device protocol."""

    @pytest.mark.asyncio
    async def test_ekcom3_server_exposes_only_cmi_routes(self) -> None:
        """EKCO.M3 simulator serves /api/dev and returns 404 for ModBus routes."""
        app = create_app("ekco_m3")
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            base = str(server.make_url("")).rstrip("/")
            async with session.get(f"{base}/api/dev") as resp:
                assert resp.status == 200
            async with session.get(f"{base}/") as resp:
                assert resp.status == 404
            async with session.get(f"{base}/api/1276/1") as resp:
                assert resp.status == 404

    @pytest.mark.asyncio
    async def test_ppe4_server_exposes_only_modbus_routes(self) -> None:
        """PPE.4 simulator serves / and /api/* and returns 404 for C.MI routes."""
        app = create_app("ppe4")
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            base = str(server.make_url("")).rstrip("/")
            async with session.get(f"{base}/") as resp:
                assert resp.status == 200
            async with session.get(f"{base}/api/1276/1") as resp:
                assert resp.status == 200
            async with session.get(f"{base}/api/dev") as resp:
                assert resp.status == 404


class TestEkcoM3Simulator:
    """End-to-end HTTP tests against the EKCO.M3 simulator."""

    @pytest.mark.asyncio
    async def test_probe_refresh_write_and_reactions(self) -> None:
        """Probe, refresh, write manual temp / OFF mode, and verify reactions."""
        app = create_app("ekco_m3", serial_number="SIM12345")
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            host = f"127.0.0.1:{server.port}"
            info = await probe_cmi_device(session, host)
            assert info is not None
            assert info.serial_number == "SIM12345"
            assert info.device_ids == [65]

            controller = EkcoM3(
                backend=HttpCmiBackend(session, info.api_base_url),
                strict_refresh=True,
            )
            await controller.refresh()
            assert controller.heater_mode == HeaterMode.WINTER

            # Switch to MANUAL and set manual temperature -> 0b31 follows 0b8d
            await controller.set_heater_mode(HeaterMode.MANUAL)
            await controller.set_manual_temperature(23.5)
            await controller.refresh()
            assert controller.heater_mode == HeaterMode.MANUAL
            assert controller.manual_temperature == 23.5
            assert controller.room_setpoint == 23.5

            # Switch to OFF -> reaction clears pump/heating bits (preserving valve bit 2) and 0b46 power
            await controller.set_heater_mode(HeaterMode.OFF)
            await controller.refresh()
            assert controller.heater_mode == HeaterMode.OFF
            assert controller.power == 0.0
            assert controller._registers["0b51"] == "0400"

            # Posting non-JSON / plain-text payload to C.MI write endpoint returns 400 (not 500)
            async with session.post(
                f"http://{host}/api/dev/65/0b8d",
                data="not-json",
                headers={"Content-Type": "text/plain"},
            ) as resp:
                assert resp.status == 400

    @pytest.mark.asyncio
    async def test_control_endpoints_and_fault_injection(self) -> None:
        """Exercise /_sim/state, /_sim/registers, /_sim/fault, and /_sim/reset."""
        app = create_app("ekco_m3")
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            base = str(server.make_url("")).rstrip("/")
            controller = EkcoM3(
                backend=HttpCmiBackend(session, f"{base}/api/dev/65"),
                strict_refresh=True,
            )
            await controller.refresh()

            # Mutate room temperature (0b4b = 195 -> 19.5°C, LE hex c300)
            async with session.post(
                f"{base}/_sim/registers", json={"0b4b": "c300"}
            ) as resp:
                assert resp.status == 200
            await controller.refresh()
            assert controller.room_temperature == 19.5

            # Partial read fault omits required register -> IncompleteRegisterRefreshError
            async with session.post(
                f"{base}/_sim/fault",
                json={"mode": "partial_read", "drop_registers": ["0b55"]},
            ) as resp:
                assert resp.status == 200
            with pytest.raises(IncompleteRegisterRefreshError):
                await controller.refresh()

            # HTTP 500 fault -> KospelConnectionError
            async with session.post(
                f"{base}/_sim/fault", json={"mode": "http_500"}
            ) as resp:
                assert resp.status == 200
            with pytest.raises(KospelConnectionError):
                await controller.refresh()

            # Offline fault (HTTP 503) -> KospelConnectionError
            async with session.post(
                f"{base}/_sim/fault", json={"mode": "offline"}
            ) as resp:
                assert resp.status == 200
            with pytest.raises(KospelConnectionError):
                await controller.refresh()

            # Write reject fault -> KospelWriteError
            async with session.post(
                f"{base}/_sim/fault", json={"mode": "write_reject"}
            ) as resp:
                assert resp.status == 200
            with pytest.raises(KospelWriteError):
                await controller.set_manual_temperature(20.0)

            # Reset restores initial registers and clears fault
            async with session.post(f"{base}/_sim/reset") as resp:
                assert resp.status == 200
            await controller.refresh()
            assert controller.room_temperature == 21.0

            async with session.get(f"{base}/_sim/state") as resp:
                assert resp.status == 200
                state = await resp.json()
                assert state["fault"]["mode"] == "none"


class TestPpe4Simulator:
    """End-to-end HTTP tests against the PPE.4 simulator."""

    @pytest.mark.asyncio
    async def test_probe_refresh_and_profile_reaction(self) -> None:
        """Probe PPE.4, refresh, switch profile, and verify target_temperature updates."""
        app = create_app("ppe4")
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            host = f"127.0.0.1:{server.port}"
            info = await probe_modbus_device(session, host)
            assert info is not None
            assert info.backend_family == "modbus"
            assert info.devices[0].model_name == "PPE.4"

            controller = Ppe4(
                backend=HttpModbusBackend(session, info.api_base_url),
                strict_refresh=True,
            )
            await controller.refresh()
            assert controller.active_profile == 1
            assert controller.target_temperature == 42.0

            # Switch to profile 3 (fixture 1394 = 500 -> 50.0°C)
            await controller.set_active_profile(3)
            await controller.refresh()
            assert controller.active_profile == 3
            assert controller.target_temperature == 50.0

            # Write manual heating (46.5°C) -> switches to profile 0 and updates 1140
            await controller.set_manual_heating(46.5)
            await controller.refresh()
            assert controller.active_profile == 0
            assert controller.manual_temperature == 46.5
            assert controller.target_temperature == 46.5

            # Out-of-bounds MODBUS start address returns HTTP 400
            async with session.get(f"http://{host}/api/-1/2") as resp:
                assert resp.status == 400
