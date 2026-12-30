"""Single cloud client for the OpenMotics API.

Cloud-only: there is exactly one client, so the request machinery,
exceptions and resource accessors all live in this one module.
"""

from __future__ import annotations

import asyncio
import logging
import socket
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, TypeVar

import aiohttp
from mashumaro.mixins.orjson import DataClassORJSONMixin
from yarl import URL

from ..__version__ import __version__
from ..const import CLOUD_API_URL
from .models import (
    GroupAction,
    Installation,
    Light,
    Output,
    Sensor,
    Shutter,
    ThermostatGroup,
    ThermostatUnit,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

_LOGGER = logging.getLogger(__name__)

_T = TypeVar("_T", bound=DataClassORJSONMixin)

# Renson cloud uses by default usage=CONTROL filter
# https://api.openmotics.com/api/v1.1/base/installations/1/outputs?filter={%22usage%22:%22CONTROL%22}
CONTROL_FILTER = {"filter": '{"usage":"CONTROL"}'}


class OpenMoticsError(Exception):
    """Generic OpenMotics exception."""


class OpenMoticsConnectionSslError(OpenMoticsError):
    """OpenMotics connection SSL exception."""


class OpenMoticsConnectionError(OpenMoticsError):
    """OpenMotics connection exception."""


class OpenMoticsConnectionTimeoutError(OpenMoticsConnectionError):
    """OpenMotics connection timeout exception."""


class AuthenticationError(OpenMoticsError):
    """Exception raised when the user credentials are not valid."""


class OpenMoticsCloud:
    """Client for the OpenMotics cloud API."""

    def __init__(
        self,
        token: str,
        *,
        request_timeout: int = 8,
        session: aiohttp.ClientSession,
        token_refresh_method: Callable[[], Awaitable[str]] | None = None,
        installation_id: int | None = None,
        base_url: str = CLOUD_API_URL,
    ) -> None:
        """Initialize connection with the OpenMotics cloud API.

        Args:
            token: Authentication token.
            request_timeout: Max timeout (seconds) for API requests.
            session: Shared, aiohttp client session.
            token_refresh_method: Async function to refresh the token.
            installation_id: Installation the session is scoped to.
            base_url: Cloud API base URL.

        """
        self.user_agent = f"PyHARensonOne/{__version__}"
        self.token = token.strip() if token else None
        self.request_timeout = request_timeout
        self.session = session
        self.token_refresh_method = token_refresh_method
        self.base_url = base_url
        self._installation_id = installation_id

    @property
    def debug_enabled(self) -> bool:
        """Return True when debug logging is enabled for this client."""
        return _LOGGER.isEnabledFor(logging.DEBUG)

    @staticmethod
    def _value_payload(value: int | None) -> dict[str, Any]:
        """Build a payload with a 0-100 clamped value, or empty when None."""
        if value is None:
            return {}
        return {"value": max(0, min(value, 100))}

    # Read methods -------------------------------------------------------

    async def get_installations(self) -> list[Installation]:
        """List all installations visible to the credentials.

        Returns:
            Deserialized :class:`Installation` objects.

        """
        return await self._get_list("/base/installations", Installation)

    async def get_outputs(self) -> list[Output]:
        """List all outputs of the configured installation.

        Only controllable outputs are requested (``CONTROL_FILTER``).

        Returns:
            Deserialized :class:`Output` objects.

        """
        return await self._get_list(
            self._installation_path("outputs"),
            Output,
            params=CONTROL_FILTER,
        )

    async def get_lights(self) -> list[Light]:
        """List all lights of the configured installation.

        Returns:
            Deserialized :class:`Light` objects.

        """
        return await self._get_list(self._installation_path("lights"), Light)

    async def get_groupactions(self) -> list[GroupAction]:
        """List all group actions (scenes) of the configured installation.

        Only controllable group actions are requested
        (``CONTROL_FILTER``).

        Returns:
            Deserialized :class:`GroupAction` objects.

        """
        return await self._get_list(
            self._installation_path("groupactions"),
            GroupAction,
            params=CONTROL_FILTER,
        )

    async def get_shutters(self) -> list[Shutter]:
        """List all shutters of the configured installation.

        Only controllable shutters are requested (``CONTROL_FILTER``).

        Returns:
            Deserialized :class:`Shutter` objects.

        """
        return await self._get_list(
            self._installation_path("shutters"),
            Shutter,
            params=CONTROL_FILTER,
        )

    async def get_sensors(self) -> list[Sensor]:
        """List all sensors of the configured installation.

        Returns:
            Deserialized :class:`Sensor` objects.

        """
        return await self._get_list(self._installation_path("sensors"), Sensor)

    async def get_thermostat_groups(self) -> list[ThermostatGroup]:
        """List all thermostat groups of the configured installation.

        Returns:
            Deserialized :class:`ThermostatGroup` objects.

        """
        return await self._get_list(
            self._installation_path("thermostats", "groups"),
            ThermostatGroup,
        )

    async def get_thermostat_units(self) -> list[ThermostatUnit]:
        """List all thermostat units of the configured installation.

        Returns:
            Deserialized :class:`ThermostatUnit` objects.

        """
        return await self._get_list(
            self._installation_path("thermostats", "units"),
            ThermostatUnit,
        )

    # Action methods -----------------------------------------------------

    async def toggle_output(self, output_id: int) -> Any:
        """Toggle a specified output.

        Args:
            output_id: ID of the output to toggle.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("outputs", output_id, "toggle"),
        )

    async def turn_on_output(
        self,
        output_id: int,
        value: int | None = None,
    ) -> Any:
        """Turn on a specified output.

        Args:
            output_id: ID of the output to turn on.
            value: Brightness/dimmer level, clamped to the range 0-100.
                When ``None``, the output turns on without a level.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("outputs", output_id, "turn_on"),
            self._value_payload(value),
        )

    async def turn_off_output(self, output_id: int | None = None) -> Any:
        """Turn off a specified output, or all outputs when no id is given.

        Args:
            output_id: ID of the output to turn off. When ``None``, every
                output of the installation is turned off.

        Returns:
            Raw response from the API.

        """
        if output_id is None:
            path = self._installation_path("outputs", "turn_off")
        else:
            path = self._installation_path("outputs", output_id, "turn_off")
        return await self._post(path)

    async def turn_on_light(
        self,
        light_id: int,
        value: int | None = None,
    ) -> Any:
        """Turn on a specified light.

        Args:
            light_id: ID of the light to turn on.
            value: Brightness level, clamped to the range 0-100. When
                ``None``, the light turns on without a level.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("lights", light_id, "turn_on"),
            self._value_payload(value),
        )

    async def turn_off_light(self, light_id: int | None = None) -> Any:
        """Turn off a specified light, or all lights when no id is given.

        Args:
            light_id: ID of the light to turn off. When ``None``, every
                light of the installation is turned off.

        Returns:
            Raw response from the API.

        """
        if light_id is None:
            path = self._installation_path("lights", "turn_off")
        else:
            path = self._installation_path("lights", light_id, "turn_off")
        return await self._post(path)

    async def trigger_groupaction(self, groupaction_id: int) -> Any:
        """Trigger a specified group action (scene).

        Args:
            groupaction_id: ID of the group action to trigger.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("groupactions", groupaction_id, "trigger"),
        )

    async def move_shutter_up(self, shutter_id: int) -> Any:
        """Move the specified shutter fully upwards (open).

        Args:
            shutter_id: ID of the shutter to open.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("shutters", shutter_id, "open"),
        )

    async def move_shutter_down(self, shutter_id: int) -> Any:
        """Move the specified shutter fully downwards (close).

        Args:
            shutter_id: ID of the shutter to close.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("shutters", shutter_id, "close"),
        )

    async def stop_shutter(self, shutter_id: int) -> Any:
        """Stop any movement of the specified shutter.

        Args:
            shutter_id: ID of the shutter to stop.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("shutters", shutter_id, "stop"),
        )

    async def change_shutter_position(
        self,
        shutter_id: int,
        position: int,
    ) -> Any:
        """Change the position of the specified shutter.

        Args:
            shutter_id: ID of the shutter to move.
            position: Target position (0-100).

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("shutters", shutter_id, "change_position"),
            {"position": position},
        )

    async def set_thermostat_state(
        self,
        thermostatunit_id: int,
        state: str,
    ) -> Any:
        """Set the state of a thermostat unit.

        Args:
            thermostatunit_id: ID of the thermostat unit.
            state: Desired state, ``"ON"`` or ``"OFF"``.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path("thermostats", "units", thermostatunit_id, "state"),
            {"state": state},
        )

    async def set_thermostat_temperature(
        self,
        thermostatunit_id: int,
        temperature: float,
    ) -> Any:
        """Set the temperature setpoint of a thermostat unit.

        Args:
            thermostatunit_id: ID of the thermostat unit.
            temperature: Target temperature in degrees Celsius.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path(
                "thermostats",
                "units",
                thermostatunit_id,
                "setpoint",
            ),
            {"temperature": temperature},
        )

    async def set_thermostat_preset(
        self,
        thermostatunit_id: int,
        preset: str,
    ) -> Any:
        """Set the preset of a thermostat unit.

        Args:
            thermostatunit_id: ID of the thermostat unit.
            preset: Desired preset, one of ``"AUTO"``, ``"AWAY"``,
                ``"PARTY"`` or ``"VACATION"``.

        Returns:
            Raw response from the API.

        """
        return await self._post(
            self._installation_path(
                "thermostats",
                "units",
                thermostatunit_id,
                "preset",
            ),
            {"preset": preset},
        )

    # HTTP plumbing ------------------------------------------------------

    def _installation_path(self, *parts: str | int) -> str:
        """Build a path under the configured installation.

        Args:
            *parts: Path segments appended after the installation ID.

        Returns:
            API path of the form ``/base/installations/{id}/<parts...>``.

        """
        return f"/base/installations/{self._installation_id}/" + "/".join(
            str(part) for part in parts
        )

    async def _get_list(
        self,
        path: str,
        model: type[_T],
        *,
        params: dict[str, Any] | None = None,
    ) -> list[_T]:
        """GET a collection endpoint and deserialize its ``data`` list.

        Args:
            path: API path of the collection endpoint.
            model: Mashumaro model class to deserialize each item into.
            params: Optional query parameters sent with the request.

        Returns:
            List of deserialized model objects.

        """
        body = await self._request(
            path,
            method=aiohttp.hdrs.METH_GET,
            params=params,
        )
        return [model.from_dict(item) for item in body["data"]]

    async def _post(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        """POST to an action endpoint, returning the raw response.

        Args:
            path: API path of the action endpoint.
            payload: Optional JSON body to send.

        Returns:
            Parsed response body (JSON or text), as returned by
            :meth:`_request`.

        """
        return await self._request(path, json=payload)

    async def _request(
        self,
        path: str,
        *,
        method: str = aiohttp.hdrs.METH_POST,
        json: Any = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        """Make a request to the OpenMotics cloud API.

        Args:
            path: API path.
            method: HTTP method (default: POST).
            json: JSON body to send.
            params: Query parameters.

        Returns:
            Response JSON or text.

        Raises:
            OpenMoticsConnectionError: Communication error.
            OpenMoticsConnectionSslError: SSL error.
            OpenMoticsConnectionTimeoutError: Timeout error.
            AuthenticationError: Token expired or invalid.

        """
        if self.token_refresh_method is not None:
            self.token = await self.token_refresh_method()

        url = self._get_url(path)

        try:
            return await self._do_request(url, method, json, params)
        except TimeoutError as err:
            msg = "Timeout occurred while connecting to OpenMotics API."
            raise OpenMoticsConnectionTimeoutError(msg) from err
        except aiohttp.ClientConnectorSSLError as err:
            msg = "Error with SSL certificate."
            raise OpenMoticsConnectionSslError(msg) from err
        except aiohttp.ClientResponseError as err:
            if err.status in (
                HTTPStatus.UNAUTHORIZED,
                HTTPStatus.FORBIDDEN,
            ):  # 401, 403
                raise AuthenticationError from err
            msg = (
                f"Authentication Error occurred: {err.status}, message='{err.message}'"
            )
            raise OpenMoticsConnectionError(msg) from err
        except (socket.gaierror, aiohttp.ClientError) as err:
            msg = "Error occurred while communicating with OpenMotics API."
            raise OpenMoticsConnectionError(msg) from err
        except Exception as err:
            msg = (
                "Unexpected error occurred while communicating "
                f"with OpenMotics API: {err}"
            )
            raise OpenMoticsError(msg) from err

    async def _do_request(
        self,
        url: str,
        method: str,
        json: Any,
        params: dict[str, Any] | None,
    ) -> Any:
        """Execute one HTTP request and parse its response body."""
        if self.debug_enabled:
            _LOGGER.debug("Making %s request to %s", method, url)

        async with asyncio.timeout(self.request_timeout):
            response = await self.session.request(
                method,
                url,
                json=json,
                params=params,
                headers=self._auth_headers(),
            )

        if self.debug_enabled:
            _LOGGER.debug(
                "Received API response from url: %s, code: %s",
                url,
                response.status,
            )

        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")
        if "application/json" in content_type:
            return await response.json()
        return await response.text()

    def _get_url(self, path: str) -> str:
        """Construct the full URL for an API path.

        Args:
            path: API path to append to :attr:`base_url`.

        Returns:
            Normalized absolute URL as a string.

        """
        return str(URL(f"{self.base_url}{path}"))

    def _auth_headers(self) -> dict[str, str]:
        """Build headers with the authentication token.

        Always includes ``User-Agent`` and ``Accept``; adds an
        ``Authorization: Bearer`` header when a token is available.

        Returns:
            Header dictionary for the request.

        """
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers


__all__ = [
    "AuthenticationError",
    "OpenMoticsCloud",
    "OpenMoticsConnectionError",
    "OpenMoticsConnectionSslError",
    "OpenMoticsConnectionTimeoutError",
    "OpenMoticsError",
]
