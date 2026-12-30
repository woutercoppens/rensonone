"""Support for OpenMotics thermostat groups and units."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ATTR_HVAC_MODE,
    PRESET_AWAY,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature

from .const import NOT_IN_USE, PRESET_AUTO, PRESET_MANUAL, PRESET_PARTY, PRESET_VACATION
from .entity import OpenMoticsEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import (
        OpenMoticsCloudConfigEntry,
        OpenMoticsCloudDataUpdateCoordinator,
    )


_LOGGER = logging.getLogger(__name__)

# OpenMotics status mode -> Home Assistant hvac mode / action.
OM_TO_HVAC_MODES: dict[str, HVACMode] = {
    "COOLING": HVACMode.COOL,
    "HEATING": HVACMode.HEAT,
    "OFF": HVACMode.OFF,
}
OM_TO_HVAC_ACTIONS: dict[str, HVACAction] = {
    "COOLING": HVACAction.COOLING,
    "HEATING": HVACAction.HEATING,
}

PRESET_MODES_TO_OM: dict[str, str] = {
    PRESET_AUTO: "AUTO",
    PRESET_AWAY: "AWAY",
    PRESET_PARTY: "PARTY",
    PRESET_MANUAL: "MANUAL",
    PRESET_VACATION: "VACATION",
}
OM_TO_PRESET_MODES = {v: k for k, v in PRESET_MODES_TO_OM.items()}


def _hvac_modes(capabilities: list[Any] | None) -> list[HVACMode]:
    """Build the supported hvac modes from a thermostat group's capabilities."""
    modes = [HVACMode.OFF]
    if "HEATING" in (capabilities or []):
        modes.append(HVACMode.HEAT)
    if "COOLING" in (capabilities or []):
        modes.append(HVACMode.COOL)
    return modes


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up climate entities for OpenMotics Controller."""
    coordinator = entry.runtime_data.coordinator
    # Units are matched to groups by id; keep the collection index, which
    # _refresh_device uses to re-fetch the current device object.
    units_by_id = {
        unit.idx: (index, unit)
        for index, unit in enumerate(coordinator.data["thermostatunits"])
    }

    tg_entities: list[ClimateEntity] = []
    tu_entities: list[ClimateEntity] = []
    for tg_index, om_thermostatgroup in enumerate(
        coordinator.data["thermostatgroups"],
    ):
        group_units = []
        for tg_id in om_thermostatgroup.thermostat_ids or []:
            match = units_by_id.get(tg_id)
            if match is None:
                continue
            tu_index, om_thermostatunit = match
            # Even if the id is in the list, if the name is not set, don't add it.
            if not om_thermostatunit.name or om_thermostatunit.name == NOT_IN_USE:
                continue
            group_units.append((tu_index, om_thermostatunit))
        if not group_units:
            continue
        if not om_thermostatgroup.name:
            # If name is empty but there are thermostat units, generate a name.
            om_thermostatgroup.name = f"Thermostatgroup-{tg_index}"
        tg_entities.append(
            OpenMoticsThermostatGroup(coordinator, tg_index, om_thermostatgroup),
        )
        tu_entities.extend(
            OpenMoticsThermostatUnit(
                coordinator,
                tu_index,
                om_thermostatunit,
                om_thermostatgroup,
            )
            for tu_index, om_thermostatunit in group_units
        )

    if not tg_entities:
        _LOGGER.info("No OpenMotics Thermostats added")
        return

    async_add_entities(tg_entities + tu_entities)


class OpenMoticsThermostatGroup(OpenMoticsEntity, ClimateEntity):
    """Representation of a OpenMotics thermostat group."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        om_thermostatgroup: Any,
    ) -> None:
        """Initialize the thermostat group."""
        super().__init__(coordinator, index, om_thermostatgroup, "climate")
        self._attr_hvac_modes = _hvac_modes(om_thermostatgroup.capabilities)

    @property
    def hvac_mode(self) -> HVACMode:
        """Return hvac operation ie. heat, cool mode."""
        device = self._refresh_device("thermostatgroups")
        if device is None or device.status is None:
            return HVACMode.OFF
        return OM_TO_HVAC_MODES.get(device.status.mode, HVACMode.OFF)


