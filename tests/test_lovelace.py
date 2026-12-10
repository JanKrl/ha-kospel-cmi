"""Tests for Kospel frontend & Lovelace resource registration."""

import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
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
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.config_validation",
    "homeassistant.helpers.device_registry",
    "homeassistant.helpers.entity_registry",
    "homeassistant.helpers.entity",
    "homeassistant.helpers.typing",
    "homeassistant.helpers.update_coordinator",
):
    sys.modules.setdefault(_mod, MagicMock())

sys.modules.setdefault(
    "homeassistant.exceptions",
    SimpleNamespace(
        HomeAssistantError=Exception,
        ConfigEntryNotReady=Exception,
        ConfigEntryError=Exception,
    ),
)

from custom_components.kospel.const import DOMAIN
from custom_components.kospel.lovelace import STATIC_URL_BASE, async_setup_frontend


class _FakeResourceStorageCollection:
    """Mimics Home Assistant's ResourceStorageCollection (async_items + loaded)."""

    def __init__(self, initial_items=None):
        self.loaded = False
        self._items = list(initial_items or [])
        self.load_calls = 0
        self.created = []
        self.updated = []
        self.deleted = []

    async def async_load(self):
        self.load_calls += 1
        self.loaded = True

    def async_items(self):
        if not self.loaded:
            raise AssertionError("async_items() called before async_load()!")
        return list(self._items)

    async def async_create_item(self, data):
        item = {"id": f"id-{len(self._items) + 1}", "type": data["res_type"], "url": data["url"]}
        self._items.append(item)
        self.created.append(data)
        return item

    async def async_update_item(self, item_id, data):
        for item in self._items:
            if item["id"] == item_id:
                item["type"] = data["res_type"]
                item["url"] = data["url"]
        self.updated.append((item_id, data))

    async def async_delete_item(self, item_id):
        self._items = [i for i in self._items if i["id"] != item_id]
        self.deleted.append(item_id)


@pytest.fixture
def frontend_mocks(monkeypatch):
    """Install fake homeassistant.components.frontend/http/loader modules."""
    add_extra_js_url = MagicMock()

    class StaticPathConfig:
        def __init__(self, url_path, path, cache_headers=True):
            self.url_path = url_path
            self.path = path
            self.cache_headers = cache_headers

    async_get_integration = AsyncMock(
        return_value=SimpleNamespace(version="1.6.0")
    )

    monkeypatch.setitem(
        sys.modules,
        "homeassistant.components.frontend",
        SimpleNamespace(add_extra_js_url=add_extra_js_url),
    )
    monkeypatch.setitem(
        sys.modules,
        "homeassistant.components.http",
        SimpleNamespace(StaticPathConfig=StaticPathConfig),
    )
    monkeypatch.setitem(
        sys.modules,
        "homeassistant.loader",
        SimpleNamespace(async_get_integration=async_get_integration),
    )
    return SimpleNamespace(
        add_extra_js_url=add_extra_js_url,
        async_get_integration=async_get_integration,
    )


@pytest.mark.asyncio
async def test_async_setup_frontend_creates_storage_resources(frontend_mocks):
    """Ensure unloaded ResourceStorageCollection is loaded and versioned cards are created."""
    resources = _FakeResourceStorageCollection()
    hass = MagicMock()
    hass.data = {
        DOMAIN: {},
        "lovelace": SimpleNamespace(resource_mode="storage", resources=resources),
    }
    hass.http.async_register_static_paths = AsyncMock()

    await async_setup_frontend(hass)

    assert resources.load_calls == 1
    assert resources.loaded is True
    assert len(resources.created) == 2
    assert resources.created == [
        {"res_type": "module", "url": f"{STATIC_URL_BASE}/kospel-program-card.js?v=1.6.0"},
        {"res_type": "module", "url": f"{STATIC_URL_BASE}/kospel-weekday-card.js?v=1.6.0"},
    ]
    assert frontend_mocks.add_extra_js_url.call_count == 0
    hass.http.async_register_static_paths.assert_awaited_once()
    static_cfg = hass.http.async_register_static_paths.call_args[0][0][0]
    assert static_cfg.url_path == STATIC_URL_BASE
    assert static_cfg.cache_headers is False


@pytest.mark.asyncio
async def test_async_setup_frontend_updates_stale_version_and_deduplicates(frontend_mocks):
    """Ensure existing stale ?v=1.4.0 entries are updated to ?v=1.6.0 and duplicates removed."""
    resources = _FakeResourceStorageCollection(
        initial_items=[
            {"id": "prog-old", "type": "module", "url": f"{STATIC_URL_BASE}/kospel-program-card.js?v=1.4.0"},
            {"id": "prog-dup", "type": "module", "url": f"{STATIC_URL_BASE}/kospel-program-card.js"},
            {"id": "week-ok", "type": "module", "url": f"{STATIC_URL_BASE}/kospel-weekday-card.js?v=1.6.0"},
            {"id": "other-card", "type": "module", "url": "/hacsfiles/mushroom/mushroom.js"},
        ]
    )
    hass = MagicMock()
    hass.data = {
        DOMAIN: {},
        "lovelace": SimpleNamespace(resource_mode="storage", resources=resources),
    }
    hass.http.async_register_static_paths = AsyncMock()

    await async_setup_frontend(hass)

    assert resources.created == []
    assert resources.updated == [
        (
            "prog-old",
            {"res_type": "module", "url": f"{STATIC_URL_BASE}/kospel-program-card.js?v=1.6.0"},
        )
    ]
    assert resources.deleted == ["prog-dup"]
    assert len(resources.async_items()) == 3


@pytest.mark.asyncio
async def test_async_setup_frontend_idempotent_across_reloads(frontend_mocks):
    """Calling async_setup_frontend twice does not re-register static paths or duplicate resources."""
    resources = _FakeResourceStorageCollection()
    hass = MagicMock()
    hass.data = {
        DOMAIN: {},
        "lovelace": SimpleNamespace(resource_mode="storage", resources=resources),
    }
    hass.http.async_register_static_paths = AsyncMock()

    await async_setup_frontend(hass)
    await async_setup_frontend(hass)

    hass.http.async_register_static_paths.assert_awaited_once()
    assert frontend_mocks.add_extra_js_url.call_count == 0
    assert len(resources.async_items()) == 2


@pytest.mark.asyncio
async def test_async_setup_frontend_yaml_mode_falls_back_to_extra_js(frontend_mocks):
    """When Lovelace uses YAML resources (no async_create_item), fall back to add_extra_js_url."""
    yaml_resources = SimpleNamespace(loaded=True, async_items=lambda: [])
    hass = MagicMock()
    hass.data = {
        DOMAIN: {},
        "lovelace": SimpleNamespace(resource_mode="yaml", resources=yaml_resources),
    }
    hass.http.async_register_static_paths = AsyncMock()

    await async_setup_frontend(hass)

    assert frontend_mocks.add_extra_js_url.call_count == 2


@pytest.mark.asyncio
async def test_async_setup_frontend_handles_duplicate_route_runtime_error(frontend_mocks):
    """If static route was already registered, RuntimeError is caught and resources still sync."""
    resources = _FakeResourceStorageCollection()
    hass = MagicMock()
    hass.data = {
        DOMAIN: {},
        "lovelace": SimpleNamespace(resource_mode="storage", resources=resources),
    }
    hass.http.async_register_static_paths = AsyncMock(side_effect=RuntimeError("Duplicate route"))

    await async_setup_frontend(hass)

    assert len(resources.created) == 2
