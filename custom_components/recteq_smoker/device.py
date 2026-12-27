"""Datapoint layouts and local Tuya access. Contains no Home Assistant code."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import tinytuya

PROTOCOL_VERSIONS = (3.3, 3.4, 3.5)

# tinytuya error codes that mean "nobody answers at this address".
_UNREACHABLE = {"901", "905"}
_KEY_OR_VERSION = "914"


class SmokerError(Exception):
    """The smoker did not deliver a usable answer."""


class SmokerUnreachable(SmokerError):
    """No connection to the smoker."""


class SmokerKeyError(SmokerError):
    """The smoker answers, but local key or protocol version do not match."""


@dataclass(frozen=True)
class Layout:
    """Datapoint numbers of one controller generation."""

    setpoint: int
    actual: int
    feed_rate: int
    probe_a: int
    probe_b: int
    calibration: int
    power_failure: int
    ignite_failure: int
    rtd_failure: int
    # Only known for the newer controller
    low_deviation: int | None = None
    high_deviation: int | None = None
    float_range: int | None = None


LAYOUTS = {
    # Tuya model 0000009u8s (RT-590)
    "new": Layout(101, 102, 103, 104, 105, 106, 108, 109, 110, 113, 114, 117),
    # Older controllers, e.g. a 2020 RT-590 and the RT-700
    "legacy": Layout(102, 103, 104, 105, 106, 107, 109, 110, 111),
}


def detect_layout(dps: set[int]) -> str | None:
    """Tell the controller generation by the datapoints it reports."""
    if 101 in dps:
        return "new"
    if dps & {102, 103}:
        return "legacy"
    return None


def power_dp(dps: set[int]) -> int:
    """Return the power datapoint: some RT-590 use 2 instead of 1."""
    return 2 if 2 in dps and 1 not in dps else 1


class SmokerClient:
    """Blocking client, one short connection per request."""

    def __init__(self, device_id: str, host: str, local_key: str, version: float) -> None:
        self._device = tinytuya.Device(device_id, host, local_key, version=version)
        self._device.set_socketPersistent(False)
        self._device.set_socketTimeout(4)
        self._device.set_socketRetryLimit(1)

    def status(self) -> dict[int, Any]:
        """Read all datapoints the smoker reports."""
        return self._datapoints(self._request(self._device.status))

    def set(self, dp: int, value: bool | int) -> None:
        """Write one datapoint."""
        self._request(self._device.set_value, dp, value)

    @staticmethod
    def _request(method, *args) -> dict:
        try:
            reply = method(*args)
        except Exception as exc:  # tinytuya passes through various low level errors
            raise SmokerError(str(exc)) from exc
        # A successful write may be acknowledged without any content.
        reply = reply if isinstance(reply, dict) else {}
        if "Err" in reply or "Error" in reply:
            code, text = str(reply.get("Err")), str(reply.get("Error"))
            if code in _UNREACHABLE:
                raise SmokerUnreachable(text)
            if code == _KEY_OR_VERSION:
                raise SmokerKeyError(text)
            raise SmokerError(f"{text} ({code})")
        return reply

    @staticmethod
    def _datapoints(reply: dict) -> dict[int, Any]:
        dps = reply.get("dps")
        if not dps:
            raise SmokerError("answer contains no datapoints")
        return {int(dp): value for dp, value in dps.items()}


def probe_connection(
    device_id: str, host: str, local_key: str, versions: tuple[float, ...] = PROTOCOL_VERSIONS
) -> tuple[float, dict[int, Any]]:
    """Find the protocol version that works and return it with the first status."""
    for version in versions:
        try:
            return version, SmokerClient(device_id, host, local_key, version).status()
        except SmokerUnreachable:
            raise
        except SmokerError:
            continue
    raise SmokerKeyError("no protocol version works with this device ID and local key")


def find_host(device_id: str) -> str | None:
    """Look for the smoker's broadcasts on the local network."""
    try:
        return (tinytuya.find_device(dev_id=device_id) or {}).get("ip")
    except Exception:  # The scan is only a convenience, the user can type the address
        return None
