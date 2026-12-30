"""Support for HomeAssistant shutters."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.const import (
    STATE_CLOSED,
    STATE_CLOSING,
    STATE_OPEN,
    STATE_OPENING,
    STATE_PAUSED,
    STATE_UNKNOWN,
)

from .const import NOT_IN_USE
from .entity import OpenMoticsEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import (
        OpenMoticsCloudConfigEntry,
        OpenMoticsCloudDataUpdateCoordinator,
    )


VALUE_TO_STATE = {
    "DOWN": STATE_CLOSED,
    "GOING_DOWN": STATE_CLOSING,
    "UP": STATE_OPEN,
    "GOING_UP": STATE_OPENING,
    "STOPPED": STATE_PAUSED,
    None: STATE_UNKNOWN,
}
STATE_TO_VALUE = {v: k for k, v in VALUE_TO_STATE.items()}

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up covers for OpenMotics Controller."""
    entities: list[CoverEntity] = []

    coordinator = entry.runtime_data.coordinator

    for index, om_cover in enumerate(coordinator.data["shutters"]):
        if om_cover.name is None or not om_cover.name or om_cover.name == NOT_IN_USE:
            continue
        entities.append(OpenMoticsShutter(coordinator, index, om_cover))

    if not entities:
        _LOGGER.info("No OpenMotics shutters added")
        return

    async_add_entities(entities)


class OpenMoticsShutter(OpenMoticsEntity, CoverEntity):
    """Representation of a OpenMotics shutter."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    # pyrefly: ignore[bad-override-mutable-attribute]  # HA _attr_* idiom
    _attr_supported_features: CoverEntityFeature

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        device: Any,
    ) -> None:
        """Initialize the shutter."""
        super().__init__(coordinator, index, device, "cover")

        self._attr_supported_features = (
            CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
        )
        if "POSITION" in (device.capabilities or []):
            self._attr_supported_features |= CoverEntityFeature.SET_POSITION

    def _state_from_device(self, device: Any) -> str | None:
        """Map the device's raw state to a Home Assistant cover state."""
        if device is None or device.status is None or not device.status.state:
            return None
        return VALUE_TO_STATE.get(device.status.state.upper())

    @property
    def is_opening(self) -> bool | None:
        """Return if the cover is opening or not."""
        state = self._state_from_device(self._refresh_device("shutters"))
        if state is None:
            return None
        return state == STATE_OPENING

    @property
    def is_closing(self) -> bool | None:
        """Return if the cover is closing or not."""
        state = self._state_from_device(self._refresh_device("shutters"))
        if state is None:
            return None
        return state == STATE_CLOSING

    @property
    def is_closed(self) -> bool | None:
        """Return if the cover is closed."""
        position = self.current_cover_position
        if position is None:
            return None
        return position == 0

    @property
    def current_cover_position(self) -> int | None:
        """Return the current position of cover."""
        # for HA None is unknown, 0 is closed, 100 is fully open.
        # for OM 0 is open and 100 is closed
        device = self._refresh_device("shutters")
        if device is None or device.status is None:
            return None
        if self._attr_supported_features & CoverEntityFeature.SET_POSITION:
            if device.status.position is None:
                return None
            return 100 - device.status.position
        state = self._state_from_device(device)
        if state == STATE_CLOSED:
            return 0
        if state == STATE_OPEN:
            return 100
        if state == STATE_PAUSED and device.status.position is not None:
            return 100 - device.status.position
        return None

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the window cover."""
        result = await self.coordinator.omclient.move_shutter_up(
            self.device_id,
        )
        await self._update_state_from_result(result, state=STATE_OPENING)

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close the window cover."""
        result = await self.coordinator.omclient.move_shutter_down(
            self.device_id,
        )
        await self._update_state_from_result(result, state=STATE_CLOSING)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Stop the window cover."""
        result = await self.coordinator.omclient.stop_shutter(
            self.device_id,
        )
        await self._update_state_from_result(result, state=STATE_PAUSED)

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        """Move the cover to a specific position."""
        if not self._attr_supported_features & CoverEntityFeature.SET_POSITION:
            return
        position = 100 - kwargs[ATTR_POSITION]
        result = await self.coordinator.omclient.change_shutter_position(
            self.device_id,
            position,
        )
        await self._update_state_from_result(result, position=position)

    async def _update_state_from_result(
        self,
        result: Any,
        *,
        state: str | None = None,
        position: int | None = None,
    ) -> None:
        if not self._result_ok(result):
            _LOGGER.debug("Invalid result, refreshing all")
            await self.coordinator.async_refresh()
            return
        device = self._refresh_device("shutters")
        if device is None or device.status is None:
            _LOGGER.debug("Invalid result, refreshing all")
            await self.coordinator.async_refresh()
            return
        if state is not None:
            device.status.state = STATE_TO_VALUE.get(state)
        if position is not None:
            device.status.position = position
        self.async_write_ha_state()
