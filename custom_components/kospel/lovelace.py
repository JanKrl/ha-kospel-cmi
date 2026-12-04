"""Frontend static path and Lovelace resource registration for Kospel cards."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STATIC_URL_BASE = "/kospel_static"
FRONTEND_CARDS: tuple[str, ...] = (
    "kospel-program-card.js",
    "kospel-weekday-card.js",
)


def _get_lovelace_resources(hass: HomeAssistant) -> Any | None:
    """Return the Lovelace resource collection if available."""
    lovelace = hass.data.get("lovelace")
    if lovelace is None:
        return None
    if hasattr(lovelace, "resources"):
        return lovelace.resources
    if isinstance(lovelace, dict):
        return lovelace.get("resources")
    return None


async def _async_sync_lovelace_resources(
    hass: HomeAssistant, card_urls: dict[str, str]
) -> bool:
    """Register or update versioned card URLs in Lovelace storage resources.

    Returns True if storage resources were synced, False if unavailable (e.g. YAML mode).
    """
    resources = _get_lovelace_resources(hass)
    if resources is None or not (
        hasattr(resources, "async_items") and hasattr(resources, "async_create_item")
    ):
        return False

    if not getattr(resources, "loaded", True):
        await resources.async_load()
        resources.loaded = True

    existing_by_base: dict[str, list[dict[str, Any]]] = {
        base_url: [] for base_url in card_urls
    }
    for item in list(resources.async_items() or []):
        if not isinstance(item, dict):
            continue
        raw_url = str(item.get("url", ""))
        base_path = raw_url.split("?", 1)[0]
        if base_path in existing_by_base:
            existing_by_base[base_path].append(item)

    for base_url, versioned_url in card_urls.items():
        matches = existing_by_base[base_url]
        if not matches:
            await resources.async_create_item(
                {"res_type": "module", "url": versioned_url}
            )
            _LOGGER.debug("Registered Lovelace resource: %s", versioned_url)
            continue

        primary = matches[0]
        if primary.get("url") != versioned_url or primary.get("type") != "module":
            await resources.async_update_item(
                primary["id"],
                {"res_type": "module", "url": versioned_url},
            )
            _LOGGER.debug("Updated Lovelace resource: %s", versioned_url)

        if hasattr(resources, "async_delete_item"):
            for duplicate in matches[1:]:
                if dup_id := duplicate.get("id"):
                    await resources.async_delete_item(dup_id)

    return True


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Serve bundled custom cards and register them in Lovelace & frontend."""
    frontend_dir = Path(__file__).resolve().parent / "frontend"
    if not frontend_dir.is_dir():
        return

    domain_data = hass.data.setdefault(DOMAIN, {})

    try:
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.loader import async_get_integration

        if not domain_data.get("_static_registered"):
            try:
                await hass.http.async_register_static_paths(
                    [
                        StaticPathConfig(
                            url_path=STATIC_URL_BASE,
                            path=str(frontend_dir),
                            cache_headers=False,
                        )
                    ]
                )
            except RuntimeError:
                _LOGGER.debug("Static path %s already registered", STATIC_URL_BASE)
            domain_data["_static_registered"] = True

        try:
            integration = await async_get_integration(hass, DOMAIN)
            version = str(integration.version or "0.0.0")
        except Exception:
            version = "0.0.0"

        card_urls = {
            f"{STATIC_URL_BASE}/{card}": f"{STATIC_URL_BASE}/{card}?v={version}"
            for card in FRONTEND_CARDS
        }

        synced_storage = False
        try:
            synced_storage = await _async_sync_lovelace_resources(hass, card_urls)
        except Exception as res_err:
            _LOGGER.warning(
                "Failed to sync Kospel Lovelace storage resources: %s", res_err
            )

        # Only fall back to add_extra_js_url when Lovelace resources are NOT in storage mode
        # (e.g. YAML resource mode). In HA 2026.x, extra_modules in index.html can execute
        # before app.js installs CustomElementRegistryPolyfill on mobile CPUs, wiping out
        # early customElements.define() calls and preventing lovelace/resources re-evaluation.
        if not synced_storage and not domain_data.get("_extra_js_registered"):
            for versioned_url in card_urls.values():
                add_extra_js_url(hass, versioned_url)
            domain_data["_extra_js_registered"] = True
    except Exception as err:
        _LOGGER.warning("Failed to register Kospel frontend custom cards: %s", err)
