"""Tests for the switch platform (outputs that are not lights)."""

from __future__ import annotations

from typing import Any

from conftest import (
    FakeCoordinator,
    collect_entities,
    make_entry,
    silence_state_writes,
)
from homeassistant.core import HomeAssistant

from custom_components.rensonone import switch as switch_platform
from custom_components.rensonone.api.models import Output


def outputs_data() -> dict[str, list[Any]]:
    return {
        "outputs": [
            Output.from_dict(
                {"id": 1, "name": "Outlet", "type": "OUTLET", "status": {"on": False}},
            ),
            Output.from_dict({"id": 2, "name": "Lamp", "type": "LIGHT"}),
            Output.from_dict(
                {"id": 3, "name": "Valve", "type": "VALVE", "status": {"on": True}},
            ),
            Output.from_dict(
                {
                    "id": 4,
                    "name": "Fan",
                    "type": "VENTILATION",
                    "status": {"on": False},
                },
            ),
            Output.from_dict(
                {"id": 5, "name": "HVAC", "type": "HVAC", "status": {"on": True}},
            ),
            Output.from_dict({"id": 6, "name": "NOT_IN_USE", "type": "OUTLET"}),
        ],
    }


async def setup_switches(
    hass: HomeAssistant,
    data: dict[str, list[Any]],
) -> tuple[list[Any], FakeCoordinator]:
    coordinator = FakeCoordinator(data)
    entry = make_entry(hass, coordinator)
    added, callback = collect_entities()
    await switch_platform.async_setup_entry(hass, entry, callback)
    silence_state_writes(added)
    return added, coordinator


async def test_setup_entry_creates_switches_for_non_light_outputs(
    hass: HomeAssistant,
) -> None:
    added, _ = await setup_switches(hass, outputs_data())

    assert [entity.device_id for entity in added] == [1, 3, 4, 5]


async def test_setup_entry_without_switches_adds_nothing(hass: HomeAssistant) -> None:
    added, _ = await setup_switches(
        hass,
        {"outputs": [Output.from_dict({"id": 2, "name": "Lamp", "type": "LIGHT"})]},
    )

    assert added == []


async def test_is_on_reflects_refreshed_device(hass: HomeAssistant) -> None:
    added, _ = await setup_switches(hass, outputs_data())

    assert added[0].is_on is False
    assert added[1].is_on is True


async def test_turn_on_sends_full_value_and_updates_state(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_switches(hass, outputs_data())

    await added[0].async_turn_on()

    coordinator.omclient.turn_on_output.assert_awaited_once_with(1, 100)
    assert added[0].device.status is not None
    assert added[0].device.status.on is True


async def test_turn_off_calls_client_and_updates_state(hass: HomeAssistant) -> None:
    added, coordinator = await setup_switches(hass, outputs_data())

    await added[1].async_turn_off()

    coordinator.omclient.turn_off_output.assert_awaited_once_with(3)
    assert added[1].device.status is not None
    assert added[1].device.status.on is False


async def test_toggle_calls_client_and_refreshes(hass: HomeAssistant) -> None:
    added, coordinator = await setup_switches(hass, outputs_data())

    await added[0].async_toggle()

    coordinator.omclient.toggle_output.assert_awaited_once_with(1)
    coordinator.async_refresh.assert_awaited_once()


async def test_turn_on_error_result_refreshes(hass: HomeAssistant) -> None:
    added, coordinator = await setup_switches(hass, outputs_data())
    coordinator.omclient.turn_on_output.return_value = {"_error": "boom"}

    await added[0].async_turn_on()

    coordinator.async_refresh.assert_awaited_once()
    assert added[0].device.status is not None
    assert added[0].device.status.on is False


async def test_icon_by_output_type_and_state(hass: HomeAssistant) -> None:
    added, _ = await setup_switches(hass, outputs_data())

    assert added[0].icon is None  # OUTLET
    assert added[1].icon == "mdi:valve-open"  # VALVE on
    assert added[2].icon == "mdi:fan-off"  # VENTILATION off
    assert added[3].icon == "mdi:hvac"  # HVAC on
