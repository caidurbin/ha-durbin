"""Tests for the TV rooms: the actions, the sensor and the storage."""

import asyncio
from unittest.mock import patch

import probatio
import pytest
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_mock_service,
)

from custom_components.durbin.const import DOMAIN
from custom_components.durbin.sensor import TvRoomsSensor
from custom_components.durbin.tv_rooms import STORAGE_KEY, TvRooms

SENSOR = "sensor.durbin_custom_tools_tv_rooms"
TV = "media_player.den_tv"
RECEIVER = "media_player.den_receiver"
BOX = "media_player.streaming_box"
LOUNGE_TV = "media_player.lounge_tv"
LOUNGE_RECEIVER = "media_player.lounge_receiver"

DEN = {
    "room": "den",
    "name": "Den",
    "display": TV,
    "display_input": "Receiver",
    "receiver": RECEIVER,
    "streamer": BOX,
    "streamer_input": "Streaming box",
    "activities": [
        {"name": "Videos", "icon": "mdi:play", "app": "Video App"},
        {"name": "Console", "receiver_source": "Game", "columns": 3},
    ],
    "volume_entity": RECEIVER,
    "volume_buttons": [
        {"name": "Quieter", "step": "down"},
        {"name": "Medium", "level": 0.4},
    ],
}
# Shares the den's streaming box through its own receiver zone.
LOUNGE = {
    "room": "lounge",
    "name": "Lounge",
    "display": LOUNGE_TV,
    "receiver": LOUNGE_RECEIVER,
    "streamer": BOX,
    "streamer_input": "Streaming box",
    "activities": [{"name": "Videos", "app": "Video App"}],
}
# A smart TV that opens its own apps, with an art mode for off.
KITCHEN = {
    "room": "kitchen",
    "name": "Kitchen",
    "display": "media_player.kitchen_tv",
    "streamer": "media_player.kitchen_tv",
    "activities": [{"name": "Videos", "app": "Video App"}],
    "off_action": {
        "action": "test.art_mode",
        "target": {"entity_id": "media_player.kitchen_tv"},
    },
}


async def call(hass: HomeAssistant, service: str, data: dict) -> None:
    await hass.services.async_call(DOMAIN, service, data, blocking=True)


def rooms(hass: HomeAssistant) -> list[dict]:
    return hass.states.get(SENSOR).attributes["rooms"]


@pytest.fixture
def players(hass: HomeAssistant) -> dict[str, list[ServiceCall]]:
    """Record media_player calls; turning a player on or off sets its state."""
    calls: dict[str, list[ServiceCall]] = {}
    calls["select_source"] = async_mock_service(hass, "media_player", "select_source")

    def setter(service: str, value: str):
        calls[service] = []

        async def handle(call: ServiceCall) -> None:
            calls[service].append(call)
            for entity_id in call.data["entity_id"]:
                state = hass.states.get(entity_id)
                hass.states.async_set(entity_id, value, state and state.attributes)

        hass.services.async_register("media_player", service, handle)

    setter("turn_on", "on")
    setter("turn_off", "off")
    return calls


def entities(calls: list[ServiceCall]) -> set[str]:
    """Each device is turned on or off in a call of its own."""
    assert all(len(c.data["entity_id"]) == 1 for c in calls)
    return {c.data["entity_id"][0] for c in calls}


def sources(calls: list[ServiceCall]) -> dict[str, str]:
    return {c.data["entity_id"][0]: c.data["source"] for c in calls}


@pytest.mark.usefixtures("entry")
async def test_set_and_show_a_room(hass: HomeAssistant) -> None:
    assert hass.states.get(SENSOR).state == "0"
    await call(hass, "set_tv_room", DEN)

    assert hass.states.get(SENSOR).state == "1"
    [room] = rooms(hass)
    assert room["room"] == "den"
    assert room["activities"][0] == {
        "name": "Videos",
        "icon": "mdi:play",
        "app": "Video App",
        "receiver_source": None,
        "columns": 6,
        "show_name": True,
    }
    assert room["activities"][1]["columns"] == 3
    assert room["volume_buttons"][1]["level"] == 0.4
    assert room["has_off_action"] is False
    assert "off_action" not in room


@pytest.mark.usefixtures("entry")
async def test_set_replaces_in_place_and_remove(hass: HomeAssistant) -> None:
    await call(hass, "set_tv_room", DEN)
    await call(hass, "set_tv_room", LOUNGE)
    await call(hass, "set_tv_room", {**DEN, "name": "Den 2"})
    assert [r["name"] for r in rooms(hass)] == ["Den 2", "Lounge"]

    await call(hass, "remove_tv_room", {"room": "den"})
    assert [r["room"] for r in rooms(hass)] == ["lounge"]
    with pytest.raises(ServiceValidationError, match="no TV room den"):
        await call(hass, "remove_tv_room", {"room": "den"})


