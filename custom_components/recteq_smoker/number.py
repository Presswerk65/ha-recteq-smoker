"""Probe targets and controller settings."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import PROBES
from .coordinator import SmokerConfigEntry, SmokerCoordinator
from .entity import SmokerEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmokerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    coordinator = entry.runtime_data
    layout = coordinator.layout
    entities: list[NumberEntity] = [ProbeTarget(coordinator, probe) for probe in PROBES]
    entities.append(FeedRate(coordinator))
    entities.append(DeltaSetting(coordinator, "calibration", layout.calibration, -25, 25))
    if layout.float_range in coordinator.known_dps:
        entities.append(DeltaSetting(coordinator, "float_range", layout.float_range, 0, 255))
    async_add_entities(entities)


# None of the numbers has the device class "temperature": Home Assistant would convert
# them to the system unit, which turns a target of 0 (= none) into 32 °F and would
# treat differences like absolute temperatures.


class ProbeTarget(SmokerEntity, RestoreNumber):
    """Target of a meat probe. Lives in Home Assistant, not in the smoker."""

    _attr_native_min_value = 0
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: SmokerCoordinator, probe: str) -> None:
        super().__init__(coordinator, f"probe_{probe}_target")
        self._probe = probe

    async def async_added_to_hass(self) -> None:
        """Restore the last target."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is None or not last.native_value:
            return
        value, unit = last.native_value, last.native_unit_of_measurement
        if unit and unit != self.coordinator.display_unit:
            value = round(
                TemperatureConverter.convert(value, unit, self.coordinator.display_unit)
            )
        self.coordinator.async_set_probe_target(self._probe, value)

    @property
    def available(self) -> bool:
        """Targets can be prepared while the smoker is off."""
        return True

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the display unit."""
        return self.coordinator.display_unit

    @property
    def native_max_value(self) -> float:
        """Return the highest target."""
        fahrenheit = self.coordinator.display_unit == UnitOfTemperature.FAHRENHEIT
        return 300 if fahrenheit else 150

    @property
    def native_value(self) -> float:
        """Return the target, 0 means none."""
        return self.coordinator.probe_targets[self._probe]

    async def async_set_native_value(self, value: float) -> None:
        """Set the target."""
        self.coordinator.async_set_probe_target(self._probe, value)


class FeedRate(SmokerEntity, NumberEntity):
    """Minimum pellet feed rate. The controller stores tenths of a percent."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0.5
    _attr_native_max_value = 25
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: SmokerCoordinator) -> None:
        super().__init__(coordinator, "feed_rate")

    @property
    def native_value(self) -> float | None:
        """Return the feed rate."""
        value = self.coordinator.value(self.coordinator.layout.feed_rate)
        return None if value is None else value / 10

    async def async_set_native_value(self, value: float) -> None:
        """Write the feed rate."""
        await self.coordinator.async_write(
            self.coordinator.layout.feed_rate, round(value * 10)
        )


class DeltaSetting(SmokerEntity, NumberEntity):
    """A setting of the controller that is a temperature difference."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_step = 0.1

    def __init__(
        self, coordinator: SmokerCoordinator, key: str, dp: int, low: int, high: int
    ) -> None:
        super().__init__(coordinator, key)
        self._dp = dp
        self._low = low
        self._high = high

    def _display(self, value: float) -> float:
        return round(self.coordinator.delta_to_display(value), 1)

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the display unit."""
        return self.coordinator.display_unit

    @property
    def native_min_value(self) -> float:
        """Return the lowest value."""
        return self._display(self._low)

    @property
    def native_max_value(self) -> float:
        """Return the highest value."""
        return self._display(self._high)

    @property
    def native_value(self) -> float | None:
        """Return the setting."""
        value = self.coordinator.value(self._dp)
        return None if value is None else self._display(value)

    async def async_set_native_value(self, value: float) -> None:
        """Write the setting."""
        await self.coordinator.async_write(
            self._dp, round(self.coordinator.delta_from_display(value))
        )
