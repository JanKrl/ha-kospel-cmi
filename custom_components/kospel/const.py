"""Constants for the Kospel integration."""

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.helpers.entity import DeviceInfo

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

DOMAIN = "kospel"

# Configuration keys
CONF_DEVICE_TYPE = "device_type"
CONF_HEATER_IP = "heater_ip"
CONF_DEVICE_ID = "device_id"
CONF_SERIAL_NUMBER = "serial_number"
CONF_BACKEND_TYPE = "backend_type"  # Deprecated; used for migration only
CONF_SIMULATION_MODE = "simulation_mode"  # Deprecated; used for migration only

# Device types
DEVICE_TYPE_EKCO_M3 = "ekco_m3"
DEVICE_TYPE_PPE4 = "ppe4"

DEVICE_TYPE_MODELS: dict[str, str] = {
    DEVICE_TYPE_EKCO_M3: "EKCO.M3",
    DEVICE_TYPE_PPE4: "PPE.4",
}

MODEL_NAME_TO_DEVICE_TYPE: dict[str, str] = {
    "EKCO.M3": DEVICE_TYPE_EKCO_M3,
    "PPE.4": DEVICE_TYPE_PPE4,
}

# Kospel S.A. MA-S prefix from IEEE registry / vendor lookup (36-bit).
# Normalized format strips separators and uses lowercase hex.
KOSPEL_MAC_PREFIXES = ("70b3d5249",)

# Update intervals
SCAN_INTERVAL = timedelta(seconds=15)

# Consecutive failed coordinator polls before entities report unavailable (6 × 15s = 90s).
COMMUNICATION_FAILURE_THRESHOLD = 6

# Delay before coordinator refresh after set operations (device needs time to persist).
CONF_REFRESH_DELAY_AFTER_SET = "refresh_delay_after_set"
DEFAULT_REFRESH_DELAY_AFTER_SET = 1.0  # seconds
REFRESH_DELAY_MIN = 0.5
REFRESH_DELAY_MAX = 5.0


def make_unique_id(serial_number: str, device_id: int) -> str:
    """Build unique_id for device registry (enables discovery update on IP change)."""
    return f"{serial_number}_{device_id}"


def get_device_identifier(entry: "ConfigEntry") -> str:
    """Return identifier for entities (unique_id prefix). Uses serial_deviceid or entry_id."""
    serial = entry.data.get(CONF_SERIAL_NUMBER)
    device_id = entry.data.get(CONF_DEVICE_ID)
    if serial is not None and device_id is not None:
        return make_unique_id(serial, device_id)
    return entry.entry_id


def get_refresh_delay_after_set(entry: "ConfigEntry") -> float:
    """Return delay (seconds) before coordinator refresh after set operations."""
    options = entry.options or {}
    return options.get(CONF_REFRESH_DELAY_AFTER_SET, DEFAULT_REFRESH_DELAY_AFTER_SET)


def get_device_info(entry: "ConfigEntry") -> DeviceInfo:
    """Return DeviceInfo for the heater device."""
    identifier = get_device_identifier(entry)
    device_type = entry.data.get(CONF_DEVICE_TYPE, DEVICE_TYPE_EKCO_M3)
    model = DEVICE_TYPE_MODELS.get(device_type, "Electric Heater")
    return DeviceInfo(
        identifiers={(DOMAIN, identifier)},
        name="Kospel Heater",
        manufacturer="Kospel",
        model=model,
        translation_key="heater",
    )
