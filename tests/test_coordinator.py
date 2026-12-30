"""Tests for the OpenMotics cloud data update coordinator.

``_async_update_data`` is exercised through the real ``OpenMoticsCloud``
client with a session fake routed by URL path; error mapping, WebSocket
event handling and the WebSocket lifecycle are covered at the coordinator
boundary.
"""

from __future__ import annotations

import asyncio
import ssl
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from conftest import FakeResponse, FakeSession, make_request_info
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rensonone.api.models import Output, Sensor
from custom_components.rensonone.const import (
    CLOUD_API_URL,
    CONF_INSTALLATION_ID,
    DOMAIN,
)
from custom_components.rensonone.coordinator import (
    OpenMoticsCloudDataUpdateCoordinator,
)


def make_coordinator(
    hass: HomeAssistant,
    fake_session: FakeSession,
    *,
    data: dict[str, Any] | None = None,
) -> OpenMoticsCloudDataUpdateCoordinator:
    """Build a coordinator whose client talks to ``fake_session``."""
    session = SimpleNamespace(
        token={"access_token": "tok"},
        async_ensure_token_valid=AsyncMock(),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_INSTALLATION_ID: 42} if data is None else data,
        title="Home",
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.rensonone.coordinator.async_get_clientsession",
        return_value=fake_session,
    ):
        return OpenMoticsCloudDataUpdateCoordinator(
            hass,
            session,  # type: ignore[arg-type]
            entry,  # type: ignore[arg-type]
            name="Home",
        )


def full_routes() -> dict[str, FakeResponse | Exception]:
    return {
        "/base/installations/42/outputs": FakeResponse(
            json_data={
                "data": [
                    {
                        "id": 1,
                        "name": "Lamp",
                        "type": "LIGHT",
                        "status": {"on": True, "value": 50},
                    },
                ],
            },
        ),
        "/base/installations/42/lights": FakeResponse(
            json_data={"data": [{"id": 2, "name": "Light", "status": {"on": False}}]},
        ),
        "/base/installations/42/groupactions": FakeResponse(
            json_data={"data": [{"id": 3, "name": "Evening"}]},
        ),
        "/base/installations/42/shutters": FakeResponse(
            json_data={
                "data": [
                    {
                        "id": 4,
                        "name": "Blind",
                        "status": {"state": "UP", "position": 0},
                    },
                ],
            },
        ),
        "/base/installations/42/sensors": FakeResponse(
            json_data={
                "data": [
                    {
                        "id": 5,
                        "name": "Temp",
                        "physical_quantity": "TEMPERATURE",
                        "status": {"temperature": 21.5},
                    },
                ],
            },
        ),
        "/base/installations/42/thermostats/groups": FakeResponse(
            json_data={
                "data": [
                    {
                        "id": 6,
                        "name": "Ground floor",
                        "capabilities": ["HEATING"],
                        "thermostat_ids": [7],
                        "status": {"mode": "HEATING", "state": "ON"},
                    },
                ],
            },
        ),
        "/base/installations/42/thermostats/units": FakeResponse(
            json_data={
                "data": [
                    {
                        "id": 7,
                        "name": "Living room",
                        "status": {
                            "state": "ON",
                            "mode": "HEATING",
                            "current_temperature": 20.0,
                            "current_setpoint": 21.0,
                            "active_preset": "AUTO",
                        },
                    },
                ],
            },
        ),
    }


