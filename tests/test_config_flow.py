"""Tests for config flow and related helpers.

Uses sys.modules mocking to avoid requiring homeassistant at test runtime,
since homeassistant has strict dependency constraints that conflict with
the project's aiohttp version.
"""

import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol

# Mock homeassistant before importing integration modules.
# homeassistant must be a module (have __path__) for "from homeassistant.x import y" to work.
class _HAModule:
    __path__ = []
    __file__ = ""
    __name__ = "homeassistant"


_ha = _HAModule()
sys.modules["homeassistant"] = _ha


class _ConfigFlowBase:
    """Minimal ConfigFlow stand-in (required by KospelConfigFlowHandler)."""

    @classmethod
    def __init_subclass__(cls, **kwargs):
        """Accept domain= and other kwargs from HA ConfigFlow pattern."""
        super().__init_subclass__()


class _OptionsFlowWithConfigEntryBase:
    """Minimal OptionsFlowWithConfigEntry stand-in for options flow tests."""

    def __init__(self, config_entry):
        self.config_entry = config_entry
        self.options = config_entry.options if config_entry.options is not None else {}

    def async_create_entry(self, title, data):
        return {"type": "create_entry", "data": data}

    def async_show_form(self, step_id, data_schema):
        return {"type": "show_form", "step_id": step_id, "data_schema": data_schema}


_config_entries_mock = MagicMock()
_config_entries_mock.ConfigFlow = _ConfigFlowBase
_config_entries_mock.OptionsFlowWithConfigEntry = _OptionsFlowWithConfigEntryBase
sys.modules["homeassistant.config_entries"] = _config_entries_mock
sys.modules["homeassistant.components"] = MagicMock()
sys.modules["homeassistant.components.network"] = MagicMock()
sys.modules["homeassistant.components.climate"] = MagicMock()
sys.modules["homeassistant.components.sensor"] = MagicMock()
sys.modules["homeassistant.components.switch"] = MagicMock()
sys.modules["homeassistant.const"] = MagicMock()
_ha_core_mock = MagicMock()
# Real identity decorator so @callback on async_get_options_flow is not a MagicMock.
_ha_core_mock.callback = lambda f: f
sys.modules["homeassistant.core"] = _ha_core_mock
sys.modules["homeassistant.data_entry_flow"] = MagicMock()
sys.modules["homeassistant.exceptions"] = SimpleNamespace(
    HomeAssistantError=Exception,
    ConfigEntryNotReady=type("ConfigEntryNotReady", (Exception,), {}),
    ConfigEntryError=type("ConfigEntryError", (Exception,), {}),
)
sys.modules["homeassistant.helpers"] = MagicMock()
sys.modules.setdefault("homeassistant.helpers.aiohttp_client", MagicMock())
sys.modules["homeassistant.helpers.entity"] = MagicMock()
sys.modules["homeassistant.helpers.entity_platform"] = MagicMock()
sys.modules["homeassistant.helpers.update_coordinator"] = MagicMock()

# DeviceInfo is typically a TypedDict - use a simple dict-like
def _device_info(**kwargs):
    return kwargs


sys.modules["homeassistant.helpers.entity"].DeviceInfo = _device_info

from custom_components.kospel.const import (
    CONF_BACKEND_TYPE,
    CONF_DEVICE_ID,
    CONF_DEVICE_TYPE,
    CONF_HEATER_IP,
    CONF_REFRESH_DELAY_AFTER_SET,
    CONF_SERIAL_NUMBER,
    CONF_SIMULATION_MODE,
    DEVICE_TYPE_EKCO_M3,
    DEVICE_TYPE_PPE4,
    REFRESH_DELAY_MAX,
    REFRESH_DELAY_MIN,
    get_device_identifier,
    get_device_info,
    make_unique_id,
)
from custom_components.kospel.config_flow import (
    CannotConnect,
    KospelConfigFlowHandler,
    KospelOptionsFlowHandler,
    validate_http_input,
    _DHCP_CANDIDATE_HOSTS,
    _discover_by_kospel_mac,
    _discover_by_network_scan,
    _get_subnets_to_scan,
    _is_kospel_mac,
    _normalize_mac,
)


