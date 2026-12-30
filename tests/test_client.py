"""Tests for the flat OpenMotics cloud client."""

from __future__ import annotations

from typing import Any, cast

import aiohttp
import pytest

from custom_components.rensonone.api import (
    AuthenticationError,
    OpenMoticsCloud,
    OpenMoticsConnectionError,
    OpenMoticsConnectionTimeoutError,
)
from custom_components.rensonone.api.models import Output, Sensor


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
                request_info=None,  # type: ignore[arg-type]
                history=(),
                status=self.status,
                message=f"HTTP {self.status}",
            )

    async def json(self) -> object:
        return self._json_data

    async def text(self) -> str:
        return self._text_data


class FakeSession:
    """Records request calls and returns queued FakeResponses."""

    def __init__(self, *responses: FakeResponse) -> None:
        self._responses = list(responses)
        self.calls: list[dict] = []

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
        return self._responses.pop(0)


def make_client(session: FakeSession, **kwargs: Any) -> OpenMoticsCloud:
    return OpenMoticsCloud(
        token="test-token",
        session=cast("aiohttp.ClientSession", session),
        installation_id=42,
        **kwargs,
    )


async def test_get_outputs_uses_control_filter_and_deserializes() -> None:
    session = FakeSession(
        FakeResponse(
            json_data={
                "data": [
                    {
                        "id": 1,
                        "name": "Lamp",
                        "type": "LIGHT",
                        "status": {"on": True, "value": 50},
                    },
                    {"id": 2, "name": "Outlet", "type": "OUTLET"},
                ],
            },
        ),
    )
    client = make_client(session)

    outputs = await client.get_outputs()

    assert len(outputs) == 2
    assert isinstance(outputs[0], Output)
    assert outputs[0].idx == 1
    assert outputs[0].status is not None
    assert outputs[0].status.on is True
    assert outputs[0].status.value == 50
    # Missing status gets the zombie default.
    assert outputs[1].status is not None
    assert outputs[1].status.on is None
    assert outputs[1].status.value is None

    call = session.calls[0]
    assert call["method"] == "GET"
    assert call["url"].endswith("/base/installations/42/outputs")
    assert call["params"] == {"filter": '{"usage":"CONTROL"}'}
    assert call["headers"]["Authorization"] == "Bearer test-token"


async def test_get_installations_uses_no_installation_id() -> None:
    session = FakeSession(
        FakeResponse(json_data={"data": [{"id": 7, "name": "Home"}]}),
    )
    client = make_client(session)

    installations = await client.get_installations()

    assert installations[0].idx == 7
    assert installations[0].name == "Home"
    assert session.calls[0]["url"].endswith("/base/installations")


async def test_get_sensors_zombie_status() -> None:
    session = FakeSession(
        FakeResponse(
            json_data={
                "data": [
                    {"id": 3, "name": "Climate", "physical_quantity": "TEMPERATURE"},
                ],
            },
        ),
    )
    client = make_client(session)

    sensors = await client.get_sensors()

    assert isinstance(sensors[0], Sensor)
    assert sensors[0].status is not None
    assert sensors[0].status.temperature is None
    assert sensors[0].status.humidity is None


async def test_turn_on_output_clamps_value() -> None:
    session = FakeSession(
        FakeResponse(json_data={"_error": None}),
        FakeResponse(json_data={"_error": None}),
        FakeResponse(json_data={"_error": None}),
    )
    client = make_client(session)

    await client.turn_on_output(5, 150)
    await client.turn_on_output(5, -10)
    await client.turn_on_output(5)

    assert session.calls[0]["json"] == {"value": 100}
    assert session.calls[1]["json"] == {"value": 0}
    assert session.calls[2]["json"] == {}
    assert session.calls[0]["url"].endswith("/base/installations/42/outputs/5/turn_on")


async def test_turn_off_output_all_vs_single() -> None:
    session = FakeSession(
        FakeResponse(json_data={"_error": None}),
        FakeResponse(json_data={"_error": None}),
    )
    client = make_client(session)

    await client.turn_off_output()
    await client.turn_off_output(9)

    assert session.calls[0]["url"].endswith("/base/installations/42/outputs/turn_off")
    assert session.calls[1]["url"].endswith("/base/installations/42/outputs/9/turn_off")


async def test_change_shutter_position_sends_json_object() -> None:
    """Regression test: the payload must be a dict, not a JSON string."""
    session = FakeSession(FakeResponse(json_data={"_error": None}))
    client = make_client(session)

    await client.change_shutter_position(3, 25)

    assert session.calls[0]["json"] == {"position": 25}
    assert session.calls[0]["url"].endswith(
        "/base/installations/42/shutters/3/change_position",
    )


async def test_set_thermostat_temperature_uses_setpoint() -> None:
    session = FakeSession(FakeResponse(json_data={"_error": None}))
    client = make_client(session)

    await client.set_thermostat_temperature(11, 21.5)

    assert session.calls[0]["json"] == {"temperature": 21.5}
    assert session.calls[0]["url"].endswith(
        "/base/installations/42/thermostats/units/11/setpoint",
    )


async def test_unauthorized_raises_authentication_error() -> None:
    session = FakeSession(FakeResponse(status=401, text_data="unauthorized"))
    client = make_client(session)

    with pytest.raises(AuthenticationError):
        await client.get_outputs()


async def test_server_error_raises_connection_error() -> None:
    session = FakeSession(FakeResponse(status=500, text_data="boom"))
    client = make_client(session)

    with pytest.raises(OpenMoticsConnectionError):
        await client.get_outputs()


async def test_timeout_raises_timeout_error() -> None:
    class TimeoutSession(FakeSession):
        async def request(self, *args: object, **kwargs: object) -> FakeResponse:
            raise TimeoutError

    client = make_client(TimeoutSession())

    with pytest.raises(OpenMoticsConnectionTimeoutError):
        await client.get_outputs()


async def test_token_refresh_method_runs_before_request() -> None:
    async def refresh() -> str:
        return "fresh-token"

    session = FakeSession(FakeResponse(json_data={"data": []}))
    client = make_client(session, token_refresh_method=refresh)

    await client.get_outputs()

    assert client.token == "fresh-token"
    assert session.calls[0]["headers"]["Authorization"] == "Bearer fresh-token"
