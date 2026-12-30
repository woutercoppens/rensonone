"""Support for OpenMotics thermostat(hroup)s."""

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


HVAC_MODES_TO_OM: dict[HVACMode, str] = {
    # HVACMode.HEAT_COOL: "Auto",
    HVACMode.COOL: "COOLING",
    # HVACMode.DRY : "Dry",
    # HVACMode.FAN_ONLY : "Fan",
    HVACMode.HEAT: "HEATING",
    HVACMode.OFF: "OFF",
}
OM_TO_HVAC_MODES = {v: k for k, v in HVAC_MODES_TO_OM.items()}

HVAC_ACTIONS_TO_OM: dict[HVACAction, str] = {
    HVACAction.COOLING: "COOLING",
    HVACAction.HEATING: "HEATING",
}
OM_TO_HVAC_ACTIONS = {v: k for k, v in HVAC_ACTIONS_TO_OM.items()}

PRESET_MODES_TO_OM: dict[str, str] = {
    PRESET_AUTO: "AUTO",
    PRESET_AWAY: "AWAY",
    PRESET_PARTY: "PARTY",
    PRESET_MANUAL: "MANUAL",
    PRESET_VACATION: "VACATION",
}
OM_TO_PRESET_MODES = {v: k for k, v in PRESET_MODES_TO_OM.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMoticsCloudConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Lights for OpenMotics Controller."""
    tg_entities: list[ClimateEntity] = []
    tu_entities: list[ClimateEntity] = []

    coordinator = entry.runtime_data.coordinator

    for tg_index, om_thermostatgroup in enumerate(coordinator.data["thermostatgroups"]):
        tu_entities = []
        for tg_id in om_thermostatgroup.thermostat_ids:
            for tu_index, om_thermostatunit in enumerate(
                coordinator.data["thermostatunits"],
            ):
                # Even if the id is in the list, if the name is not set, don't add it.
                if (
                    om_thermostatunit.name is None
                    or not om_thermostatunit.name
                    or om_thermostatunit.name == NOT_IN_USE
                ):
                    continue

                if tg_id == om_thermostatunit.idx:
                    tu_entities.append(
                        OpenMoticsThermostatUnit(
                            coordinator,
                            tu_index,
                            om_thermostatunit,
                            om_thermostatgroup,
                        ),
                    )
        if tu_entities:
            if om_thermostatgroup.name is None or not om_thermostatgroup.name:
                # If name is empty but there thermostatunits, generate a name
                om_thermostatgroup.name = f"Thermostatgroup-{tg_index}"

            tg_entities.append(
                OpenMoticsThermostatGroup(
                    coordinator,
                    tg_index,
                    om_thermostatgroup,
                ),
            )

    if not tg_entities and not tu_entities:
        _LOGGER.info("No OpenMotics Thermostats added")
        return

    async_add_entities(tg_entities)
    async_add_entities(tu_entities)


class OpenMoticsThermostatGroup(OpenMoticsEntity, ClimateEntity):
    """Representation of a OpenMotics thermostat group."""

    coordinator: OpenMoticsCloudDataUpdateCoordinator

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    # _attr_supported_features = ClimateEntityFeature.HVAC_MODE

    def __init__(
        self,
        coordinator: OpenMoticsCloudDataUpdateCoordinator,
        index: int,
        om_thermostatgroup: Any,
    ) -> None:
        """Initialize the thermostat group."""
        super().__init__(coordinator, index, om_thermostatgroup, "climate")

        self._attr_hvac_modes = [HVACMode.OFF]
        if "HEATING" in om_thermostatgroup.capabilities:
            self._attr_hvac_modes.append(HVACMode.HEAT)
        if "COOLING" in om_thermostatgroup.capabilities:
            self._attr_hvac_modes.append(HVACMode.COOL)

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

        self._attr_hvac_modes = [HVACMode.OFF]
        if "HEATING" in om_thermostatgroup.capabilities:
            self._attr_hvac_modes.append(HVACMode.HEAT)
        if "COOLING" in om_thermostatgroup.capabilities:
            self._attr_hvac_modes.append(HVACMode.COOL)

        # Preset modes
        self._attr_preset_modes = list(PRESET_MODES_TO_OM.keys())

    @property
    def hvac_mode(self) -> HVACMode:
        """Return hvac operation ie. heat, cool mode."""
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None:
            return HVACMode.OFF
        if device.status.state == "OFF":
            return HVACMode.OFF
        return OM_TO_HVAC_MODES.get(device.status.mode, HVACMode.OFF)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set new target hvac mode."""
        _LOGGER.debug(
            "Setting thermostat: %s to mode %s",
            self.device_id,
            hvac_mode,
        )
        if hvac_mode == HVACMode.OFF:
            result = await self.coordinator.omclient.set_thermostat_state(
                self.device_id,
                "OFF",  # value
            )
        else:
            # heating/cooling is set on Thermostatgroup level, here we can only
            # turn it on/off
            result = await self.coordinator.omclient.set_thermostat_state(
                self.device_id,
                "ON",  # value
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
            temperature,  # value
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
        hvac_mode: str | None = None,
    ) -> None:
        if not self._result_ok(result):
            _LOGGER.debug("Invalid result, refreshing all")
            await self.coordinator.async_refresh()
            return
        device = self._refresh_device("thermostatunits")
        if device is None or device.status is None:
            _LOGGER.debug("Invalid result, refreshing all")
            await self.coordinator.async_refresh()
            return
        if setpoint is not None:
            device.status.current_setpoint = setpoint
        if om_preset_mode is not None:
            device.status.active_preset = om_preset_mode
        if hvac_mode is not None:
            if hvac_mode == HVACMode.OFF:
                device.status.state = "OFF"
            else:
                device.status.state = "ON"
                # device.status.mode = PRESET_MODES_INVERTED[preset_mode]
        self.async_write_ha_state()