class OpenMoticsThermostatUnit(OpenMoticsEntity, ClimateEntity):
    """Representation of a OpenMotics thermostat unit."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    # pyrefly: ignore[bad-override-mutable-attribute]  # HA _attr_* idiom
    _attr_supported_features: ClimateEntityFeature = (
        ClimateEntityFeature.PRESET_MODE | ClimateEntityFeature.TARGET_TEMPERATURE
    )
    _attr_preset_modes = list(PRESET_MODES_TO_OM)

    # OpenMotics thermostats go from 6 to 32 degrees
    _attr_min_temp = 6.0
    _attr_max_temp = 32.0

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        om_thermostat: Any,
        om_thermostatgroup: Any,
    ) -> None:
        """Initialize the thermostat unit."""
        super().__init__(coordinator, index, om_thermostat, "climate")
        self._attr_hvac_modes = _hvac_modes(om_thermostatgroup.capabilities)

    @property
    def hvac_mode(self) -> HVACMode:
        """Return hvac operation ie. heat, cool mode."""
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None or device.status.state == "OFF":
            return HVACMode.OFF
        return OM_TO_HVAC_MODES.get(device.status.mode, HVACMode.OFF)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set new target hvac mode."""
        _LOGGER.debug(
            "Setting thermostat: %s to mode %s",
            self.device_id,
            hvac_mode,
        )
        # Heating/cooling is set on the thermostat group level; a unit can
        # only be switched on or off.
        result = await self.coordinator.omclient.set_thermostat_state(
            self.device_id,
            "OFF" if hvac_mode == HVACMode.OFF else "ON",
        )
        await self._update_state_from_result(result, hvac_mode=hvac_mode)

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return the current running hvac operation if supported."""
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None:
            return None
        return OM_TO_HVAC_ACTIONS.get(device.status.mode)

    @property
    def native_current_temperature(self) -> float | None:
        """Return current temperature."""
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None:
            return None
        return device.status.current_temperature

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set new target temperature."""
        if hvac_mode := kwargs.get(ATTR_HVAC_MODE):
            await self.async_set_hvac_mode(hvac_mode)

        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is None:
            return

        _LOGGER.debug(
            "Setting thermostat: %s to temperature %s",
            self.device_id,
            temperature,
        )
        result = await self.coordinator.omclient.set_thermostat_temperature(
            self.device_id,
            temperature,
        )
        await self._update_state_from_result(result, setpoint=temperature)

    @property
    def native_target_temperature(self) -> float | None:
        """Return the temperature we try to reach."""
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None:
            return None
        return device.status.current_setpoint

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set preset mode."""
        om_preset_mode = PRESET_MODES_TO_OM[preset_mode]
        _LOGGER.debug(
            "Setting thermostat: %s to preset %s",
            self.device_id,
            om_preset_mode,
        )
        result = await self.coordinator.omclient.set_thermostat_preset(
            self.device_id,
            om_preset_mode,
        )
        await self._update_state_from_result(result, om_preset_mode=om_preset_mode)

    @property
    def preset_mode(self) -> str | None:
        """Return the current preset mode, e.g., home, away, temp."""
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None:
            return None
        return OM_TO_PRESET_MODES.get(device.status.active_preset)

    async def _update_state_from_result(
        self,
        result: Any,
        *,
        setpoint: float | None = None,
        om_preset_mode: str | None = None,
        hvac_mode: HVACMode | None = None,
    ) -> None:
        if self._result_ok(result):
            device = self._refresh_device("thermostatunits")
            if device is not None and device.status is not None:
                if setpoint is not None:
                    device.status.current_setpoint = setpoint
                if om_preset_mode is not None:
                    device.status.active_preset = om_preset_mode
                if hvac_mode is not None:
                    device.status.state = "OFF" if hvac_mode == HVACMode.OFF else "ON"
                self.async_write_ha_state()
                return
        _LOGGER.debug("Invalid result, refreshing all")
        await self.coordinator.async_refresh()
