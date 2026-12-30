"""Sensor model for the OpenMotics cloud API.

Only fields actually read by the integration are mapped; unmapped
API fields are ignored on deserialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin

zombie_status = {
    "humidity": None,
    "temperature": None,
    "brightness": None,
    "power": None,
}


@dataclass
class Status(DataClassORJSONMixin):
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
    status: Status | None = field(default=None)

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
            obj.status = Status.from_dict(zombie_status)
        return obj

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"
