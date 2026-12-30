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

        self._install_id = coordinator.install_id
        self._index = index
        self._device = device

        self._idx = device.idx
        self._type = device_type

        # inherited properties
        self._attr_name = device.name
        # Because polling is so common, Home Assistant by default assumes
        # that your entity is based on polling.
        self._attr_should_poll = False

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.unique_id)},
            name=self.name if isinstance(self.name, str) else None,
            model=self._type,
            manufacturer="OpenMotics",
        )

    def _refresh_device(self, collection: str) -> Any:
        """Re-fetch the current device object from coordinator data.

        Returns the fresh device, or ``None`` (and clears ``self._device``)
        when the collection or index is no longer available.
        """
        try:
            self._device = self.coordinator.data[collection][self.index]
        except KeyError, IndexError, TypeError:
            self._device = None
            return None
        return self._device

    @staticmethod
    def _result_ok(result: Any) -> bool:
        """Return True when an action response reports success."""
        return isinstance(result, dict) and result.get("_error") is None

    @property
    def device(self) -> Any:
        """Return the device."""
        return self._device

    @property
    def index(self) -> int:
        """Return the index."""
        return self._index

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self.install_id}-{self.device_id}"

    @property
    def device_id(self) -> int:
        """Return the device ID."""
        return self._idx

    @property
    def type(self) -> str:
        """Return the device type."""
        return self._type

    @property
    def install_id(self) -> int | None:
        """Return the installation ID."""
        return self._install_id
