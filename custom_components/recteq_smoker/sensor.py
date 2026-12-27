"""Temperature sensors and the status."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SmokerConfigEntry, SmokerCoordinator
from .entity import SmokerEntity
from .status import SmokerStatus


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmokerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    layout = coordinator.layout
    async_add_entities(
        [
            SmokerStatusSensor(coordinator),
            SmokerTemperature(coordinator, "grill_temperature", layout.actual),
            SmokerTemperature(coordinator, "grill_setpoint", layout.setpoint),
            SmokerTemperature(coordinator, "probe_a", layout.probe_a),
            SmokerTemperature(coordinator, "probe_b", layout.probe_b),
        ]
    )


class SmokerTemperature(SmokerEntity, SensorEntity):
    """One temperature, converted to the display unit by Home Assistant."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: SmokerCoordinator, key: str, dp: int) -> None:
        super().__init__(coordinator, key)
        self._dp = dp
        self._attr_native_unit_of_measurement = coordinator.device_unit

    @property
    def native_value(self) -> float | None:
        """Return the temperature in the unit of the device."""
        return self.coordinator.temperature(self._dp)


class SmokerStatusSensor(SmokerEntity, SensorEntity):
    """Readable status, also available while the smoker is unplugged."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [status.value for status in SmokerStatus]

    def __init__(self, coordinator: SmokerCoordinator) -> None:
        super().__init__(coordinator, "status")

    @property
    def available(self) -> bool:
        """Being offline is one of the states."""
        return True

    @property
    def native_value(self) -> str:
        """Return the status."""
        return self.coordinator.status.value
