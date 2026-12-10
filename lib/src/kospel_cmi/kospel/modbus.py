"""HTTP client and protocol for Kospel MODBUS-over-HTTP devices (e.g. PPE.4).

The built-in Wi-Fi module exposes a decimal-addressed MODBUS-over-HTTP API:
- GET  {api_base_url}/{start}/{count} -> {"ver":"1.0","status":"OK","res":{"1140":420,...}}
- POST {api_base_url}/write           -> compact JSON {"1390":0,"1391":450}
"""

import json
import logging
import re
from typing import Any, Optional, Protocol, runtime_checkable

import aiohttp

from ..exceptions import KospelConnectionError, KospelWriteError

logger = logging.getLogger(__name__)
_DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=5)

# The firmware emits malformed JSON for empty reads: `...,"res":}}`.
_RES_RE = re.compile(r'"res"\s*:\s*(\{.*\})\s*\}\s*$')
_STATUS_RE = re.compile(r'"status"\s*:\s*"([^"]*)"')


@runtime_checkable
class ModbusClientProtocol(Protocol):
    """Protocol for integer-addressed MODBUS-over-HTTP register read/write."""

    async def read_registers(
        self, start_register: int, count: int
    ) -> dict[int, int]:
        """Read `count` consecutive registers starting at `start_register`."""
        ...

    async def write_register(self, register: int, value: int) -> None:
        """Write a single 16-bit integer register."""
        ...

    async def write_registers(self, values: dict[int, int]) -> None:
        """Write one or more 16-bit integer registers atomically."""
        ...

    async def aclose(self) -> None:
        """Release any underlying transport resources."""
        ...


def parse_modbus_read_response(text: str) -> dict[int, int]:
    """Parse a MODBUS-over-HTTP register read response into {address: value}.

    Tolerates the firmware's malformed empty payload (`"res":}}`) so reverse
    engineering and register scanning tools can query unmapped address ranges.

    Raises:
        KospelConnectionError: If status is not OK or payload is malformed.
    """
    status = _STATUS_RE.search(text)
    if not status or status.group(1) != "OK":
        raise KospelConnectionError(
            f"Device returned non-OK status for MODBUS read: {text.strip()}"
        )

    match = _RES_RE.search(text.strip())
    if not match:
        return {}
    try:
        raw: dict[str, Any] = json.loads(match.group(1))
    except json.JSONDecodeError as err:
        raise KospelConnectionError(f"Invalid MODBUS res payload: {err}") from err

    try:
        return {int(k): int(v) for k, v in raw.items()}
    except (ValueError, TypeError) as err:
        raise KospelConnectionError(
            f"Non-integer key or value in MODBUS res payload: {err}"
        ) from err


class ModbusClient:
    """HTTP client for the Kospel MODBUS-over-HTTP API."""

    _session: Optional[aiohttp.ClientSession]

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_base_url: str,
    ) -> None:
        self._session = session
        self._api_base_url = api_base_url.rstrip("/")

    def _require_session(self) -> aiohttp.ClientSession:
        if self._session is None:
            raise KospelConnectionError("ModbusClient HTTP session is closed")
        return self._session

    async def read_registers(
        self, start_register: int, count: int
    ) -> dict[int, int]:
        """Read `count` consecutive 16-bit registers starting at `start_register`."""
        session = self._require_session()
        url = f"{self._api_base_url}/{start_register}/{count}"
        logger.debug(
            "Reading %s MODBUS registers starting from %s at %s",
            count,
            start_register,
            url,
        )
        try:
            async with session.get(url, timeout=_DEFAULT_TIMEOUT) as response:
                response.raise_for_status()
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise KospelConnectionError(
                f"HTTP error reading MODBUS registers from {start_register} at {url}"
            ) from err

        return parse_modbus_read_response(text)

    async def write_registers(self, values: dict[int, int]) -> None:
        """Write one or more 16-bit MODBUS registers via POST /api/write.

        The firmware rejects any whitespace in the JSON body (status_value -10),
        so `separators=(",", ":")` is required.
        """
        session = self._require_session()
        url = f"{self._api_base_url}/write"
        body = {str(addr): int(value) & 0xFFFF for addr, value in values.items()}
        payload = json.dumps(body, separators=(",", ":"))
        logger.debug("Writing MODBUS registers %s to %s", payload, url)
        try:
            async with session.post(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
                timeout=_DEFAULT_TIMEOUT,
            ) as response:
                response.raise_for_status()
                text = await response.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise KospelConnectionError(
                f"HTTP error writing MODBUS registers to {url}"
            ) from err

        status = _STATUS_RE.search(text)
        if status and status.group(1) == "OK":
            logger.debug("Successfully wrote MODBUS registers %s", body)
            return

        raise KospelWriteError(
            f"Device rejected MODBUS write to {url}: {text.strip()}"
        )

    async def write_register(self, register: int, value: int) -> None:
        """Write a single 16-bit integer register."""
        await self.write_registers({register: value})

    async def aclose(self) -> None:
        """Close the HTTP session and release resources (idempotent)."""
        if self._session is not None:
            await self._session.close()
            self._session = None