@pytest.mark.usefixtures("entry")
@pytest.mark.parametrize(
    ("change", "match"),
    [
        ({"streamer": None}, "needs a streamer"),
        ({"receiver": None, "streamer_input": None}, "needs a receiver"),
        ({"streamer_input": "x", "receiver": None}, "needs a receiver"),
        ({"volume_entity": None}, "need a volume entity"),
        (
            {"activities": [{"name": "A", "app": "x"}, {"name": "A", "app": "y"}]},
            "its own name",
        ),
    ],
)
async def test_parts_must_fit(hass: HomeAssistant, change: dict, match: str) -> None:
    room = {k: v for k, v in {**DEN, **change}.items() if v is not None}
    with pytest.raises(ServiceValidationError, match=match):
        await call(hass, "set_tv_room", room)
    assert rooms(hass) == []


@pytest.mark.usefixtures("entry")
@pytest.mark.parametrize(
    "change",
    [
        {"room": "Den Room"},
        {"display": "light.den"},
        {"activities": []},
        {"activities": [{"name": "Both", "app": "x", "receiver_source": "y"}]},
        {"activities": [{"name": "Neither"}]},
        {"activities": [{"name": "Wide", "app": "x", "columns": 13}]},
        {"volume_buttons": [{"name": "Both", "level": 0.2, "step": "up"}]},
        {"volume_buttons": [{"name": "Loud", "level": 1.5}]},
        {"off_action": {"action": "not an action"}},
    ],
)
async def test_bad_rooms_are_refused(hass: HomeAssistant, change: dict) -> None:
    with pytest.raises(probatio.Invalid):
        await call(hass, "set_tv_room", {**DEN, **change})
    assert rooms(hass) == []


@pytest.mark.usefixtures("entry")
async def test_non_admin_cannot_change_rooms(
    hass: HomeAssistant, hass_read_only_user
) -> None:
    context = Context(user_id=hass_read_only_user.id)
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "set_tv_room", DEN, blocking=True, context=context
        )


@pytest.mark.usefixtures("entry")
async def test_start_an_app(hass: HomeAssistant, players) -> None:
    await call(hass, "set_tv_room", DEN)
    await call(hass, "start_tv_activity", {"room": "den", "activity": "Videos"})

    assert entities(players["turn_on"]) == {TV, RECEIVER, BOX}
    assert sources(players["select_source"]) == {
        TV: "Receiver",
        RECEIVER: "Streaming box",
        BOX: "Video App",
    }


@pytest.mark.usefixtures("entry")
async def test_start_a_receiver_input(hass: HomeAssistant, players) -> None:
    await call(hass, "set_tv_room", DEN)
    await call(hass, "start_tv_activity", {"room": "den", "activity": "Console"})

    # The streaming box isn't needed, so it stays off.
    assert entities(players["turn_on"]) == {TV, RECEIVER}
    assert sources(players["select_source"]) == {TV: "Receiver", RECEIVER: "Game"}


@pytest.mark.usefixtures("entry")
async def test_display_input_is_left_alone_when_already_set(
    hass: HomeAssistant, players
) -> None:
    await call(hass, "set_tv_room", DEN)
    hass.states.async_set(TV, "on", {"source": "Receiver"})
    await call(hass, "start_tv_activity", {"room": "den", "activity": "Videos"})
    assert TV not in sources(players["select_source"])


@pytest.mark.usefixtures("entry")
async def test_display_input_waits_for_the_display(hass: HomeAssistant) -> None:
    selects = async_mock_service(hass, "media_player", "select_source")
    async_mock_service(hass, "media_player", "turn_on")  # Turns nothing on.
    await call(hass, "set_tv_room", DEN)

    task = hass.async_create_task(
        call(hass, "start_tv_activity", {"room": "den", "activity": "Videos"})
    )
    await asyncio.sleep(0.05)
    assert TV not in sources(selects)
    hass.states.async_set(TV, "on")
    await task
    assert sources(selects)[TV] == "Receiver"


@pytest.mark.usefixtures("entry")
async def test_display_that_stays_off_is_reported(hass: HomeAssistant) -> None:
    selects = async_mock_service(hass, "media_player", "select_source")
    async_mock_service(hass, "media_player", "turn_on")
    await call(hass, "set_tv_room", DEN)

    with (
        patch("custom_components.durbin.tv_rooms.DISPLAY_ON_TIMEOUT", 0.05),
        pytest.raises(HomeAssistantError, match="did not turn on"),
    ):
        await call(hass, "start_tv_activity", {"room": "den", "activity": "Videos"})
    # The receiver and the app were still set.
    assert sources(selects) == {RECEIVER: "Streaming box", BOX: "Video App"}


