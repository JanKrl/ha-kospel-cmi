"""Unit tests for kospel.cmi (CmiClient and write_registers_sequential)."""

import aiohttp
import aioresponses
import pytest

from kospel_cmi.exceptions import (
    KospelConnectionError,
    KospelWriteError,
    RegisterMissingError,
    RegisterValueInvalidError,
)
from kospel_cmi.kospel.cmi import (
    CmiClient,
    CmiClientProtocol,
    write_registers_sequential,
)

BASE = "http://192.168.101.49/api/dev/65"


@pytest.mark.asyncio
async def test_read_register_success_normalizes_hex_case() -> None:
    """read_register returns validated lowercase hex."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/0b55/1",
            payload={"regs": {"0b55": "D700"}},
        )
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            assert isinstance(client, CmiClientProtocol)
            v = await client.read_register("0b55")
            assert v == "d700"


@pytest.mark.asyncio
async def test_read_register_missing_raises() -> None:
    """read_register raises RegisterMissingError when key absent from regs."""
    with aioresponses.aioresponses() as m:
        m.get(f"{BASE}/0b55/1", payload={"regs": {}})
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(RegisterMissingError, match="0b55"):
                await client.read_register("0b55")


@pytest.mark.asyncio
async def test_read_register_invalid_hex_raises() -> None:
    """read_register raises RegisterValueInvalidError for bad hex."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/0b55/1",
            payload={"regs": {"0b55": "zzzz"}},
        )
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(RegisterValueInvalidError):
                await client.read_register("0b55")


@pytest.mark.asyncio
async def test_read_register_connection_error_wraps() -> None:
    """read_register raises KospelConnectionError on HTTP failure."""
    with aioresponses.aioresponses() as m:
        m.get(f"{BASE}/0b55/1", status=500)
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(KospelConnectionError):
                await client.read_register("0b55")


@pytest.mark.asyncio
async def test_read_register_timeout_wraps_as_connection_error() -> None:
    """read_register wraps TimeoutError as KospelConnectionError."""
    with aioresponses.aioresponses() as m:
        m.get(f"{BASE}/0b55/1", exception=TimeoutError("timed out"))
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(KospelConnectionError):
                await client.read_register("0b55")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        ("{bad json", "application/json"),
        ("<html>nope</html>", "text/html"),
    ],
)
async def test_read_register_invalid_json_or_content_type_raises(
    body: str, content_type: str
) -> None:
    """read_register raises KospelConnectionError on malformed JSON or non-JSON content."""
    with aioresponses.aioresponses() as m:
        m.get(f"{BASE}/0b55/1", body=body, content_type=content_type)
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(KospelConnectionError):
                await client.read_register("0b55")


@pytest.mark.asyncio
async def test_read_registers_partial_ok_validates_present_values() -> None:
    """read_registers accepts partial regs dict; validates each value."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/0b00/4",
            payload={"regs": {"0b00": "0100", "0b02": "0300"}},
        )
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            regs = await client.read_registers("0b00", 4)
            assert regs == {"0b00": "0100", "0b02": "0300"}


@pytest.mark.asyncio
async def test_read_registers_invalid_entry_raises() -> None:
    """read_registers raises if any returned value is invalid hex."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/0b00/2",
            payload={"regs": {"0b00": "123"}},
        )
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(RegisterValueInvalidError):
                await client.read_registers("0b00", 2)


@pytest.mark.asyncio
async def test_read_registers_skips_empty_values() -> None:
    """read_registers skips empty string values and returns only valid entries."""
    with aioresponses.aioresponses() as m:
        m.get(
            f"{BASE}/0b00/4",
            payload={"regs": {"0b00": "0100", "0b8e": ""}},
        )
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            regs = await client.read_registers("0b00", 4)
            assert regs == {"0b00": "0100"}


@pytest.mark.asyncio
async def test_write_register_success_returns_none() -> None:
    """write_register completes without error on status 0."""
    with aioresponses.aioresponses() as m:
        m.post(f"{BASE}/0b55", payload={"status": "0"})
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            await client.write_register("0b55", "d700")


@pytest.mark.asyncio
async def test_write_register_nonzero_status_raises() -> None:
    """write_register raises KospelWriteError when device returns non-zero status."""
    with aioresponses.aioresponses() as m:
        m.post(f"{BASE}/0b55", payload={"status": "1"})
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            with pytest.raises(KospelWriteError, match="rejected"):
                await client.write_register("0b55", "d700")


@pytest.mark.asyncio
async def test_aclose_closes_session_and_is_idempotent() -> None:
    """aclose() closes the underlying ClientSession and can be called repeatedly."""
    async with aiohttp.ClientSession() as session:
        client = CmiClient(session, f"{BASE}/")
        assert not session.closed
        await client.aclose()
        assert session.closed
        await client.aclose()

        with pytest.raises(KospelConnectionError, match="closed"):
            await client.read_register("0b55")


@pytest.mark.asyncio
async def test_write_registers_sequential_writes_all_registers() -> None:
    """write_registers_sequential writes each register in order."""
    with aioresponses.aioresponses() as m:
        m.post(f"{BASE}/0b55", payload={"status": "0"})
        m.post(f"{BASE}/0b8d", payload={"status": "0"})
        async with aiohttp.ClientSession() as session:
            client = CmiClient(session, BASE)
            await write_registers_sequential(
                client, {"0b55": "2000", "0b8d": "d700"}, delay=0.0
            )
