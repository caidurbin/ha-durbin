"""Tests for the device metrics, on the page Home Assistant's exporter serves."""

import asyncio
import re
from datetime import timedelta
from unittest.mock import patch

import prometheus_client
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import (
    async_set_domains_to_be_loaded,
    async_setup_component,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.durbin.const import DOMAIN, NAME
from custom_components.durbin.device_metrics import (
    METRIC,
    REBUILD_DELAY,
    DeviceInfoCollector,
)


@pytest.fixture(autouse=True)
def metrics_registry():
    """Give each test its own metrics: the exporter's are global."""
    registry = prometheus_client.CollectorRegistry(auto_describe=True)
    with patch.object(prometheus_client, "REGISTRY", registry):
        yield registry


@pytest.fixture
async def exporter(hass: HomeAssistant) -> None:
    assert await async_setup_component(hass, "prometheus", {"prometheus": {}})


@pytest.fixture
def camera(hass: HomeAssistant) -> dr.DeviceEntry:
    """A made-up camera, with two entities."""
    source = MockConfigEntry(domain="example")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={("example", "camera")},
        name="Example camera",
    )
    for domain, key in (("camera", "video"), ("binary_sensor", "motion")):
        er.async_get(hass).async_get_or_create(
            domain,
            "example",
            key,
            suggested_object_id=f"example_{key}",
            device_id=device.id,
            config_entry=source,
        )
    return device


async def _scrape(hass: HomeAssistant, hass_client) -> str:
    response = await (await hass_client()).get("/api/prometheus")
    assert response.status == 200
    return await response.text()


def _rows(page: str) -> dict[str, dict[str, str]]:
    """The metric's labels, by entity, without the integration's own entities."""
    rows = {}
    for line in page.splitlines():
        if not line.startswith(f"{METRIC}{{"):
            continue
        assert line.endswith("} 1.0")
        labels = dict(re.findall(r'(\w+)="((?:[^"\\]|\\.)*)"', line))
        entity = labels.pop("entity")
        assert entity not in rows
        if labels["integration"] != DOMAIN:
            rows[entity] = labels
    return rows


async def _let_rebuild(hass: HomeAssistant) -> None:
    await hass.async_block_till_done()
    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=REBUILD_DELAY + 1)
    )
    await hass.async_block_till_done()


async def test_entities_are_listed_with_their_device(
    hass: HomeAssistant, hass_client, exporter, camera, entry, caplog
) -> None:
    labels = {
        "device_id": camera.id,
        "device_name": "Example camera",
        "integration": "example",
    }
    assert _rows(await _scrape(hass, hass_client)) == {
        "camera.example_video": labels,
        "binary_sensor.example_motion": labels,
    }
    # Home Assistant reports deprecated use of its registries in the log, and
    # each report is slow enough to matter when there is one for every entity.
    assert not [
        record
        for record in caplog.get_records("setup")
        if "Detected that custom integration" in record.getMessage()
    ]


async def test_entity_label_joins_with_the_exporters_own_metric(
    hass: HomeAssistant, hass_client, exporter, camera, entry
) -> None:
    hass.states.async_set("camera.example_video", "unavailable")
    await hass.async_block_till_done()

    page = await _scrape(hass, hass_client)

    (available,) = [
        line
        for line in page.splitlines()
        if line.startswith("homeassistant_entity_available{")
        and "camera.example_video" in line
    ]
    assert 'entity="camera.example_video"' in available
    assert available.endswith(" 0.0")
    assert "camera.example_video" in _rows(page)


async def test_device_and_entity_renames_show(
    hass: HomeAssistant, hass_client, exporter, camera, entry
) -> None:
    dr.async_get(hass).async_update_device(camera.id, name_by_user='The "new" one')
    er.async_get(hass).async_update_entity(
        "camera.example_video", new_entity_id="camera.renamed"
    )
    await _let_rebuild(hass)

    rows = _rows(await _scrape(hass, hass_client))
    assert set(rows) == {"camera.renamed", "binary_sensor.example_motion"}
    assert rows["camera.renamed"]["device_name"] == r"The \"new\" one"


async def test_disabled_and_removed_entities_go(
    hass: HomeAssistant, hass_client, exporter, camera, entry
) -> None:
    entities = er.async_get(hass)
    entities.async_update_entity(
        "camera.example_video", disabled_by=er.RegistryEntryDisabler.USER
    )
    await _let_rebuild(hass)
    assert set(_rows(await _scrape(hass, hass_client))) == {
        "binary_sensor.example_motion"
    }

    entities.async_remove("binary_sensor.example_motion")
    await _let_rebuild(hass)
    assert _rows(await _scrape(hass, hass_client)) == {}