@pytest.mark.usefixtures("entry")
async def test_app_on_the_display_waits_for_it(hass: HomeAssistant, players) -> None:
    await call(hass, "set_tv_room", KITCHEN)
    await call(hass, "start_tv_activity", {"room": "kitchen", "activity": "Videos"})

    assert entities(players["turn_on"]) == {"media_player.kitchen_tv"}
    assert sources(players["select_source"]) == {"media_player.kitchen_tv": "Video App"}


@pytest.mark.usefixtures("entry")
async def test_unknown_room_or_activity(hass: HomeAssistant, players) -> None:
    await call(hass, "set_tv_room", DEN)
    with pytest.raises(ServiceValidationError, match="no TV room attic"):
        await call(hass, "start_tv_activity", {"room": "attic", "activity": "Videos"})
    with pytest.raises(ServiceValidationError, match="no activity Radio"):
        await call(hass, "start_tv_activity", {"room": "den", "activity": "Radio"})
    assert not players["turn_on"]


@pytest.mark.usefixtures("entry")
async def test_off_turns_off_an_unshared_streamer(hass: HomeAssistant, players) -> None:
    await call(hass, "set_tv_room", DEN)
    await call(hass, "turn_off_tv_room", {"room": "den"})
    assert entities(players["turn_off"]) == {TV, RECEIVER, BOX}
    # The streamer goes last, once the room reports off.
    assert players["turn_off"][-1].data["entity_id"] == [BOX]


@pytest.mark.usefixtures("entry")
async def test_off_keeps_a_shared_streamer_on(hass: HomeAssistant, players) -> None:
    await call(hass, "set_tv_room", DEN)
    await call(hass, "set_tv_room", LOUNGE)
    hass.states.async_set(LOUNGE_RECEIVER, "on")

    await call(hass, "turn_off_tv_room", {"room": "den"})
    assert entities(players["turn_off"]) == {TV, RECEIVER}

    hass.states.async_set(LOUNGE_RECEIVER, "off")
    await call(hass, "turn_off_tv_room", {"room": "den"})
    assert players["turn_off"][-1].data["entity_id"] == [BOX]


@pytest.mark.usefixtures("entry")
async def test_off_action_replaces_turning_the_display_off(
    hass: HomeAssistant, players
) -> None:
    art_mode = async_mock_service(hass, "test", "art_mode")
    await call(hass, "set_tv_room", KITCHEN)
    await call(hass, "turn_off_tv_room", {"room": "kitchen"})

    assert len(art_mode) == 1
    assert art_mode[0].data["entity_id"] == ["media_player.kitchen_tv"]
    # The TV is the streamer too, so nothing else is turned off.
    assert players["turn_off"] == []


async def test_rooms_are_stored(
    hass: HomeAssistant, entry: MockConfigEntry, hass_storage
) -> None:
    await call(hass, "set_tv_room", DEN)
    fresh = TvRooms(hass)
    await fresh.async_load()
    assert [r.room for r in fresh.rooms] == ["den"]
    assert fresh.rooms[0].activities[1].receiver_source == "Game"

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert STORAGE_KEY not in hass_storage


@pytest.mark.usefixtures("entry")
async def test_rooms_are_capped(hass: HomeAssistant) -> None:
    with patch("custom_components.durbin.tv_rooms.MAX_ROOMS", 1):
        await call(hass, "set_tv_room", DEN)
        await call(hass, "set_tv_room", {**DEN, "name": "Den again"})
        with pytest.raises(ServiceValidationError, match="at most 1"):
            await call(hass, "set_tv_room", LOUNGE)


def test_rooms_are_not_recorded() -> None:
    assert "rooms" in TvRoomsSensor._unrecorded_attributes


@pytest.mark.usefixtures("entry")
async def test_starting_and_stopping_are_for_every_user(
    hass: HomeAssistant, players
) -> None:
    """A non-admin user may start and stop a room; the calls carry the user."""
    group = await hass.auth.async_get_group(GROUP_ID_USER)
    user = MockUser(name="Viewer", groups=[group]).add_to_hass(hass)
    assert not user.is_admin
    art_mode = async_mock_service(hass, "test", "art_mode")
    await call(hass, "set_tv_room", DEN)
    await call(hass, "set_tv_room", KITCHEN)
    context = Context(user_id=user.id)

    for service, data in (
        ("start_tv_activity", {"room": "den", "activity": "Videos"}),
        ("turn_off_tv_room", {"room": "den"}),
        ("turn_off_tv_room", {"room": "kitchen"}),
    ):
        await hass.services.async_call(
            DOMAIN, service, data, blocking=True, context=context
        )
    every_call = [*players["turn_on"], *players["turn_off"], *art_mode]
    assert every_call
    assert {c.context.user_id for c in every_call} == {user.id}
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "remove_tv_room", {"room": "den"}, blocking=True, context=context
        )