async def test_async_update_data_fetches_all_collections_via_client(
    hass: HomeAssistant,
) -> None:
    fake_session = FakeSession(full_routes())
    coordinator = make_coordinator(hass, fake_session)

    data = await coordinator._async_update_data()

    assert set(data) == {
        "outputs",
        "lights",
        "groupactions",
        "shutters",
        "sensors",
        "thermostatgroups",
        "thermostatunits",
    }
    assert isinstance(data["outputs"][0], Output)
    assert data["outputs"][0].idx == 1
    assert data["outputs"][0].status is not None
    assert data["outputs"][0].status.on is True
    assert data["lights"][0].status is not None
    assert data["lights"][0].status.on is False
    assert data["groupactions"][0].name == "Evening"
    assert data["shutters"][0].status is not None
    assert data["shutters"][0].status.state == "UP"
    assert data["sensors"][0].status is not None
    assert data["sensors"][0].status.temperature == 21.5
    assert data["thermostatgroups"][0].thermostat_ids == [7]
    assert data["thermostatunits"][0].status is not None
    assert data["thermostatunits"][0].status.current_setpoint == 21.0

    # Every collection went through the client, with the bearer token.
    assert len(fake_session.calls) == 7
    for call in fake_session.calls:
        assert call["method"] == "GET"
        assert call["headers"]["Authorization"] == "Bearer tok"
    assert {call["url"] for call in fake_session.calls} == {
        f"{CLOUD_API_URL}/base/installations/42/outputs",
        f"{CLOUD_API_URL}/base/installations/42/lights",
        f"{CLOUD_API_URL}/base/installations/42/groupactions",
        f"{CLOUD_API_URL}/base/installations/42/shutters",
        f"{CLOUD_API_URL}/base/installations/42/sensors",
        f"{CLOUD_API_URL}/base/installations/42/thermostats/groups",
        f"{CLOUD_API_URL}/base/installations/42/thermostats/units",
    }


async def test_async_update_data_timeout_becomes_update_failed(
    hass: HomeAssistant,
) -> None:
    fake_session = FakeSession(
        {"/base/installations/42/outputs": TimeoutError("slow")},
    )
    coordinator = make_coordinator(hass, fake_session)

    with pytest.raises(UpdateFailed) as excinfo:
        await coordinator._async_update_data()

    assert excinfo.value.translation_key == "update_failed"


async def test_async_update_data_unauthorized_becomes_cannot_authenticate(
    hass: HomeAssistant,
) -> None:
    fake_session = FakeSession(
        {
            "/base/installations/42/outputs": FakeResponse(
                status=401,
                text_data="unauthorized",
            ),
        },
    )
    coordinator = make_coordinator(hass, fake_session)

    with pytest.raises(UpdateFailed) as excinfo:
        await coordinator._async_update_data()

    assert excinfo.value.translation_key == "cannot_authenticate"


async def test_async_update_data_ssl_error_becomes_ssl_failed(
    hass: HomeAssistant,
) -> None:
    fake_session = FakeSession(
        {
            "/base/installations/42/outputs": aiohttp.ClientConnectorSSLError(
                make_request_info(CLOUD_API_URL),
                (),
                ssl.SSLError("bad certificate"),
            ),
        },
    )
    coordinator = make_coordinator(hass, fake_session)

    with pytest.raises(UpdateFailed) as excinfo:
        await coordinator._async_update_data()

    assert excinfo.value.translation_key == "ssl_failed"


async def test_handle_websocket_message_applies_output_change(
    hass: HomeAssistant,
) -> None:
    coordinator = make_coordinator(hass, FakeSession())
    output = Output.from_dict(
        {"id": 1, "name": "Lamp", "type": "LIGHT", "status": {"on": False, "value": 0}},
    )
    coordinator.data = {"outputs": [output]}
    coordinator.async_set_updated_data = MagicMock()  # type: ignore[method-assign]

    coordinator._handle_websocket_message(
        {
            "type": "OUTPUT_CHANGE",
            "data": {"id": 1, "status": {"on": True, "value": 80}},
        },
    )

    assert output.status is not None
    assert output.status.on is True
    assert output.status.value == 80
    coordinator.async_set_updated_data.assert_called_once_with(coordinator.data)


