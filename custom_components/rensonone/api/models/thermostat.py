"""Thermostat models for the OpenMotics cloud API.

Only fields actually read by the integration are mapped; unmapped
API fields are ignored on deserialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin

zombie_groupstatus = {"mode": None, "state": None}
zombie_unitstatus = {
    "state": None,
    "mode": None,
    "current_temperature": None,
    "current_setpoint": None,
    "active_preset": None,
}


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
