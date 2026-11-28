"""Sensors: one per feature that dashboards read."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DurbinConfigEntry
from .const import DOMAIN, NAME
from .music_shortcuts import MusicShortcuts


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DurbinConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(
        [MusicShortcutsSensor(entry, entry.runtime_data.music_shortcuts)]
    )


class MusicShortcutsSensor(SensorEntity):
    """The music shortcuts, in order, for dashboard cards to draw.

    The state is how many there are; the list is in the `shortcuts` attribute.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "music_shortcuts"
    _attr_should_poll = False
    # The list changes rarely and the recorder would store all of it each time.
    _unrecorded_attributes = frozenset({"shortcuts"})

    def __init__(
        self, entry: DurbinConfigEntry, music_shortcuts: MusicShortcuts
    ) -> None:
        self._music_shortcuts = music_shortcuts
        self._attr_unique_id = f"{entry.entry_id}_music_shortcuts"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Update the state after every change to the list."""
        self.async_on_remove(
            self._music_shortcuts.async_add_listener(self.async_write_ha_state)
        )

    @property
    def native_value(self) -> int:
        return len(self._music_shortcuts.items)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"shortcuts": [i.as_attribute() for i in self._music_shortcuts.items]}
