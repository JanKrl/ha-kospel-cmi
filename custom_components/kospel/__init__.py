"""The Kospel Heater integration."""

import logging
from typing import Any

from kospel_cmi import (
    EkcoM3,
    HttpCmiBackend,
    HttpModbusBackend,
    KospelController,
    Ppe4,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_BACKEND_TYPE,
    CONF_DEVICE_ID,
    CONF_DEVICE_TYPE,
    CONF_HEATER_IP,
    DEVICE_TYPE_EKCO_M3,
    DEVICE_TYPE_PPE4,
    DOMAIN,
)
from .coordinator import KospelDataUpdateCoordinator
from .lovelace import async_setup_frontend
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = [
    "binary_sensor",
    "climate",
    "number",
    "select",
    "sensor",
    "water_heater",
]


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the Kospel domain (frontend assets and schedule services)."""
    hass.data.setdefault(DOMAIN, {})
    async_setup_services(hass)
    await async_setup_frontend(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Kospel from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    if (
        entry.data.get(CONF_BACKEND_TYPE) == "yaml"
        or CONF_HEATER_IP not in entry.data
    ):
        raise ConfigEntryError(
            "YAML backend has been discontinued. Remove this config entry and "
            "connect via HTTP (or use tools/simulator for local development)."
        )

    device_type = entry.data.get(CONF_DEVICE_TYPE, DEVICE_TYPE_EKCO_M3)
    heater_ip = entry.data[CONF_HEATER_IP]
    session = async_get_clientsession(hass)
    heater_controller: KospelController

    if device_type == DEVICE_TYPE_PPE4:
        api_base_url = f"http://{heater_ip}/api"
        backend_modbus_http = HttpModbusBackend(session, api_base_url)
        heater_controller = Ppe4(
            backend=backend_modbus_http, strict_refresh=True
        )
    else:
        device_id = entry.data[CONF_DEVICE_ID]
        api_base_url = f"http://{heater_ip}/api/dev/{device_id}"
        backend_cmi_http = HttpCmiBackend(session, api_base_url)
        heater_controller = EkcoM3(
            backend=backend_cmi_http, strict_refresh=True
        )

    try:
        coordinator = KospelDataUpdateCoordinator(hass, entry, heater_controller)
        hass.data[DOMAIN][entry.entry_id] = coordinator
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:
        _LOGGER.error("Error setting up Kospel integration: %s", err)
        raise ConfigEntryNotReady from err

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async_setup_services(hass)
    await async_setup_frontend(hass)

    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate config entry from version 2 to 3."""
    if entry.version >= 3:
        return True

    data = dict(entry.data)
    if data.get(CONF_BACKEND_TYPE) == "yaml" or CONF_HEATER_IP not in data:
        _LOGGER.error(
            "YAML backend has been discontinued. Remove config entry %s and "
            "connect via HTTP (or use tools/simulator for local development).",
            entry.entry_id,
        )
        return False

    data.pop(CONF_BACKEND_TYPE, None)
    hass.config_entries.async_update_entry(entry, data=data, version=3)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        # Shared ClientSession is owned by Home Assistant; do not close it on unload.
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok
