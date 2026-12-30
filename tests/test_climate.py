"""Tests for the climate platform (thermostat groups and units)."""

from __future__ import annotations

from typing import Any

from conftest import FakeCoordinator, make_entry, silence_state_writes
from homeassistant.components.climate.const import (
    PRESET_AWAY,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.core import HomeAssistant

from custom_components.rensonone import climate as climate_platform
from custom_components.rensonone.api.models import ThermostatGroup, ThermostatUnit
from custom_components.rensonone.climate import (
    OpenMoticsThermostatGroup,
    OpenMoticsThermostatUnit,
)
from custom_components.rensonone.const import PRESET_AUTO


def thermostat_data() -> dict[str, list[Any]]:
    return {
        "thermostatgroups": [
            ThermostatGroup.from_dict(
                {
                    "id": 10,
                    "name": "Ground floor",
                    "capabilities": ["HEATING", "COOLING"],
                    "thermostat_ids": [11, 12],
                    "status": {"mode": "HEATING", "state": "ON"},
                },
            ),
            ThermostatGroup.from_dict(
                {
                    "id": 20,
                    "name": "Empty",
                    "capabilities": ["HEATING"],
                    "thermostat_ids": [99],
                    "status": {"mode": None, "state": "OFF"},
                },
            ),
        ],
        "thermostatunits": [
            ThermostatUnit.from_dict(
                {
                    "id": 11,
                    "name": "Living room",
                    "status": {
                        "state": "ON",
                        "mode": "HEATING",
                        "current_temperature": 20.0,
                        "current_setpoint": 21.0,
                        "active_preset": "AUTO",
                    },
                },
            ),
            ThermostatUnit.from_dict(
                {
                    "id": 12,
                    "name": "Bedroom",
                    "status": {
                        "state": "OFF",
                        "mode": None,
                        "current_temperature": 18.5,
                        "current_setpoint": 19.0,
                        "active_preset": None,
                    },
                },
            ),
            ThermostatUnit.from_dict(
                {
                    "id": 13,
                    "name": "Orphan",
                    "status": {"state": "ON", "mode": "HEATING"},
                },
            ),
        ],
    }


async def setup_climate(
    hass: HomeAssistant,
    data: dict[str, list[Any]],
) -> tuple[list[Any], FakeCoordinator]:
    coordinator = FakeCoordinator(data)
    entry = make_entry(hass, coordinator)
    all_added: list[Any] = []
    await climate_platform.async_setup_entry(
        hass,
        entry,
        lambda new_entities, update_before_add=False: all_added.extend(new_entities),
    )
    silence_state_writes(all_added)
    return all_added, coordinator


async def test_setup_entry_creates_groups_and_member_units_only(
    hass: HomeAssistant,
) -> None:
    added, _ = await setup_climate(hass, thermostat_data())

    groups = [
        entity for entity in added if isinstance(entity, OpenMoticsThermostatGroup)
    ]
    units = [entity for entity in added if isinstance(entity, OpenMoticsThermostatUnit)]
    assert [entity.device_id for entity in groups] == [10]
    assert [entity.device_id for entity in units] == [11, 12]


async def test_setup_entry_without_thermostats_adds_nothing(
    hass: HomeAssistant,
) -> None:
    added, _ = await setup_climate(
        hass,
        {"thermostatgroups": [], "thermostatunits": []},
    )

    assert added == []


async def test_group_without_thermostat_ids_is_skipped(hass: HomeAssistant) -> None:
    """A group whose thermostat_ids is missing does not crash setup."""
    added, _ = await setup_climate(
        hass,
        {
            "thermostatgroups": [
                ThermostatGroup.from_dict({"id": 10, "name": "Ground floor"}),
            ],
            "thermostatunits": [],
        },
    )

    assert added == []


async def test_group_without_capabilities_supports_only_off(
    hass: HomeAssistant,
) -> None:
    """A group whose capabilities is missing only supports the OFF mode."""
    added, _ = await setup_climate(
        hass,
        {
            "thermostatgroups": [
                ThermostatGroup.from_dict(
                    {
                        "id": 10,
                        "name": "Ground floor",
                        "thermostat_ids": [11],
                    },
                ),
            ],
            "thermostatunits": [
                ThermostatUnit.from_dict(
                    {"id": 11, "name": "Living room", "status": {"state": "OFF"}},
                ),
            ],
        },
    )

    assert [entity.device_id for entity in added] == [10, 11]
    assert added[0]._attr_hvac_modes == [HVACMode.OFF]
    assert added[1]._attr_hvac_modes == [HVACMode.OFF]


async def test_hvac_modes_come_from_group_capabilities(hass: HomeAssistant) -> None:
    added, _ = await setup_climate(hass, thermostat_data())

    group = next(
        entity for entity in added if isinstance(entity, OpenMoticsThermostatGroup)
    )
    unit = next(
        entity for entity in added if isinstance(entity, OpenMoticsThermostatUnit)
    )
    assert group._attr_hvac_modes == [HVACMode.OFF, HVACMode.HEAT, HVACMode.COOL]
    assert unit._attr_hvac_modes == [HVACMode.OFF, HVACMode.HEAT, HVACMode.COOL]


async def test_group_hvac_mode_from_status_mode(hass: HomeAssistant) -> None:
    added, _ = await setup_climate(hass, thermostat_data())

    group = next(
        entity for entity in added if isinstance(entity, OpenMoticsThermostatGroup)
    )
    assert group.hvac_mode is HVACMode.HEAT


async def test_unit_hvac_mode_and_action(hass: HomeAssistant) -> None:
    added, _ = await setup_climate(hass, thermostat_data())

    heating, off = [
        entity for entity in added if isinstance(entity, OpenMoticsThermostatUnit)
    ]
    assert heating.hvac_mode is HVACMode.HEAT
    assert heating.hvac_action is HVACAction.HEATING
    assert off.hvac_mode is HVACMode.OFF
    assert off.hvac_action is None


async def test_unit_temperatures_and_preset(hass: HomeAssistant) -> None:
    added, _ = await setup_climate(hass, thermostat_data())

    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 11
    )
    assert unit.native_current_temperature == 20.0
    assert unit.native_target_temperature == 21.0
    assert unit.preset_mode == PRESET_AUTO


