"""Tests for the cloud WebSocket push client."""

from __future__ import annotations

import asyncio
import base64
from typing import Any

import aiohttp
import msgpack
import pytest

from custom_components.rensonone.api.websocket import (
    INITIAL_BACKOFF,
    OpenMoticsCloudWebSocket,
)


class FakeWSMessage:
    """Minimal stand-in for aiohttp.WSMessage."""

    def __init__(
        self,
        msg_type: aiohttp.WSMsgType,
        data: str | bytes | None = None,
        json_data: dict | None = None,
    ) -> None:
        self.type = msg_type
        self.data = data
        self._json_data = json_data

    def json(self) -> dict:
        assert self._json_data is not None
        return self._json_data


class FakeWebSocket:
    """Replays canned messages, then closes."""

    def __init__(self, messages: list[FakeWSMessage] | None = None) -> None:
        self._messages = list(messages or [])
        # MessagePack frames sent by the client, kept raw for byte checks.
        self.sent: list[bytes] = []
        self.closed = False
        self.close_code: int | None = None
        self.close_msg: str | None = None

    async def send_bytes(self, data: bytes) -> None:
        self.sent.append(data)

    def __aiter__(self) -> FakeWebSocket:
        return self

    async def __anext__(self) -> FakeWSMessage:
        if not self._messages:
            raise StopAsyncIteration
        return self._messages.pop(0)

    def exception(self) -> Exception | None:
        return None

    async def close(self) -> None:
        self.closed = True


class BlockingWebSocket(FakeWebSocket):
    """Never yields a message; waits until cancelled."""

    async def __anext__(self) -> FakeWSMessage:
        await asyncio.Event().wait()
        raise StopAsyncIteration  # pragma: no cover - cancelled first


class FakeSession:
    """Returns queued websockets from ws_connect; raises when exhausted."""

    def __init__(
        self,
        *websockets: FakeWebSocket,
        error: Exception | None = None,
    ) -> None:
        self._websockets = list(websockets)
        self._error = error
        self.calls: list[dict[str, Any]] = []

    async def ws_connect(
        self,
        url: str,
        *,
        headers: dict | None = None,
        origin: str | None = None,
        heartbeat: int | None = None,
    ) -> FakeWebSocket:
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "origin": origin,
                "heartbeat": heartbeat,
            },
        )
        if self._error is not None:
            raise self._error
        if not self._websockets:
            raise asyncio.CancelledError
        return self._websockets.pop(0)


