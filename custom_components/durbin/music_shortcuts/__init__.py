"""Music shortcuts: an ordered list of albums and playlists to play in one tap.

The list is the integration's own data, kept in Home Assistant's storage. A
dashboard card draws it as a grid of tiles, and each dashboard says what a tap
runs. Artwork is downloaded once, when a shortcut is added, and served by the
integration.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.storage import Store

from ..const import ART_URL, DOMAIN
from .art import async_fetch_art, remove_all_art, remove_art, remove_unused_art

STORAGE_KEY = f"{DOMAIN}.music_shortcuts"
STORAGE_VERSION = 1
# Every change sends the whole list to every open dashboard, and each tile
# can bring up to 5 MB of art.
MAX_SHORTCUTS = 100


@dataclass(slots=True)
class MusicShortcut:
    """One shortcut. `art` is a file name in the art folder, or None."""

    media_id: str
    name: str
    subtitle: str = ""
    shuffle: bool = False
    art: str | None = None

    @property
    def kind(self) -> str:
        """The media kind in the ID, such as "album" in `provider://album/1`."""
        _, _, rest = self.media_id.partition("://")
        return rest.split("/", 1)[0]

    def as_attribute(self) -> dict[str, Any]:
        """The shortcut as the sensor shows it to dashboards."""
        return {
            "media_id": self.media_id,
            "name": self.name,
            "subtitle": self.subtitle,
            "kind": self.kind,
            "shuffle": self.shuffle,
            "art_url": f"{ART_URL}/{self.art}" if self.art else None,
        }


class MusicShortcuts:
    """The ordered list, its storage and its artwork."""

    def __init__(self, hass: HomeAssistant, art_dir: Path) -> None:
        self._hass = hass
        self._art_dir = art_dir
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._items: list[MusicShortcut] = []
        self._listeners: list[Callable[[], None]] = []
        # Actions can run at the same time; each change reads, then writes.
        self._lock = asyncio.Lock()

    @property
    def items(self) -> tuple[MusicShortcut, ...]:
        """The shortcuts, in order."""
        return tuple(self._items)

    async def async_load(self) -> None:
        """Read the list from storage, and delete art that nothing uses."""
        data = await self._store.async_load() or {}
        self._items = [MusicShortcut(**item) for item in data.get("shortcuts", [])]
        used = {i.art for i in self._items if i.art}
        await self._hass.async_add_executor_job(remove_unused_art, self._art_dir, used)

    async def async_clear(self) -> None:
        """Delete the list and all art, as when the integration is removed."""
        async with self._lock:
            self._items = []
            await self._store.async_remove()
            await self._hass.async_add_executor_job(remove_all_art, self._art_dir)
            self._notify()

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `listener` after every change. Returns the function that stops it."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def async_add(
        self,
        media_id: str,
        name: str,
        subtitle: str,
        shuffle: bool,
        art_url: str | None,
        position: int | None,
    ) -> None:
        """Add a shortcut at `position`, or at the end."""
        async with self._lock:
            if self._find(media_id) is not None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="shortcut_exists",
                    translation_placeholders={"media_id": media_id},
                )
            if len(self._items) >= MAX_SHORTCUTS:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="too_many_shortcuts",
                    translation_placeholders={"max": str(MAX_SHORTCUTS)},
                )
            art = await self._async_fetch(art_url) if art_url else None
            item = MusicShortcut(media_id, name, subtitle, shuffle, art)
            index = len(self._items) if position is None else position
            self._items.insert(min(index, len(self._items)), item)
            await self._async_save()

    async def async_update(self, media_id: str, changes: dict[str, Any]) -> None:
        """Change a shortcut's name, subtitle, shuffle or art."""
        async with self._lock:
            item = self._require(media_id)
            old_art = item.art
            if (art_url := changes.get("art_url")) is not None:
                item.art = await self._async_fetch(art_url)
            for key in ("name", "subtitle", "shuffle"):
                if key in changes:
                    setattr(item, key, changes[key])
            await self._async_save()
            if old_art != item.art:
                await self._async_remove_unused_art(old_art)

    async def async_remove(self, media_id: str) -> None:
        """Remove a shortcut, and its art if no other shortcut uses it."""
        async with self._lock:
            item = self._require(media_id)
            self._items.remove(item)
            await self._async_save()
            await self._async_remove_unused_art(item.art)

    async def async_move(self, media_id: str, position: int) -> None:
        """Move a shortcut to `position`, counted from 0."""
        async with self._lock:
            item = self._require(media_id)
            self._items.remove(item)
            self._items.insert(min(position, len(self._items)), item)
            await self._async_save()

    def _find(self, media_id: str) -> MusicShortcut | None:
        return next((i for i in self._items if i.media_id == media_id), None)

    def _require(self, media_id: str) -> MusicShortcut:
        if (item := self._find(media_id)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="shortcut_not_found",
                translation_placeholders={"media_id": media_id},
            )
        return item

    async def _async_fetch(self, art_url: str) -> str:
        return await async_fetch_art(self._hass, art_url, self._art_dir)

    async def _async_remove_unused_art(self, art: str | None) -> None:
        if art and all(i.art != art for i in self._items):
            await self._hass.async_add_executor_job(remove_art, self._art_dir, art)

    async def _async_save(self) -> None:
        await self._store.async_save({"shortcuts": [asdict(i) for i in self._items]})
        self._notify()

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()
