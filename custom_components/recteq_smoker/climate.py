"""The smoker as a thermostat."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_WHOLE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import SETPOINT_MAX_F, SETPOINT_MIN_F, SETPOINT_STEP_F
from .coordinator import SmokerConfigEntry, SmokerCoordinator
from .entity import SmokerEntity
from .status import SmokerStatus

ACTIONS = {
    SmokerStatus.IGNITING: HVACAction.PREHEATING,
    SmokerStatus.HEATING: HVACAction.HEATING,
    SmokerStatus.RECOVERING: HVACAction.HEATING,
    SmokerStatus.AT_TEMPERATURE: HVACAction.IDLE,
    SmokerStatus.COOLING: HVACAction.IDLE,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmokerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the thermostat."""
    async_add_entities([SmokerClimate(entry.runtime_data)])


class SmokerClimate(SmokerEntity, ClimateEntity):
    """Grill chamber with set point and actual temperature."""

    _attr_name = None
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
    _attr_precision = PRECISION_WHOLE
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: SmokerCoordinator) -> None:
        super().__init__(coordinator, "smoker")

    @property
    def temperature_unit(self) -> str:
        """Return the unit of the Home Assistant system.

        Home Assistant always converts thermostats to the system unit. Claiming that unit
        and delivering values in the display unit is the only way to show the other one.
        """
        return self.hass.config.units.temperature_unit

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the unit the numbers are really in."""
        return {"display_unit": self.coordinator.display_unit}

    @property
    def current_temperature(self) -> float | None:
        """Return the temperature of the grill chamber."""
        coordinator = self.coordinator
        return coordinator.to_display(coordinator.temperature(coordinator.layout.actual))

    @property
    def target_temperature(self) -> float | None:
        """Return the set point."""
        coordinator = self.coordinator
        return coordinator.to_display(coordinator.temperature(coordinator.layout.setpoint))

    @property
    def min_temp(self) -> float:
        """Return the lowest set point."""
        return self._limit(SETPOINT_MIN_F)

    @property
    def max_temp(self) -> float:
        """Return the highest set point."""
        return self._limit(SETPOINT_MAX_F)

    @property
    def target_temperature_step(self) -> float:
        """Return the step of the set point."""
        fahrenheit = self.coordinator.display_unit == UnitOfTemperature.FAHRENHEIT
        return SETPOINT_STEP_F if fahrenheit else 1

    def _limit(self, fahrenheit: float) -> float:
        return round(
            TemperatureConverter.convert(
                fahrenheit, UnitOfTemperature.FAHRENHEIT, self.coordinator.display_unit
            )
        )

    @property
    def hvac_mode(self) -> HVACMode:
        """Return whether the smoker is on."""
        return HVACMode.HEAT if self.coordinator.power else HVACMode.OFF

    @property
    def hvac_action(self) -> HVACAction:
        """Return what the smoker is doing."""
        if not self.coordinator.power:
            return HVACAction.OFF
        return ACTIONS.get(self.coordinator.status, HVACAction.IDLE)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Switch the smoker on or off."""
        await self.coordinator.async_write(
            self.coordinator.power_dp, hvac_mode == HVACMode.HEAT
        )

    async def async_turn_on(self) -> None:
        """Switch the smoker on."""
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self) -> None:
        """Switch the smoker off."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Write a new set point."""
        coordinator = self.coordinator
        value = coordinator.from_display(kwargs[ATTR_TEMPERATURE])
        if coordinator.device_unit == UnitOfTemperature.FAHRENHEIT:
            value = SETPOINT_STEP_F * round(value / SETPOINT_STEP_F)
            value = min(max(value, SETPOINT_MIN_F), SETPOINT_MAX_F)
        await coordinator.async_write(coordinator.layout.setpoint, round(value))
