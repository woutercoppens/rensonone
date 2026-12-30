"""Diagnostics support for the Renson One integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_CLIENT_SECRET
from homeassistant.core import HomeAssistant

from .coordinator import OpenMoticsCloudConfigEntry

# The OAuth2 token lives under "token" in the entry data; the nested
# access/refresh keys are redacted too in case the shape ever flattens.
# The client secret is stored in the entry data and must never leak.
TO_REDACT = {"token", "access_token", "refresh_token", CONF_CLIENT_SECRET}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    config_entry: OpenMoticsCloudConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = config_entry.runtime_data.coordinator
    return {
        "config_entry_data": async_redact_data(config_entry.data, TO_REDACT),
        "config_entry_options": async_redact_data(config_entry.options, TO_REDACT),
        "last_update_success": coordinator.last_update_success,
        "coordinator_data": {
            collection: [device.to_dict() for device in devices]
            for collection, devices in (coordinator.data or {}).items()
        },
    }
