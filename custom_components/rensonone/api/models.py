"""Models for the OpenMotics cloud API.

Only fields actually read by the integration are mapped; unmapped
API fields are ignored on deserialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin

zombie_output_status = {"on": None, "value": None}
zombie_sensor_status = {
    "humidity": None,
    "temperature": None,
    "brightness": None,
    "power": None,
}
zombie_groupstatus = {"mode": None, "state": None}
zombie_unitstatus = {
    "state": None,
    "mode": None,
    "current_temperature": None,
    "current_setpoint": None,
    "active_preset": None,
}


@dataclass
class GroupAction(DataClassORJSONMixin):
    """An OpenMotics group action (scene)."""

    idx: int = field(metadata=field_options(alias="id"))
    name: str | None = field(default=None)

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


@dataclass
class Installation(DataClassORJSONMixin):
    """An OpenMotics installation."""

    name: str
    idx: int = field(metadata=field_options(alias="id"))

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


@dataclass
class LightStatus(DataClassORJSONMixin):
    """Status of a light."""

    on: bool | None = field(default=None)
    value: int | None = field(default=None)


@dataclass
class Light(DataClassORJSONMixin):
    """An OpenMotics light."""

    idx: int = field(metadata=field_options(alias="id"))
    name: str | None = field(default=None)
    capabilities: list[Any] | None = field(default=None)
    status: LightStatus | None = field(default=None)

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


@dataclass
class OutputStatus(DataClassORJSONMixin):
    """Status of an output."""

    on: bool | None = field(default=None)
    value: int | None = field(default=None)


@dataclass
class Output(DataClassORJSONMixin):
    """An OpenMotics output."""

    name: str
    idx: int = field(metadata=field_options(alias="id"))
    output_type: str = field(metadata=field_options(alias="type"))
    capabilities: list[Any] | None = field(default=None)
    status: OutputStatus | None = field(default=None)

    @classmethod
    def __post_deserialize__(
        cls,
        obj: Output,
    ) -> Output:
        """Fill in a default (zombie) status when the API omits one.

        Guards the integration against ``None`` status objects when the
        cloud returns a device without a status payload.
        """
        if not obj.status:
            obj.status = OutputStatus.from_dict(zombie_output_status)
        return obj

    def __str__(self) -> str:
        """Return ``{idx}_{name}_{output_type}`` for this output."""
        return f"{self.idx}_{self.name}_{self.output_type}"


@dataclass
class SensorStatus(DataClassORJSONMixin):
    """Status of a sensor."""

    humidity: float | None = field(default=None)
    temperature: float | None = field(default=None)
    brightness: int | None = field(default=None)
    power: float | None = field(default=None)


@dataclass
class Sensor(DataClassORJSONMixin):
    """An OpenMotics sensor."""

    idx: int = field(metadata=field_options(alias="id"))
    name: str
    physical_quantity: str | None = field(default=None)
    status: SensorStatus | None = field(default=None)

    @classmethod
    def __post_deserialize__(
        cls,
        obj: Sensor,
    ) -> Sensor:
        """Fill in a default (zombie) status when the API omits one.

        Guards the integration against ``None`` status objects when the
        cloud returns a device without a status payload.
        """
        if not obj.status:
            obj.status = SensorStatus.from_dict(zombie_sensor_status)
        return obj

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


@dataclass
class ShutterStatus(DataClassORJSONMixin):
    """Status of a shutter."""

    state: str | None = field(default=None)
    position: int | None = field(default=None)


@dataclass
class Shutter(DataClassORJSONMixin):
    """An OpenMotics shutter."""

    name: str
    idx: int = field(metadata=field_options(alias="id"))
    status: ShutterStatus
    capabilities: list[str] | None = field(default=None)

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


@dataclass
class GroupStatus(DataClassORJSONMixin):
    """Status of a thermostat group."""

    mode: str | None = field(default=None)
    state: str | None = field(default=None)


@dataclass
class UnitStatus(DataClassORJSONMixin):
    """Status of a thermostat unit."""

    state: str | None = field(default=None)
    mode: str | None = field(default=None)
    current_temperature: float | None = field(default=None)
    current_setpoint: float | None = field(default=None)
    active_preset: str | None = field(default=None)


@dataclass
class ThermostatGroup(DataClassORJSONMixin):
    """An OpenMotics thermostat group."""

    idx: int = field(metadata=field_options(alias="id"))
    name: str
    capabilities: list[Any] | None = field(default=None)
    thermostat_ids: list[Any] | None = field(default=None)
    status: GroupStatus | None = field(default=None)

    @classmethod
    def __post_deserialize__(
        cls,
        obj: ThermostatGroup,
    ) -> ThermostatGroup:
        """Fill in a default (zombie) status when the API omits one.

        Guards the integration against ``None`` status objects when the
        cloud returns a device without a status payload.
        """
        if not obj.status:
            obj.status = GroupStatus.from_dict(zombie_groupstatus)
        return obj

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


@dataclass
class ThermostatUnit(DataClassORJSONMixin):
    """An OpenMotics thermostat unit."""

    name: str
    idx: int = field(metadata=field_options(alias="id"))
    status: UnitStatus | None = field(default=None)

    @classmethod
    def __post_deserialize__(
        cls,
        obj: ThermostatUnit,
    ) -> ThermostatUnit:
        """Fill in a default (zombie) status when the API omits one.

        Guards the integration against ``None`` status objects when the
        cloud returns a device without a status payload.
        """
        if not obj.status:
            obj.status = UnitStatus.from_dict(zombie_unitstatus)
        return obj

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"


__all__ = [
    "GroupAction",
    "GroupStatus",
    "Installation",
    "Light",
    "LightStatus",
    "Output",
    "OutputStatus",
    "Sensor",
    "SensorStatus",
    "Shutter",
    "ShutterStatus",
    "ThermostatGroup",
    "ThermostatUnit",
    "UnitStatus",
]
