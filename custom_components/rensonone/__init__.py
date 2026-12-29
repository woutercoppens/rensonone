"""The Renson One integration (cloud-only OpenMotics)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import PLATFORMS
from .coordinator import (
    OpenMoticsCloudConfigEntry,
    OpenMoticsCloudDataUpdateCoordinator,
)
from .oauth_impl import OpenMoticsOauth2Implementation

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

type RensonOneConfigEntry = OpenMoticsCloudConfigEntry


@dataclass
class RensonOneRuntimeData:
    """Runtime data for a Renson One config entry."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
) -> bool:
    """Set up Renson One from a config entry (cloud OAuth2)."""
    implementation = OpenMoticsOauth2Implementation(
        hass,
        entry.domain,
        entry.data[CONF_CLIENT_ID],
        entry.data[CONF_CLIENT_SECRET],
    )
    oauth2_session = OAuth2Session(hass, entry, implementation)

    try:
        await oauth2_session.async_ensure_token_valid()
    except ConfigEntryAuthFailed, ConfigEntryNotReady:
        # OAuth2TokenRequestReauthError / OAuth2TokenRequestConnectionError
        # arrive as these subclasses; let them propagate so HA reauths/retries.
        raise
    except Exception as err:
        _LOGGER.exception("Unexpected error during async_setup_entry")
        raise ConfigEntryNotReady from err

    coordinator = OpenMoticsCloudDataUpdateCoordinator(
        hass,
        session=oauth2_session,
        entry=entry,
        name=entry.title,
    )

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = RensonOneRuntimeData(coordinator=coordinator)

    await coordinator.async_start_websocket()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
) -> bool:
    """Unload a config entry."""
    await entry.runtime_data.coordinator.async_stop_websocket()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
