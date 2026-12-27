"""Probe alarms and faults."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PROBES
from .coordinator import SmokerConfigEntry, SmokerCoordinator
from .entity import SmokerEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmokerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    layout = coordinator.layout
    flags = {
        "power_failure": layout.power_failure,
        "ignite_failure": layout.ignite_failure,
        "rtd_failure": layout.rtd_failure,
    }
    # These exist only on some controllers.
    for key, dp in (
        ("low_deviation", layout.low_deviation),
        ("high_deviation", layout.high_deviation),
    ):
        if dp in coordinator.known_dps:
            flags[key] = dp
    async_add_entities(
        [
            *(ProbeAboveTarget(coordinator, probe) for probe in PROBES),
            *(SmokerFlag(coordinator, key, dp) for key, dp in flags.items()),
        ]
    )


class ProbeAboveTarget(SmokerEntity, BinarySensorEntity):
    """On while a probe is above its target and the target is above 0."""

    def __init__(self, coordinator: SmokerCoordinator, probe: str) -> None:
        super().__init__(coordinator, f"probe_{probe}_above_target")
        self._probe = probe

    @property
    def is_on(self) -> bool | None:
        """Return the comparison."""
        return self.coordinator.probe_above_target(self._probe)


class SmokerFlag(SmokerEntity, BinarySensorEntity):
    """A fault reported by the controller."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SmokerCoordinator, key: str, dp: int) -> None:
        super().__init__(coordinator, key)
        self._dp = dp

    @property
    def is_on(self) -> bool | None:
        """Return the flag."""
        value = self.coordinator.value(self._dp)
        return None if value is None else bool(value)
