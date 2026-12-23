"""Device metrics: which device each entity belongs to, for Prometheus.

Home Assistant's Prometheus exporter labels its metrics with the entity, but
not the entity's device. This adds a metric that maps one to the other, to join
on, to the page the exporter already serves.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import TYPE_CHECKING

from homeassistant.const import EVENT_COMPONENT_LOADED
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.setup import ATTR_COMPONENT

if TYPE_CHECKING:
    from datetime import datetime

    from prometheus_client.core import GaugeMetricFamily

_LOGGER = logging.getLogger(__name__)

EXPORTER = "prometheus"
METRIC = "durbin_entity_device_info"
LABELS = ("entity", "device_id", "device_name", "integration")
# Registry changes come in bursts, such as while integrations start.
REBUILD_DELAY = 1


@callback
def async_setup_device_metrics(hass: HomeAssistant) -> CALLBACK_TYPE:
    """Add the metric to the exporter's page, and return what removes it.

    Without the exporter, this only waits for it. The manifest doesn't name it
    in after_dependencies, because then an exporter that fails to set up would
    keep the whole integration from loading.
    """
    if EXPORTER in hass.config.components:
        return _add_to_exporter(hass)

    undo: CALLBACK_TYPE

    @callback
    def component_loaded(event: Event) -> None:
        nonlocal undo
        if event.data[ATTR_COMPONENT] == EXPORTER:
            undo()
            undo = _add_to_exporter(hass)

    undo = hass.bus.async_listen(EVENT_COMPONENT_LOADED, component_loaded)
    return callback(lambda: undo())


@callback
def _add_to_exporter(hass: HomeAssistant) -> CALLBACK_TYPE:
    # The exporter's own requirement, so it may not be installed without it.
    import prometheus_client

    registry = prometheus_client.REGISTRY
    try:
        collector = DeviceInfoCollector(hass)
        registry.register(collector)
    except Exception:
        # The integration's other features don't need the metric.
        _LOGGER.exception("Could not add the device metrics")
        return callback(lambda: None)
    stop_updates = collector.async_start_updates()

    @callback
    def remove() -> None:
        stop_updates()
        registry.unregister(collector)

    return remove


class DeviceInfoCollector:
    """Give the exporter one row for each enabled entity that has a device."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._cancel_rebuild: CALLBACK_TYPE | None = None
        self._rows = self._build()

    def collect(self) -> Iterator[GaugeMetricFamily]:
        """Return the metric.

        The exporter calls this in a worker thread, where the registries can't
        be read safely. So it only reads the finished rows, which are replaced
        as a whole and never changed.
        """
        from prometheus_client.core import GaugeMetricFamily

        metric = GaugeMetricFamily(
            METRIC, "The device an entity belongs to", labels=LABELS
        )
        for row in self._rows:
            metric.add_metric(row, 1)
        yield metric

    @callback
    def async_start_updates(self) -> CALLBACK_TYPE:
        """Follow the registries, and return what stops that."""
        bus = self._hass.bus
        unsubscribes = [
            bus.async_listen(event, self._schedule_rebuild)
            for event in (
                er.EVENT_ENTITY_REGISTRY_UPDATED,
                dr.EVENT_DEVICE_REGISTRY_UPDATED,
            )
        ]

        @callback
        def stop() -> None:
            for unsubscribe in unsubscribes:
                unsubscribe()
            if self._cancel_rebuild:
                self._cancel_rebuild()
                self._cancel_rebuild = None

        return stop

    @callback
    def _schedule_rebuild(self, _event: Event) -> None:
        # A rebuild already waiting covers this change too. It isn't pushed
        # back, so steady changes can't hold it off.
        if self._cancel_rebuild is None:
            self._cancel_rebuild = async_call_later(
                self._hass, REBUILD_DELAY, self._rebuild
            )

    @callback
    def _rebuild(self, _now: datetime) -> None:
        self._cancel_rebuild = None
        self._rows = self._build()

    @callback
    def _build(self) -> tuple[tuple[str, ...], ...]:
        devices = dr.async_get(self._hass)
        rows = []
        for entity in er.async_get(self._hass).entities.values():
            if entity.disabled_by or entity.device_id is None:
                continue
            if (device := devices.async_get(entity.device_id)) is None:
                continue
            # The registry lets a name through that isn't a string, and one of
            # those would fail the exporter's whole page.
            name = str(device.name_by_user or device.name or "")
            rows.append((entity.entity_id, device.id, name, entity.platform))
        return tuple(rows)
