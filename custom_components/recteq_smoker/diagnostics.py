"""Diagnostics with the raw datapoints."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_DEVICE_ID, CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_LOCAL_KEY
from .coordinator import SmokerConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SmokerConfigEntry
) -> dict[str, Any]:
    """Return everything needed to check the datapoint layout."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_LOCAL_KEY, CONF_DEVICE_ID, CONF_HOST}),
        "options": dict(entry.options),
        "layout": coordinator.layout_name,
        "power_dp": coordinator.power_dp,
        "status": coordinator.status,
        "online": coordinator.last_update_success,
        "datapoints": {str(dp): value for dp, value in sorted(coordinator.data.items())},
    }
