"""Tests for the music shortcuts: the actions, the sensor and the art."""

import ipaddress
from pathlib import Path
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.durbin.const import DOMAIN
from custom_components.durbin.music_shortcuts import STORAGE_KEY, MusicShortcuts
from custom_components.durbin.music_shortcuts.art import (
    async_check_public_host,
    is_public_address,
)
from custom_components.durbin.sensor import MusicShortcutsSensor

SENSOR = "sensor.durbin_custom_tools_music_shortcuts"
ART = "https://images.example.com/cover.jpg"
ART_2 = "https://images.example.com/other.png"
JPEG = b"\xff\xd8\xff\xe0fake jpeg"
PNG = b"\x89PNG\r\n\x1a\nfake png"


def shortcuts(hass: HomeAssistant) -> list[dict]:
    return hass.states.get(SENSOR).attributes["shortcuts"]


def media_ids(hass: HomeAssistant) -> list[str]:
    return [s["media_id"] for s in shortcuts(hass)]


def art_dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(DOMAIN, "music_shortcuts", "art"))


async def add(hass: HomeAssistant, media_id: str, **data) -> None:
    await hass.services.async_call(
        DOMAIN,
        "add_music_shortcut",
        {"media_id": media_id, "name": data.pop("name", media_id), **data},
        blocking=True,
    )


@pytest.fixture(autouse=True)
def public_hosts():
    """Treat every host as public: the tests make no real DNS lookups."""
    with patch("custom_components.durbin.music_shortcuts.art.async_check_public_host"):
        yield


