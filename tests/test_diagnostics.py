"""Tests for Kospel diagnostics and shared HTTP ClientSession lifecycle."""

from enum import Enum
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

if "homeassistant" not in sys.modules:

    class _HAModule:
        __path__ = []
        __file__ = ""
        __name__ = "homeassistant"
        __spec__ = None

    sys.modules["homeassistant"] = _HAModule()

for _mod in (
    "homeassistant.config_entries",
    "homeassistant.components",
    "homeassistant.components.diagnostics",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.config_validation",
    "homeassistant.helpers.device_registry",
    "homeassistant.helpers.entity",
    "homeassistant.helpers.entity_registry",
    "homeassistant.helpers.typing",
    "homeassistant.helpers.update_coordinator",
):
    sys.modules.setdefault(_mod, MagicMock())

sys.modules.setdefault(
    "homeassistant.exceptions",
    SimpleNamespace(
        HomeAssistantError=Exception,
        ConfigEntryNotReady=type("ConfigEntryNotReady", (Exception,), {}),
        ConfigEntryError=type("ConfigEntryError", (Exception,), {}),
    ),
)

from custom_components.kospel import ConfigEntryError, async_setup_entry, async_unload_entry
from custom_components.kospel.const import (
    CONF_BACKEND_TYPE,
    CONF_DEVICE_ID,
    CONF_DEVICE_TYPE,
    CONF_HEATER_IP,
    DEVICE_TYPE_EKCO_M3,
    DOMAIN,
)
from custom_components.kospel.diagnostics import (
    TO_REDACT,
    async_get_config_entry_diagnostics,
)


class _DummyMode(Enum):
    WINTER = "winter"


class _DummyDevice:
    """Fake device exposing raw registers and properties (including Enum and raising)."""

    def __init__(self) -> None:
        self._registers = {"0b55": "2000"}

    @property
    def mode(self) -> _DummyMode:
        return _DummyMode.WINTER

    @property
    def temperature(self) -> float:
        return 21.5

    @property
    def broken(self) -> int:
        raise RuntimeError("boom")

    def helper_method(self) -> str:
        return "ignored"


def _make_entry(data: dict | None = None) -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "test_entry_1"
    entry.data = data if data is not None else {
        CONF_DEVICE_TYPE: DEVICE_TYPE_EKCO_M3,
        CONF_HEATER_IP: "192.168.1.50",
        CONF_DEVICE_ID: 65,
    }
    entry.as_dict.return_value = {
        "entry_id": "test_entry_1",
        "unique_id": "secret-uid",
        "host": "192.168.1.50",
        "mac": "aa:bb:cc:dd:ee:ff",
        "title": "Kospel",
    }
    return entry


def _redact(data: dict, to_redact: set[str]) -> dict:
    return {
        k: "**REDACTED**" if k in to_redact else v for k, v in data.items()
    }


@pytest.mark.asyncio
async def test_diagnostics_dumps_properties_enums_errors_and_redacts() -> None:
    """Diagnostics redacts sensitive keys and formats properties, Enums, and errors."""
    entry = _make_entry()
    coordinator = SimpleNamespace(data=_DummyDevice())
    hass = SimpleNamespace(data={DOMAIN: {entry.entry_id: coordinator}})

    with patch(
        "custom_components.kospel.diagnostics.async_redact_data",
        side_effect=_redact,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)

    for key in TO_REDACT:
        assert result["config_entry"][key] == "**REDACTED**"
    assert result["config_entry"]["title"] == "Kospel"

    lib_data = result["kospel_cmi_library"]
    assert lib_data["raw_registers"] == {"0b55": "2000"}
    assert lib_data["parsed_properties"]["mode"] == "_DummyMode.WINTER ('winter')"
    assert lib_data["parsed_properties"]["temperature"] == 21.5
    assert lib_data["parsed_properties"]["broken"] == "Error: boom"
    assert "helper_method" not in lib_data["parsed_properties"]


@pytest.mark.asyncio
async def test_diagnostics_handles_missing_device_data() -> None:
    """Diagnostics reports unavailable message when coordinator.data is None."""
    entry = _make_entry()
    coordinator = SimpleNamespace(data=None)
    hass = SimpleNamespace(data={DOMAIN: {entry.entry_id: coordinator}})

    with patch(
        "custom_components.kospel.diagnostics.async_redact_data",
        side_effect=_redact,
    ):
        result = await async_get_config_entry_diagnostics(hass, entry)

    assert (
        result["kospel_cmi_library"]
        == "Device data not available (coordinator failed)"
    )


@pytest.mark.asyncio
async def test_setup_entry_uses_shared_session_and_does_not_close_on_failure() -> None:
    """async_setup_entry gets HA shared session and never closes it on refresh failure."""
    entry = _make_entry()
    hass = MagicMock()
    hass.data = {}
    shared_session = MagicMock()
    shared_session.close = AsyncMock()

    coordinator = MagicMock()
    coordinator.async_config_entry_first_refresh = AsyncMock(
        side_effect=RuntimeError("connection failed")
    )

    with (
        patch(
            "custom_components.kospel.async_get_clientsession",
            return_value=shared_session,
        ) as get_session_mock,
        patch(
            "custom_components.kospel.KospelDataUpdateCoordinator",
            return_value=coordinator,
        ),
        pytest.raises(Exception),
    ):
        await async_setup_entry(hass, entry)

    get_session_mock.assert_called_once_with(hass)
    shared_session.close.assert_not_called()


@pytest.mark.asyncio
async def test_setup_and_unload_entry_never_close_shared_session() -> None:
    """async_unload_entry leaves HA's shared ClientSession open."""
    entry = _make_entry()
    hass = MagicMock()
    hass.data = {}
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)

    shared_session = MagicMock()
    shared_session.close = AsyncMock()

    coordinator = MagicMock()
    coordinator.async_config_entry_first_refresh = AsyncMock()

    with (
        patch(
            "custom_components.kospel.async_get_clientsession",
            return_value=shared_session,
        ) as get_session_mock,
        patch(
            "custom_components.kospel.KospelDataUpdateCoordinator",
            return_value=coordinator,
        ),
        patch("custom_components.kospel.async_setup_services"),
        patch(
            "custom_components.kospel.async_setup_frontend",
            new_callable=AsyncMock,
        ),
    ):
        assert await async_setup_entry(hass, entry) is True
        assert entry.entry_id in hass.data[DOMAIN]

        assert await async_unload_entry(hass, entry) is True
        assert entry.entry_id not in hass.data[DOMAIN]

    get_session_mock.assert_called_once_with(hass)
    shared_session.close.assert_not_called()


@pytest.mark.asyncio
async def test_setup_entry_rejects_legacy_yaml_entry() -> None:
    """async_setup_entry raises ConfigEntryError for discontinued YAML entries."""
    entry = _make_entry(
        data={CONF_BACKEND_TYPE: "yaml", CONF_DEVICE_TYPE: DEVICE_TYPE_EKCO_M3}
    )
    hass = MagicMock()
    hass.data = {}

    with pytest.raises(ConfigEntryError):
        await async_setup_entry(hass, entry)
