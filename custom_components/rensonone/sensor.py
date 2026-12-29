"""Support for HomeAssistant lights."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import (
    PERCENTAGE,
    UnitOfPower,
    UnitOfTemperature,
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


_LOGGER = logging.getLogger(__name__)

ATTR_HUMIDITY = "humidity"
ATTR_ILLUMINANCE = "illuminance"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sensors for OpenMotics Controller."""
    entities = []

    coordinator = entry.runtime_data.coordinator

    for index, om_sensor in enumerate(coordinator.data["sensors"]):
        if om_sensor.name is None or not om_sensor.name or om_sensor.name == NOT_IN_USE:  # pyrefly: ignore
            continue

        if om_sensor.physical_quantity == "temperature":  # pyrefly: ignore
            entities.append(OpenMoticsTemperature(coordinator, index, om_sensor))

        if om_sensor.physical_quantity == "humidity":
            entities.append(OpenMoticsHumidity(coordinator, index, om_sensor))

        if om_sensor.physical_quantity == "brightness":
            entities.append(OpenMoticsBrightness(coordinator, index, om_sensor))

        if om_sensor.physical_quantity == "power":
            entities.append(OpenMoticsPower(coordinator, index, om_sensor))

    if not entities:
        _LOGGER.info("No OpenMotics sensors added")
        return

    async_add_entities(entities)


class OpenMoticsSensor(OpenMoticsEntity, SensorEntity):
    """Representation of a OpenMotics sensor."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        device: dict[str, Any],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, index, device, "sensor")

        self._state = None


class OpenMoticsTemperature(OpenMoticsSensor):
    """Representation of a OpenMotics temperature sensor."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    @property
    def native_value(self) -> float | None:
        """Return % chance the aurora is visible."""
        try:
            self._device = self.coordinator.data["sensors"][self.index]
            return self._device.status.temperature
        except AttributeError, KeyError:
            return None


class OpenMoticsHumidity(OpenMoticsSensor):
    """Representation of a OpenMotics humidity sensor."""

    _attr_device_class = SensorDeviceClass.HUMIDITY
    _attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> float | None:
        """Return % chance the aurora is visible."""
        try:
            self._device = self.coordinator.data["sensors"][self.index]
            return self._device.status.humidity
        except AttributeError, KeyError:
            return None


class OpenMoticsBrightness(OpenMoticsSensor):
    """Representation of a OpenMotics humidity sensor."""

    _attr_device_class = SensorDeviceClass.ILLUMINANCE
    # _attr_native_unit_of_measurement = LIGHT_LUX
    # TODO: convert percentage to flux
    _attr_native_unit_of_measurement = PERCENTAGE

    @property
    def native_value(self) -> float | None:
        """Return % chance the aurora is visible."""
        try:
            self._device = self.coordinator.data["sensors"][self.index]
            return self._device.status.brightness
        except AttributeError, KeyError:
            return None


class OpenMoticsPower(OpenMoticsSensor):
    """Representation of a OpenMotics humidity sensor."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT

    @property
    def native_value(self) -> float | None:
        """Return % chance the aurora is visible."""
        try:
            self._device = self.coordinator.data["sensors"][self.index]
            return self._device.status.power
        except AttributeError, KeyError:
            return None