async def test_entities_without_a_device_are_left_out(
    hass: HomeAssistant, hass_client, exporter, entry
) -> None:
    er.async_get(hass).async_get_or_create("sensor", "example", "alone")
    await _let_rebuild(hass)
    assert _rows(await _scrape(hass, hass_client)) == {}


async def test_steady_changes_do_not_hold_off_the_update(
    hass: HomeAssistant, hass_client, exporter, camera, entry, freezer
) -> None:
    devices = dr.async_get(hass)
    for step in range(4):
        devices.async_update_device(camera.id, name_by_user=f"Name {step}")
        await hass.async_block_till_done()
        # async_fire_time_changed adds half a second of its own.
        freezer.tick(REBUILD_DELAY * 0.4)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    rows = _rows(await _scrape(hass, hass_client))
    assert rows["camera.example_video"]["device_name"] != "Example camera"


async def test_reload_and_unload(
    hass: HomeAssistant, hass_client, exporter, camera, entry
) -> None:
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(_rows(await _scrape(hass, hass_client))) == 2

    # A change still waiting to be shown must not outlive the entry.
    dr.async_get(hass).async_update_device(camera.id, name_by_user="Late")
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert METRIC not in await _scrape(hass, hass_client)


async def test_without_the_exporter(
    hass: HomeAssistant, metrics_registry, camera
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert METRIC.encode() not in prometheus_client.generate_latest(metrics_registry)


async def test_exporter_that_loads_later(
    hass: HomeAssistant, hass_client, camera, entry
) -> None:
    assert await async_setup_component(hass, "prometheus", {"prometheus": {}})
    await hass.async_block_till_done()
    assert len(_rows(await _scrape(hass, hass_client))) == 2

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert METRIC not in await _scrape(hass, hass_client)


async def test_exporter_that_loads_after_an_unload(
    hass: HomeAssistant, hass_client, camera, entry
) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert await async_setup_component(hass, "prometheus", {"prometheus": {}})
    await hass.async_block_till_done()
    assert METRIC not in await _scrape(hass, hass_client)


async def test_broken_exporter_does_not_stop_the_integration(
    hass: HomeAssistant,
) -> None:
    config = {"prometheus": {"requires_auth": "not a boolean"}}
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    # As at startup, where an integration waits for the ones it depends on.
    async_set_domains_to_be_loaded(hass, {"prometheus", DOMAIN})
    results = await asyncio.gather(
        async_setup_component(hass, DOMAIN, config),
        async_setup_component(hass, "prometheus", config),
    )
    await hass.async_block_till_done()
    assert results == [True, False]
    assert entry.state is ConfigEntryState.LOADED


async def test_rows_are_built_once_per_burst_and_never_by_a_scrape(
    hass: HomeAssistant, hass_client, exporter, camera, entry
) -> None:
    await _let_rebuild(hass)
    with patch.object(
        DeviceInfoCollector, "_build", autospec=True, return_value=()
    ) as build:
        await _scrape(hass, hass_client)
        build.assert_not_called()

        for step in range(3):
            dr.async_get(hass).async_update_device(camera.id, name_by_user=f"N{step}")
        await _let_rebuild(hass)
        build.assert_called_once()


@pytest.mark.parametrize(("name", "label"), [(None, ""), (123, "123")])
async def test_odd_device_names_do_not_break_the_page(
    hass: HomeAssistant, hass_client, exporter, camera, entry, name, label
) -> None:
    dr.async_get(hass).async_update_device(camera.id, name=name)
    await _let_rebuild(hass)
    rows = _rows(await _scrape(hass, hass_client))
    assert rows["camera.example_video"]["device_name"] == label


@pytest.mark.parametrize("exporter_first", [True, False])
async def test_metric_that_cannot_be_added_does_not_stop_the_integration(
    hass: HomeAssistant, caplog, exporter_first
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title=NAME)
    entry.add_to_hass(hass)
    order = ["prometheus", DOMAIN] if exporter_first else [DOMAIN, "prometheus"]
    with patch.object(DeviceInfoCollector, "_build", side_effect=ValueError):
        for domain in order:
            assert await async_setup_component(hass, domain, {domain: {}})
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert caplog.text.count("Could not add the device metrics") == 1

    caplog.clear()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "Unable to remove" not in caplog.text
