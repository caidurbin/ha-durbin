"""Durbin Custom Tools: small Home Assistant tools, one feature per module."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util.hass_dict import HassKey

from .const import ART_DIR, ART_URL, CARDS_FILE, DOMAIN, FRONTEND_URL
from .device_metrics import async_setup_device_metrics
from .music_shortcuts import MusicShortcuts
from .music_shortcuts.services import async_setup_services
from .tv_rooms import TvRooms
from .tv_rooms.services import async_setup_services as async_setup_tv_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]
DATA_MUSIC_SHORTCUTS: HassKey[MusicShortcuts] = HassKey(f"{DOMAIN}_music_shortcuts")
DATA_TV_ROOMS: HassKey[TvRooms] = HassKey(f"{DOMAIN}_tv_rooms")


@dataclass(slots=True)
class DurbinData:
    """What a loaded entry holds."""

    music_shortcuts: MusicShortcuts
    tv_rooms: TvRooms


type DurbinConfigEntry = ConfigEntry[DurbinData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the files the integration serves.

    These are set up once per start, not per entry, so the actions exist (and
    say why they can't run) even while no entry is loaded.
    """
    async_setup_services(hass)
    async_setup_tv_services(hass)

    art_dir = Path(hass.config.path(*ART_DIR))
    # One list for the whole run, not one per entry setup, so that an action
    # still running when the entry reloads saves into the same list.
    music_shortcuts = MusicShortcuts(hass, art_dir)
    await music_shortcuts.async_load()
    hass.data[DATA_MUSIC_SHORTCUTS] = music_shortcuts
    tv_rooms = TvRooms(hass)
    await tv_rooms.async_load()
    hass.data[DATA_TV_ROOMS] = tv_rooms
    # aiohttp refuses to serve a folder that doesn't exist yet.
    await hass.async_add_executor_job(
        lambda: art_dir.mkdir(parents=True, exist_ok=True)
    )
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(FRONTEND_URL, str(Path(__file__).parent / "frontend")),
            StaticPathConfig(ART_URL, str(art_dir)),
        ]
    )
    if "frontend" in hass.config.components:
        # The version in the URL makes browsers fetch the cards again after
        # an update, despite the long cache headers.
        integration = await async_get_integration(hass, DOMAIN)
        add_extra_js_url(hass, f"{FRONTEND_URL}/{CARDS_FILE}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DurbinConfigEntry) -> bool:
    """Set up the integration from its config entry."""
    entry.runtime_data = DurbinData(
        hass.data[DATA_MUSIC_SHORTCUTS], hass.data[DATA_TV_ROOMS]
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(async_setup_device_metrics(hass))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DurbinConfigEntry) -> bool:
    """Unload the config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: DurbinConfigEntry) -> None:
    """Delete the integration's data when it is removed."""
    await hass.data[DATA_MUSIC_SHORTCUTS].async_clear()
    await hass.data[DATA_TV_ROOMS].async_clear()