class TestMakeUniqueId:
    """Tests for make_unique_id."""

    def test_returns_serial_and_device_id(self) -> None:
        """make_unique_id combines serial_number and device_id."""
        assert make_unique_id("mi01_00006047", 65) == "mi01_00006047_65"

    def test_handles_different_device_ids(self) -> None:
        """make_unique_id works for various device IDs."""
        assert make_unique_id("sn123", 1) == "sn123_1"
        assert make_unique_id("sn123", 255) == "sn123_255"


class TestGetDeviceIdentifier:
    """Tests for get_device_identifier."""

    def test_uses_serial_and_device_id_when_available(self) -> None:
        """get_device_identifier uses make_unique_id when serial in entry."""
        entry = MagicMock()
        entry.data = {CONF_SERIAL_NUMBER: "mi01_001", CONF_DEVICE_ID: 65}
        entry.entry_id = "abc-123"
        assert get_device_identifier(entry) == "mi01_001_65"

    def test_fallback_to_entry_id_when_no_serial(self) -> None:
        """get_device_identifier falls back to entry_id for legacy entries."""
        entry = MagicMock()
        entry.data = {CONF_DEVICE_ID: 65}
        entry.entry_id = "legacy-uuid"
        assert get_device_identifier(entry) == "legacy-uuid"

    def test_fallback_when_device_id_missing(self) -> None:
        """get_device_identifier falls back when device_id missing."""
        entry = MagicMock()
        entry.data = {CONF_SERIAL_NUMBER: "sn"}
        entry.entry_id = "uuid"
        assert get_device_identifier(entry) == "uuid"


class TestGetDeviceInfo:
    """Tests for get_device_info."""

    def test_identifiers_use_unique_id_when_serial_present(self) -> None:
        """DeviceInfo.identifiers uses make_unique_id when serial available."""
        entry = MagicMock()
        entry.data = {CONF_SERIAL_NUMBER: "mi01_001", CONF_DEVICE_ID: 65}
        entry.entry_id = "abc"
        info = get_device_info(entry)
        assert ("kospel", "mi01_001_65") in info["identifiers"]

    def test_identifiers_use_entry_id_for_legacy(self) -> None:
        """DeviceInfo.identifiers uses entry_id for legacy entries."""
        entry = MagicMock()
        entry.data = {}
        entry.entry_id = "legacy-uuid"
        info = get_device_info(entry)
        assert ("kospel", "legacy-uuid") in info["identifiers"]

    def test_model_reflects_device_type(self) -> None:
        """get_device_info reflects device_type."""
        entry_ekco = MagicMock()
        entry_ekco.data = {CONF_DEVICE_TYPE: DEVICE_TYPE_EKCO_M3}
        entry_ekco.entry_id = "e1"
        assert get_device_info(entry_ekco)["model"] == "EKCO.M3"

        entry_ppe4 = MagicMock()
        entry_ppe4.data = {CONF_DEVICE_TYPE: DEVICE_TYPE_PPE4}
        entry_ppe4.entry_id = "e2"
        assert get_device_info(entry_ppe4)["model"] == "PPE.4"


