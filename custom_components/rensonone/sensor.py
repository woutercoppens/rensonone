"""Support for HomeAssistant sensors."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, UnitOfPower, UnitOfTemperature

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

# Keyed by the (lowercased) physical_quantity of the sensor; the key also
# names the matching field on the sensor's status object.
SENSOR_DESCRIPTIONS: dict[str, SensorEntityDescription] = {
    "temperature": SensorEntityDescription(
        key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    "humidity": SensorEntityDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
    ),
    "brightness": SensorEntityDescription(
        key="brightness",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement=PERCENTAGE,
    ),
    "power": SensorEntityDescription(
        key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sensors for OpenMotics Controller."""
    entities: list[SensorEntity] = []

    coordinator = entry.runtime_data.coordinator

    for index, om_sensor in enumerate(coordinator.data["sensors"]):
        if om_sensor.name is None or not om_sensor.name or om_sensor.name == NOT_IN_USE:
            continue

        description = SENSOR_DESCRIPTIONS.get(
            (om_sensor.physical_quantity or "").lower(),
        )
        if description is None:
            continue

        entities.append(OpenMoticsSensor(coordinator, index, om_sensor, description))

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
        device: Any,
        description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, index, device, "sensor")
        # pyrefly: ignore[bad-override-mutable-attribute]  # HA idiom
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the current value of the sensor."""
        device = self._refresh_device("sensors")
        if device is None or device.status is None:
            return None
        return getattr(device.status, self.entity_description.key, None)
