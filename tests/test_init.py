"""Tests for integration setup and unload.

The OAuth2 token fetch is faked at the ``OpenMoticsOauth2Implementation``
client boundary and the REST calls at the ``OpenMoticsCloud`` client
boundary; the WebSocket lifecycle is stubbed out.
"""

from __future__ import annotations

import time
from collections.abc import AsyncGenerator, Generator
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from conftest import make_request_info
from homeassistant import config_entries
from homeassistant.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import OAuth2TokenRequestReauthError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rensonone.api import OpenMoticsCloud
from custom_components.rensonone.const import CONF_INSTALLATION_ID, DOMAIN, OAUTH2_TOKEN
from custom_components.rensonone.coordinator import (
    OpenMoticsCloudDataUpdateCoordinator,
)
from custom_components.rensonone.oauth_impl import OpenMoticsOauth2Implementation


@pytest.fixture(autouse=True)
async def _no_websocket(
    hass: HomeAssistant,
) -> AsyncGenerator[SimpleNamespace]:
    """Prevent the push WebSocket from connecting during entry setup."""
    start = AsyncMock()
    stop = AsyncMock()
    with (
        patch(
            "custom_components.rensonone.coordinator.OpenMoticsCloudDataUpdateCoordinator.async_start_websocket",
            new=start,
        ),
        patch(
            "custom_components.rensonone.coordinator.OpenMoticsCloudDataUpdateCoordinator.async_stop_websocket",
            new=stop,
        ),
    ):
        yield SimpleNamespace(start=start, stop=stop)


@pytest.fixture
def mock_token_request() -> Generator[None]:
    """Make the OAuth2 client return a fresh token."""
    with patch.object(
        OpenMoticsOauth2Implementation,
        "async_refresh_token",
        new=AsyncMock(
            return_value={
                "access_token": "tok",
                "expires_in": 3600,
                "expires_at": time.time() + 3600,
            },
        ),
    ):
        yield


@pytest.fixture
def mock_api() -> Generator[None]:
    """Make all REST calls return empty collections."""
    with (
        patch.object(OpenMoticsCloud, "get_outputs", new=AsyncMock(return_value=[])),
        patch.object(OpenMoticsCloud, "get_lights", new=AsyncMock(return_value=[])),
        patch.object(
            OpenMoticsCloud,
            "get_groupactions",
            new=AsyncMock(return_value=[]),
        ),
        patch.object(OpenMoticsCloud, "get_shutters", new=AsyncMock(return_value=[])),
        patch.object(OpenMoticsCloud, "get_sensors", new=AsyncMock(return_value=[])),
        patch.object(
            OpenMoticsCloud,
            "get_thermostat_groups",
            new=AsyncMock(return_value=[]),
        ),
        patch.object(
            OpenMoticsCloud,
            "get_thermostat_units",
            new=AsyncMock(return_value=[]),
        ),
    ):
        yield


def make_test_entry() -> MockConfigEntry:
    """A config entry with a stale token so setup refreshes it."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        data={
            CONF_CLIENT_ID: "client-id",
            CONF_CLIENT_SECRET: "secret",
            "token": {"access_token": "stale", "expires_in": 3600, "expires_at": 0},
            CONF_INSTALLATION_ID: 42,
        },
        unique_id="rensonone-client-id-42",
    )


async def test_async_setup_entry_wires_coordinator_and_starts_websocket(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
    mock_api: None,
    _no_websocket: SimpleNamespace,
) -> None:
    entry = make_test_entry()
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is config_entries.ConfigEntryState.LOADED
    coordinator = entry.runtime_data.coordinator
    assert isinstance(coordinator, OpenMoticsCloudDataUpdateCoordinator)
    assert coordinator.install_id == 42
    assert coordinator.data == {
        "outputs": [],
        "lights": [],
        "groupactions": [],
        "shutters": [],
        "sensors": [],
        "thermostatgroups": [],
        "thermostatunits": [],
    }
    _no_websocket.start.assert_awaited_once()


async def test_async_unload_entry_stops_websocket(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
    mock_api: None,
    _no_websocket: SimpleNamespace,
) -> None:
    entry = make_test_entry()
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED
    _no_websocket.stop.assert_awaited_once()


async def test_async_setup_entry_auth_failure_fails_setup(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_api: None,
) -> None:
    """A reauth error from the token client fails setup instead of retrying."""
    error = OAuth2TokenRequestReauthError(
        request_info=make_request_info(OAUTH2_TOKEN, method="POST"),
        status=400,
        message="bad",
        domain=DOMAIN,
    )
    with patch.object(
        OpenMoticsOauth2Implementation,
        "async_refresh_token",
        new=AsyncMock(side_effect=error),
    ):
        entry = make_test_entry()
        entry.add_to_hass(hass)

        assert not await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
