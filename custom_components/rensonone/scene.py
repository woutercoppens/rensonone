"""Support for HomeAssistant scenes (aka group actions)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.scene import Scene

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


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Scenes for OpenMotics Controller."""
    entities = []

    coordinator = entry.runtime_data.coordinator

    for index, om_scene in enumerate(coordinator.data["groupactions"]):
        if om_scene.name is None or not om_scene.name or om_scene.name == NOT_IN_USE:  # pyrefly: ignore
            continue
        entities.append(OpenMoticsScene(coordinator, index, om_scene))

    if not entities:
        _LOGGER.info("No OpenMotics Group Actions (Scenes) added")
        return

    async_add_entities(entities)


class OpenMoticsScene(OpenMoticsEntity, Scene):
    """Representation of a OpenMotics group action."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        om_scene: dict[str, Any],
    ) -> None:
        """Initialize the scene."""
        super().__init__(coordinator, index, om_scene, "scene")

        self._device = self.coordinator.data["groupactions"][self.index]

    async def async_activate(self, **kwargs: Any) -> None:
        """Activate the scene."""
        await self.coordinator.omclient.trigger_groupaction(
            self.device_id,
        )