class TestValidateHttpInput:
    """Tests for validate_http_input."""

    @pytest.mark.asyncio
    async def test_returns_title_and_serial_on_success(self) -> None:
        """validate_http_input returns title and serial_number when probe succeeds."""
        mock_info = MagicMock()
        mock_info.device_ids = [65]
        mock_info.serial_number = "mi01_00006047"

        with patch(
            "custom_components.kospel.config_flow.probe_device",
            new_callable=AsyncMock,
            return_value=mock_info,
        ):
            result = await validate_http_input(
                MagicMock(),
                {"heater_ip": "192.168.1.100", "device_id": 65},
            )
        assert result["title"] == "Kospel Heater 192.168.1.100 (device 65)"
        assert result["serial_number"] == "mi01_00006047"

    @pytest.mark.asyncio
    async def test_raises_cannot_connect_when_probe_returns_none(self) -> None:
        """validate_http_input raises CannotConnect when probe returns None."""
        with patch(
            "custom_components.kospel.config_flow.probe_device",
            new_callable=AsyncMock,
            return_value=None,
        ):
            with pytest.raises(CannotConnect):
                await validate_http_input(
                    MagicMock(),
                    {"heater_ip": "192.168.1.100", "device_id": 65},
                )

    @pytest.mark.asyncio
    async def test_raises_cannot_connect_when_device_id_not_in_module(
        self,
    ) -> None:
        """validate_http_input raises CannotConnect when device_id not in device_ids."""
        mock_info = MagicMock()
        mock_info.device_ids = [66, 67]
        mock_info.serial_number = "mi01_001"

        with patch(
            "custom_components.kospel.config_flow.probe_device",
            new_callable=AsyncMock,
            return_value=mock_info,
        ):
            with pytest.raises(CannotConnect):
                await validate_http_input(
                    MagicMock(),
                    {"heater_ip": "192.168.1.100", "device_id": 65},
                )


class TestGetSubnetsToScan:
    """Tests for _get_subnets_to_scan."""

    @pytest.mark.asyncio
    async def test_returns_empty_when_network_fails(self) -> None:
        """_get_subnets_to_scan returns empty when network raises."""
        hass = MagicMock()
        with patch(
            "custom_components.kospel.config_flow.network.async_get_adapters",
            new_callable=AsyncMock,
            side_effect=Exception("Network not loaded"),
        ):
            result = await _get_subnets_to_scan(hass)
        assert result == []

    @pytest.mark.asyncio
    async def test_returns_subnets_from_adapters(self) -> None:
        """_get_subnets_to_scan builds subnets from Network adapters."""
        hass = MagicMock()
        adapters = [
            {
                "enabled": True,
                "ipv4": [
                    {"address": "192.168.1.100", "network_prefix": 24},
                ],
            },
        ]
        with patch(
            "custom_components.kospel.config_flow.network.async_get_adapters",
            new_callable=AsyncMock,
            return_value=adapters,
        ):
            result = await _get_subnets_to_scan(hass)
        assert "192.168.1.0/24" in result

    @pytest.mark.asyncio
    async def test_skips_disabled_adapters(self) -> None:
        """_get_subnets_to_scan skips disabled adapters."""
        hass = MagicMock()
        adapters = [
            {"enabled": False, "ipv4": [{"address": "10.0.0.1", "network_prefix": 24}]},
        ]
        with patch(
            "custom_components.kospel.config_flow.network.async_get_adapters",
            new_callable=AsyncMock,
            return_value=adapters,
        ):
            result = await _get_subnets_to_scan(hass)
        assert result == []

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_ipv4(self) -> None:
        """_get_subnets_to_scan returns empty when no IPv4 addresses."""
        hass = MagicMock()
        adapters = [{"enabled": True, "ipv4": []}]
        with patch(
            "custom_components.kospel.config_flow.network.async_get_adapters",
            new_callable=AsyncMock,
            return_value=adapters,
        ):
            result = await _get_subnets_to_scan(hass)
        assert result == []


class TestMacFilteringHelpers:
    """Tests for MAC normalization and Kospel MAC filtering."""

    def test_normalize_mac_removes_separators_and_lowercases(self) -> None:
        """_normalize_mac returns lowercase hex string without separators."""
        assert _normalize_mac("70:B3:D5:24:9A:BC") == "70b3d5249abc"

    def test_is_kospel_mac_matches_registered_prefix(self) -> None:
        """_is_kospel_mac returns True for known Kospel vendor prefix."""
        assert _is_kospel_mac("70-B3-D5-24-9F-00")

    def test_is_kospel_mac_rejects_other_vendors(self) -> None:
        """_is_kospel_mac returns False for non-Kospel prefixes."""
        assert not _is_kospel_mac("AA:BB:CC:DD:EE:FF")

