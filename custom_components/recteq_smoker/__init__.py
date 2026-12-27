"""recteq smoker integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import SmokerConfigEntry, SmokerCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: SmokerConfigEntry) -> bool:
    """Set up a smoker."""
    coordinator = SmokerCoordinator(hass, entry)
    # A smoker is unplugged most of the time, so being offline must not block the setup.
    await coordinator.async_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SmokerConfigEntry) -> bool:
    """Unload a smoker."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
