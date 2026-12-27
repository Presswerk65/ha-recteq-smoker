"""Derives a readable status from the values of the smoker. Contains no Home Assistant code."""

from __future__ import annotations

from enum import StrEnum


class SmokerStatus(StrEnum):
    """States of the status sensor."""

    OFF = "off"
    OFFLINE = "offline"
    READY = "ready"
    IGNITING = "igniting"
    HEATING = "heating"
    AT_TEMPERATURE = "at_temperature"
    RECOVERING = "recovering"
    COOLING = "cooling"
    SHUTTING_DOWN = "shutting_down"
    ERROR = "error"


# All temperatures in °F
REACHED_WITHIN = 10  # Target counts as reached inside this band ...
LOST_BEYOND = 25  # ... and as lost again outside this one.
IGNITED_RISE = 20  # Rise after power on that proves a burning fire.
IGNITION_SECONDS = 15 * 60
COOLED_DOWN = 120


class StatusTracker:
    """Keeps the little history that is needed to tell the states apart."""

    def __init__(self) -> None:
        self._power: bool | None = None
        self._power_on_at: float | None = None
        self._start_temp: float | None = None
        self._target: float | None = None
        self._reached = False
        self.status = SmokerStatus.OFFLINE

    def update(
        self,
        now: float,
        *,
        online: bool,
        power: bool = False,
        actual: float | None = None,
        target: float | None = None,
        error: bool = False,
    ) -> SmokerStatus:
        """Feed new values (temperatures in °F, time in seconds) and return the status."""
        if not online:
            # Cut from mains after it was switched off: harmless. Lost while running: not.
            self.status = SmokerStatus.OFF if self._power is False else SmokerStatus.OFFLINE
        else:
            self.status = self._evaluate(now, power, actual, target)
            if error:
                self.status = SmokerStatus.ERROR
        return self.status

    def _evaluate(
        self, now: float, power: bool, actual: float | None, target: float | None
    ) -> SmokerStatus:
        if not power:
            self._power = False
            self._power_on_at = self._start_temp = self._target = None
            self._reached = False
            if actual is not None and actual > COOLED_DOWN:
                return SmokerStatus.SHUTTING_DOWN
            return SmokerStatus.READY

        if self._power is False:
            self._power_on_at = now
        self._power = True
        if target != self._target:
            self._target = target
            self._reached = False

        if self._power_on_at is not None:
            if self._start_temp is None:
                self._start_temp = actual
            burning = actual is not None and actual >= self._start_temp + IGNITED_RISE
            if burning or now - self._power_on_at > IGNITION_SECONDS:
                self._power_on_at = None

        if actual is None or target is None:
            return SmokerStatus.IGNITING if self._power_on_at is not None else SmokerStatus.HEATING

        difference = actual - target
        band = LOST_BEYOND if self.status is SmokerStatus.AT_TEMPERATURE else REACHED_WITHIN
        if abs(difference) <= band:
            self._reached = True
            return SmokerStatus.AT_TEMPERATURE
        if difference > 0:
            return SmokerStatus.COOLING
        if self._power_on_at is not None:
            return SmokerStatus.IGNITING
        return SmokerStatus.RECOVERING if self._reached else SmokerStatus.HEATING