class TestDiscoverByKospelMac:
    """Tests for discovery path using DHCP candidate hosts."""

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_dhcp_candidates(self) -> None:
        """_discover_by_kospel_mac returns empty when no DHCP candidates exist."""
        _DHCP_CANDIDATE_HOSTS.clear()
        result = await _discover_by_kospel_mac(MagicMock())
        assert result == []

    @pytest.mark.asyncio
    async def test_discovers_from_dhcp_candidate_hosts(self) -> None:
        """_discover_by_kospel_mac probes DHCP hosts and expands device IDs."""
        _DHCP_CANDIDATE_HOSTS.clear()
        _DHCP_CANDIDATE_HOSTS.update({"192.168.1.10"})
        session = MagicMock()
        discovered = MagicMock()
        discovered.device_ids = [65, 66]

        with patch(
            "custom_components.kospel.config_flow.probe_device",
            new_callable=AsyncMock,
            return_value=discovered,
        ) as mock_probe:
            result = await _discover_by_kospel_mac(session)

        mock_probe.assert_awaited_once_with(session, "192.168.1.10")
        assert result == [(discovered, 65), (discovered, 66)]


class TestConfigFlowDiscoveryFallback:
    """Tests for config flow fallback behavior in discovery."""

    @pytest.mark.asyncio
    async def test_run_discovery_falls_back_to_subnet_scan(self) -> None:
        """_async_run_discovery uses network scan when method is network_scan."""
        handler = KospelConfigFlowHandler()
        handler.hass = MagicMock()
        handler._discovery_method = "network_scan"
        handler.async_show_progress_done = lambda next_step_id: {
            "type": "progress_done",
            "next_step_id": next_step_id,
        }

        found = MagicMock()
        found.device_ids = [65]

        with patch(
            "custom_components.kospel.config_flow._discover_by_network_scan",
            new_callable=AsyncMock,
            return_value=[(found, 65)],
        ) as mock_discover:
            result = await handler._async_run_discovery()

        mock_discover.assert_awaited_once()
        assert handler._discovered_devices == [(found, 65)]
        assert result is None

    @pytest.mark.asyncio
    async def test_discover_step_transitions_when_task_done(self) -> None:
        """async_step_discover returns progress_done when task already finished."""
        handler = KospelConfigFlowHandler()
        handler.hass = MagicMock()
        handler._discover_task = MagicMock()
        handler._discover_task.done.return_value = True
        handler.async_show_progress_done = lambda next_step_id: {
            "type": "progress_done",
            "next_step_id": next_step_id,
        }

        result = await handler.async_step_discover()

        assert result == {"type": "progress_done", "next_step_id": "discover_result"}
        assert handler._discover_task is None

    @pytest.mark.asyncio
    async def test_discover_result_with_no_devices_shows_manual_retry(self) -> None:
        """async_step_discover_result shows no-devices form with manual/retry choices."""
        handler = KospelConfigFlowHandler()
        handler._discovered_devices = []
        handler.async_show_form = lambda step_id, data_schema, errors=None: {
            "type": "show_form",
            "step_id": step_id,
            "data_schema": data_schema,
            "errors": errors,
        }

        result = await handler.async_step_discover_result()

        assert result["type"] == "show_form"
        assert result["step_id"] == "discover"
        assert result["errors"] == {"base": "no_devices_found"}

    @pytest.mark.asyncio
    async def test_run_discovery_uses_auto_discovery_by_default(self) -> None:
        """_async_run_discovery uses MAC candidate auto discovery by default."""
        handler = KospelConfigFlowHandler()
        handler.hass = MagicMock()
        handler.async_show_progress_done = lambda next_step_id: {
            "type": "progress_done",
            "next_step_id": next_step_id,
        }
        found = MagicMock()
        found.device_ids = [65]

        with patch(
            "custom_components.kospel.config_flow._discover_by_kospel_mac",
            new_callable=AsyncMock,
            return_value=[(found, 65)],
        ) as mock_auto:
            await handler._async_run_discovery()

        mock_auto.assert_awaited_once()


