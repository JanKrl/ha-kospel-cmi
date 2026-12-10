"""Unit tests for kospel.modbus (ModbusClient and parse_modbus_read_response)."""

import aiohttp
import aioresponses
import pytest
from yarl import URL

from kospel_cmi.exceptions import (
    KospelConnectionError,
    KospelWriteError,
)
from kospel_cmi.kospel.modbus import (
    ModbusClient,
    ModbusClientProtocol,
)

BASE = "http://192.168.1.36/api"


@pytest.mark.asyncio
async def test_read_registers_parses_integer_map() -> None:
    """read_registers returns dict[int, int] from valid MODBUS JSON response."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/1134/3",
            body='{"ver":"1.0","status":"OK","status_value":"0","res":{"1134":206,"1135":420,"1136":220}}',
        )
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            assert isinstance(client, ModbusClientProtocol)
            regs = await client.read_registers(1134, 3)
            assert regs == {1134: 206, 1135: 420, 1136: 220}


@pytest.mark.asyncio
async def test_read_registers_tolerates_malformed_empty_res() -> None:
    """read_registers tolerates firmware's malformed empty payload ('\"res\":}}')."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/1800/10",
            body='{"ver":"1.0","status":"OK","status_value":"0","res":}}',
        )
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            regs = await client.read_registers(1800, 10)
            assert regs == {}


@pytest.mark.asyncio
async def test_read_registers_raises_on_error_status() -> None:
    """read_registers raises KospelConnectionError when status != OK."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/1134/999",
            body='{"ver":"1.0","status":"ERROR","status_value":"-14","msg":"Wrong MODBUS register count."}',
        )
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            with pytest.raises(KospelConnectionError):
                await client.read_registers(1134, 999)


@pytest.mark.asyncio
async def test_read_registers_raises_on_http_error() -> None:
    """read_registers raises KospelConnectionError on HTTP failure."""
    with aioresponses.aioresponses() as m:
        m.get(f"{BASE}/1134/2", status=500)
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            with pytest.raises(KospelConnectionError):
                await client.read_registers(1134, 2)


@pytest.mark.asyncio
async def test_read_registers_wraps_timeout_as_connection_error() -> None:
    """read_registers wraps TimeoutError as KospelConnectionError."""
    with aioresponses.aioresponses() as m:
        m.get(f"{BASE}/1134/2", exception=TimeoutError("timed out"))
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            with pytest.raises(KospelConnectionError):
                await client.read_registers(1134, 2)


@pytest.mark.asyncio
async def test_write_registers_sends_compact_json_without_whitespace() -> None:
    """write_registers sends compact JSON (no spaces) to POST /api/write."""
    with aioresponses.aioresponses() as m:
        m.post(
            f"{BASE}/write",
            body='{"ver":"1.0","status":"OK","status_value":"0"}',
        )
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            await client.write_registers({1390: 0, 1391: 450})

        calls = m.requests[("POST", URL(f"{BASE}/write"))]
        assert len(calls) == 1
        sent_data = calls[0].kwargs.get("data")
        assert sent_data == '{"1390":0,"1391":450}'
        assert " " not in sent_data


@pytest.mark.asyncio
async def test_write_register_delegates_single_register() -> None:
    """write_register writes a single register via POST /api/write."""
    with aioresponses.aioresponses() as m:
        m.post(
            f"{BASE}/write",
            body='{"ver":"1.0","status":"OK","status_value":"0"}',
        )
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            await client.write_register(1393, 450)

        calls = m.requests[("POST", URL(f"{BASE}/write"))]
        assert len(calls) == 1
        assert calls[0].kwargs.get("data") == '{"1393":450}'


@pytest.mark.asyncio
async def test_write_registers_raises_on_error_status() -> None:
    """write_registers raises KospelWriteError when device rejects write."""
    with aioresponses.aioresponses() as m:
        m.post(
            f"{BASE}/write",
            body='{"ver":"1.0","status":"ERROR","status_value":"-10"}',
        )
        async with aiohttp.ClientSession() as session:
            client = ModbusClient(session, BASE)
            with pytest.raises(KospelWriteError):
                await client.write_registers({1391: 450})


@pytest.mark.asyncio
async def test_aclose_closes_session_and_is_idempotent() -> None:
    """aclose() closes the underlying ClientSession and can be called repeatedly."""
    async with aiohttp.ClientSession() as session:
        client = ModbusClient(session, BASE)
        assert not session.closed
        await client.aclose()
        assert session.closed
        await client.aclose()

        with pytest.raises(KospelConnectionError, match="closed"):
            await client.read_registers(1134, 2)
