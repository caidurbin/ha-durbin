"""Actions that change the music shortcuts. Only admins may run them."""

from __future__ import annotations

from typing import TYPE_CHECKING

import probatio
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from ..const import DOMAIN

if TYPE_CHECKING:
    from . import MusicShortcuts

SERVICE_ADD = "add_music_shortcut"
SERVICE_UPDATE = "update_music_shortcut"
SERVICE_REMOVE = "remove_music_shortcut"
SERVICE_MOVE = "move_music_shortcut"

ATTR_MEDIA_ID = "media_id"
ATTR_NAME = "name"
ATTR_SUBTITLE = "subtitle"
ATTR_SHUFFLE = "shuffle"
ATTR_ART_URL = "art_url"
ATTR_POSITION = "position"

_MEDIA_ID = probatio.All(
    cv.string, probatio.Length(min=1, max=255), probatio.Match(r"^\S+$")
)
_NAME = probatio.All(cv.string, probatio.Length(min=1, max=200))
_SUBTITLE = probatio.All(cv.string, probatio.Length(max=200))
_ART_URL = probatio.All(cv.url, probatio.Length(max=2048))
_POSITION = probatio.All(cv.positive_int, probatio.Range(max=1000))

ADD_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_MEDIA_ID): _MEDIA_ID,
        probatio.Required(ATTR_NAME): _NAME,
        probatio.Optional(ATTR_SUBTITLE, default=""): _SUBTITLE,
        probatio.Optional(ATTR_SHUFFLE, default=False): cv.boolean,
        probatio.Optional(ATTR_ART_URL): _ART_URL,
        probatio.Optional(ATTR_POSITION): _POSITION,
    }
)
UPDATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_MEDIA_ID): _MEDIA_ID,
        probatio.Optional(ATTR_NAME): _NAME,
        probatio.Optional(ATTR_SUBTITLE): _SUBTITLE,
        probatio.Optional(ATTR_SHUFFLE): cv.boolean,
        probatio.Optional(ATTR_ART_URL): _ART_URL,
    }
)
REMOVE_SCHEMA = probatio.Schema({probatio.Required(ATTR_MEDIA_ID): _MEDIA_ID})
MOVE_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_MEDIA_ID): _MEDIA_ID,
        probatio.Required(ATTR_POSITION): _POSITION,
    }
)


def _manager(hass: HomeAssistant) -> MusicShortcuts:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_loaded"
        )
    return entries[0].runtime_data.music_shortcuts


async def _async_add(call: ServiceCall) -> None:
    data = call.data
    await _manager(call.hass).async_add(
        data[ATTR_MEDIA_ID],
        data[ATTR_NAME],
        data[ATTR_SUBTITLE],
        data[ATTR_SHUFFLE],
        data.get(ATTR_ART_URL),
        data.get(ATTR_POSITION),
    )


async def _async_update(call: ServiceCall) -> None:
    changes = {k: v for k, v in call.data.items() if k != ATTR_MEDIA_ID}
    await _manager(call.hass).async_update(call.data[ATTR_MEDIA_ID], changes)


async def _async_remove(call: ServiceCall) -> None:
    await _manager(call.hass).async_remove(call.data[ATTR_MEDIA_ID])


async def _async_move(call: ServiceCall) -> None:
    await _manager(call.hass).async_move(
        call.data[ATTR_MEDIA_ID], call.data[ATTR_POSITION]
    )


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    for service, handler, schema in (
        (SERVICE_ADD, _async_add, ADD_SCHEMA),
        (SERVICE_UPDATE, _async_update, UPDATE_SCHEMA),
        (SERVICE_REMOVE, _async_remove, REMOVE_SCHEMA),
        (SERVICE_MOVE, _async_move, MOVE_SCHEMA),
    ):
        async_register_admin_service(hass, DOMAIN, service, handler, schema)
