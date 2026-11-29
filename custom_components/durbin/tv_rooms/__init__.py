"""TV rooms: each room's TV, receiver and streamer, and what it can be put on.

A room is described once: the display (the TV), and optionally a receiver
that switches inputs and a streamer that opens apps. Its activities are what a
tap puts it on, either an app on the streamer or a receiver input such as a
games console. Starting an activity turns on what it needs and sets each
device's input; turning the room off leaves a streamer on while another room
that shares it is still on. A dashboard card draws a room's activities and its
volume buttons.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine, Iterable
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from homeassistant.const import (
    ATTR_ENTITY_ID,
    STATE_OFF,
    STATE_STANDBY,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store

from ..const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = f"{DOMAIN}.tv_rooms"
STORAGE_VERSION = 1
MAX_ROOMS = 50
# How long a display has to turn on before its input can be set. TVs that
# wake over the network take a few seconds.
DISPLAY_ON_TIMEOUT = 10
# How long turning a room off waits for it to report off, so that a room that
# shares its streamer and is turned off next sees it as off.
OFF_REPORT_TIMEOUT = 5

MEDIA_PLAYER = "media_player"
ATTR_INPUT_SOURCE = "source"
# A device in any other state counts as on: players report on, idle, playing
# and more once they are awake.
NOT_ON = {STATE_OFF, STATE_STANDBY, STATE_UNAVAILABLE, STATE_UNKNOWN}


@dataclass(slots=True)
class Activity:
    """What a room can be put on: an app on the streamer, or a receiver input."""

    name: str
    icon: str | None = None
    app: str | None = None
    receiver_source: str | None = None
    # How the card lays the button out, in a 12-column grid.
    columns: int = 6
    show_name: bool = True


@dataclass(slots=True)
class VolumeButton:
    """A volume button: set a level, or step down or up."""

    name: str
    icon: str | None = None
    level: float | None = None
    step: str | None = None
    columns: int = 4


@dataclass(slots=True)
class TvRoom:
    """One room. `room` is its ID; `streamer_input` is the receiver input the
    streamer is on. With no receiver, the streamer may be the display itself.
    """

    room: str
    name: str
    display: str
    display_input: str | None = None
    receiver: str | None = None
    streamer: str | None = None
    streamer_input: str | None = None
    activities: list[Activity] = field(default_factory=list)
    volume_entity: str | None = None
    volume_buttons: list[VolumeButton] = field(default_factory=list)
    # An action to run instead of turning the display off, such as a TV's
    # art mode: {"action": "domain.name", "target": {...}, "data": {...}}.
    off_action: dict[str, Any] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TvRoom:
        data = dict(data)
        data["activities"] = [_known(Activity, a) for a in data.get("activities", [])]
        data["volume_buttons"] = [
            _known(VolumeButton, b) for b in data.get("volume_buttons", [])
        ]
        return _known(cls, data)

    def activity(self, name: str) -> Activity | None:
        return next((a for a in self.activities if a.name == name), None)

    def as_attribute(self) -> dict[str, Any]:
        """The room as the sensor shows it to dashboards.

        The off action is left out: cards don't need it, and it can hold any
        action's data.
        """
        attribute = asdict(self)
        del attribute["off_action"]
        attribute["has_off_action"] = self.off_action is not None
        return attribute

    def check(self) -> None:
        """Reject a room whose parts don't fit together."""
        for activity in self.activities:
            if activity.app is not None and self.streamer is None:
                _invalid("app_without_streamer", activity=activity.name)
            if activity.receiver_source is not None and self.receiver is None:
                _invalid("source_without_receiver", activity=activity.name)
        if self.streamer_input is not None and self.receiver is None:
            _invalid("streamer_input_without_receiver")
        if self.volume_buttons and self.volume_entity is None:
            _invalid("volume_buttons_without_entity")
        names = [a.name for a in self.activities]
        if len(names) != len(set(names)):
            _invalid("duplicate_activity")
        # Turning a room off runs its off action, so one of this integration's
        # own actions could call itself.
        if self.off_action and self.off_action["action"].startswith(f"{DOMAIN}."):
            _invalid("off_action_in_integration")


