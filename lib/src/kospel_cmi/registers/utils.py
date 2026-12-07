"""
Low-level utility functions for encoding/decoding heater register formats.

This module handles the conversion between Python data types and the heater's
register format (little-endian hex strings representing signed 16-bit integers).

Important: The bit manipulation functions (get_bit, set_bit) are low-level
utilities and should not be used directly in application code.
"""

import logging
import struct

from ..exceptions import RegisterValueInvalidError

logger = logging.getLogger(__name__)


def validate_register_hex(value: str) -> str:
    """Validate on-wire register payload: exactly four hex digits (case-insensitive).

    The device sends values in little-endian **wire** form (see ``reg_to_int`` /
    ``int_to_reg``). This function only checks that the string is a valid opaque
    4-character hex token; byte order and signed 16-bit interpretation happen in
    ``reg_to_int``, not here.

    Args:
        value: Raw string from API or cache.

    Returns:
        Normalized lowercase four-character hex string.

    Raises:
        RegisterValueInvalidError: If value is not a valid register hex payload.
    """
    if not isinstance(value, str):
        raise RegisterValueInvalidError(
            f"Register value must be str, got {type(value).__name__}"
        )
    s = value.strip()
    if len(s) != 4:
        raise RegisterValueInvalidError(
            f"Register value must be exactly 4 hex characters, got {value!r}"
        )
    try:
        int(s, 16)
    except ValueError as exc:
        raise RegisterValueInvalidError(
            f"Register value is not valid hexadecimal: {value!r}"
        ) from exc
    return s.lower()


def int_to_reg(value: int) -> str:
    """
    Converts a signed 16-bit integer to the heater's little-endian hex string.

    This is the inverse of reg_to_int(). Converts a Python integer to the format
    expected by the heater API (little-endian hex string) using native little-endian
    struct packing.

    Example:
        215 -> struct.pack("<h", 215).hex() -> "d700"

    Args:
        value: Signed 16-bit integer (-32768 to 32767)

    Returns:
        4-character hex string in little-endian format
    """
    try:
        return struct.pack("<h", value).hex()
    except (ValueError, TypeError, struct.error) as e:
        logger.error(f"Error encoding int value '{value}': {e}")
        return "0000"


def reg_to_int(hex_val: str) -> int:
    """
    Converts the heater's little-endian hex string to a signed 16-bit integer.
    e.g., "d700" -> 0x00d7 -> 215
    """
    try:
        return struct.unpack("<h", bytes.fromhex(hex_val))[0]
    except (ValueError, TypeError, struct.error) as e:
        logger.error(f"Error decoding hex value '{hex_val}': {e}")
        return 0


def get_bit(value: int, bit_index: int) -> bool:
    """
    Checks if a specific bit is set in an integer.

    Note: This is a low-level utility function. For application code,
    prefer using the settings API in settings.py instead of direct bit manipulation.
    """
    return (value & (1 << bit_index)) != 0


def set_bit(value: int, bit_index: int, state: bool) -> int:
    """
    Sets or clears a specific bit in an integer.

    Note: This is a low-level utility function. For application code,
    prefer using the settings API in settings.py instead of direct bit manipulation.
    """
    if state:
        return value | (1 << bit_index)  # Set bit
    else:
        return value & ~(1 << bit_index)  # Clear bit


def reg_address_to_int(address: str) -> int:
    """
    Converts a register address string (e.g., '0b51') to integer (i.e. for sorting).
    """
    return int(address[2:], 16)


def int_to_reg_address(prefix: str, reg_int: int) -> str:
    """
    Converts an integer to a register address string in 4-character format.

    Register addresses use exactly 2 hex digits (0x00-0xFF). Values outside
    this range raise ValueError since the device uses an 8-bit address space.

    Args:
        prefix: 2-character prefix (e.g., "0b").
        reg_int: Register index (must be 0-255).

    Returns:
        4-character register address (e.g., "0b00", "0bff").

    Raises:
        ValueError: If reg_int is not in range 0-255.
    """
    if not 0 <= reg_int <= 255:
        raise ValueError(
            f"Register index {reg_int} outside 8-bit address space (0-255)"
        )
    return f"{prefix}{reg_int:02x}"
