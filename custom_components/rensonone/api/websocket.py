"""WebSocket push client for the OpenMotics cloud API.

Structure follows the proven local-gateway client in
``tmds/hass-renson-smartliving``: ``connect_events`` opens and subscribes a
single connection, and ``run`` owns one task that reconnects with
elapsed-aware exponential backoff.

The WebSocket code in ``pyhaopenmotics`` never worked, so the cloud
protocol here is derived from the local gateway client instead: same
``set_subscription`` envelope, ``Authorization: Bearer`` header, and
``serialization=json`` query parameter (without it the server sends binary
frames). The cloud protocol is still unverified against a live
server; frames are logged so the actual envelope can be confirmed.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from typing import TYPE_CHECKING, Any

import aiohttp
import msgpack
from yarl import URL

from ..const import CLOUD_API_URL

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

_LOGGER = logging.getLogger(__name__)

INITIAL_BACKOFF = 10
MAX_BACKOFF = 300
BACKOFF_FACTOR = 2
WS_HEARTBEAT = 11

# Exact types list captured from the Renson portal's subscription frame.
# Anything else (e.g. SENSOR_CHANGE, which the portal does not subscribe
# to) makes the server close the connection with 1008. The coordinator
# maps only the first four collections; the rest are logged and ignored.
WS_SUBSCRIPTION_TYPES = [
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
]


class OpenMoticsCloudWebSocket:
    """Push connection to the OpenMotics cloud event stream."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token_provider: Callable[[], Awaitable[str]],
        installation_id: int,
        on_message: Callable[[dict[str, Any]], None],
        *,
        base_url: str = CLOUD_API_URL,
    ) -> None:
        """Initialize the WebSocket client.

        Args:
            session: Shared aiohttp client session.
            token_provider: Async function returning a valid access token.
            installation_id: Installation the subscription is scoped to.
            on_message: Callback invoked with each parsed JSON message.
            base_url: Cloud API base URL.

        """
        self._session = session
        self._token_provider = token_provider
        self._installation_id = installation_id
        self._on_message = on_message
        self._base_url = base_url

    async def run(self) -> None:
        """Connect, listen and reconnect until cancelled.

        Owns the connection lifecycle for the lifetime of the task:
        connects via :meth:`connect_events`, listens for events, and on
        failure or clean close reconnects with elapsed-aware exponential
        backoff (``INITIAL_BACKOFF`` doubling up to ``MAX_BACKOFF``).
        ``CancelledError`` propagates so the task stops cleanly.

        """
        backoff = INITIAL_BACKOFF
        while True:
            started = time.monotonic()
            try:
                await self._listen()
            except asyncio.CancelledError:
                raise
            except Exception:
                _LOGGER.exception("WebSocket connection failed")
                backoff = min(backoff * BACKOFF_FACTOR, MAX_BACKOFF)
            else:
                backoff = INITIAL_BACKOFF

            elapsed = time.monotonic() - started
            remaining = max(0, backoff - elapsed)
            if remaining > 0:
                await asyncio.sleep(remaining)

    async def connect_events(self) -> aiohttp.ClientWebSocketResponse:
        """Open a WebSocket connection and subscribe to change events.

        Authenticates with the ``authorization.bearer`` subprotocol
        (URL-safe base64 token, no padding), sends the
        ``set_subscription`` action scoped to the installation, and
        issues an initial application-level ``PING``.

        Returns:
            The connected, subscribed WebSocket response.

        """
        token = await self._token_provider()
        # Auth is the authorization.bearer subprotocol only (the server
        # answers 503 without it, and the portal sends no other auth
        # header). URL-safe base64 without padding, as the portal does:
        # `=` and `/` are not valid characters in a Sec-WebSocket-Protocol
        # header value.
        headers = {
            "Sec-WebSocket-Protocol": (
                "authorization.bearer."
                + base64.urlsafe_b64encode(token.encode()).rstrip(b"=").decode()
            ),
        }
        # The server closes the connection (1008) when the Origin header is
        # missing; the portal sends the cloud origin, so do the same.
        ws = await self._session.ws_connect(
            self._ws_url(),
            headers=headers,
            origin="https://cloud.renson.eu",
            heartbeat=WS_HEARTBEAT,
        )
        # The cloud is multi-installation, so the subscription must scope
        # by installation (the local gateway needs no such field). Without
        # it the server closes with 1008 (policy violation) right after the
        # subscription is sent. The wire format is MessagePack, as the
        # portal sends it — JSON text frames are rejected.
        subscription = {
            "type": "ACTION",
            "data": {
                "action": "set_subscription",
                "types": WS_SUBSCRIPTION_TYPES,
                "installation_ids": [self._installation_id],
            },
        }
        _LOGGER.debug("WS -> %s", subscription)
        await ws.send_bytes(msgpack.packb(subscription))
        # The server probes liveness with application-level PING frames and
        # closes the connection (1008) when they go unanswered; ping once
        # right after subscribing, as the portal does.
        await ws.send_bytes(msgpack.packb({"type": "PING", "data": {}}))
        _LOGGER.debug("Connected to %s and subscribed", self._ws_url())
        return ws

    async def _listen(self) -> None:
        """Listen on one connection until it closes, then return.

        Decodes incoming frames (MessagePack for binary frames, JSON
        for text frames), answers ``PING`` probes with ``PONG``, and
        forwards all other payloads to the ``on_message`` callback.
        Returns when the server closes the connection; the socket is
        always closed on exit.

        """
        ws = await self.connect_events()
        _LOGGER.debug("Listening for events from %s", self._ws_url())
        first_frame = True
        try:
            async for msg in ws:
                if msg.type in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
                    if first_frame:
                        # The first frame after subscribing is usually the
                        # server's acknowledgement; surface it at INFO so a
                        # rejected subscription is visible.
                        _LOGGER.info(
                            "First WS frame after subscribe (%s): %s",
                            msg.type.name,
                            msg.data,
                        )
                        first_frame = False
                    _LOGGER.debug("WS <- %s", msg.data)
                    try:
                        if msg.type == aiohttp.WSMsgType.BINARY:
                            payload = msgpack.unpackb(msg.data, raw=False)
                        else:
                            payload = msg.json()
                    except ValueError, msgpack.exceptions.UnpackException:
                        _LOGGER.debug(
                            "Ignoring unparsable WS frame (%s): %s",
                            msg.type.name,
                            msg.data,
                        )
                        continue
                    if payload.get("type") == "PING":
                        # Answer the liveness probe; the server closes the
                        # connection (1008) when a PING goes unanswered.
                        await ws.send_bytes(
                            msgpack.packb(
                                {"type": "PONG", "data": payload.get("data")},
                            ),
                        )
                        continue
                    if payload.get("type") == "PONG":
                        continue
                    self._on_message(payload)
                elif msg.type == aiohttp.WSMsgType.ERROR:
                    msg_text = f"WebSocket error: {ws.exception()}"
                    raise ConnectionError(msg_text)
                elif msg.type in (
                    aiohttp.WSMsgType.CLOSE,
                    aiohttp.WSMsgType.CLOSING,
                    aiohttp.WSMsgType.CLOSED,
                ):
                    _LOGGER.debug("WebSocket closed (code=%s)", ws.close_code)
                    return
            _LOGGER.debug(
                "WebSocket listener ended without a close frame "
                "(closed=%s, close_code=%s, exception=%r)",
                ws.closed,
                ws.close_code,
                ws.exception(),
            )
        finally:
            await ws.close()

    def _ws_url(self) -> str:
        """Build the WebSocket URL from the configured API base URL.

        Same as the portal: plain ``/ws/events`` with no query parameters;
        the server speaks MessagePack by default.
        """
        return str(URL(f"{self._base_url}/ws/events").with_scheme("wss"))
