"""Tests for the light platform (outputs of type LIGHT and lights)."""

from __future__ import annotations

from typing import Any

from conftest import (
    FakeCoordinator,
    collect_entities,
    make_entry,
    silence_state_writes,
)
from homeassistant.components.light import ColorMode
from homeassistant.core import HomeAssistant

from custom_components.rensonone import light as light_platform
from custom_components.rensonone.api.models import Light, Output
from custom_components.rensonone.light import (
    OpenMoticsLight,
    OpenMoticsOutputLight,
    brightness_from_percentage,
    brightness_to_percentage,
)


def outputs_data() -> dict[str, list[Any]]:
    return {
        "outputs": [
            Output.from_dict(
                {
                    "id": 1,
                    "name": "Lamp",
                    "type": "LIGHT",
                    "capabilities": ["RANGE"],
                    "status": {"on": True, "value": 50},
                },
            ),
            Output.from_dict({"id": 2, "name": "Outlet", "type": "OUTLET"}),
            Output.from_dict({"id": 3, "name": "NOT_IN_USE", "type": "LIGHT"}),
            Output.from_dict({"id": 4, "name": "", "type": "LIGHT"}),
        ],
        "lights": [
            Light.from_dict(
                {"id": 5, "name": "Ceiling", "status": {"on": False, "value": 0}},
            ),
        ],
    }


async def setup_lights(
    hass: HomeAssistant,
    data: dict[str, list[Any]],
) -> tuple[list[Any], FakeCoordinator]:
    coordinator = FakeCoordinator(data)
    entry = make_entry(hass, coordinator)
    added, callback = collect_entities()
    await light_platform.async_setup_entry(hass, entry, callback)
    silence_state_writes(added)
    return added, coordinator


async def test_setup_entry_filters_and_creates_lights(hass: HomeAssistant) -> None:
    added, _ = await setup_lights(hass, outputs_data())

    assert len(added) == 2
    assert isinstance(added[0], OpenMoticsOutputLight)
    assert added[0].device_id == 1
    assert isinstance(added[1], OpenMoticsLight)
    assert added[1].device_id == 5


async def test_setup_entry_without_lights_adds_nothing(hass: HomeAssistant) -> None:
    added, _ = await setup_lights(
        hass,
        {
            "outputs": [
                Output.from_dict({"id": 2, "name": "Outlet", "type": "OUTLET"}),
            ],
            "lights": [],
        },
    )

    assert added == []


async def test_color_mode_depends_on_range_capability(hass: HomeAssistant) -> None:
    added, _ = await setup_lights(hass, outputs_data())

    assert added[0]._attr_color_mode is ColorMode.BRIGHTNESS
    assert added[0]._attr_supported_color_modes == {ColorMode.BRIGHTNESS}
    assert added[1]._attr_color_mode is ColorMode.ONOFF
    assert added[1]._attr_supported_color_modes == {ColorMode.ONOFF}


async def test_is_on_and_brightness(hass: HomeAssistant) -> None:
    added, _ = await setup_lights(hass, outputs_data())

    assert added[0].is_on is True
    assert added[0].brightness == brightness_from_percentage(50)
    assert added[1].is_on is False
    assert added[1].brightness == 0


async def test_turn_on_with_brightness_calls_client_and_updates_state(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_lights(hass, outputs_data())

    await added[0].async_turn_on(brightness=255)

    coordinator.omclient.turn_on_output.assert_awaited_once_with(1, 100)
    device = added[0].device
    assert device.status is not None
    assert device.status.on is True
    assert device.status.value == 100


async def test_turn_on_without_brightness_calls_client_with_none(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_lights(hass, outputs_data())

    await added[0].async_turn_on()

    coordinator.omclient.turn_on_output.assert_awaited_once_with(1, None)
    assert added[0].device.status is not None
    assert added[0].device.status.on is True
    # No brightness given: the previous level is kept.
    assert added[0].device.status.value == 50


async def test_turn_on_light_uses_light_client_method(hass: HomeAssistant) -> None:
    added, coordinator = await setup_lights(hass, outputs_data())

    await added[1].async_turn_on(brightness=128)

    coordinator.omclient.turn_on_light.assert_awaited_once_with(5, 50)
    assert added[1].device.status is not None
    assert added[1].device.status.on is True


async def test_turn_off_calls_client_and_updates_state(hass: HomeAssistant) -> None:
    added, coordinator = await setup_lights(hass, outputs_data())

    await added[0].async_turn_off()

    coordinator.omclient.turn_off_output.assert_awaited_once_with(1)
    assert added[0].device.status is not None
    assert added[0].device.status.on is False


async def test_turn_on_error_result_refreshes_instead_of_updating_state(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_lights(hass, outputs_data())
    coordinator.omclient.turn_on_output.return_value = {"_error": "boom"}

    await added[0].async_turn_on(brightness=255)

    coordinator.async_refresh.assert_awaited_once()
    assert added[0].device.status is not None
    assert added[0].device.status.on is True  # unchanged from the fixture
    assert added[0].device.status.value == 50


def test_brightness_conversion_helpers() -> None:
    assert brightness_to_percentage(255) == 100
    assert brightness_to_percentage(0) == 0
    assert brightness_to_percentage(128) == 50
    assert brightness_to_percentage(300) == 100
    assert brightness_from_percentage(100) == 255
    assert brightness_from_percentage(0) == 0
    assert brightness_from_percentage(50) == 128
    assert brightness_from_percentage(150) == 255