class TestDhcpDiscoveryStep:
    """Tests for Home Assistant DHCP discovery flow step."""

    @pytest.mark.asyncio
    async def test_dhcp_ignores_non_kospel_mac(self) -> None:
        """async_step_dhcp aborts for non-Kospel MAC addresses."""
        handler = KospelConfigFlowHandler()
        handler.async_abort = lambda reason: {"type": "abort", "reason": reason}
        result = await handler.async_step_dhcp(
            {"ip": "192.168.1.10", "macaddress": "AA:BB:CC:DD:EE:FF"}
        )
        assert result == {"type": "abort", "reason": "not_kospel_device"}

    @pytest.mark.asyncio
    async def test_dhcp_creates_entry_for_single_device(self) -> None:
        """async_step_dhcp probes host and creates entry for single device ID."""
        handler = KospelConfigFlowHandler()
        _DHCP_CANDIDATE_HOSTS.clear()
        info = MagicMock()
        info.device_ids = [65]
        info.serial_number = "mi01_123"
        info.host = "192.168.1.10"
        handler.async_create_entry = lambda title, data: {
            "type": "create_entry",
            "title": title,
            "data": data,
        }
        handler.async_set_unique_id = AsyncMock()
        handler._abort_if_unique_id_configured = MagicMock()

        with patch(
            "custom_components.kospel.config_flow.probe_device",
            new_callable=AsyncMock,
            return_value=info,
        ):
            result = await handler.async_step_dhcp(
                {"ip": "192.168.1.10", "macaddress": "70:B3:D5:24:9A:CC"}
            )

        assert "192.168.1.10" in _DHCP_CANDIDATE_HOSTS
        assert result["type"] == "create_entry"


class TestDiscoverByNetworkScan:
    """Tests for adapter-subnet network scan discovery."""

    @pytest.mark.asyncio
    async def test_returns_empty_without_subnets(self) -> None:
        """_discover_by_network_scan returns empty when no adapter subnets exist."""
        with patch(
            "custom_components.kospel.config_flow._get_subnets_to_scan",
            new_callable=AsyncMock,
            return_value=[],
        ):
            result = await _discover_by_network_scan(MagicMock(), MagicMock())
        assert result == []

    @pytest.mark.asyncio
    async def test_scans_all_subnets_and_expands_device_ids(self) -> None:
        """_discover_by_network_scan scans all subnets from adapters."""
        info = MagicMock()
        info.device_ids = [65, 66]
        with patch(
            "custom_components.kospel.config_flow._get_subnets_to_scan",
            new_callable=AsyncMock,
            return_value=["192.168.1.0/24", "10.0.0.0/24"],
        ), patch(
            "custom_components.kospel.config_flow.discover_devices",
            new_callable=AsyncMock,
            side_effect=[[info], []],
        ) as mock_discover:
            result = await _discover_by_network_scan(MagicMock(), MagicMock())
        assert mock_discover.await_count == 2
        assert result == [(info, 65), (info, 66)]


class TestHttpMethodSelection:
    """Tests for explicit HTTP connection method selection."""

    @pytest.mark.asyncio
    async def test_http_method_selects_auto_discovery(self) -> None:
        """Selecting auto_discovery stores method and continues to discover step."""
        handler = KospelConfigFlowHandler()
        with patch.object(
            handler,
            "async_step_discover",
            new_callable=AsyncMock,
            return_value={"type": "discover"},
        ) as mock_step:
            result = await handler.async_step_http_method(
                {"http_method": "auto_discovery"}
            )
        assert handler._discovery_method == "auto_discovery"
        mock_step.assert_awaited_once()
        assert result == {"type": "discover"}

    @pytest.mark.asyncio
    async def test_http_method_selects_network_scan(self) -> None:
        """Selecting network_scan stores method and continues to discover step."""
        handler = KospelConfigFlowHandler()
        with patch.object(
            handler,
            "async_step_discover",
            new_callable=AsyncMock,
            return_value={"type": "discover"},
        ) as mock_step:
            result = await handler.async_step_http_method(
                {"http_method": "network_scan"}
            )
        assert handler._discovery_method == "network_scan"
        mock_step.assert_awaited_once()
        assert result == {"type": "discover"}


