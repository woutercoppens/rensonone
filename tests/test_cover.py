"""Tests for the cover platform (shutters)."""

from __future__ import annotations

from typing import Any

from conftest import (
    FakeCoordinator,
    collect_entities,
    make_entry,
    silence_state_writes,
)
from homeassistant.components.cover import ATTR_POSITION, CoverEntityFeature
from homeassistant.const import STATE_CLOSED, STATE_OPEN
from homeassistant.core import HomeAssistant

from custom_components.rensonone import cover as cover_platform
from custom_components.rensonone.api.models import Shutter


def shutters_data() -> dict[str, list[Any]]:
    return {
        "shutters": [
            Shutter.from_dict(
                {
                    "id": 1,
                    "name": "Front",
                    "capabilities": ["POSITION"],
                    "status": {"state": "UP", "position": 0},
                },
            ),
            Shutter.from_dict(
                {
                    "id": 2,
                    "name": "Back",
                    "status": {"state": "DOWN", "position": 100},
                },
            ),
            Shutter.from_dict(
                {
                    "id": 3,
                    "name": "Side",
                    "capabilities": ["POSITION"],
                    "status": {"state": "STOPPED", "position": 30},
                },
            ),
            Shutter.from_dict(
                {
                    "id": 4,
                    "name": "NOT_IN_USE",
                    "status": {"state": "UP", "position": 0},
                },
            ),
        ],
    }


async def setup_covers(
    hass: HomeAssistant,
    data: dict[str, list[Any]],
) -> tuple[list[Any], FakeCoordinator]:
    coordinator = FakeCoordinator(data)
    entry = make_entry(hass, coordinator)
    added, callback = collect_entities()
    await cover_platform.async_setup_entry(hass, entry, callback)
    silence_state_writes(added)
    return added, coordinator


async def test_setup_entry_creates_shutters(hass: HomeAssistant) -> None:
    added, _ = await setup_covers(hass, shutters_data())

    assert [entity.device_id for entity in added] == [1, 2, 3]


async def test_setup_entry_without_shutters_adds_nothing(hass: HomeAssistant) -> None:
    added, _ = await setup_covers(hass, {"shutters": []})

    assert added == []


async def test_supported_features_depend_on_position_capability(
    hass: HomeAssistant,
) -> None:
    added, _ = await setup_covers(hass, shutters_data())

    assert added[0]._attr_supported_features & CoverEntityFeature.SET_POSITION
    assert not added[1]._attr_supported_features & CoverEntityFeature.SET_POSITION
    assert added[1]._attr_supported_features & CoverEntityFeature.OPEN
    assert added[1]._attr_supported_features & CoverEntityFeature.CLOSE
    assert added[1]._attr_supported_features & CoverEntityFeature.STOP


async def test_position_is_inverted(hass: HomeAssistant) -> None:
    """OpenMotics 0 is open / 100 is closed; HA is the other way round."""
    added, _ = await setup_covers(hass, shutters_data())

    assert added[0].current_cover_position == 100  # OM 0 -> HA 100
    assert added[0].is_closed is False
    assert added[1].current_cover_position == 0  # DOWN -> HA 0
    assert added[1].is_closed is True
    assert added[2].current_cover_position == 70  # OM 30 -> HA 70


async def test_moving_states_map_to_opening_and_closing(hass: HomeAssistant) -> None:
    data = {
        "shutters": [
            Shutter.from_dict(
                {"id": 1, "name": "A", "status": {"state": "GOING_UP", "position": 50}},
            ),
            Shutter.from_dict(
                {
                    "id": 2,
                    "name": "B",
                    "status": {"state": "GOING_DOWN", "position": 50},
                },
            ),
        ],
    }
    added, _ = await setup_covers(hass, data)

    assert added[0].is_opening is True
    assert added[0].is_closing is False
    assert added[1].is_opening is False
    assert added[1].is_closing is True
    # Moving without POSITION capability: position unknown.
    assert added[0].current_cover_position is None


async def test_open_cover_calls_client_and_updates_state(hass: HomeAssistant) -> None:
    added, coordinator = await setup_covers(hass, shutters_data())

    await added[0].async_open_cover()

    coordinator.omclient.move_shutter_up.assert_awaited_once_with(1)
    assert added[0].device.status is not None
    assert added[0].device.status.state == "GOING_UP"


async def test_close_cover_calls_client_and_updates_state(hass: HomeAssistant) -> None:
    added, coordinator = await setup_covers(hass, shutters_data())

    await added[1].async_close_cover()

    coordinator.omclient.move_shutter_down.assert_awaited_once_with(2)
    assert added[1].device.status is not None
    assert added[1].device.status.state == "GOING_DOWN"


async def test_stop_cover_calls_client_and_updates_state(hass: HomeAssistant) -> None:
    added, coordinator = await setup_covers(hass, shutters_data())

    await added[0].async_stop_cover()

    coordinator.omclient.stop_shutter.assert_awaited_once_with(1)
    assert added[0].device.status is not None
    assert added[0].device.status.state == "STOPPED"


async def test_set_cover_position_inverts_and_calls_client(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_covers(hass, shutters_data())

    await added[0].async_set_cover_position(**{ATTR_POSITION: 25})

    coordinator.omclient.change_shutter_position.assert_awaited_once_with(1, 75)
    assert added[0].device.status is not None
    assert added[0].device.status.position == 75


async def test_set_cover_position_without_feature_is_noop(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_covers(hass, shutters_data())

    await added[1].async_set_cover_position(**{ATTR_POSITION: 25})

    coordinator.omclient.change_shutter_position.assert_not_awaited()


async def test_open_error_result_refreshes(hass: HomeAssistant) -> None:
    added, coordinator = await setup_covers(hass, shutters_data())
    coordinator.omclient.move_shutter_up.return_value = {"_error": "boom"}

    await added[0].async_open_cover()

    coordinator.async_refresh.assert_awaited_once()
    assert added[0].device.status is not None
    assert added[0].device.status.state == "UP"


async def test_state_constants_match_mapping() -> None:
    """Sanity: STATE_OPEN/STATE_CLOSED are the values the mapping uses."""
    from custom_components.rensonone.cover import VALUE_TO_STATE

    assert VALUE_TO_STATE["UP"] == STATE_OPEN
    assert VALUE_TO_STATE["DOWN"] == STATE_CLOSED
