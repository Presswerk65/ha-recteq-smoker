"""Fixtures: a simulated smoker behind the tinytuya interface."""

from unittest.mock import patch

import pytest

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.recteq_smoker.const import DOMAIN

KEY = "0123456789abcdef"
NEW = {1: False, 101: 225, 102: 0, 103: 60, 104: 0, 105: 0, 106: 0, 107: False,
       108: False, 109: False, 110: False, 113: False, 114: False, 117: 25}
LEGACY = {1: False, 102: 300, 103: 0, 104: 30, 105: 0, 106: 0, 107: 0,
          109: False, 110: False, 111: False}


class FakeSmoker:
    """State of the simulated device."""

    def __init__(self):
        self.dps = dict(NEW)
        self.version = 3.3
        self.online = True
        self.key = KEY

    def device(self, device_id, host, local_key, version):
        smoker = self

        class Device:
            set_socketPersistent = set_socketTimeout = set_socketRetryLimit = (
                lambda self, value: None
            )

            def _error(self):
                if not smoker.online:
                    return {"Error": "Network Error: Unable to Connect", "Err": "901"}
                if version != smoker.version or local_key != smoker.key:
                    return {"Error": "Check device key or version", "Err": "914"}
                return None

            def status(self):
                return self._error() or {"dps": {str(k): v for k, v in smoker.dps.items()}}

            def set_value(self, dp, value):
                assert type(value) in (int, bool)
                if error := self._error():
                    return error
                smoker.dps[dp] = value
                return None

        return Device()


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    return


@pytest.fixture
def smoker():
    fake = FakeSmoker()
    with patch("custom_components.recteq_smoker.device.tinytuya.Device", fake.device):
        yield fake


@pytest.fixture
def entry(hass, smoker):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Smoker",
        unique_id="dev1",
        data={"device_id": "dev1", "host": "10.0.0.5", "local_key": KEY,
              "protocol_version": 3.3, "known_dps": sorted(NEW)},
    )
    entry.add_to_hass(hass)
    return entry
