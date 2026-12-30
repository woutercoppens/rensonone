"""Support for HomeAssistant switches."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.switch import SwitchEntity

from .const import NOT_IN_USE
from .entity import OpenMoticsEntity

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import (
        OpenMoticsCloudConfigEntry,
        OpenMoticsCloudDataUpdateCoordinator,
    )


_LOGGER = logging.getLogger(__name__)

# Output type -> (icon when on, icon when off).
_ICONS_BY_TYPE = {
    "VALVE": ("mdi:valve-open", "mdi:valve-closed"),
    "VENTILATION": ("mdi:fan", "mdi:fan-off"),
    "HVAC": ("mdi:hvac", "mdi:hvac-off"),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Switches for OpenMotics Controller."""
    entities: list[SwitchEntity] = []

    coordinator = entry.runtime_data.coordinator

    for index, om_outlet in enumerate(coordinator.data["outputs"]):
        if not om_outlet.name or om_outlet.name == NOT_IN_USE:
            continue

        # Outputs can contain outlets and lights, so filter out only the outlets
        # (aka switches)
        if om_outlet.output_type != "LIGHT":
            entities.append(OpenMoticsSwitch(coordinator, index, om_outlet))

    if not entities:
        _LOGGER.info("No OpenMotics Outlets added")
        return

    async_add_entities(entities)


class OpenMoticsSwitch(OpenMoticsEntity, SwitchEntity):
    """Representation of an OpenMotics switch."""

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        om_switch: Any,
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, index, om_switch, "switch")

    @property
    def is_on(self) -> bool | None:
        """Return true if device is on."""
        device = self._refresh_device("outputs")
        if device is None or device.status is None:
            return None
        return device.status.on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn device on (outlets only go on/off, so use the full 100 value)."""
        await self._async_set_state(
            self.coordinator.omclient.turn_on_output(self.device_id, 100),
            True,
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn device off."""
        await self._async_set_state(
            self.coordinator.omclient.turn_off_output(self.device_id),
            False,
        )

    async def async_toggle(self, **kwargs: Any) -> None:
        """Toggle the device."""
        await self.coordinator.omclient.toggle_output(self.device_id)
        await self.coordinator.async_refresh()

    @property
    def icon(self) -> str | None:
        """Return the icon to use."""
        device = self._refresh_device("outputs")
        if device is None:
            return None
        icons = _ICONS_BY_TYPE.get(device.output_type)
        if icons is None:
            return None
        return icons[0] if self.is_on else icons[1]

    async def _async_set_state(self, request: Awaitable[Any], state: bool) -> None:
        """Run a client request and apply its result to the local state."""
        await self._update_state_from_result(await request, state)

    async def _update_state_from_result(self, result: Any, state: bool) -> None:
        if self._result_ok(result):
            device = self._refresh_device("outputs")
            if device is not None and device.status is not None:
                device.status.on = state
                self.async_write_ha_state()
                return
        _LOGGER.debug("Invalid result, refreshing all")
        await self.coordinator.async_refresh()
