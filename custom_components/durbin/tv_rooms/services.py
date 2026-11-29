"""Actions for the TV rooms.

Anyone may start an activity or turn a room off; only admins may change the
rooms.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import probatio
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from ..const import DOMAIN
from ..runtime import loaded_data
from . import MEDIA_PLAYER, TvRoom

if TYPE_CHECKING:
    from . import TvRooms

SERVICE_SET = "set_tv_room"
SERVICE_REMOVE = "remove_tv_room"
SERVICE_START = "start_tv_activity"
SERVICE_TURN_OFF = "turn_off_tv_room"

ATTR_ROOM = "room"
ATTR_ACTIVITY = "activity"

_ROOM_ID = probatio.All(
    cv.string, probatio.Length(min=1, max=64), probatio.Match(r"^[a-z0-9_]+$")
)
_TEXT = probatio.All(cv.string, probatio.Length(min=1, max=200))
_PLAYER = cv.entity_domain(MEDIA_PLAYER)
_COLUMNS = probatio.All(probatio.Coerce(int), probatio.Range(min=1, max=12))


def _one_of(*keys: str):
    """Exactly one of `keys` must be given."""

    def validate(value: dict) -> dict:
        if sum(value.get(k) is not None for k in keys) != 1:
            raise probatio.Invalid(f"give exactly one of {', '.join(keys)}")
        return value

    return validate


ACTIVITY_SCHEMA = probatio.All(
    probatio.Schema(
        {
            probatio.Required("name"): _TEXT,
            probatio.Optional("icon"): cv.icon,
            probatio.Optional("app"): _TEXT,
            probatio.Optional("receiver_source"): _TEXT,
            probatio.Optional("columns", default=6): _COLUMNS,
            probatio.Optional("show_name", default=True): cv.boolean,
        }
    ),
    _one_of("app", "receiver_source"),
)
VOLUME_BUTTON_SCHEMA = probatio.All(
    probatio.Schema(
        {
            probatio.Required("name"): _TEXT,
            probatio.Optional("icon"): cv.icon,
            probatio.Optional("level"): probatio.All(
                probatio.Coerce(float), probatio.Range(min=0, max=1)
            ),
            probatio.Optional("step"): probatio.In(["down", "up"]),
            probatio.Optional("columns", default=4): _COLUMNS,
        }
    ),
    _one_of("level", "step"),
)
OFF_ACTION_SCHEMA = probatio.Schema(
    {
        probatio.Required("action"): cv.service,
        probatio.Optional("target"): probatio.Schema(cv.TARGET_SERVICE_FIELDS),
        probatio.Optional("data"): dict,
    }
)

SET_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_ROOM): _ROOM_ID,
        probatio.Required("name"): _TEXT,
        probatio.Required("display"): _PLAYER,
        probatio.Optional("display_input"): _TEXT,
        probatio.Optional("receiver"): _PLAYER,
        probatio.Optional("streamer"): _PLAYER,
        probatio.Optional("streamer_input"): _TEXT,
        probatio.Required("activities"): probatio.All(
            [ACTIVITY_SCHEMA], probatio.Length(min=1, max=30)
        ),
        probatio.Optional("volume_entity"): _PLAYER,
        probatio.Optional("volume_buttons", default=[]): probatio.All(
            [VOLUME_BUTTON_SCHEMA], probatio.Length(max=10)
        ),
        probatio.Optional("off_action"): OFF_ACTION_SCHEMA,
    }
)
REMOVE_SCHEMA = probatio.Schema({probatio.Required(ATTR_ROOM): _ROOM_ID})
TURN_OFF_SCHEMA = REMOVE_SCHEMA
START_SCHEMA = probatio.Schema(
    {probatio.Required(ATTR_ROOM): _ROOM_ID, probatio.Required(ATTR_ACTIVITY): _TEXT}
)


def _manager(hass: HomeAssistant) -> TvRooms:
    return loaded_data(hass).tv_rooms


async def _async_set(call: ServiceCall) -> None:
    await _manager(call.hass).async_set(TvRoom.from_dict(dict(call.data)))


async def _async_remove(call: ServiceCall) -> None:
    await _manager(call.hass).async_remove(call.data[ATTR_ROOM])


async def _async_start(call: ServiceCall) -> None:
    await _manager(call.hass).async_start(
        call.data[ATTR_ROOM], call.data[ATTR_ACTIVITY], call.context
    )


async def _async_turn_off(call: ServiceCall) -> None:
    await _manager(call.hass).async_turn_off(call.data[ATTR_ROOM], call.context)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    for service, handler, schema in (
        (SERVICE_SET, _async_set, SET_SCHEMA),
        (SERVICE_REMOVE, _async_remove, REMOVE_SCHEMA),
    ):
        async_register_admin_service(hass, DOMAIN, service, handler, schema)
    for service, handler, schema in (
        (SERVICE_START, _async_start, START_SCHEMA),
        (SERVICE_TURN_OFF, _async_turn_off, TURN_OFF_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, service, handler, schema)
