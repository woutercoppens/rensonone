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

        self.device = device
        self.index = index
        self.device_id = device.idx
        self.type = device_type
        self.install_id = coordinator.install_id
        unique_id = f"{self.install_id}-{self.device_id}"
        self._attr_unique_id = unique_id

        # inherited properties
        self._attr_name = device.name
        # Because polling is so common, Home Assistant by default assumes
        # that your entity is based on polling.
        self._attr_should_poll = False

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            name=device.name if isinstance(device.name, str) else None,
            model=self.type,
            manufacturer="OpenMotics",
        )

    def _refresh_device(self, collection: str) -> Any:
        """Re-fetch the current device object from coordinator data.

        Returns the fresh device, or ``None`` (and clears ``self.device``)
        when the collection or index is no longer available.
        """
        try:
            self.device = self.coordinator.data[collection][self.index]
        except KeyError, IndexError, TypeError:
            self.device = None
            return None
        return self.device

    @staticmethod
    def _result_ok(result: Any) -> bool:
        """Return True when an action response reports success."""
        return isinstance(result, dict) and result.get("_error") is None
