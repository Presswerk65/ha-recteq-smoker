"""Base entity."""

from __future__ import annotations

from homeassistant.const import CONF_DEVICE_ID
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SmokerCoordinator


class SmokerEntity(CoordinatorEntity[SmokerCoordinator]):
    """Common parts of all entities of the smoker."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SmokerCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_id = entry.data[CONF_DEVICE_ID]
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=entry.title,
            manufacturer="recteq",
        )