class TestKospelOptionsFlowHandler:
    """Tests for KospelOptionsFlowHandler (options flow for refresh delay)."""

    @pytest.mark.asyncio
    async def test_init_form_shows_default_delay(self) -> None:
        """async_step_init with no user_input shows form with default delay."""
        config_entry = MagicMock()
        config_entry.options = {}
        handler = KospelOptionsFlowHandler(config_entry)

        result = await handler.async_step_init(user_input=None)

        assert result["type"] == "show_form"
        assert result["step_id"] == "init"
        assert CONF_REFRESH_DELAY_AFTER_SET in result["data_schema"].schema
        # Default when options empty is DEFAULT_REFRESH_DELAY_AFTER_SET
        assert handler.options.get(CONF_REFRESH_DELAY_AFTER_SET) is None

    @pytest.mark.asyncio
    async def test_init_form_saves_user_input(self) -> None:
        """async_step_init with user_input saves and returns create_entry."""
        config_entry = MagicMock()
        config_entry.options = {}
        handler = KospelOptionsFlowHandler(config_entry)
        user_input = {CONF_REFRESH_DELAY_AFTER_SET: 2.0}

        result = await handler.async_step_init(user_input=user_input)

        assert result["type"] == "create_entry"
        assert result["data"] == user_input

    @pytest.mark.asyncio
    async def test_init_form_uses_existing_option_as_default(self) -> None:
        """async_step_init shows form when existing options present."""
        config_entry = MagicMock()
        config_entry.options = {CONF_REFRESH_DELAY_AFTER_SET: 2.5}
        handler = KospelOptionsFlowHandler(config_entry)

        result = await handler.async_step_init(user_input=None)

        assert result["type"] == "show_form"
        assert result["step_id"] == "init"
        assert handler.options.get(CONF_REFRESH_DELAY_AFTER_SET) == 2.5

    def test_async_get_options_flow_returns_handler(self) -> None:
        """async_get_options_flow returns KospelOptionsFlowHandler instance."""
        config_entry = MagicMock()
        result = KospelConfigFlowHandler.async_get_options_flow(config_entry)
        assert isinstance(result, KospelOptionsFlowHandler)
        assert result.config_entry is config_entry

    def test_validation_rejects_out_of_range(self) -> None:
        """vol.Range rejects values outside 0.5 to 5.0."""
        schema = vol.Schema(
            {
                vol.Required(CONF_REFRESH_DELAY_AFTER_SET): vol.All(
                    vol.Coerce(float),
                    vol.Range(min=REFRESH_DELAY_MIN, max=REFRESH_DELAY_MAX),
                ),
            }
        )
        schema({CONF_REFRESH_DELAY_AFTER_SET: 2.0})  # Valid
        with pytest.raises(vol.Invalid):
            schema({CONF_REFRESH_DELAY_AFTER_SET: 0.1})
        with pytest.raises(vol.Invalid):
            schema({CONF_REFRESH_DELAY_AFTER_SET: 10.0})