def _known[T](cls: type[T], data: dict[str, Any]) -> T:
    """Build `cls` from the keys it has, so stored data with a key from another
    version doesn't stop the rooms from loading.
    """
    names = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in data.items() if k in names})


def _invalid(key: str, **placeholders: str) -> None:
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _is_on(hass: HomeAssistant, entity_id: str) -> bool:
    state = hass.states.get(entity_id)
    return state is not None and state.state not in NOT_ON


async def _async_errors(
    steps: Iterable[Coroutine[Any, Any, None]],
) -> list[BaseException]:
    """Run `steps` together, and return what they raised.

    Each step gets its chance whatever the others do: one device that fails
    doesn't keep the rest from turning on, off, or to their input.
    """
    results = await asyncio.gather(*steps, return_exceptions=True)
    return [r for r in results if isinstance(r, BaseException)]


def _raise_first(errors: list[BaseException]) -> None:
    for error in errors[1:]:
        _LOGGER.warning("A TV room step also failed: %s", error)
    if errors:
        raise errors[0]


class TvRooms:
    """The rooms, their storage, and starting and stopping their activities."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._rooms: list[TvRoom] = []
        self._listeners: list[Callable[[], None]] = []
        # Actions can run at the same time; each change reads, then writes.
        self._lock = asyncio.Lock()
        # One per streamer: starting and turning off the rooms that share one
        # take turns, so an off doesn't judge the streamer unused while
        # another room is being put on it.
        self._streamer_locks: dict[str, asyncio.Lock] = {}

    @property
    def rooms(self) -> tuple[TvRoom, ...]:
        """The rooms, in the order they were added."""
        return tuple(self._rooms)

    async def async_load(self) -> None:
        """Read the rooms from storage."""
        data = await self._store.async_load() or {}
        self._rooms = [TvRoom.from_dict(r) for r in data.get("rooms", [])]

    async def async_clear(self) -> None:
        """Delete every room, as when the integration is removed."""
        async with self._lock:
            self._rooms = []
            await self._store.async_remove()
            self._notify()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `listener` after every change. Returns the function that stops it."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def async_set(self, room: TvRoom) -> None:
        """Add a room, or replace the one with the same ID where it stands."""
        room.check()
        async with self._lock:
            for index, existing in enumerate(self._rooms):
                if existing.room == room.room:
                    self._rooms[index] = room
                    break
            else:
                if len(self._rooms) >= MAX_ROOMS:
                    _invalid("too_many_rooms", max=str(MAX_ROOMS))
                self._rooms.append(room)
            await self._async_save()

    async def async_remove(self, room_id: str) -> None:
        """Remove a room."""
        async with self._lock:
            self._rooms.remove(self._require(room_id))
            await self._async_save()

    async def async_start(
        self, room_id: str, activity_name: str, context: Context | None = None
    ) -> None:
        """Put the room on an activity.

        Turns on the display, the receiver, and the streamer if the activity
        is an app, then sets the display's input once it is on, the receiver's
        input and the app, at the same time.
        """
        room = self._require(room_id)
        activity = room.activity(activity_name)
        if activity is None:
            _invalid("activity_not_found", room=room_id, activity=activity_name)
        uses_streamer = activity.app is not None
        app_on_display = uses_streamer and room.streamer == room.display

        power = [room.display]
        if room.receiver:
            power.append(room.receiver)
        if uses_streamer and not app_on_display:
            power.append(room.streamer)
        steps = [
            self._async_set_display(
                room, activity.app if app_on_display else None, context
            )
        ]
        source = activity.receiver_source or (
            room.streamer_input if uses_streamer else None
        )
        if room.receiver and source:
            steps.append(self._async_select(room.receiver, source, context))
        if uses_streamer and not app_on_display:
            steps.append(self._async_select(room.streamer, activity.app, context))

        async with self._streamer_lock(room):
            errors = await _async_errors(
                self._async_call("turn_on", [entity_id], context) for entity_id in power
            )
            errors += await _async_errors(steps)
        _raise_first(errors)

    async def async_turn_off(
        self, room_id: str, context: Context | None = None
    ) -> None:
        """Turn the room off.

        The display (or the room's off action instead) and the receiver, then
        the streamer, unless another room that shares it is still on.
        """
        room = self._require(room_id)
        off = [room.receiver] if room.receiver else []
        steps = [
            self._async_call("turn_off", [entity_id], context) for entity_id in off
        ]
        if room.off_action is None:
            steps.insert(0, self._async_call("turn_off", [room.display], context))
        else:
            steps.insert(0, self._async_run(room.off_action, context))
        shared = room.streamer is not None and room.streamer != room.display

        async with self._streamer_lock(room):
            errors = await _async_errors(steps)
            if shared:
                # A display left on by an off action, such as an art mode,
                # keeps reporting on, so only a receiver is waited for then.
                watched = room.receiver or (
                    room.display if room.off_action is None else None
                )
                if watched is not None:
                    await self._async_wait(
                        watched, on=False, seconds=OFF_REPORT_TIMEOUT
                    )
                if not self._streamer_in_use(room):
                    errors += await _async_errors(
                        [self._async_call("turn_off", [room.streamer], context)]
                    )
        _raise_first(errors)

    def _streamer_lock(self, room: TvRoom) -> asyncio.Lock:
        key = room.streamer or f"room:{room.room}"
        return self._streamer_locks.setdefault(key, asyncio.Lock())

    def _streamer_in_use(self, room: TvRoom) -> bool:
        """Whether another room on the same streamer is still on.

        A room counts as on while its receiver is, or its display when it has
        no receiver: those are what a shared streamer is watched through.
        """
        for other in self._rooms:
            if other.room == room.room or other.streamer != room.streamer:
                continue
            if _is_on(self._hass, other.receiver or other.display):
                return True
        return False

    async def _async_set_display(
        self, room: TvRoom, app: str | None, context: Context | None
    ) -> None:
        """Once the display is on, open the app on it, or else set its input
        unless it is already on it. An app is the display's input itself.
        """
        if room.display_input is None and app is None:
            return
        if not await self._async_wait(
            room.display, on=True, seconds=DISPLAY_ON_TIMEOUT
        ):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="display_not_on",
                translation_placeholders={
                    "entity_id": room.display,
                    "seconds": str(DISPLAY_ON_TIMEOUT),
                },
            )
        if app is not None:
            await self._async_select(room.display, app, context)
            return
        state = self._hass.states.get(room.display)
        if state.attributes.get(ATTR_INPUT_SOURCE) != room.display_input:
            await self._async_select(room.display, room.display_input, context)

    async def _async_wait(self, entity_id: str, *, on: bool, seconds: float) -> bool:
        """Wait until the entity is on, or off. Returns whether it got there."""
        if _is_on(self._hass, entity_id) == on:
            return True
        reached = asyncio.Event()

        @callback
        def _changed(event: Event[EventStateChangedData]) -> None:
            if _is_on(self._hass, entity_id) == on:
                reached.set()

        remove = async_track_state_change_event(self._hass, entity_id, _changed)
        try:
            async with asyncio.timeout(seconds):
                await reached.wait()
        except TimeoutError:
            return False
        finally:
            remove()
        return True

    async def _async_select(
        self, entity_id: str, source: str, context: Context | None
    ) -> None:
        await self._async_call("select_source", [entity_id], context, source=source)

    async def _async_call(
        self,
        service: str,
        entity_ids: list[str],
        context: Context | None,
        **data: Any,
    ) -> None:
        await self._hass.services.async_call(
            MEDIA_PLAYER,
            service,
            {ATTR_ENTITY_ID: entity_ids, **data},
            blocking=True,
            context=context,
        )

    async def _async_run(self, action: dict[str, Any], context: Context | None) -> None:
        domain, service = action["action"].split(".", 1)
        await self._hass.services.async_call(
            domain,
            service,
            action.get("data") or {},
            blocking=True,
            context=context,
            target=action.get("target"),
        )

    def _require(self, room_id: str) -> TvRoom:
        room = next((r for r in self._rooms if r.room == room_id), None)
        if room is None:
            _invalid("room_not_found", room=room_id)
        return room

    async def _async_save(self) -> None:
        await self._store.async_save({"rooms": [asdict(r) for r in self._rooms]})
        self._notify()

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()