@pytest.fixture
def art(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    aioclient_mock.get(ART, content=JPEG, headers={"Content-Type": "image/jpeg"})
    return aioclient_mock


@pytest.mark.usefixtures("entry")
async def test_starts_empty(hass: HomeAssistant) -> None:
    state = hass.states.get(SENSOR)
    assert state.state == "0"
    assert state.attributes["shortcuts"] == []


@pytest.mark.usefixtures("entry", "art")
async def test_add_with_art(hass: HomeAssistant, hass_client) -> None:
    await add(
        hass,
        "provider://playlist/pl.one",
        name="Morning Coffee",
        subtitle="Example Curator",
        shuffle=True,
        art_url=ART,
    )

    state = hass.states.get(SENSOR)
    assert state.state == "1"
    [item] = state.attributes["shortcuts"]
    assert item["media_id"] == "provider://playlist/pl.one"
    assert item["name"] == "Morning Coffee"
    assert item["subtitle"] == "Example Curator"
    assert item["kind"] == "playlist"
    assert item["shuffle"] is True
    assert item["art_url"].startswith("/durbin/music_shortcuts/art/")
    assert item["art_url"].endswith(".jpg")

    client = await hass_client()
    resp = await client.get(item["art_url"])
    assert resp.status == 200
    assert await resp.read() == JPEG


@pytest.mark.usefixtures("entry")
async def test_add_without_art_and_at_a_position(hass: HomeAssistant) -> None:
    await add(hass, "provider://album/1")
    await add(hass, "provider://album/2")
    await add(hass, "provider://album/3", position=0)
    await add(hass, "provider://album/4", position=99)

    assert media_ids(hass) == [
        "provider://album/3",
        "provider://album/1",
        "provider://album/2",
        "provider://album/4",
    ]
    assert shortcuts(hass)[0]["art_url"] is None
    assert shortcuts(hass)[0]["shuffle"] is False


@pytest.mark.usefixtures("entry")
async def test_add_twice_is_refused(hass: HomeAssistant) -> None:
    await add(hass, "provider://album/1")
    with pytest.raises(ServiceValidationError, match="already exists"):
        await add(hass, "provider://album/1")
    assert media_ids(hass) == ["provider://album/1"]


@pytest.mark.usefixtures("entry", "art")
async def test_update_replaces_art(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(ART_2, content=PNG)
    await add(hass, "provider://album/1", art_url=ART)
    [old] = list(art_dir(hass).iterdir())

    await hass.services.async_call(
        DOMAIN,
        "update_music_shortcut",
        {"media_id": "provider://album/1", "art_url": ART_2},
        blocking=True,
    )

    [new] = list(art_dir(hass).iterdir())
    assert new != old
    assert new.suffix == ".png"
    assert shortcuts(hass)[0]["art_url"].endswith(new.name)


@pytest.mark.usefixtures("entry", "art")
async def test_update(hass: HomeAssistant) -> None:
    await add(hass, "provider://album/1", name="Old", subtitle="Artist")
    await hass.services.async_call(
        DOMAIN,
        "update_music_shortcut",
        {
            "media_id": "provider://album/1",
            "name": "New",
            "shuffle": True,
            "art_url": ART,
        },
        blocking=True,
    )

    [item] = shortcuts(hass)
    assert item["name"] == "New"
    assert item["subtitle"] == "Artist"
    assert item["shuffle"] is True
    assert item["art_url"] is not None


@pytest.mark.usefixtures("entry")
async def test_move(hass: HomeAssistant) -> None:
    for n in (1, 2, 3):
        await add(hass, f"provider://album/{n}")
    await hass.services.async_call(
        DOMAIN,
        "move_music_shortcut",
        {"media_id": "provider://album/3", "position": 0},
        blocking=True,
    )
    assert media_ids(hass) == [
        "provider://album/3",
        "provider://album/1",
        "provider://album/2",
    ]


@pytest.mark.usefixtures("entry", "art")
async def test_remove_deletes_art_only_when_unused(hass: HomeAssistant) -> None:
    await add(hass, "provider://album/1", art_url=ART)
    await add(hass, "provider://album/2", art_url=ART)
    [file] = list(art_dir(hass).iterdir())

    await hass.services.async_call(
        DOMAIN,
        "remove_music_shortcut",
        {"media_id": "provider://album/1"},
        blocking=True,
    )
    assert media_ids(hass) == ["provider://album/2"]
    assert file.exists()

    await hass.services.async_call(
        DOMAIN,
        "remove_music_shortcut",
        {"media_id": "provider://album/2"},
        blocking=True,
    )
    assert media_ids(hass) == []
    assert not file.exists()


@pytest.mark.usefixtures("entry")
async def test_unknown_shortcut_is_refused(hass: HomeAssistant) -> None:
    with pytest.raises(ServiceValidationError, match="no music shortcut"):
        await hass.services.async_call(
            DOMAIN,
            "remove_music_shortcut",
            {"media_id": "provider://album/9"},
            blocking=True,
        )


async def test_list_survives_a_reload(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    await add(hass, "provider://album/1", shuffle=True)
    await add(hass, "provider://album/2")

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert media_ids(hass) == ["provider://album/1", "provider://album/2"]
    assert shortcuts(hass)[0]["shuffle"] is True


@pytest.mark.usefixtures("entry")
async def test_non_admin_is_refused(hass: HomeAssistant, hass_read_only_user) -> None:
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "add_music_shortcut",
            {"media_id": "provider://album/1", "name": "One"},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )


async def test_actions_need_a_loaded_entry(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError, match="not set up"):
        await add(hass, "provider://album/1")


@pytest.mark.usefixtures("entry")
@pytest.mark.parametrize(
    ("url", "response", "reason"),
    [
        ("http://images.example.com/cover.jpg", None, "must use https"),
        (ART, {"status": 404}, "HTTP 404"),
        (ART, {"content": b"<html>"}, "not a JPEG"),
        (
            ART,
            {"status": 302, "headers": {"Location": "http://example.com/a.jpg"}},
            "must use https",
        ),
        (ART, {"status": 302}, "no location"),
        (ART, {"exc": TimeoutError()}, "timed out"),
        (ART, {"exc": aiohttp.ClientError()}, "download failed"),
    ],
)
async def test_bad_art_is_refused(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    url: str,
    response: dict | None,
    reason: str,
) -> None:
    if response is not None:
        aioclient_mock.get(url, **response)
    with pytest.raises(ServiceValidationError, match=reason):
        await add(hass, "provider://album/1", art_url=url)
    assert media_ids(hass) == []


@pytest.mark.usefixtures("entry", "art")
async def test_art_over_the_size_limit_is_refused(hass: HomeAssistant) -> None:
    with (
        patch("custom_components.durbin.music_shortcuts.art.MAX_ART_BYTES", 4),
        pytest.raises(ServiceValidationError, match="larger than"),
    ):
        await add(hass, "provider://album/1", art_url=ART)
    assert media_ids(hass) == []
    assert list(art_dir(hass).iterdir()) == []


@pytest.mark.usefixtures("entry")
async def test_redirect_to_https_is_followed(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(ART, status=301, headers={"Location": ART_2})
    aioclient_mock.get(ART_2, content=PNG)
    await add(hass, "provider://album/1", art_url=ART)
    assert shortcuts(hass)[0]["art_url"].endswith(".png")


@pytest.mark.usefixtures("entry")
async def test_endless_redirects_are_refused(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(ART, status=302, headers={"Location": ART})
    with pytest.raises(ServiceValidationError, match="too many redirects"):
        await add(hass, "provider://album/1", art_url=ART)


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "10.0.0.1", "192.168.0.1", "169.254.169.254", "::1"]
)
async def test_private_hosts_are_refused(hass: HomeAssistant, host: str) -> None:
    with pytest.raises(ValueError, match="not on the public internet"):
        await async_check_public_host(hass, host)


@pytest.mark.parametrize(
    ("address", "public"),
    [
        ("8.8.8.8", True),
        ("10.0.0.1", False),
        ("::ffff:10.0.0.1", False),
        ("::ffff:8.8.8.8", True),
        ("64:ff9b::a00:1", False),
        ("64:ff9b::808:808", True),
        ("::127.0.0.1", False),
        ("2001:4860:4860::8888", True),
        ("fd00::1", False),
    ],
)
def test_public_address(address: str, public: bool) -> None:
    assert is_public_address(ipaddress.ip_address(address)) is public


@pytest.mark.usefixtures("entry")
async def test_every_redirect_hop_is_checked(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    inside = "https://inside.example/cover.jpg"
    aioclient_mock.get(ART, status=302, headers={"Location": inside})
    aioclient_mock.get(inside, content=JPEG)
    checked = []

    async def check(hass: HomeAssistant, host: str) -> None:
        checked.append(host)
        if host == "inside.example":
            raise ValueError("the host is not on the public internet")

    with (
        patch(
            "custom_components.durbin.music_shortcuts.art.async_check_public_host",
            side_effect=check,
        ),
        pytest.raises(ServiceValidationError, match="not on the public internet"),
    ):
        await add(hass, "provider://album/1", art_url=ART)
    assert checked == ["images.example.com", "inside.example"]
    assert media_ids(hass) == []


@pytest.mark.usefixtures("entry")
async def test_the_encoded_host_is_checked(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    url = "https://straße.example/cover.jpg"
    aioclient_mock.get(url, content=JPEG)
    checked = []

    async def check(hass: HomeAssistant, host: str) -> None:
        checked.append(host)

    with patch(
        "custom_components.durbin.music_shortcuts.art.async_check_public_host",
        side_effect=check,
    ):
        await add(hass, "provider://album/1", art_url=url)
    assert checked == ["xn--strae-oqa.example"]


@pytest.mark.usefixtures("entry")
async def test_bad_redirect_location_is_refused(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(ART, status=302, headers={"Location": "https://[bad"})
    with pytest.raises(ServiceValidationError, match="bad location"):
        await add(hass, "provider://album/1", art_url=ART)


@pytest.mark.usefixtures("entry")
async def test_list_is_capped(hass: HomeAssistant) -> None:
    with patch("custom_components.durbin.music_shortcuts.MAX_SHORTCUTS", 2):
        await add(hass, "provider://album/1")
        await add(hass, "provider://album/2")
        with pytest.raises(ServiceValidationError, match="at most 2"):
            await add(hass, "provider://album/3")
    assert len(media_ids(hass)) == 2


@pytest.mark.usefixtures("art")
async def test_removing_the_entry_deletes_its_data(
    hass: HomeAssistant, entry: MockConfigEntry, hass_storage
) -> None:
    await add(hass, "provider://album/1", art_url=ART)
    assert STORAGE_KEY in hass_storage

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert STORAGE_KEY not in hass_storage
    assert not art_dir(hass).exists()


@pytest.mark.usefixtures("entry", "art")
async def test_unused_art_is_deleted_at_load(hass: HomeAssistant) -> None:
    await add(hass, "provider://album/1", art_url=ART)
    stray = art_dir(hass) / "left-by-a-crash.jpg"
    stray.write_bytes(JPEG)

    fresh = MusicShortcuts(hass, art_dir(hass))
    await fresh.async_load()

    assert [i.media_id for i in fresh.items] == ["provider://album/1"]
    assert not stray.exists()
    assert len(list(art_dir(hass).iterdir())) == 1


def test_list_is_not_recorded() -> None:
    assert "shortcuts" in MusicShortcutsSensor._unrecorded_attributes
