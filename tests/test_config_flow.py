"""Tests for the Renson One config flow (client credentials + installations).

The token fetch is faked at the ``OpenMoticsOauth2Implementation`` client
boundary and the REST calls at the ``OpenMoticsCloud`` client boundary;
no test touches the raw token URL transport.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator
from unittest.mock import AsyncMock, patch

import pytest
from conftest import make_request_info
from homeassistant import config_entries
from homeassistant.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import (
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestError,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rensonone.api import OpenMoticsCloud, OpenMoticsError
from custom_components.rensonone.api.models import Installation
from custom_components.rensonone.const import CONF_INSTALLATION_ID, DOMAIN, OAUTH2_TOKEN
from custom_components.rensonone.oauth_impl import OpenMoticsOauth2Implementation

TOKEN = {"access_token": "tok", "expires_in": 3600, "expires_at": 9999999999}


@pytest.fixture(autouse=True)
async def _no_websocket(hass: HomeAssistant) -> AsyncGenerator[None]:
    """Prevent the push WebSocket from connecting during entry setup."""
    with patch(
        "custom_components.rensonone.coordinator.OpenMoticsCloudDataUpdateCoordinator.async_start_websocket",
        new=AsyncMock(),
    ):
        yield


@pytest.fixture
def mock_token_request() -> Generator[None]:
    """Make the OAuth2 client return a fresh token."""
    with patch.object(
        OpenMoticsOauth2Implementation,
        "async_refresh_token",
        new=AsyncMock(return_value=dict(TOKEN)),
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


async def test_flow_single_installation_creates_entry_directly(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
    mock_api: None,
) -> None:
    """One installation: no picker, entry is created straight away."""
    with patch.object(
        OpenMoticsCloud,
        "get_installations",
        new=AsyncMock(return_value=[Installation(name="Home", idx=42)]),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"][CONF_CLIENT_ID] == "client-id"
    assert result["data"][CONF_CLIENT_SECRET] == "secret"
    assert result["data"][CONF_INSTALLATION_ID] == 42
    assert result["data"]["token"]["access_token"] == "tok"

    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.state is config_entries.ConfigEntryState.LOADED


async def test_flow_multiple_installations_shows_picker(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
    mock_api: None,
) -> None:
    """Several installations: the user picks one before the entry is created."""
    with patch.object(
        OpenMoticsCloud,
        "get_installations",
        new=AsyncMock(
            return_value=[
                Installation(name="Home", idx=42),
                Installation(name="Office", idx=43),
            ],
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "installation"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_INSTALLATION_ID: 43},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Office"
    assert result["data"][CONF_INSTALLATION_ID] == 43


async def test_flow_skips_already_configured_installations(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
    mock_api: None,
) -> None:
    """Installations already on an entry are filtered out of the picker."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_CLIENT_ID: "client-id",
            CONF_CLIENT_SECRET: "secret",
            "token": dict(TOKEN),
            CONF_INSTALLATION_ID: 42,
        },
        unique_id="rensonone-client-id-42",
    )
    existing.add_to_hass(hass)

    with patch.object(
        OpenMoticsCloud,
        "get_installations",
        new=AsyncMock(
            return_value=[
                Installation(name="Home", idx=42),
                Installation(name="Office", idx=43),
            ],
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )

    # Only the unconfigured installation remains: straight to entry creation.
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Office"
    assert result["data"][CONF_INSTALLATION_ID] == 43


async def test_flow_no_installations_aborts(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
) -> None:
    """No installations reachable: the flow aborts."""
    with patch.object(
        OpenMoticsCloud,
        "get_installations",
        new=AsyncMock(return_value=[]),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_available_installation"


async def test_flow_installations_error_shows_cannot_connect(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
) -> None:
    """A failing installation fetch re-shows the form as cannot_connect."""
    with patch.object(
        OpenMoticsCloud,
        "get_installations",
        new=AsyncMock(side_effect=OpenMoticsError("boom")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_flow_token_failure_shows_error(
    hass: HomeAssistant,
    enable_custom_integrations: None,
) -> None:
    """A failing token request re-shows the form with an error."""
    error = OAuth2TokenRequestError(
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
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "invalid_auth"}


async def test_flow_token_connection_failure_shows_cannot_connect(
    hass: HomeAssistant,
    enable_custom_integrations: None,
) -> None:
    """A token request that never got a response maps to cannot_connect."""
    with patch.object(
        OpenMoticsOauth2Implementation,
        "async_refresh_token",
        new=AsyncMock(
            side_effect=OAuth2TokenRequestConnectionError(domain=DOMAIN),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "secret"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_flow_reauth_updates_entry(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    mock_token_request: None,
    mock_api: None,
) -> None:
    """Reauth re-fetches the token and updates the entry in place."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_CLIENT_ID: "client-id",
            CONF_CLIENT_SECRET: "old-secret",
            "token": {"access_token": "old", "expires_in": 3600, "expires_at": 0},
            CONF_INSTALLATION_ID: 42,
        },
        unique_id="rensonone-client-id-42",
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: ""},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data["token"]["access_token"] == "tok"
    # An empty secret keeps the stored one.
    assert entry.data[CONF_CLIENT_SECRET] == "old-secret"
    assert entry.data[CONF_INSTALLATION_ID] == 42


async def test_flow_reauth_failure_shows_error(
    hass: HomeAssistant,
    enable_custom_integrations: None,
) -> None:
    """A failing token request during reauth re-shows the confirm form."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_CLIENT_ID: "client-id",
            CONF_CLIENT_SECRET: "old-secret",
            "token": {"access_token": "old", "expires_in": 3600, "expires_at": 0},
            CONF_INSTALLATION_ID: 42,
        },
        unique_id="rensonone-client-id-42",
    )
    entry.add_to_hass(hass)

    error = OAuth2TokenRequestError(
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
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CLIENT_ID: "client-id", CONF_CLIENT_SECRET: "new-secret"},
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["errors"] == {"base": "invalid_auth"}
