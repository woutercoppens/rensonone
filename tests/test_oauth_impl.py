"""Tests for the client-credentials OAuth2 implementation."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.rensonone.const import CLOUD_SCOPE, OAUTH2_TOKEN
from custom_components.rensonone.oauth_impl import OpenMoticsOauth2Implementation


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

    with patch(
        "custom_components.rensonone.oauth_impl.oauth2.async_token_request",
        new=AsyncMock(return_value={"access_token": "abc", "expires_in": 3600}),
    ) as token_request:
        token = await impl._async_refresh_token({})

    assert token == {"access_token": "abc", "expires_in": 3600}
    token_request.assert_awaited_once()
    args, kwargs = token_request.call_args
    assert args[1] == OAUTH2_TOKEN
    assert kwargs["domain"] == "rensonone.client-id"
    # client_secret_post: credentials go in the body, not a header.
    assert args[2] == {
        "grant_type": "client_credentials",
        "scope": CLOUD_SCOPE,
        "client_id": "client-id",
        "client_secret": "client-secret",
    }
    assert kwargs["headers"] == {}


async def test_async_refresh_token_normalizes_expiry() -> None:
    impl = make_impl()
    before = time.time()

    with patch(
        "custom_components.rensonone.oauth_impl.oauth2.async_token_request",
        new=AsyncMock(return_value={"access_token": "abc", "expires_in": "3600"}),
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
    from aiohttp import client_reqrep
    from homeassistant.exceptions import OAuth2TokenRequestError
    from multidict import CIMultiDict, CIMultiDictProxy
    from yarl import URL

    impl = make_impl()
    error = OAuth2TokenRequestError(
        request_info=client_reqrep.RequestInfo(
            method="POST",
            url=URL("https://example.invalid/token"),
            headers=CIMultiDictProxy(CIMultiDict()),
            real_url=URL("https://example.invalid/token"),
        ),
        status=400,
        message="bad",
        domain="rensonone",
    )
    with (
        patch(
            "custom_components.rensonone.oauth_impl.oauth2.async_token_request",
            new=AsyncMock(side_effect=error),
        ),
        pytest.raises(OAuth2TokenRequestError),
    ):
        await impl.async_refresh_token({})