async def test_set_hvac_mode_on_calls_client_with_on(hass: HomeAssistant) -> None:
    added, coordinator = await setup_climate(hass, thermostat_data())
    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 12
    )

    await unit.async_set_hvac_mode(HVACMode.HEAT)

    coordinator.omclient.set_thermostat_state.assert_awaited_once_with(12, "ON")
    assert unit.device.status is not None
    assert unit.device.status.state == "ON"


async def test_set_hvac_mode_off_calls_client_with_off(hass: HomeAssistant) -> None:
    added, coordinator = await setup_climate(hass, thermostat_data())
    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 11
    )

    await unit.async_set_hvac_mode(HVACMode.OFF)

    coordinator.omclient.set_thermostat_state.assert_awaited_once_with(11, "OFF")
    assert unit.device.status is not None
    assert unit.device.status.state == "OFF"


async def test_set_temperature_calls_client_and_updates_setpoint(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_climate(hass, thermostat_data())
    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 11
    )

    await unit.async_set_temperature(**{ATTR_TEMPERATURE: 22.5})

    coordinator.omclient.set_thermostat_temperature.assert_awaited_once_with(11, 22.5)
    assert unit.device.status is not None
    assert unit.device.status.current_setpoint == 22.5


async def test_set_temperature_with_hvac_mode_sets_mode_first(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_climate(hass, thermostat_data())
    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 12
    )

    await unit.async_set_temperature(
        **{ATTR_TEMPERATURE: 20.0, "hvac_mode": HVACMode.HEAT},
    )

    coordinator.omclient.set_thermostat_state.assert_awaited_once_with(12, "ON")
    coordinator.omclient.set_thermostat_temperature.assert_awaited_once_with(12, 20.0)


async def test_set_preset_mode_calls_client_and_updates_preset(
    hass: HomeAssistant,
) -> None:
    added, coordinator = await setup_climate(hass, thermostat_data())
    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 11
    )

    await unit.async_set_preset_mode(PRESET_AWAY)

    coordinator.omclient.set_thermostat_preset.assert_awaited_once_with(11, "AWAY")
    assert unit.device.status is not None
    assert unit.device.status.active_preset == "AWAY"


async def test_set_temperature_error_result_refreshes(hass: HomeAssistant) -> None:
    added, coordinator = await setup_climate(hass, thermostat_data())
    coordinator.omclient.set_thermostat_temperature.return_value = {"_error": "boom"}
    unit = next(
        entity
        for entity in added
        if isinstance(entity, OpenMoticsThermostatUnit) and entity.device_id == 11
    )

    await unit.async_set_temperature(**{ATTR_TEMPERATURE: 22.5})

    coordinator.async_refresh.assert_awaited_once()
    assert unit.device.status is not None
    assert unit.device.status.current_setpoint == 21.0
