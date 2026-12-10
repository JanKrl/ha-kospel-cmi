"""Local HTTP device simulator server (aiohttp.web) for Kospel devices.

Each server instance runs in a single device mode: either ``ekco_m3`` (C.MI HTTP API)
or ``ppe4`` (MODBUS-over-HTTP API), never both simultaneously. Control and fault
injection endpoints are always exposed under ``/_sim/*``.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from aiohttp import web

from .reactions import apply_ekcom3_reaction, apply_ppe4_reaction

logger = logging.getLogger(__name__)

DeviceType = Literal["ekco_m3", "ppe4"]
FaultMode = Literal[
    "none",
    "offline",
    "http_500",
    "timeout",
    "partial_read",
    "write_reject",
]

VALID_FAULT_MODES: frozenset[str] = frozenset(
    {"none", "offline", "http_500", "timeout", "partial_read", "write_reject"}
)

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@dataclass
class FaultConfig:
    """Fault injection configuration for device endpoints."""

    mode: FaultMode = "none"
    delay_s: float = 0.0
    drop_registers: set[str | int] = field(default_factory=set)

    def to_dict(self) -> dict[str, Any]:
        """Serialize fault config to a JSON-friendly dictionary."""
        return {
            "mode": self.mode,
            "delay_s": self.delay_s,
            "drop_registers": sorted(str(r) for r in self.drop_registers),
        }


@dataclass
class SimulatorState:
    """Mutable runtime state for a single simulated Kospel device."""

    device_type: DeviceType
    device_id: int
    serial_number: str
    initial_registers: dict[Any, Any]
    registers: dict[Any, Any]
    fault: FaultConfig = field(default_factory=FaultConfig)
    enable_reactions: bool = True


SIMULATOR_STATE_KEY = web.AppKey("simulator_state", SimulatorState)


def _normalize_cmi_hex(value: Any, *, name: str) -> str:
    """Validate and normalize a 4-character hex token."""
    token = str(value).strip().lower()
    if len(token) != 4:
        raise ValueError(f"Expected 4-char hex for {name}, got {value!r}")
    int(token, 16)
    return token


def load_fixture(
    device_type: DeviceType, state_file: str | Path | None = None
) -> dict[Any, Any]:
    """Load initial register map from YAML for the selected device type."""
    if state_file is not None:
        path = Path(state_file)
    elif device_type == "ekco_m3":
        path = FIXTURES_DIR / "state_ekcom3.yaml"
    else:
        path = FIXTURES_DIR / "state_ppe4.yaml"

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Fixture {path} must contain a YAML mapping")

    if device_type == "ekco_m3":
        return {
            _normalize_cmi_hex(k, name="address"): _normalize_cmi_hex(
                v, name=f"register {k}"
            )
            for k, v in raw.items()
        }
    return {int(k): int(v) & 0xFFFF for k, v in raw.items()}


async def _apply_transport_fault(state: SimulatorState) -> web.Response | None:
    """Apply transport-level fault if configured; return early Response if aborted."""
    mode = state.fault.mode
    if mode == "offline":
        return web.Response(status=503, text="Device offline (simulated)")
    if mode == "http_500":
        return web.Response(status=500, text="Internal error (simulated)")
    if mode == "timeout":
        delay = state.fault.delay_s if state.fault.delay_s > 0 else 10.0
        await asyncio.sleep(delay)
    return None


def _mount_control_routes(app: web.Application, state: SimulatorState) -> None:
    """Mount /_sim/* inspection, mutation, fault-injection, and reset endpoints."""

    async def get_state(_request: web.Request) -> web.Response:
        return web.json_response(
            {
                "device_type": state.device_type,
                "device_id": state.device_id,
                "serial_number": state.serial_number,
                "enable_reactions": state.enable_reactions,
                "fault": state.fault.to_dict(),
                "registers": {str(k): v for k, v in state.registers.items()},
            }
        )

    async def set_registers(request: web.Request) -> web.Response:
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON body"}, status=400)
        if not isinstance(payload, dict):
            return web.json_response(
                {"error": "Expected JSON object of {register: value}"}, status=400
            )

        try:
            if state.device_type == "ekco_m3":
                updates = {
                    _normalize_cmi_hex(k, name="address"): _normalize_cmi_hex(
                        v, name=f"register {k}"
                    )
                    for k, v in payload.items()
                }
            else:
                updates = {int(k): int(v) & 0xFFFF for k, v in payload.items()}
        except (ValueError, TypeError) as err:
            return web.json_response({"error": str(err)}, status=400)

        state.registers.update(updates)
        return web.json_response({"status": "ok", "updated": len(updates)})

    async def set_fault(request: web.Request) -> web.Response:
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "Invalid JSON body"}, status=400)
        if not isinstance(payload, dict):
            return web.json_response({"error": "Expected JSON object"}, status=400)

        mode = str(payload.get("mode", "none"))
        if mode not in VALID_FAULT_MODES:
            return web.json_response(
                {"error": f"Invalid fault mode {mode!r}"}, status=400
            )

        try:
            delay_s = float(payload.get("delay_s", 0.0))
        except (ValueError, TypeError):
            return web.json_response({"error": "delay_s must be numeric"}, status=400)

        raw_drops = payload.get("drop_registers", [])
        if not isinstance(raw_drops, list):
            return web.json_response(
                {"error": "drop_registers must be a list"}, status=400
            )

        try:
            if state.device_type == "ekco_m3":
                drops: set[str | int] = {
                    _normalize_cmi_hex(r, name="drop_register") for r in raw_drops
                }
            else:
                drops = {int(r) for r in raw_drops}
        except (ValueError, TypeError) as err:
            return web.json_response({"error": str(err)}, status=400)

        state.fault = FaultConfig(
            mode=mode,  # type: ignore[arg-type]
            delay_s=delay_s,
            drop_registers=drops,
        )
        return web.json_response({"status": "ok", "fault": state.fault.to_dict()})

    async def reset(_request: web.Request) -> web.Response:
        state.registers = dict(state.initial_registers)
        state.fault = FaultConfig()
        return web.json_response({"status": "ok"})

    app.router.add_get("/_sim/state", get_state)
    app.router.add_post("/_sim/registers", set_registers)
    app.router.add_post("/_sim/fault", set_fault)
    app.router.add_post("/_sim/reset", reset)


def _mount_cmi_routes(app: web.Application, state: SimulatorState) -> None:
    """Mount Kospel C.MI (EKCO.M3) HTTP API endpoints."""

    async def get_devs(_request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp
        return web.json_response(
            {
                "status": "0",
                "devs": [str(state.device_id)],
                "sn": state.serial_number,
            }
        )

    async def get_dev_info(request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp
        if request.match_info["dev_id"] != str(state.device_id):
            return web.json_response({"status": "1"}, status=404)
        return web.json_response(
            {
                "status": "0",
                "info": {
                    "id": 19,  # EKCO.M3
                    "moduleID": str(state.device_id),
                },
            }
        )

    async def read_cmi_registers(request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp
        if request.match_info["dev_id"] != str(state.device_id):
            return web.json_response({"status": "1"}, status=404)

        try:
            start_addr = _normalize_cmi_hex(
                request.match_info["start"], name="start"
            )
            start_int = int(start_addr, 16)
            count = int(request.match_info["count"])
        except ValueError:
            return web.json_response({"status": "1"}, status=400)

        if count < 0 or count > 512:
            return web.json_response({"status": "1"}, status=400)

        drops = state.fault.drop_registers if state.fault.mode == "partial_read" else set()
        regs: dict[str, str] = {}
        for offset in range(count):
            addr_int = start_int + offset
            if addr_int > 0xFFFF:
                break
            addr = f"{addr_int:04x}"
            if addr in drops:
                continue
            if addr in state.registers:
                regs[addr] = state.registers[addr]
            elif addr_int < 0x0C00:
                regs[addr] = "0000"

        return web.json_response({"status": "0", "regs": regs})

    async def write_cmi_register(request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp
        if request.match_info["dev_id"] != str(state.device_id):
            return web.json_response({"status": "1"}, status=404)

        if state.fault.mode == "write_reject":
            return web.json_response({"status": "1"})

        try:
            reg = _normalize_cmi_hex(request.match_info["reg"], name="reg")
            body = json.loads(await request.text())
            hex_value = _normalize_cmi_hex(body, name=f"value for {reg}")
        except (ValueError, TypeError, json.JSONDecodeError):
            return web.json_response({"status": "1"}, status=400)

        state.registers[reg] = hex_value
        if state.enable_reactions:
            apply_ekcom3_reaction(state.registers, reg, hex_value)

        return web.json_response({"status": "0"})

    app.router.add_get("/api/dev", get_devs)
    app.router.add_get("/api/dev/{dev_id}/info", get_dev_info)
    app.router.add_get("/api/dev/{dev_id}/{start}/{count}", read_cmi_registers)
    app.router.add_post("/api/dev/{dev_id}/{reg}", write_cmi_register)


def _mount_modbus_routes(app: web.Application, state: SimulatorState) -> None:
    """Mount Kospel MODBUS-over-HTTP (PPE.4) endpoints."""

    async def get_root(_request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp
        return web.Response(
            text="<html><body>Kospel PPE.4 Simulator</body></html>",
            content_type="text/html",
        )

    async def read_modbus_registers(request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp

        try:
            start = int(request.match_info["start"])
            count = int(request.match_info["count"])
        except ValueError:
            return web.json_response({"ver": "1.0", "status": "ERR"}, status=400)

        if start < 0 or start > 0xFFFF or count < 0 or count > 512:
            return web.json_response({"ver": "1.0", "status": "ERR"}, status=400)

        drops = state.fault.drop_registers if state.fault.mode == "partial_read" else set()
        res: dict[str, int] = {}
        for addr in range(start, start + count):
            if addr in drops:
                continue
            res[str(addr)] = state.registers.get(addr, 0)

        return web.json_response({"ver": "1.0", "status": "OK", "res": res})

    async def write_modbus_registers(request: web.Request) -> web.Response:
        if fault_resp := await _apply_transport_fault(state):
            return fault_resp

        if state.fault.mode == "write_reject":
            return web.json_response({"ver": "1.0", "status": "ERR"})

        raw_text = await request.text()
        if any(ch.isspace() for ch in raw_text):
            logger.warning(
                "MODBUS write payload contains whitespace (real firmware rejects this): %r",
                raw_text,
            )

        try:
            payload = json.loads(raw_text)
            if not isinstance(payload, dict):
                raise ValueError("Expected JSON object")
            written = {int(k): int(v) & 0xFFFF for k, v in payload.items()}
        except (ValueError, TypeError, json.JSONDecodeError):
            return web.json_response({"ver": "1.0", "status": "ERR"}, status=400)

        state.registers.update(written)
        if state.enable_reactions:
            apply_ppe4_reaction(state.registers, written)

        return web.json_response({"ver": "1.0", "status": "OK"})

    app.router.add_get("/", get_root)
    app.router.add_get("/api/{start}/{count}", read_modbus_registers)
    app.router.add_post("/api/write", write_modbus_registers)


def create_app(
    device_type: DeviceType = "ekco_m3",
    *,
    state_file: str | Path | None = None,
    device_id: int = 65,
    serial_number: str | None = None,
    enable_reactions: bool = True,
) -> web.Application:
    """Create an aiohttp Application simulating a single Kospel device."""
    if device_type not in ("ekco_m3", "ppe4"):
        raise ValueError(
            f"Unsupported device_type {device_type!r}; expected 'ekco_m3' or 'ppe4'"
        )

    initial_registers = load_fixture(device_type, state_file)
    if serial_number is None:
        if device_type == "ppe4":
            suffix = initial_registers.get(1276, 12345)
            serial_number = f"ppe4_{suffix:08d}"
        else:
            serial_number = "SIM00001"

    state = SimulatorState(
        device_type=device_type,
        device_id=device_id,
        serial_number=serial_number,
        initial_registers=initial_registers,
        registers=dict(initial_registers),
        enable_reactions=enable_reactions,
    )

    app = web.Application()
    app[SIMULATOR_STATE_KEY] = state

    _mount_control_routes(app, state)
    if device_type == "ekco_m3":
        _mount_cmi_routes(app, state)
    else:
        _mount_modbus_routes(app, state)

    return app
