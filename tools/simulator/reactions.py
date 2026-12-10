"""Basic firmware-like register reaction hooks for the local HTTP simulator."""

from __future__ import annotations

_BIT_SUMMER = 1 << 3
_BIT_WINTER = 1 << 5
_BIT_MANUAL = 1 << 9
_MASK_ACTIVE_HEATING = (1 << 0) | (1 << 7) | (1 << 8)  # pump + CH/DHW circuits


def _hex_to_u16(hex_value: str) -> int:
    """Parse a 4-char little-endian hex register into an unsigned 16-bit int."""
    return int.from_bytes(bytes.fromhex(hex_value), byteorder="little", signed=False)


def _u16_to_hex(value: int) -> str:
    """Format an unsigned 16-bit int into a 4-char little-endian hex register."""
    return (value & 0xFFFF).to_bytes(2, byteorder="little", signed=False).hex()


def apply_ekcom3_reaction(registers: dict[str, str], reg: str, hex_value: str) -> None:
    """Apply basic EKCO.M3 firmware reactions after a register write.

    - Writing manual temperature (0b8d) while manual flag (bit 9 of 0b55) is active
      updates the active CH room setpoint (0b31).
    - Writing mode flags (0b55) syncs room mode (0b32) to manual (4000) or auto (0000),
      and clears pump/heating bits in 0b51 + power (0b46) when switched to OFF while
      preserving valve position (bit 2 of 0b51).
    """
    if reg == "0b8d":
        flags = _hex_to_u16(registers.get("0b55", "0000"))
        if flags & _BIT_MANUAL:
            registers["0b31"] = hex_value
    elif reg == "0b55":
        flags = _hex_to_u16(hex_value)
        is_manual = bool(flags & _BIT_MANUAL)
        registers["0b32"] = "4000" if is_manual else "0000"

        if is_manual:
            manual_temp = registers.get("0b8d")
            if manual_temp is not None:
                registers["0b31"] = manual_temp

        is_summer = bool(flags & _BIT_SUMMER)
        is_winter = bool(flags & _BIT_WINTER)
        if not is_summer and not is_winter:
            status_flags = _hex_to_u16(registers.get("0b51", "0000"))
            registers["0b51"] = _u16_to_hex(status_flags & ~_MASK_ACTIVE_HEATING)
            registers["0b46"] = "0000"


def apply_ppe4_reaction(registers: dict[int, int], written: dict[int, int]) -> None:
    """Apply basic PPE.4 firmware reactions after MODBUS register writes.

    When active profile (1390) or any setpoint (1391..1394, 1388) changes, updates
    live target temperature (1140) to the selected profile's setpoint clamped to
    max temperature (1388).
    """
    watched = {1388, 1390, 1391, 1392, 1393, 1394}
    if not watched.intersection(written.keys()):
        return

    active_profile = registers.get(1390, 0)
    if 0 <= active_profile <= 3:
        source_reg = 1391 + active_profile
        if source_reg in registers:
            max_temp = registers.get(1388, 600)
            registers[1140] = min(registers[source_reg], max_temp)
