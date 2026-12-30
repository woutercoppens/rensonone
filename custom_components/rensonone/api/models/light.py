"""Light model for the OpenMotics cloud API.

Only fields actually read by the integration are mapped; unmapped
API fields are ignored on deserialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin


@dataclass
class Status(DataClassORJSONMixin):
    """Status of a light."""

    on: bool | None = field(default=None)
    value: int | None = field(default=None)


@dataclass
class Light(DataClassORJSONMixin):
    """An OpenMotics light."""

    idx: int = field(metadata=field_options(alias="id"))
    name: str | None = field(default=None)
    capabilities: list[Any] | None = field(default=None)
    status: Status | None = field(default=None)

    def __str__(self) -> str:
        """Return ``{idx}_{name}`` for this object."""
        return f"{self.idx}_{self.name}"