@pytest.mark.usefixtures("entry")
async def test_app_on_the_display_skips_its_input(hass: HomeAssistant, players) -> None:
    """On a smart TV that opens its own apps, the app is the input."""
    await call(hass, "set_tv_room", {**KITCHEN, "display_input": "HDMI 1"})
    await call(hass, "start_tv_activity", {"room": "kitchen", "activity": "Videos"})
    assert [c.data["source"] for c in players["select_source"]] == ["Video App"]


@pytest.mark.usefixtures("entry")
async def test_app_on_the_display_waits_until_it_is_on(hass: HomeAssistant) -> None:
    selects = async_mock_service(hass, "media_player", "select_source")
    async_mock_service(hass, "media_player", "turn_on")  # Turns nothing on.
    hass.states.async_set("media_player.kitchen_tv", "off")
    await call(hass, "set_tv_room", KITCHEN)

    task = hass.async_create_task(
        call(hass, "start_tv_activity", {"room": "kitchen", "activity": "Videos"})
    )
    await asyncio.sleep(0.05)
    assert not selects
    hass.states.async_set("media_player.kitchen_tv", "on")
    await task
    assert [c.data["source"] for c in selects] == ["Video App"]


@pytest.mark.usefixtures("entry")
async def test_one_failing_device_does_not_stop_the_rest(
    hass: HomeAssistant, players
) -> None:
    async def refuse(call: ServiceCall) -> None:
        if call.data["entity_id"] == [RECEIVER]:
            raise HomeAssistantError("receiver unreachable")
        players["select_source"].append(call)

    hass.services.async_register("media_player", "select_source", refuse)
    await call(hass, "set_tv_room", DEN)
    with pytest.raises(HomeAssistantError, match="receiver unreachable"):
        await call(hass, "start_tv_activity", {"room": "den", "activity": "Videos"})
    assert sources(players["select_source"]) == {TV: "Receiver", BOX: "Video App"}


@pytest.mark.usefixtures("entry")
async def test_a_failing_off_action_still_turns_the_rest_off(
    hass: HomeAssistant, players
) -> None:
    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("art mode failed")

    hass.services.async_register("test", "art_mode", fail)
    await call(hass, "set_tv_room", {**KITCHEN, "receiver": RECEIVER})
    with pytest.raises(HomeAssistantError, match="art mode failed"):
        await call(hass, "turn_off_tv_room", {"room": "kitchen"})
    assert entities(players["turn_off"]) == {RECEIVER}


@pytest.mark.usefixtures("entry")
async def test_a_room_without_a_receiver_counts_by_its_display(
    hass: HomeAssistant, players
) -> None:
    await call(hass, "set_tv_room", DEN)
    nook = {
        "room": "nook",
        "name": "Nook",
        "display": LOUNGE_TV,
        "streamer": BOX,
        "activities": [{"name": "Videos", "app": "Video App"}],
    }
    await call(hass, "set_tv_room", nook)
    hass.states.async_set(LOUNGE_TV, "on")
    await call(hass, "turn_off_tv_room", {"room": "den"})
    assert BOX not in entities(players["turn_off"])


@pytest.mark.usefixtures("entry")
async def test_two_rooms_turned_off_together_turn_off_their_streamer(
    hass: HomeAssistant, players
) -> None:
    await call(hass, "set_tv_room", DEN)
    await call(hass, "set_tv_room", LOUNGE)
    hass.states.async_set(RECEIVER, "on")
    hass.states.async_set(LOUNGE_RECEIVER, "on")
    await asyncio.gather(
        call(hass, "turn_off_tv_room", {"room": "den"}),
        call(hass, "turn_off_tv_room", {"room": "lounge"}),
    )
    assert [c.data["entity_id"] for c in players["turn_off"]].count([BOX]) == 1


@pytest.mark.usefixtures("entry")
async def test_off_action_cannot_be_this_integrations_own(hass: HomeAssistant) -> None:
    room = {**KITCHEN, "off_action": {"action": "durbin.turn_off_tv_room"}}
    with pytest.raises(ServiceValidationError, match="own actions"):
        await call(hass, "set_tv_room", room)


async def test_off_action_and_unknown_keys_survive_storage(
    hass: HomeAssistant, entry: MockConfigEntry, hass_storage
) -> None:
    await call(hass, "set_tv_room", KITCHEN)
    hass_storage[STORAGE_KEY]["data"]["rooms"][0]["from_a_later_version"] = True
    fresh = TvRooms(hass)
    await fresh.async_load()
    assert fresh.rooms[0].off_action["action"] == "test.art_mode"