class TestManualMultiDeviceFlow:
    """Tests for unified Manual (C.MI / ModBus) and mismatch confirmation flow."""

    def _setup_handler(self) -> KospelConfigFlowHandler:
        handler = KospelConfigFlowHandler()
        handler.hass = MagicMock()
        handler.async_show_form = lambda step_id, data_schema, errors=None, description_placeholders=None: {
            "type": "show_form",
            "step_id": step_id,
            "data_schema": data_schema,
            "errors": errors,
            "description_placeholders": description_placeholders,
        }
        handler.async_create_entry = lambda title, data: {
            "type": "create_entry",
            "title": title,
            "data": data,
        }
        handler.async_set_unique_id = AsyncMock()
        handler._abort_if_unique_id_configured = MagicMock()
        return handler

    @pytest.mark.asyncio
    async def test_user_step_excludes_yaml_mode(self) -> None:
        """User step only offers network_scan and manual (no YAML option)."""
        handler = self._setup_handler()
        step1 = await handler.async_step_user(None)
        assert step1["type"] == "show_form"
        assert step1["step_id"] == "user"
        mode_validator = step1["data_schema"].schema["connection_mode"]
        assert "yaml" not in mode_validator.container

    @pytest.mark.asyncio
    async def test_http_cmi_accepts_host_with_port(self) -> None:
        """Manual C.MI setup preserves host:port (for local HTTP simulator)."""
        handler = self._setup_handler()
        dev_detail = MagicMock()
        dev_detail.device_id = 65
        dev_detail.model_name = "EKCO.M3"
        info = MagicMock()
        info.device_ids = [65]
        info.serial_number = "SIM00001"
        info.devices = [dev_detail]

        with patch(
            "custom_components.kospel.config_flow.probe_device",
            new_callable=AsyncMock,
            return_value=info,
        ):
            result = await handler.async_step_http_cmi(
                {
                    "heater_ip": "127.0.0.1:8080",
                    CONF_DEVICE_ID: 65,
                    CONF_DEVICE_TYPE: DEVICE_TYPE_EKCO_M3,
                }
            )

        assert result["type"] == "create_entry"
        assert result["data"][CONF_HEATER_IP] == "127.0.0.1:8080"
        assert CONF_BACKEND_TYPE not in result["data"]

    @pytest.mark.asyncio
    async def test_manual_mode_selects_cmi_or_modbus(self) -> None:
        """Selecting manual in user step shows family choice (cmi vs modbus)."""
        handler = self._setup_handler()
        step1 = await handler.async_step_user({"connection_mode": "manual"})
        assert step1["type"] == "show_form"
        assert step1["step_id"] == "manual"

        cmi_form = await handler.async_step_manual({"connection_family": "cmi"})
        assert cmi_form["step_id"] == "http_cmi"

        modbus_form = await handler.async_step_manual({"connection_family": "modbus"})
        assert modbus_form["step_id"] == "http_modbus"

    @pytest.mark.asyncio
    async def test_http_modbus_matching_model_creates_entry_immediately(self) -> None:
        """When probed ModBus device model matches PPE.4, entry is created directly."""
        handler = self._setup_handler()
        dev_detail = MagicMock()
        dev_detail.device_id = 0
        dev_detail.model_name = "PPE.4"
        info = MagicMock()
        info.device_ids = [0]
        info.serial_number = "ppe4_00012345"
        info.devices = [dev_detail]
        info.backend_family = "modbus"

        with patch(
            "custom_components.kospel.config_flow.probe_modbus_device",
            new_callable=AsyncMock,
            return_value=info,
        ):
            result = await handler.async_step_http_modbus(
                {"heater_ip": "192.168.1.36", CONF_DEVICE_TYPE: DEVICE_TYPE_PPE4}
            )

        assert result["type"] == "create_entry"
        assert result["data"][CONF_DEVICE_TYPE] == DEVICE_TYPE_PPE4
        assert result["data"][CONF_SERIAL_NUMBER] == "ppe4_00012345"

    @pytest.mark.asyncio
    async def test_http_modbus_mismatch_shows_confirm_with_type_and_serial(self) -> None:
        """When probed model does not match, confirm_device_mismatch shows detected type & serial."""
        handler = self._setup_handler()
        dev_detail = MagicMock()
        dev_detail.device_id = 0
        dev_detail.model_name = "Kospel SN00012345"
        info = MagicMock()
        info.device_ids = [0]
        info.serial_number = "00012345"
        info.devices = [dev_detail]
        info.backend_family = "modbus"

        with patch(
            "custom_components.kospel.config_flow.probe_modbus_device",
            new_callable=AsyncMock,
            return_value=info,
        ):
            result = await handler.async_step_http_modbus(
                {"heater_ip": "192.168.1.36", CONF_DEVICE_TYPE: DEVICE_TYPE_PPE4}
            )

        assert result["type"] == "show_form"
        assert result["step_id"] == "confirm_device_mismatch"
        placeholders = result["description_placeholders"]
        assert placeholders["detected_model"] == "Kospel SN00012345"
        assert placeholders["serial_number"] == "00012345"
        assert placeholders["selected_model"] == "PPE.4"

        # Choosing 'back' returns to http_modbus form
        back_res = await handler.async_step_confirm_device_mismatch({"action": "back"})
        assert back_res["type"] == "show_form"
        assert back_res["step_id"] == "http_modbus"

        # Choosing 'confirm' creates the entry with selected device_type
        confirm_res = await handler.async_step_confirm_device_mismatch(
            {"action": "confirm"}
        )
        assert confirm_res["type"] == "create_entry"
        assert confirm_res["data"][CONF_DEVICE_TYPE] == DEVICE_TYPE_PPE4


