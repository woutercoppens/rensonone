"""Tests for the sensor platform."""

from __future__ import annotations

from typing import Any

from conftest import FakeCoordinator, collect_entities, make_entry
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import PERCENTAGE, UnitOfPower, UnitOfTemperature
from homeassistant.core import HomeAssistant

from custom_components.rensonone import sensor as sensor_platform
from custom_components.rensonone.api.models import Sensor


def sensors_data() -> dict[str, list[Any]]:
    return {
        "sensors": [
            Sensor.from_dict(
                {
                    "id": 1,
                    "name": "Temp",
                    "physical_quantity": "TEMPERATURE",
                    "status": {"temperature": 21.5},
                },
            ),
            Sensor.from_dict(
                {
                    "id": 2,
                    "name": "Humidity",
                    "physical_quantity": "HUMIDITY",
                    "status": {"humidity": 45.0},
                },
            ),
            Sensor.from_dict(
                {
                    "id": 3,
                    "name": "CO2",
                    "physical_quantity": "CO2",
                    "status": {},
                },
            ),
            Sensor.from_dict(
                {
                    "id": 4,
                    "name": "NOT_IN_USE",
                    "physical_quantity": "TEMPERATURE",
                    "status": {"temperature": 20.0},
                },
            ),
            Sensor.from_dict(
                {
                    "id": 5,
                    "name": "Power",
                    "physical_quantity": "POWER",
                    "status": {"power": 120.0},
                },
            ),
        ],
    }


async def setup_sensors(
    hass: HomeAssistant,
    data: dict[str, list[Any]],
) -> tuple[list[Any], FakeCoordinator]:
    coordinator = FakeCoordinator(data)
    entry = make_entry(hass, coordinator)
    added, callback = collect_entities()
    await sensor_platform.async_setup_entry(hass, entry, callback)
    return added, coordinator


async def test_setup_entry_creates_known_quantities_only(
    hass: HomeAssistant,
) -> None:
    added, _ = await setup_sensors(hass, sensors_data())

    assert [entity.device_id for entity in added] == [1, 2, 5]


async def test_setup_entry_without_sensors_adds_nothing(hass: HomeAssistant) -> None:
    added, _ = await setup_sensors(hass, {"sensors": []})

    assert added == []


async def test_descriptions_map_quantity_to_device_class(hass: HomeAssistant) -> None:
    added, _ = await setup_sensors(hass, sensors_data())

    assert added[0].entity_description.device_class is SensorDeviceClass.TEMPERATURE
    assert (
        added[0].entity_description.native_unit_of_measurement
        is UnitOfTemperature.CELSIUS
    )
    assert added[1].entity_description.device_class is SensorDeviceClass.HUMIDITY
    assert added[1].entity_description.native_unit_of_measurement is PERCENTAGE
    assert added[2].entity_description.device_class is SensorDeviceClass.POWER
    assert added[2].entity_description.native_unit_of_measurement is UnitOfPower.WATT


async def test_native_value_reads_matching_status_field(hass: HomeAssistant) -> None:
    added, _ = await setup_sensors(hass, sensors_data())

    assert added[0].native_value == 21.5
    assert added[1].native_value == 45.0
    assert added[2].native_value == 120.0


async def test_native_value_none_when_status_field_missing(
    hass: HomeAssistant,
) -> None:
    added, _ = await setup_sensors(
        hass,
        {
            "sensors": [
                Sensor.from_dict(
                    {
                        "id": 1,
                        "name": "Temp",
                        "physical_quantity": "TEMPERATURE",
                    },
                ),
            ],
        },
    )

    assert added[0].native_value is None
