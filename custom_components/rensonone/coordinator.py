"""DataUpdateCoordinator for the Renson One (cloud) integration."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    AuthenticationError,
    OpenMoticsCloud,
    OpenMoticsConnectionError,
    OpenMoticsConnectionSslError,
    OpenMoticsConnectionTimeoutError,
)
from .api.websocket import OpenMoticsCloudWebSocket
from .const import CONF_INSTALLATION_ID, DEFAULT_SCAN_INTERVAL, DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

    from . import RensonOneRuntimeData

_LOGGER = logging.getLogger(__name__)

type OpenMoticsCloudConfigEntry = ConfigEntry["RensonOneRuntimeData"]

# Pushed event types mapped to the coordinator.data collection they update.
_WS_EVENT_COLLECTIONS = {
    "OUTPUT_CHANGE": "outputs",
    "SENSOR_CHANGE": "sensors",
    "SHUTTER_CHANGE": "shutters",
    "THERMOSTAT_CHANGE": "thermostatunits",
    "THERMOSTAT_GROUP_CHANGE": "thermostatgroups",
}


class OpenMoticsCloudDataUpdateCoordinator(
    DataUpdateCoordinator[dict[str, list[Any]]],
):
    """Query OpenMotics cloud devices and keep track of seen conditions."""

    def __init__(
        self,
        hass: HomeAssistant,
        session: OAuth2Session,
        entry: OpenMoticsCloudConfigEntry,
        *,
        name: str,
    ) -> None:
        """Initialize the OpenMotics cloud coordinator."""
        super().__init__(
            hass=hass,
            logger=_LOGGER,
            name=name or DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.session = session
        self._entry = entry
        self._install_id = entry.data.get(CONF_INSTALLATION_ID)
        self._ws_client: OpenMoticsCloudWebSocket | None = None
        self._ws_task: asyncio.Task[None] | None = None

        async def async_token_refresh() -> str:
            await session.async_ensure_token_valid()
            return session.token["access_token"]

        self._token_provider = async_token_refresh

        self._omclient = OpenMoticsCloud(
            token=session.token["access_token"],
            session=async_get_clientsession(hass),
            token_refresh_method=async_token_refresh,
            installation_id=self._install_id,
        )

    async def _async_update_data(self) -> dict[str, list[Any]]:
        """Fetch data from API endpoint.

        This is the place to pre-process the data to lookup tables
        so entities can quickly look up their data.
        """
        try:
            (
                my_outputs,
                my_lights,
                my_groupactions,
                my_shutters,
                my_sensors,
                my_thermostatgroups,
                my_thermostatunits,
            ) = await asyncio.gather(
                self._omclient.get_outputs(),
                self._omclient.get_lights(),
                self._omclient.get_groupactions(),
                self._omclient.get_shutters(),
                self._omclient.get_sensors(),
                self._omclient.get_thermostat_groups(),
                self._omclient.get_thermostat_units(),
            )
        except (OpenMoticsConnectionTimeoutError, OpenMoticsConnectionError) as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": repr(err)},
            ) from err
        except OpenMoticsConnectionSslError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="ssl_failed",
                translation_placeholders={"error": repr(err)},
            ) from err
        # Expired credentials are refreshed automatically on the next
        # request, so surface them as an update failure instead of
        # ConfigEntryAuthFailed (which would disable the entry).
        # See https://developers.home-assistant.io/docs/integration_setup_failures#handling-expired-credentials
        except AuthenticationError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_authenticate",
                translation_placeholders={"error": repr(err)},
            ) from err
        except Exception as err:
            _LOGGER.exception("Unexpected error during _async_update_data")
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="exception_occurred",
                translation_placeholders={"error": repr(err)},
            ) from err

        # Store data in a way Home Assistant can easily consume it
        return {
            "outputs": my_outputs,
            "lights": my_lights,
            "groupactions": my_groupactions,
            "shutters": my_shutters,
            "sensors": my_sensors,
            "thermostatgroups": my_thermostatgroups,
            "thermostatunits": my_thermostatunits,
        }

    @property
    def omclient(self) -> OpenMoticsCloud:
        """Return the backend client."""
        return self._omclient

    @property
    def install_id(self) -> int | None:
        """Return the installation ID."""
        return self._install_id

    async def async_start_websocket(self) -> None:
        """Start the push WebSocket connection (idempotent)."""
        if self._ws_task is not None or self._install_id is None:
            return
        self._ws_client = OpenMoticsCloudWebSocket(
            session=async_get_clientsession(self.hass),
            token_provider=self._token_provider,
            installation_id=self._install_id,
            on_message=self._handle_websocket_message,
        )
        # Background task: a plain hass.async_create_task() would be
        # tracked in hass._tasks and block Home Assistant startup until
        # TIMEOUT_EVENT_START expires, since run() never returns.
        self._ws_task = self._entry.async_create_background_task(
            self.hass,
            self._ws_client.run(),
            name=f"{DOMAIN} websocket",
        )

    async def async_stop_websocket(self) -> None:
        """Stop the push WebSocket connection, awaiting its task."""
        if self._ws_task is None:
            return
        self._ws_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._ws_task
        self._ws_task = None
        self._ws_client = None

    def _handle_websocket_message(self, message: dict[str, Any]) -> None:
        """Apply a pushed event to coordinator data and notify entities."""
        if not self.data:
            return
        parsed = self._parse_ws_event(message)
        if parsed is None:
            return
        event_type, collection, data, device_id = parsed
        for device in self.data.get(collection, []):
            if device.idx != device_id:
                continue
            if self._apply_ws_update(device, event_type, data):
                _LOGGER.debug(
                    "Applied WS event %s for device %s",
                    event_type,
                    device_id,
                )
                self.async_set_updated_data(self.data)
            else:
                _LOGGER.info("WS message without a usable status: %s", message)
            return
        _LOGGER.info("WS event for unknown device %s: %s", device_id, message)

    def _parse_ws_event(
        self,
        message: dict[str, Any],
    ) -> tuple[str, str, dict[str, Any], int] | None:
        """Extract (event_type, collection, data, device_id) from a message."""
        event_type = message.get("type") or message.get("event")
        if isinstance(event_type, dict):
            event_type = event_type.get("type")
        if not isinstance(event_type, str):
            _LOGGER.info("Ignoring WS message without a type: %s", message)
            return None
        collection = _WS_EVENT_COLLECTIONS.get(event_type)
        data = message.get("data")
        if collection is None or not isinstance(data, dict):
            _LOGGER.info("Ignoring WS message: %s", message)
            return None
        raw_id = data.get("id")
        if not isinstance(raw_id, (int, str)):
            _LOGGER.info("WS message without a numeric id: %s", message)
            return None
        try:
            device_id = int(raw_id)
        except ValueError:
            _LOGGER.info("WS message without a numeric id: %s", message)
            return None
        return event_type, collection, data, device_id

    @staticmethod
    def _apply_ws_update(
        device: Any,
        event_type: str,
        data: dict[str, Any],
    ) -> bool:
        """Apply a pushed status/value to a device. Return True if applied."""
        if isinstance(data.get("status"), dict) and device.status is not None:
            for key, value in data["status"].items():
                if hasattr(device.status, key):
                    setattr(device.status, key, value)
            return True
        if (
            event_type == "SENSOR_CHANGE"
            and isinstance(data.get("value"), (int, float))
            and getattr(device, "physical_quantity", None)
            and device.status is not None
        ):
            # Local-gateway shape: a bare value for the sensor's quantity.
            attr = device.physical_quantity.lower()
            if hasattr(device.status, attr):
                setattr(device.status, attr, data["value"])
                return True
        return False