class TestConfigEntryMigration:
    """Tests for V1/V2 -> V3 config entry migration."""

    @pytest.mark.asyncio
    async def test_migrates_v2_http_entry_to_v3(self) -> None:
        """V2 HTTP entry strips backend_type and bumps version to 3."""
        handler = KospelConfigFlowHandler()
        hass = MagicMock()
        entry = MagicMock()
        entry.version = 2
        entry.entry_id = "e-http-v2"
        entry.data = {
            CONF_BACKEND_TYPE: "http",
            CONF_DEVICE_TYPE: DEVICE_TYPE_EKCO_M3,
            CONF_HEATER_IP: "192.168.1.50",
            CONF_DEVICE_ID: 65,
            CONF_SERIAL_NUMBER: "mi01_1",
        }

        assert await handler.async_migrate_entry(hass, entry) is True
        hass.config_entries.async_update_entry.assert_called_once()
        _, kwargs = hass.config_entries.async_update_entry.call_args
        assert kwargs["version"] == 3
        assert CONF_BACKEND_TYPE not in kwargs["data"]
        assert kwargs["data"][CONF_HEATER_IP] == "192.168.1.50"

    @pytest.mark.asyncio
    async def test_migrates_v1_http_entry_to_v3(self) -> None:
        """V1 HTTP entry strips simulation_mode and bumps version to 3."""
        handler = KospelConfigFlowHandler()
        hass = MagicMock()
        entry = MagicMock()
        entry.version = 1
        entry.entry_id = "e-http-v1"
        entry.data = {
            CONF_SIMULATION_MODE: False,
            CONF_HEATER_IP: "192.168.1.50",
            CONF_DEVICE_ID: 65,
        }

        assert await handler.async_migrate_entry(hass, entry) is True
        _, kwargs = hass.config_entries.async_update_entry.call_args
        assert kwargs["version"] == 3
        assert CONF_SIMULATION_MODE not in kwargs["data"]
        assert kwargs["data"][CONF_HEATER_IP] == "192.168.1.50"

    @pytest.mark.asyncio
    async def test_rejects_v2_yaml_entry_migration(self) -> None:
        """Discontinued V2 YAML entry returns False during migration."""
        handler = KospelConfigFlowHandler()
        hass = MagicMock()
        entry = MagicMock()
        entry.version = 2
        entry.entry_id = "e-yaml-v2"
        entry.data = {
            CONF_BACKEND_TYPE: "yaml",
            CONF_DEVICE_TYPE: DEVICE_TYPE_EKCO_M3,
        }

        assert await handler.async_migrate_entry(hass, entry) is False
        hass.config_entries.async_update_entry.assert_not_called()

    @pytest.mark.asyncio
    async def test_rejects_v1_simulation_entry_migration(self) -> None:
        """Discontinued V1 simulation_mode=True entry returns False during migration."""
        handler = KospelConfigFlowHandler()
        hass = MagicMock()
        entry = MagicMock()
        entry.version = 1
        entry.entry_id = "e-sim-v1"
        entry.data = {CONF_SIMULATION_MODE: True}

        assert await handler.async_migrate_entry(hass, entry) is False
        hass.config_entries.async_update_entry.assert_not_called()
