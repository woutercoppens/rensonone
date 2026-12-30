"""Output model for the OpenMotics cloud API.

Only fields actually read by the integration are mapped; unmapped
API fields are ignored on deserialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from mashumaro import field_options
from mashumaro.mixins.orjson import DataClassORJSONMixin

zombie_status = {"on": None, "value": None}


@dataclass
class Status(DataClassORJSONMixin):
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
    status: Status | None = field(default=None)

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
            obj.status = Status.from_dict(zombie_status)
        return obj

    def __str__(self) -> str:
        """Return ``{idx}_{name}_{output_type}`` for this output."""
        return f"{self.idx}_{self.name}_{self.output_type}"
