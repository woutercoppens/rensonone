"""Support for HomeAssistant lights."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity

from .const import NOT_IN_USE
from .entity import OpenMoticsEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .api.models import Light, Output
    from .coordinator import (
        OpenMoticsCloudConfigEntry,
        OpenMoticsCloudDataUpdateCoordinator,
    )


_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lights for OpenMotics Controller."""
    entities: list[LightEntity] = []

    coordinator = entry.runtime_data.coordinator

    for index, om_light in enumerate(coordinator.data["outputs"]):
        if om_light.name is None or not om_light.name or om_light.name == NOT_IN_USE:
            continue

        # Outputs can contain outlets and lights, so filter out only the lights
        if om_light.output_type == "LIGHT":
            entities.append(OpenMoticsOutputLight(coordinator, index, om_light))

    for index, om_light in enumerate(coordinator.data["lights"]):
        if om_light.name is None or not om_light.name or om_light.name == NOT_IN_USE:
            continue

        entities.append(OpenMoticsLight(coordinator, index, om_light))

    if not entities:
        _LOGGER.info("No OpenMotics Lights added")
        return

    async_add_entities(entities)


def brightness_to_percentage(byt: int) -> int:
    """Convert brightness from absolute 0..255 to percentage."""
    return min(max(int(round(byt * 100 / 255, 0)), 0), 100)


def brightness_from_percentage(percent: float) -> int:
    """Convert percentage to absolute value 0..255."""
    return min(max(int(round(percent * 255 / 100, 0)), 0), 255)


class _BaseLight(OpenMoticsEntity, LightEntity):
    """Shared implementation for OpenMotics lights and output lights."""

    _collection: str

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        device: Light | Output,
    ) -> None:
        """Initialize the light."""
        super().__init__(coordinator, index, device, "light")

        # Only advertise modes the status model actually carries (on/value);
        # color temperature and color data are not exposed by the API.
        if "RANGE" in (device.capabilities or []):
            self._attr_supported_color_modes = {ColorMode.BRIGHTNESS}
            self._attr_color_mode = ColorMode.BRIGHTNESS
        else:
            self._attr_supported_color_modes = {ColorMode.ONOFF}
            self._attr_color_mode = ColorMode.ONOFF

    @property
    def is_on(self) -> bool | None:
        """Return true if device is on."""
        device = self._refresh_device(self._collection)
        if device is None or device.status is None:
            return None
        return device.status.on

    @property
    def brightness(self) -> int | None:
        """Return the brightness of this light between 0..255."""
        device = self._refresh_device(self._collection)
        if device is None or device.status is None or device.status.value is None:
            return None
        return brightness_from_percentage(device.status.value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn device on."""
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        value = brightness_to_percentage(brightness) if brightness is not None else None
        if brightness is not None:
            # Openmotics brightness (value) is between 0..100
            _LOGGER.debug(
                "Turning on light: %s brightness %s",
                self.device_id,
                brightness,
            )
        else:
            _LOGGER.debug("Turning on light: %s", self.device_id)
        result = await self._turn_on(self.device_id, value)
        await self._update_state_from_result(result, True, brightness)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn device off."""
        _LOGGER.debug("Turning off light: %s", self.device_id)
        result = await self._turn_off(self.device_id)
        await self._update_state_from_result(result, False, None)

    async def _turn_on(self, device_id: int, value: int | None) -> Any:
        """Turn the device on, optionally with a brightness value 0..100."""
        raise NotImplementedError

    async def _turn_off(self, device_id: int) -> Any:
        """Turn the device off."""
        raise NotImplementedError

    async def _update_state_from_result(
        self,
        result: Any,
        state: bool,
        brightness: int | None,
    ) -> None:
        if not self._result_ok(result):
            _LOGGER.debug("Invalid result, refreshing all")
            await self.coordinator.async_refresh()
            return
        device = self._refresh_device(self._collection)
        if device is None or device.status is None:
            _LOGGER.debug("Invalid result, refreshing all")
            await self.coordinator.async_refresh()
            return
        device.status.on = state
        if brightness is not None:
            device.status.value = brightness_to_percentage(brightness)
        self.async_write_ha_state()


class OpenMoticsOutputLight(_BaseLight):
    """Representation of a OpenMotics Output light."""

    _collection = "outputs"

    async def _turn_on(self, device_id: int, value: int | None) -> Any:
        """Turn the output on."""
        return await self.coordinator.omclient.turn_on_output(device_id, value)

    async def _turn_off(self, device_id: int) -> Any:
        """Turn the output off."""
        return await self.coordinator.omclient.turn_off_output(device_id)


class OpenMoticsLight(_BaseLight):
    """Representation of a OpenMotics light."""

    _collection = "lights"

    async def _turn_on(self, device_id: int, value: int | None) -> Any:
        """Turn the light on."""
        return await self.coordinator.omclient.turn_on_light(device_id, value)

    async def _turn_off(self, device_id: int) -> Any:
        """Turn the light off."""
        return await self.coordinator.omclient.turn_off_light(device_id)
