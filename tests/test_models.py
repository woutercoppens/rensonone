"""Tests for the API data models (deserialization and zombie defaults)."""

from __future__ import annotations

import pytest
from mashumaro.exceptions import MissingField

from custom_components.rensonone.api.models import (
    GroupAction,
    Installation,
    Light,
    Output,
    Sensor,
    Shutter,
    ThermostatGroup,
    ThermostatUnit,
)


def test_output_deserializes_aliases_and_status() -> None:
    output = Output.from_dict(
        {"id": 1, "name": "Lamp", "type": "LIGHT", "status": {"on": True, "value": 50}},
    )

    assert output.idx == 1
    assert output.name == "Lamp"
    assert output.output_type == "LIGHT"
    assert output.status is not None
    assert output.status.on is True
    assert output.status.value == 50
    assert str(output) == "1_Lamp_LIGHT"


def test_output_without_status_gets_zombie_default() -> None:
    output = Output.from_dict({"id": 2, "name": "Outlet", "type": "OUTLET"})

    assert output.status is not None
    assert output.status.on is None
    assert output.status.value is None


def test_sensor_without_status_gets_zombie_default() -> None:
    sensor = Sensor.from_dict(
        {"id": 3, "name": "Climate", "physical_quantity": "TEMPERATURE"},
    )

    assert sensor.status is not None
    assert sensor.status.temperature is None
    assert sensor.status.humidity is None
    assert sensor.status.brightness is None
    assert sensor.status.power is None
    assert str(sensor) == "3_Climate"


def test_sensor_deserializes_status_values() -> None:
    sensor = Sensor.from_dict(
        {
            "id": 4,
            "name": "Temp",
            "physical_quantity": "TEMPERATURE",
            "status": {"temperature": 21.5, "humidity": 45.0},
        },
    )

    assert sensor.status is not None
    assert sensor.status.temperature == 21.5
    assert sensor.status.humidity == 45.0
    assert sensor.status.brightness is None


def test_light_without_status_stays_none() -> None:
    """Lights have no zombie default; a missing status stays None."""
    light = Light.from_dict({"id": 5, "name": "Lamp"})

    assert light.idx == 5
    assert light.status is None
    assert light.capabilities is None
    assert str(light) == "5_Lamp"


def test_shutter_requires_status() -> None:
    with pytest.raises(MissingField):
        Shutter.from_dict({"id": 6, "name": "Blind"})

    shutter = Shutter.from_dict(
        {"id": 6, "name": "Blind", "status": {"state": "UP", "position": 0}},
    )
    assert shutter.status.state == "UP"
    assert shutter.status.position == 0
    assert str(shutter) == "6_Blind"


def test_group_action_defaults() -> None:
    action = GroupAction.from_dict({"id": 7})

    assert action.idx == 7
    assert action.name is None
    assert str(action) == "7_None"

    named = GroupAction.from_dict({"id": 8, "name": "Evening"})
    assert str(named) == "8_Evening"


def test_thermostat_group_without_status_gets_zombie_default() -> None:
    group = ThermostatGroup.from_dict(
        {"id": 9, "name": "Ground floor", "capabilities": ["HEATING"]},
    )

    assert group.status is not None
    assert group.status.mode is None
    assert group.status.state is None
    assert group.thermostat_ids is None
    assert str(group) == "9_Ground floor"


def test_thermostat_unit_without_status_gets_zombie_default() -> None:
    unit = ThermostatUnit.from_dict({"id": 10, "name": "Living room"})

    assert unit.status is not None
    assert unit.status.state is None
    assert unit.status.mode is None
    assert unit.status.current_temperature is None
    assert unit.status.current_setpoint is None
    assert unit.status.active_preset is None
    assert str(unit) == "10_Living room"


def test_installation_deserializes_alias() -> None:
    installation = Installation.from_dict({"id": 42, "name": "Home"})

    assert installation.idx == 42
    assert installation.name == "Home"
    assert str(installation) == "42_Home"
