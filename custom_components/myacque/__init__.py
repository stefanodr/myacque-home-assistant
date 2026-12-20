"""The MyAcque (Acque SpA, my.acque.net) integration."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .api import BridgeClient
from .const import CONF_BRIDGE_TOKEN, CONF_BRIDGE_URL, DOMAIN
from .coordinator import AcqueConfigEntry, AcqueCoordinator
from .views import InvoicePdfView
from .websocket import async_register as async_register_websocket

CARDS_FILE = "myacque-cards.js"
CARDS_URL = "/myacque_static/myacque-cards.js"

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the PDF view, the WebSocket API and the dashboard cards."""
    hass.http.register_view(InvoicePdfView(hass))
    async_register_websocket(hass)
    # The cards (custom:myacque-billing-card, custom:myacque-readings-card) are loaded
    # by the frontend automatically: no dashboard resource has to be added.
    version = (await async_get_integration(hass, DOMAIN)).version
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(Path(__file__).parent / "frontend" / CARDS_FILE), False)]
    )
    add_extra_js_url(hass, f"{CARDS_URL}?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AcqueConfigEntry) -> bool:
    """Set up the integration from a config entry."""
    client = BridgeClient(
        async_get_clientsession(hass),
        entry.data[CONF_BRIDGE_URL],
        entry.data[CONF_BRIDGE_TOKEN],
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
    )
    coordinator = AcqueCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AcqueConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
