"""Generic OpenMotics device entity."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

if TYPE_CHECKING:
    from .coordinator import OpenMoticsCloudDataUpdateCoordinator


class OpenMoticsEntity(CoordinatorEntity["OpenMoticsCloudDataUpdateCoordinator"]):
    """Representation of a base OpenMotics device."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        device: Any,
        device_type: str,
    ) -> None:
        """Initialize the device."""
        super().__init__(coordinator=coordinator)

        self.omclient = coordinator.omclient
        self._install_id = coordinator.install_id
        self._index = index
        self._device = device

        self._idx = device.idx
        self._type = device_type

        # inherited properties
        self._attr_name = device.name
        self._attr_available = True
        # Because polling is so common, Home Assistant by default assumes
        # that your entity is based on polling.
        self._attr_should_poll = False

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(self.unique_id))},
            name=self.name if isinstance(self.name, str) else None,
            model=self._type,
            manufacturer="OpenMotics",
        )

    @property
    def device(self) -> Any:
        """Return the device."""
        return self._device

    @property
    def floor(self) -> Any:
        """Return the floor of the device."""
        location = getattr(self._device, "location", None)
        if isinstance(location, dict):
            return location.get("floor_id", "N/A")
        return getattr(location, "floor_id", "N/A")

    @property
    def room(self) -> Any:
        """Return the room of the device."""
        location = getattr(self._device, "location", None)
        if isinstance(location, dict):
            return location.get("room_id", "N/A")
        return getattr(location, "room_id", "N/A")

    @property
    def index(self) -> Any:
        """Return the index."""
        return self._index

    @property
    def unique_id(self) -> Any:
        """Return a unique ID."""
        return f"{self.install_id}-{self.device_id}"

    @property
    def device_id(self) -> Any:
        """Return a unique ID."""
        return self._idx

    @property
    def type(self) -> Any:
        """Return a unique ID."""
        return self._type

    @property
    def install_id(self) -> Any:
        """Return the installation ID."""
        return self._install_id
