"""Polling, unit handling and derived values."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DEVICE_ID, CONF_HOST, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.unit_conversion import TemperatureConverter, TemperatureDeltaConverter

from .const import (
    CONF_KNOWN_DPS,
    CONF_LOCAL_KEY,
    CONF_VERSION,
    DOMAIN,
    LAYOUT_AUTO,
    OPT_DEVICE_UNIT,
    OPT_DISPLAY_UNIT,
    OPT_LAYOUT,
    PROBES,
)
from .device import (
    LAYOUTS,
    SmokerClient,
    SmokerError,
    SmokerKeyError,
    detect_layout,
    power_dp,
)
from .status import SmokerStatus, StatusTracker

_LOGGER = logging.getLogger(__name__)

POLL_ONLINE = timedelta(seconds=5)
POLL_OFFLINE = timedelta(seconds=30)
# Single failures are normal, e.g. while the recteq app holds the connection.
TOLERATED_FAILURES = 3
# Only then is a rejected key taken seriously and the user asked for a new one.
KEY_FAILURES = 10

type SmokerConfigEntry = ConfigEntry[SmokerCoordinator]


class SmokerCoordinator(DataUpdateCoordinator[dict[int, Any]]):
    """Owns the connection to one smoker."""

    config_entry: SmokerConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SmokerConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=POLL_ONLINE
        )
        known = set(entry.data[CONF_KNOWN_DPS])
        layout = entry.options.get(OPT_LAYOUT, LAYOUT_AUTO)
        if layout == LAYOUT_AUTO:
            layout = detect_layout(known) or "new"
        self.layout_name = layout
        self.layout = LAYOUTS[layout]
        self.known_dps = known
        self.power_dp = power_dp(known)
        self.device_unit = entry.options.get(OPT_DEVICE_UNIT, UnitOfTemperature.FAHRENHEIT)
        self.display_unit = entry.options.get(
            OPT_DISPLAY_UNIT, hass.config.units.temperature_unit
        )
        # Probe targets in the display unit, 0 means "no target".
        self.probe_targets: dict[str, float] = dict.fromkeys(PROBES, 0)
        self.status = SmokerStatus.OFFLINE
        self._tracker = StatusTracker()
        self._client: SmokerClient | None = None
        self._lock = asyncio.Lock()
        self._failures = 0
        self._key_failures = 0
        self.data = {}

    # --- Values ---------------------------------------------------------------

    def value(self, dp: int | None) -> Any:
        """Return the raw value of a datapoint."""
        return self.data.get(dp) if dp is not None else None

    @property
    def power(self) -> bool:
        """Return whether the smoker is switched on."""
        return bool(self.value(self.power_dp))

    def temperature(self, dp: int) -> float | None:
        """Return a measured temperature in the device unit."""
        # The controller reports 0 if it is off or if no probe is plugged in.
        return self.value(dp) or None

    def to_display(self, value: float | None) -> float | None:
        """Convert a temperature from the device unit to the display unit."""
        if value is None:
            return None
        return TemperatureConverter.convert(value, self.device_unit, self.display_unit)

    def from_display(self, value: float) -> float:
        """Convert a temperature from the display unit to the device unit."""
        return TemperatureConverter.convert(value, self.display_unit, self.device_unit)

    def delta_to_display(self, value: float) -> float:
        """Convert a temperature difference to the display unit."""
        return TemperatureDeltaConverter.convert(value, self.device_unit, self.display_unit)

    def delta_from_display(self, value: float) -> float:
        """Convert a temperature difference to the device unit."""
        return TemperatureDeltaConverter.convert(value, self.display_unit, self.device_unit)

    def probe_dp(self, probe: str) -> int:
        """Return the datapoint of a meat probe."""
        return self.layout.probe_a if probe == "a" else self.layout.probe_b

    def probe_above_target(self, probe: str) -> bool | None:
        """Tell whether a probe is above its target; without a target it never is."""
        target = self.probe_targets[probe]
        if target <= 0:
            return False
        actual = self.to_display(self.temperature(self.probe_dp(probe)))
        return None if actual is None else actual > target

    # --- Changes --------------------------------------------------------------

    @callback
    def async_set_probe_target(self, probe: str, value: float) -> None:
        """Set a probe target in the display unit."""
        self.probe_targets[probe] = value
        self.async_update_listeners()

    @callback
    def async_set_display_unit(self, unit: str) -> None:
        """Switch all temperatures to another unit."""
        if unit == self.display_unit:
            return
        for probe, target in self.probe_targets.items():
            if target > 0:
                self.probe_targets[probe] = round(
                    TemperatureConverter.convert(target, self.display_unit, unit)
                )
        self.display_unit = unit
        self.hass.config_entries.async_update_entry(
            self.config_entry, options={**self.config_entry.options, OPT_DISPLAY_UNIT: unit}
        )
        self.async_apply_sensor_unit()
        self.async_update_listeners()

    @callback
    def async_apply_sensor_unit(self) -> None:
        """Set the display unit of the temperature sensors.

        Home Assistant converts temperature sensors to the unit of the system. The
        supported way to get another one is the per-entity setting the user also has.
        """
        registry = er.async_get(self.hass)
        for entity in er.async_entries_for_config_entry(registry, self.config_entry.entry_id):
            if entity.domain == "sensor" and entity.original_device_class == "temperature":
                registry.async_update_entity_options(
                    entity.entity_id,
                    "sensor",
                    {**entity.options.get("sensor", {}), "unit_of_measurement": self.display_unit},
                )

    async def async_write(self, dp: int, value: bool | int) -> None:
        """Write a datapoint.

        The new value is shown right away, the next poll shows what the smoker made of it.
        """
        async with self._lock:
            try:
                await self.hass.async_add_executor_job(self._get_client().set, dp, value)
            except SmokerError as exc:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={"error": str(exc)},
                ) from exc
        self.data = {**self.data, dp: value}
        self._update_status()
        self.async_set_updated_data(self.data)

    # --- Polling --------------------------------------------------------------

    def _get_client(self) -> SmokerClient:
        if self._client is None:
            data = self.config_entry.data
            self._client = SmokerClient(
                data[CONF_DEVICE_ID], data[CONF_HOST], data[CONF_LOCAL_KEY], data[CONF_VERSION]
            )
        return self._client

    def _read(self) -> dict[int, Any]:
        return self._get_client().status()

    async def _async_update_data(self) -> dict[int, Any]:
        try:
            async with self._lock:
                dps = await self.hass.async_add_executor_job(self._read)
        except SmokerError as exc:
            self._failures += 1
            self._key_failures = (
                self._key_failures + 1 if isinstance(exc, SmokerKeyError) else 0
            )
            if self._failures < TOLERATED_FAILURES and self.data:
                return self.data
            self.update_interval = POLL_OFFLINE
            self.status = self._tracker.update(self.hass.loop.time(), online=False)
            if self._key_failures >= KEY_FAILURES:
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN, translation_key="key_rejected"
                ) from exc
            raise UpdateFailed(str(exc)) from exc

        self._failures = self._key_failures = 0
        self.update_interval = POLL_ONLINE
        # Some answers only hold the datapoints that changed.
        self.data = {**self.data, **dps}
        self._update_status()
        return self.data

    def _update_status(self) -> None:
        layout = self.layout

        def fahrenheit(value: float | None) -> float | None:
            if value is None:
                return None
            return TemperatureConverter.convert(
                value, self.device_unit, UnitOfTemperature.FAHRENHEIT
            )

        self.status = self._tracker.update(
            self.hass.loop.time(),
            online=True,
            power=self.power,
            actual=fahrenheit(self.temperature(layout.actual)),
            target=fahrenheit(self.temperature(layout.setpoint)),
            error=any(
                self.value(dp)
                for dp in (layout.power_failure, layout.ignite_failure, layout.rtd_failure)
            ),
        )
