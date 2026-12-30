"""Shutter model for the OpenMotics cloud API.

Only fields actually read by the integration are mapped; unmapped
API fields are ignored on deserialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin


@dataclass
class Status(DataClassORJSONMixin):
    """Status of a shutter."""

    state: str | None = field(default=None)
    position: int | None = field(default=None)


@dataclass
class Shutter(DataClassORJSONMixin):
    """An OpenMotics shutter."""

    name: str
    idx: int = field(metadata=field_options(alias="id"))
    status: Status
    capabilities: list[str] | None = field(default=None)

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"
