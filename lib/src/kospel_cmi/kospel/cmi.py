"""HTTP client and protocol for Kospel C.MI hex-string register API."""

import asyncio
import json
import logging
from typing import Dict, Optional, Protocol, runtime_checkable

import aiohttp

from ..exceptions import (
    KospelConnectionError,
    KospelWriteError,
    RegisterMissingError,
    RegisterValueInvalidError,
)
from ..registers.utils import reg_to_int, validate_register_hex

logger = logging.getLogger(__name__)
_DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=5)


@runtime_checkable
class CmiClientProtocol(Protocol):
    """Protocol for C.MI hex-string register read/write."""

    async def read_register(self, register: str) -> str:
        """Read a single register. Returns hex string; raises on HTTP/invalid data."""
        ...

    async def read_registers(
        self, start_register: str, count: int
    ) -> Dict[str, str]:
        """Read multiple registers. May return a partial dict; raises on transport failure."""
        ...

    async def write_register(self, register: str, hex_value: str) -> None:
        """Write a value. Raises on failure."""
        ...


class CmiClient:
    """HTTP client for the Kospel C.MI hex-string register API."""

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
            raise KospelConnectionError("CmiClient HTTP session is closed")
        return self._session

    async def read_register(self, register: str) -> str:
        """Read a single register from the heater via HTTP.

        Args:
            register: Register address (e.g., "0b55").

        Returns:
            Validated 4-character hex string value of the register.

        Raises:
            KospelConnectionError: On network/HTTP/JSON failure.
            RegisterMissingError: If the response does not contain the register.
            RegisterValueInvalidError: If the value is not valid hex.
        """
        session = self._require_session()
        url = f"{self._api_base_url}/{register}/1"
        logger.debug("Reading register %s from %s", register, url)
        try:
            async with session.get(url, timeout=_DEFAULT_TIMEOUT) as response:
                response.raise_for_status()
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError, json.JSONDecodeError) as e:
            raise KospelConnectionError(
                f"HTTP or JSON error reading register {register} from {url}"
            ) from e

        if not isinstance(data, dict):
            raise KospelConnectionError(
                f"Unexpected response shape reading register {register}: "
                "expected JSON object"
            )

        regs = data.get("regs", {})
        if not isinstance(regs, dict):
            raise KospelConnectionError(
                f"Unexpected 'regs' field reading register {register}: expected object"
            )

        if register not in regs:
            raise RegisterMissingError(
                register, detail="not present in device response"
            )

        raw = regs[register]
        try:
            validated = validate_register_hex(str(raw))
        except RegisterValueInvalidError as e:
            raise RegisterValueInvalidError(
                f"Invalid hex for register {register}"
            ) from e

        int_val = reg_to_int(validated)
        logger.debug("Register %s: %s (%s)", register, validated, int_val)
        return validated

    async def read_registers(
        self, start_register: str, count: int
    ) -> Dict[str, str]:
        """Read multiple registers from the heater in a single batch call.

        Partial responses are allowed: only keys returned by the device are included.
        Each present value must be valid 4-character hex.

        Raises:
            KospelConnectionError: On network/HTTP/JSON failure.
            RegisterValueInvalidError: If any returned value is not valid hex.
        """
        session = self._require_session()
        url = f"{self._api_base_url}/{start_register}/{count}"
        logger.debug(
            "Reading %s registers starting from %s from %s", count, start_register, url
        )
        try:
            async with session.get(url, timeout=_DEFAULT_TIMEOUT) as response:
                response.raise_for_status()
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError, json.JSONDecodeError) as e:
            raise KospelConnectionError(
                f"HTTP or JSON error reading registers from {start_register} at {url}"
            ) from e

        if not isinstance(data, dict):
            raise KospelConnectionError(
                f"Unexpected response shape reading registers from {start_register}: "
                "expected JSON object"
            )

        regs = data.get("regs", {})
        if not isinstance(regs, dict):
            raise KospelConnectionError(
                "Unexpected 'regs' field in batch read: expected object"
            )

        out: Dict[str, str] = {}
        for reg_addr, raw in regs.items():
            if not isinstance(reg_addr, str):
                raise KospelConnectionError(
                    f"Unexpected register key type in batch read: {type(reg_addr).__name__}"
                )
            raw_value = str(raw)
            if raw is None or raw_value.strip() == "":
                logger.debug(
                    "Skipping register %s with unparsed batch value %r from %s",
                    reg_addr,
                    raw,
                    start_register,
                )
                continue
            try:
                out[reg_addr] = validate_register_hex(raw_value)
            except RegisterValueInvalidError as e:
                raise RegisterValueInvalidError(
                    f"Invalid hex for register {reg_addr} in batch read"
                ) from e

        logger.debug(
            "Read %s registers from %s (partial batch allowed)", len(out), start_register
        )
        return out

    async def write_register(self, register: str, hex_value: str) -> None:
        """Write a value to a single register via HTTP.

        Raises:
            KospelConnectionError: On network/HTTP/JSON failure or unexpected response.
            KospelWriteError: If the device reports a non-success status.
        """
        session = self._require_session()
        url = f"{self._api_base_url}/{register}"
        int_val = reg_to_int(hex_value)
        logger.debug(
            "Writing register %s: %s (%s) to %s", register, hex_value, int_val, url
        )
        try:
            async with session.post(
                url, json=hex_value, timeout=_DEFAULT_TIMEOUT
            ) as response:
                response.raise_for_status()
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError, json.JSONDecodeError) as e:
            raise KospelConnectionError(
                f"HTTP or JSON error writing register {register} to {url}"
            ) from e

        if not isinstance(data, dict):
            raise KospelConnectionError(
                f"Unexpected response shape after write to {register}: expected JSON object"
            )

        status = data.get("status")
        if status == "0":
            logger.debug("Successfully wrote register %s", register)
            return

        logger.warning(
            "Register %s write returned non-zero status: %s", register, status
        )
        raise KospelWriteError(
            f"Device rejected write to register {register}: status={status!r}"
        )

    async def aclose(self) -> None:
        """Close the HTTP session and release resources (idempotent)."""
        if self._session is not None:
            await self._session.close()
            self._session = None


async def write_registers_sequential(
    client: CmiClientProtocol,
    registers: Dict[str, str],
    delay: float = 0.1,
) -> None:
    """Write multiple registers sequentially with a delay between writes."""
    for addr, hex_val in registers.items():
        await client.write_register(addr, hex_val)
        if delay > 0:
            await asyncio.sleep(delay)
