"""Adds config flow for Renson One (cloud-only).

The Renson One cloud only supports the ``client_credentials`` grant, so the
flow collects ``client_id`` and ``client_secret`` directly, fetches a token,
and lists the installations reachable with those credentials. When exactly
one installation is available the entry is created straight away; with
several, the user picks one. The entry title is the installation's name.
"""

from __future__ import annotations

import logging
from typing import Any

import probatio
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET
from homeassistant.exceptions import (
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestError,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    AuthenticationError,
    Installation,
    OpenMoticsCloud,
    OpenMoticsError,
)
from .const import CONF_INSTALLATION_ID, DOMAIN
from .oauth_impl import OpenMoticsOauth2Implementation

_LOGGER = logging.getLogger(__name__)


class RensonOneConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Renson One (cloud only)."""

    VERSION = 1

    def __init__(self) -> None:
        """Instantiate the config flow."""
        self._client_id: str = ""
        self._client_secret: str = ""
        self._token: dict[str, Any] = {}
        self._installations: list[Installation] = []

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ask for client credentials, then fetch the installations."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._client_id = user_input[CONF_CLIENT_ID]
            self._client_secret = user_input[CONF_CLIENT_SECRET]
            try:
                await self._async_fetch_token()
            except OAuth2TokenRequestConnectionError:
                errors["base"] = "cannot_connect"
            except OAuth2TokenRequestError:
                errors["base"] = "invalid_auth"
            else:
                try:
                    await self._async_fetch_installations()
                except AuthenticationError, OpenMoticsError:
                    errors["base"] = "cannot_connect"
                else:
                    if not self._installations:
                        return self.async_abort(reason="no_available_installation")
                    if len(self._installations) == 1:
                        return await self._async_create_entry(self._installations[0])
                    return await self.async_step_installation()

        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_CLIENT_ID): str,
                    probatio.Required(CONF_CLIENT_SECRET): str,
                },
            ),
            errors=errors,
            description_placeholders={CONF_CLIENT_ID: self._client_id},
        )

    async def async_step_installation(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ask the user to select the installation to use."""
        if user_input is not None:
            installation = next(
                inst
                for inst in self._installations
                if inst.idx == user_input[CONF_INSTALLATION_ID]
            )
            return await self._async_create_entry(installation)

        return self.async_show_form(
            step_id="installation",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_INSTALLATION_ID): probatio.In(
                        {inst.idx: inst.name for inst in self._installations},
                    ),
                },
            ),
        )

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> ConfigFlowResult:
        """Handle re-authentication with Renson One (cloud only)."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ask for new credentials and update the entry in place."""
        return await self._async_step_credentials(user_input, step_id="reauth_confirm")

    async def async_step_reconfigure(
        self,
        entry_data: dict[str, Any],
    ) -> ConfigFlowResult:
        """Handle reconfiguration by re-entering the credentials."""
        return await self.async_step_reconfigure_confirm()

    async def async_step_reconfigure_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ask for new credentials and update the entry in place."""
        return await self._async_step_credentials(
            user_input,
            step_id="reconfigure_confirm",
        )

    async def _async_step_credentials(
        self,
        user_input: dict[str, Any] | None,
        *,
        step_id: str,
    ) -> ConfigFlowResult:
        """Re-validate credentials and update the entry in place."""
        entry = (
            self._get_reauth_entry()
            if self.source == SOURCE_REAUTH
            else self._get_reconfigure_entry()
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            self._client_id = user_input[CONF_CLIENT_ID]
            # An empty secret keeps the one already stored on the entry.
            self._client_secret = (
                user_input.get(CONF_CLIENT_SECRET) or entry.data[CONF_CLIENT_SECRET]
            )
            try:
                await self._async_fetch_token()
            except OAuth2TokenRequestConnectionError:
                errors["base"] = "cannot_connect"
            except OAuth2TokenRequestError:
                errors["base"] = "invalid_auth"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        **entry.data,
                        CONF_CLIENT_ID: self._client_id,
                        CONF_CLIENT_SECRET: self._client_secret,
                        "token": self._token,
                    },
                )

        return self.async_show_form(
            step_id=step_id,
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_CLIENT_ID,
                        default=entry.data.get(CONF_CLIENT_ID, ""),
                    ): str,
                    probatio.Optional(CONF_CLIENT_SECRET): str,
                },
            ),
            errors=errors,
        )

    async def _async_fetch_token(self) -> None:
        """Fetch a fresh client-credentials token for the entered credentials."""
        implementation = OpenMoticsOauth2Implementation(
            self.hass,
            DOMAIN,
            self._client_id,
            self._client_secret,
        )
        self._token = await implementation.async_refresh_token({})

    async def _async_fetch_installations(self) -> None:
        """Fetch the installations reachable with the fetched token."""
        client = OpenMoticsCloud(
            token=self._token["access_token"],
            session=async_get_clientsession(self.hass),
        )
        configured = {
            entry.data[CONF_INSTALLATION_ID]
            for entry in self._async_current_entries()
            if CONF_INSTALLATION_ID in entry.data
        }
        self._installations = [
            installation
            for installation in await client.get_installations()
            if installation.idx not in configured
        ]

    async def _async_create_entry(self, installation: Installation) -> ConfigFlowResult:
        """Create the config entry for the selected installation."""
        await self.async_set_unique_id(
            f"rensonone-{self._client_id}-{installation.idx}",
        )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=installation.name,
            data={
                CONF_CLIENT_ID: self._client_id,
                CONF_CLIENT_SECRET: self._client_secret,
                "token": self._token,
                CONF_INSTALLATION_ID: installation.idx,
            },
        )
