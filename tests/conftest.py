"""Shared fakes and helpers for the Renson One test suite.

HTTP is faked at the aiohttp-session boundary: tests drive the real
``OpenMoticsCloud`` client and record what it would have sent, instead of
patching transport helpers or constructing raw URLs. Platform tests fake
the coordinator and talk to the platform through ``coordinator.omclient``,
the same client boundary production code uses.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import aiohttp
from homeassistant.core import HomeAssistant
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

from custom_components.rensonone.const import CLOUD_API_URL, DOMAIN


def make_request_info(
    url: str,
    method: str = "GET",
) -> aiohttp.client_reqrep.RequestInfo:
    """Build an aiohttp RequestInfo for ``url`` (for raised errors only)."""
    return aiohttp.client_reqrep.RequestInfo(
        method=method,
        url=URL(url),
        headers=CIMultiDictProxy(CIMultiDict()),
        real_url=URL(url),
    )


class FakeResponse:
    """Minimal stand-in for aiohttp.ClientResponse."""

    def __init__(
        self,
        status: int = 200,
        json_data: object = None,
        text_data: str = "",
        content_type: str = "application/json",
    ) -> None:
        self.status = status
        self._json_data = json_data
        self._text_data = text_data
        self.headers = {"Content-Type": content_type}

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise aiohttp.ClientResponseError(
                request_info=make_request_info(CLOUD_API_URL),
                history=(),
                status=self.status,
                message=f"HTTP {self.status}",
            )

    async def json(self) -> object:
        return self._json_data

    async def text(self) -> str:
        return self._text_data


class FakeSession:
    """aiohttp.ClientSession stand-in routing by URL path suffix.

    ``routes`` maps a path suffix (e.g. ``"/base/installations/42/outputs"``)
    to the FakeResponse (or Exception) returned for requests ending with it.
    Unmatched requests get an empty ``{"data": []}`` response.
    """

    def __init__(
        self,
        routes: dict[str, FakeResponse | Exception] | None = None,
    ) -> None:
        self.routes = routes or {}
        self.calls: list[dict[str, Any]] = []

    async def request(
        self,
        method: str,
        url: str,
        *,
        json: object = None,
        params: dict | None = None,
        headers: dict | None = None,
    ) -> FakeResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "json": json,
                "params": params,
                "headers": headers,
            },
        )
        for suffix, outcome in self.routes.items():
            if url.endswith(suffix):
                if isinstance(outcome, Exception):
                    raise outcome
                return outcome
        return FakeResponse(json_data={"data": []})


class FakeOmClient:
    """Stand-in for OpenMoticsCloud recording action calls.

    Every action method returns a successful ``{"_error": None}`` response
    unless the test overrides the mock's return value.
    """

    def __init__(self) -> None:
        self.turn_on_output = AsyncMock(return_value={"_error": None})
        self.turn_off_output = AsyncMock(return_value={"_error": None})
        self.toggle_output = AsyncMock(return_value={"_error": None})
        self.turn_on_light = AsyncMock(return_value={"_error": None})
        self.turn_off_light = AsyncMock(return_value={"_error": None})
        self.trigger_groupaction = AsyncMock(return_value={"_error": None})
        self.move_shutter_up = AsyncMock(return_value={"_error": None})
        self.move_shutter_down = AsyncMock(return_value={"_error": None})
        self.stop_shutter = AsyncMock(return_value={"_error": None})
        self.change_shutter_position = AsyncMock(return_value={"_error": None})
        self.set_thermostat_state = AsyncMock(return_value={"_error": None})
        self.set_thermostat_temperature = AsyncMock(return_value={"_error": None})
        self.set_thermostat_preset = AsyncMock(return_value={"_error": None})


class FakeCoordinator:
    """Stand-in for OpenMoticsCloudDataUpdateCoordinator."""

    def __init__(
        self,
        data: dict[str, list[Any]] | None = None,
        *,
        install_id: int | None = 42,
    ) -> None:
        self.data = data if data is not None else {}
        self.install_id = install_id
        self.omclient = FakeOmClient()
        self.async_refresh = AsyncMock()
        self.async_set_updated_data = MagicMock()


def make_entry(
    hass: HomeAssistant,
    coordinator: Any,
    data: dict[str, Any] | None = None,
) -> Any:
    """Create a MockConfigEntry wired to ``coordinator`` as runtime data."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN, data=data or {}, title="Test")
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(coordinator=coordinator)  # type: ignore[attr-defined]
    return entry


def collect_entities() -> tuple[list[Any], Any]:
    """Return (added, async_add_entities callback) collecting entities."""
    added: list[Any] = []
    return added, added.extend


def silence_state_writes(entities: list[Any]) -> None:
    """Prevent async_write_ha_state from raising on un-added entities."""
    for entity in entities:
        entity.async_write_ha_state = MagicMock()
