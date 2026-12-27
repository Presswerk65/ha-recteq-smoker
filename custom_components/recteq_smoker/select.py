"""Switch between °C and °F."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SmokerConfigEntry, SmokerCoordinator
from .entity import SmokerEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmokerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the unit selector."""
    async_add_entities([DisplayUnit(entry.runtime_data)])


class DisplayUnit(SmokerEntity, SelectEntity):
    """Unit in which all temperatures of the smoker are shown."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = [UnitOfTemperature.CELSIUS.value, UnitOfTemperature.FAHRENHEIT.value]

    def __init__(self, coordinator: SmokerCoordinator) -> None:
        super().__init__(coordinator, "display_unit")

    @property
    def available(self) -> bool:
        """The unit does not depend on the smoker."""
        return True

    @property
    def current_option(self) -> str:
        """Return the unit."""
        return str(self.coordinator.display_unit)

    async def async_select_option(self, option: str) -> None:
        """Change the unit."""
        self.coordinator.async_set_display_unit(option)