async def test_handle_websocket_message_applies_sensor_bare_value(
    hass: HomeAssistant,
) -> None:
    coordinator = make_coordinator(hass, FakeSession())
    sensor = Sensor.from_dict(
        {
            "id": 5,
            "name": "Temp",
            "physical_quantity": "TEMPERATURE",
            "status": {"temperature": 20.0},
        },
    )
    coordinator.data = {"sensors": [sensor]}
    coordinator.async_set_updated_data = MagicMock()  # type: ignore[method-assign]

    coordinator._handle_websocket_message(
        {"type": "SENSOR_CHANGE", "data": {"id": 5, "value": 22.5}},
    )

    assert sensor.status is not None
    assert sensor.status.temperature == 22.5
    coordinator.async_set_updated_data.assert_called_once()


async def test_handle_websocket_message_ignores_unknown_and_malformed(
    hass: HomeAssistant,
) -> None:
    coordinator = make_coordinator(hass, FakeSession())
    coordinator.data = {
        "outputs": [Output.from_dict({"id": 1, "name": "Lamp", "type": "LIGHT"})],
    }
    coordinator.async_set_updated_data = MagicMock()  # type: ignore[method-assign]

    # Unknown device id.
    coordinator._handle_websocket_message(
        {"type": "OUTPUT_CHANGE", "data": {"id": 999, "status": {"on": True}}},
    )
    # Unknown event type.
    coordinator._handle_websocket_message(
        {"type": "SCENE_CHANGE", "data": {"id": 1, "status": {"on": True}}},
    )
    # Malformed payloads.
    coordinator._handle_websocket_message({"data": {"id": 1}})
    coordinator._handle_websocket_message({"type": "OUTPUT_CHANGE"})
    coordinator._handle_websocket_message(
        {"type": "OUTPUT_CHANGE", "data": {"id": "x"}},
    )

    coordinator.async_set_updated_data.assert_not_called()


async def test_handle_websocket_message_without_data_is_noop(
    hass: HomeAssistant,
) -> None:
    coordinator = make_coordinator(hass, FakeSession())
    coordinator.async_set_updated_data = MagicMock()  # type: ignore[method-assign]

    coordinator._handle_websocket_message(
        {"type": "OUTPUT_CHANGE", "data": {"id": 1, "status": {"on": True}}},
    )

    coordinator.async_set_updated_data.assert_not_called()


class FakeWebSocketClient:
    """Records construction; run() blocks until cancelled."""

    instances: list[FakeWebSocketClient] = []

    def __init__(
        self,
        *,
        session: Any,
        token_provider: Any,
        installation_id: int | None,
        on_message: Any,
    ) -> None:
        self.session = session
        self.token_provider = token_provider
        self.installation_id = installation_id
        self.on_message = on_message
        type(self).instances.append(self)

    async def run(self) -> None:
        await asyncio.Event().wait()


async def test_start_and_stop_websocket(hass: HomeAssistant) -> None:
    FakeWebSocketClient.instances.clear()
    coordinator = make_coordinator(hass, FakeSession())

    with (
        patch(
            "custom_components.rensonone.coordinator.OpenMoticsCloudWebSocket",
            FakeWebSocketClient,
        ),
        patch(
            "custom_components.rensonone.coordinator.async_get_clientsession",
            return_value=FakeSession(),
        ),
    ):
        await coordinator.async_start_websocket()
        # Idempotent: a second start does not create another client.
        await coordinator.async_start_websocket()

    assert len(FakeWebSocketClient.instances) == 1
    client = FakeWebSocketClient.instances[0]
    assert client.installation_id == 42
    assert client.on_message == coordinator._handle_websocket_message
    assert coordinator._ws_task is not None

    await coordinator.async_stop_websocket()
    assert coordinator._ws_task is None
    assert coordinator._ws_client is None

    # Stopping again with no task is a no-op.
    await coordinator.async_stop_websocket()


async def test_start_websocket_without_installation_id_is_noop(
    hass: HomeAssistant,
) -> None:
    FakeWebSocketClient.instances.clear()
    coordinator = make_coordinator(hass, FakeSession(), data={})

    with patch(
        "custom_components.rensonone.coordinator.OpenMoticsCloudWebSocket",
        FakeWebSocketClient,
    ):
        await coordinator.async_start_websocket()

    assert FakeWebSocketClient.instances == []
    assert coordinator._ws_task is None
