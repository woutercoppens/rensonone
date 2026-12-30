"""Tests for the client-credentials OAuth2 implementation.

The token request is faked at the aiohttp-session boundary: the real
``homeassistant.helpers.oauth2.async_token_request`` runs and the tests
record what the implementation would have POSTed, instead of patching
the transport helper or building raw URL errors by hand.
"""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import MagicMock, patch

import aiohttp
import pytest
from conftest import make_request_info
from homeassistant.exceptions import OAuth2TokenRequestError

from custom_components.rensonone.const import CLOUD_SCOPE, OAUTH2_TOKEN
from custom_components.rensonone.oauth_impl import OpenMoticsOauth2Implementation


class FakeTokenResponse:
    """Minimal stand-in for the token endpoint's aiohttp response."""

    def __init__(
        self,
        status: int = 200,
        json_data: Any = None,
        text_data: str = "",
    ) -> None:
        self.status = status
        self._json_data = json_data
        self._text_data = text_data
        self.headers: dict[str, str] = {}

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise aiohttp.ClientResponseError(
                request_info=make_request_info(OAUTH2_TOKEN, method="POST"),
                history=(),
                status=self.status,
                message="token request failed",
            )

    async def json(self) -> Any:
        return self._json_data

    async def text(self) -> str:
        return self._text_data


class FakeTokenSession:
    """Records token POSTs and returns queued FakeTokenResponses."""

    def __init__(self, *responses: FakeTokenResponse) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def post(
        self,
        url: str,
        *,
        data: Any = None,
        headers: Any = None,
        allow_redirects: bool = True,
    ) -> FakeTokenResponse:
        self.calls.append(
            {
                "url": url,
                "data": data,
                "headers": headers,
                "allow_redirects": allow_redirects,
            },
        )
        return self._responses.pop(0)


def make_impl() -> OpenMoticsOauth2Implementation:
    return OpenMoticsOauth2Implementation(
        MagicMock(),
        domain="rensonone.client-id",
        client_id="client-id",
        client_secret="client-secret",
        name="Test credential",
    )


async def test_refresh_token_posts_client_credentials_grant() -> None:
    impl = make_impl()
    session = FakeTokenSession(
        FakeTokenResponse(json_data={"access_token": "abc", "expires_in": 3600}),
    )

    with patch(
        "homeassistant.helpers.oauth2.async_get_clientsession",
        return_value=session,
    ):
        token = await impl._async_refresh_token({})

    assert token == {"access_token": "abc", "expires_in": 3600}
    assert len(session.calls) == 1
    call = session.calls[0]
    assert call["url"] == OAUTH2_TOKEN
    # client_secret_post: credentials go in the body, not a header.
    assert call["data"] == {
        "grant_type": "client_credentials",
        "scope": CLOUD_SCOPE,
        "client_id": "client-id",
        "client_secret": "client-secret",
    }
    assert call["headers"] == {}


async def test_async_refresh_token_normalizes_expiry() -> None:
    impl = make_impl()
    before = time.time()
    session = FakeTokenSession(
        FakeTokenResponse(json_data={"access_token": "abc", "expires_in": "3600"}),
    )

    with patch(
        "homeassistant.helpers.oauth2.async_get_clientsession",
        return_value=session,
    ):
        token = await impl.async_refresh_token({})

    assert token["expires_in"] == 3600
    assert isinstance(token["expires_in"], int)
    assert before + 3600 <= token["expires_at"] <= time.time() + 3600


def test_name_and_domain_properties() -> None:
    impl = make_impl()
    assert impl.name == "Test credential"
    assert impl.domain == "rensonone.client-id"

    unnamed = OpenMoticsOauth2Implementation(
        MagicMock(),
        domain="rensonone.client-id",
        client_id="client-id",
        client_secret="s",
    )
    assert unnamed.name == "client-id"


async def test_token_error_propagates() -> None:
    """A 4xx from the token endpoint surfaces as OAuth2TokenRequestError."""
    impl = make_impl()
    session = FakeTokenSession(
        FakeTokenResponse(
            status=400,
            text_data='{"error": "invalid_client"}',
        ),
    )

    with (
        patch(
            "homeassistant.helpers.oauth2.async_get_clientsession",
            return_value=session,
        ),
        pytest.raises(OAuth2TokenRequestError),
    ):
        await impl.async_refresh_token({})

    assert len(session.calls) == 1
    assert session.calls[0]["url"] == OAUTH2_TOKEN