@pytest.fixture(autouse=True)
def _no_backoff_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep reconnect delays out of the test clock (overridden by backoff test)."""
    monkeypatch.setattr("custom_components.rensonone.api.websocket.INITIAL_BACKOFF", 0)


async def token_provider() -> str:
    return "test-token"


def make_client(
    session: FakeSession,
    on_message: Any = None,
) -> OpenMoticsCloudWebSocket:
    return OpenMoticsCloudWebSocket(
        session=session,  # type: ignore[arg-type]
        token_provider=token_provider,
        installation_id=42,
        on_message=on_message or (lambda message: None),
    )


async def test_connects_with_bearer_subprotocol_and_subscribes() -> None:
    ws = FakeWebSocket()
    session = FakeSession(ws)
    client = make_client(session)

    with pytest.raises(asyncio.CancelledError):
        await client.run()

    # First connect, then a reconnect attempt that the exhausted fake stops.
    assert len(session.calls) == 2
    assert session.calls[0]["url"] == "wss://api.openmotics.com/api/v1.1/ws/events"
    # Subprotocol only, URL-safe base64 without padding — as the portal sends.
    expected = (
        "authorization.bearer."
        + base64.urlsafe_b64encode(b"test-token").rstrip(b"=").decode()
    )
    assert session.calls[0]["headers"] == {"Sec-WebSocket-Protocol": expected}
    assert session.calls[0]["origin"] == "https://cloud.renson.eu"
    assert session.calls[0]["heartbeat"] == 11

    # Both frames are MessagePack, as the portal sends them.
    assert [msgpack.unpackb(frame, raw=False) for frame in ws.sent] == [
        {
            "type": "ACTION",
            "data": {
                "action": "set_subscription",
                # Exact list from the portal's subscription frame.
                "types": [
                    "OUTPUT_CHANGE",
                    "SHUTTER_CHANGE",
                    "THERMOSTAT_CHANGE",
                    "THERMOSTAT_GROUP_CHANGE",
                    "INPUT_TRIGGER",
                    "VENTILATION_CHANGE",
                    "HOT_WATER_CHANGE",
                    "SCENE_CHANGE",
                    "SCENE_DELETED",
                    "BACKUP_CHANGE",
                    "RESTORE_CHANGE",
                ],
                # The portal sends installation ids as ints.
                "installation_ids": [42],
            },
        },
        {"type": "PING", "data": {}},
    ]
    assert ws.closed


async def test_answers_msgpack_ping_with_pong() -> None:
    """A MessagePack PING is answered with a PONG, not forwarded."""
    received: list[dict] = []
    ws = FakeWebSocket(
        [
            FakeWSMessage(
                aiohttp.WSMsgType.BINARY,
                data=msgpack.packb({"type": "PING", "data": {"seq": 7}}),
            ),
            FakeWSMessage(aiohttp.WSMsgType.CLOSE),
        ],
    )
    session = FakeSession(ws)
    client = make_client(session, on_message=received.append)

    with pytest.raises(asyncio.CancelledError):
        await client.run()

    assert received == []
    assert msgpack.packb({"type": "PONG", "data": {"seq": 7}}) in ws.sent
    assert ws.closed


async def test_dispatches_msgpack_binary_messages_to_callback() -> None:
    received: list[dict] = []
    payload = {"type": "OUTPUT_CHANGE", "data": {"id": 1, "status": {"on": True}}}
    ws = FakeWebSocket(
        [
            FakeWSMessage(
                aiohttp.WSMsgType.BINARY,
                data=msgpack.packb(payload),
            ),
            FakeWSMessage(aiohttp.WSMsgType.CLOSE),
        ],
    )
    session = FakeSession(ws)
    client = make_client(session, on_message=received.append)

    with pytest.raises(asyncio.CancelledError):
        await client.run()

    assert received == [payload]
    assert ws.closed


async def test_dispatches_text_messages_to_callback() -> None:
    received: list[dict] = []
    payload = {"type": "OUTPUT_CHANGE", "data": {"id": 1, "status": {"on": True}}}
    ws = FakeWebSocket(
        [
            FakeWSMessage(
                aiohttp.WSMsgType.TEXT,
                data='{"type": "OUTPUT_CHANGE"}',
                json_data=payload,
            ),
            FakeWSMessage(aiohttp.WSMsgType.CLOSE),
        ],
    )
    session = FakeSession(ws)
    client = make_client(session, on_message=received.append)

    with pytest.raises(asyncio.CancelledError):
        await client.run()

    assert received == [payload]
    assert ws.closed


async def test_reconnects_with_backoff_after_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    real_sleep = asyncio.sleep

    async def recording_sleep(delay: float) -> None:
        sleeps.append(delay)
        await real_sleep(0)

    monkeypatch.setattr(asyncio, "sleep", recording_sleep)
    monkeypatch.setattr("custom_components.rensonone.api.websocket.INITIAL_BACKOFF", 10)

    ws = FakeWebSocket()
    failing = FakeSession(error=aiohttp.ServerConnectionError("boom"))
    session = FakeSession(ws)

    client = OpenMoticsCloudWebSocket(
        session=failing,  # type: ignore[arg-type]
        token_provider=token_provider,
        installation_id=42,
        on_message=lambda message: None,
    )
    # First attempt fails (error), retry uses the healthy session.
    attempts = 0

    async def flaky_connect(*args: Any, **kwargs: Any) -> FakeWebSocket:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise aiohttp.ServerConnectionError("boom")
        return await session.ws_connect(*args, **kwargs)

    failing.ws_connect = flaky_connect  # type: ignore[method-assign]

    with pytest.raises(asyncio.CancelledError):
        await client.run()

    # After the failure, backoff doubled from INITIAL_BACKOFF (minus elapsed).
    assert sleeps[0] == pytest.approx(INITIAL_BACKOFF * 2, abs=1)
    assert attempts == 3  # fail, subscribe, then CancelledError when exhausted


async def test_cancellation_closes_open_connection() -> None:
    ws = BlockingWebSocket()
    session = FakeSession(ws)
    client = make_client(session)

    task = asyncio.create_task(client.run())
    await asyncio.sleep(0.05)  # let it connect and block on receive
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert ws.closed
    assert len(session.calls) == 1
