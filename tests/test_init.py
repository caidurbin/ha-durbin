"""Tests for setting up and unloading the integration."""

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.durbin.const import DOMAIN, NAME


async def test_setup_and_unload(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_cards_load_on_every_dashboard(hass: HomeAssistant) -> None:
    hass.config.components.add("frontend")
    with patch("custom_components.durbin.add_extra_js_url") as add_url:
        assert await async_setup_component(hass, DOMAIN, {})
    add_url.assert_called_once()
    url = add_url.call_args.args[1]
    assert url.startswith("/durbin/frontend/durbin-cards.js?v=")


async def test_cards_file_is_served(hass: HomeAssistant, hass_client) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client()
    resp = await client.get("/durbin/frontend/durbin-cards.js")
    assert resp.status == 200
    text = await resp.text()
    assert "durbin-music-shortcuts-card" in text
    assert "durbin-music-controls-card" in text
