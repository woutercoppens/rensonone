"""OAuth2 implementation for the Renson One cloud.

The Renson One cloud only supports the ``client_credentials`` grant
(Azure AD B2C), so there is no authorize step. The implementation issues
a fresh client-credentials grant on every refresh; there is no
``refresh_token`` to preserve.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import oauth2
from homeassistant.helpers.config_entry_oauth2_flow import (
    AbstractOAuth2BaseImplementation,
)

from .const import CLOUD_SCOPE, OAUTH2_TOKEN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


class OpenMoticsOauth2Implementation(AbstractOAuth2BaseImplementation):
    """Client-credentials OAuth2 implementation for the Renson One cloud."""

    def __init__(
        self,
        hass: HomeAssistant,
        domain: str,
        client_id: str,
        client_secret: str,
        name: str | None = None,
    ) -> None:
        """Initialize the OpenMotics OAuth2 implementation."""
        self.hass = hass
        self._domain = domain
        self._client_id = client_id
        self._client_secret = client_secret
        self._name = name

    @property
    def name(self) -> str:
        """Name of the implementation."""
        return self._name or self._client_id

    @property
    def domain(self) -> str:
        """Domain that is providing the implementation."""
        return self._domain

    async def _async_refresh_token(self, token: dict[str, Any]) -> dict[str, Any]:
        """Fetch a fresh client-credentials token."""
        data, headers = oauth2.client_auth(
            {
                "grant_type": "client_credentials",
                "scope": CLOUD_SCOPE,
            },
            self._client_id,
            self._client_secret,
        )
        return await oauth2.async_token_request(
            self.hass,
            OAUTH2_TOKEN,
            data,
            domain=self._domain,
            headers=headers,
        )
