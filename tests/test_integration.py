"""Entities inside Home Assistant (metric system)."""

from datetime import timedelta

import pytest

from homeassistant.core import State
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import METRIC_SYSTEM
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from .conftest import LEGACY


async def setup(hass, entry):
    hass.config.units = METRIC_SYSTEM
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def poll(hass, times=1):
    for i in range(times):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=60 * (i + 1)))
        await hass.async_block_till_done(wait_background_tasks=True)


async def call(hass, domain, service, entity, **data):
    await hass.services.async_call(
        domain, service, {"entity_id": entity, **data}, blocking=True
    )
    await hass.async_block_till_done()


def value(hass, entity):
    state = hass.states.get(entity)
    assert state, f"{entity} missing: {hass.states.async_entity_ids()}"
    return state.state


async def test_celsius_and_fahrenheit(hass, smoker, entry):
    smoker.dps.update({1: True, 101: 225, 102: 212, 104: 165})
    await setup(hass, entry)

    climate = hass.states.get("climate.smoker")
    assert climate.state == "heat"
    assert climate.attributes["temperature"] == 107
    assert climate.attributes["current_temperature"] == 100
    assert (climate.attributes["min_temp"], climate.attributes["max_temp"]) == (82, 260)
    assert float(value(hass, "sensor.smoker_probe_a")) == pytest.approx(73.9, abs=0.1)
    assert value(hass, "sensor.smoker_probe_b") == "unknown"

    await call(hass, "climate", "set_temperature", "climate.smoker", temperature=120)
    assert smoker.dps[101] == 250
    await call(hass, "number", "set_value", "number.smoker_probe_a_target", value=75)
    await call(hass, "number", "set_value", "number.smoker_temperature_correction", value=-5.6)
    assert smoker.dps[106] == -10

    await call(hass, "select", "select_option", "select.smoker_temperature_unit", option="°F")
    climate = hass.states.get("climate.smoker")
    assert climate.attributes["temperature"] == 250
    assert climate.attributes["current_temperature"] == 212
    assert (climate.attributes["min_temp"], climate.attributes["max_temp"]) == (180, 500)
    for entity, expected in (
        ("sensor.smoker_probe_a", 165),
        ("sensor.smoker_grill", 212),
        ("sensor.smoker_grill_set_point", 250),
        ("number.smoker_probe_a_target", 167),
        ("number.smoker_probe_b_target", 0),
        ("number.smoker_temperature_correction", -10),
    ):
        assert float(value(hass, entity)) == expected, entity
        assert hass.states.get(entity).attributes["unit_of_measurement"] == "°F", entity
    await call(hass, "climate", "set_temperature", "climate.smoker", temperature=300)
    assert smoker.dps[101] == 300

    # The choice survives a restart.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert value(hass, "select.smoker_temperature_unit") == "°F"
    assert hass.states.get("sensor.smoker_probe_a").attributes["unit_of_measurement"] == "°F"

    await call(hass, "select", "select_option", "select.smoker_temperature_unit", option="°C")
    assert hass.states.get("sensor.smoker_probe_a").attributes["unit_of_measurement"] == "°C"
    assert hass.states.get("climate.smoker").attributes["temperature"] == 149


async def test_probe_alarm(hass, smoker, entry):
    smoker.dps.update({1: True, 105: 165})
    await setup(hass, entry)
    alarm = "binary_sensor.smoker_probe_b_above_target"
    target = "number.smoker_probe_b_target"
    assert value(hass, alarm) == "off"  # Target 0
    await call(hass, "number", "set_value", target, value=74)
    assert value(hass, alarm) == "off"  # 73.9 °C
    smoker.dps[105] = 166
    await poll(hass)
    assert value(hass, alarm) == "on"
    await call(hass, "number", "set_value", target, value=0)
    assert value(hass, alarm) == "off"


async def test_probe_target_is_restored(hass, smoker, entry):
    mock_restore_cache_with_extra_data(
        hass,
        [(State("number.smoker_probe_a_target", "165"),
          {"native_max_value": 300, "native_min_value": 0, "native_step": 1,
           "native_unit_of_measurement": "°F", "native_value": 165})],
    )
    await setup(hass, entry)
    assert float(value(hass, "number.smoker_probe_a_target")) == 74


async def test_power_feed_rate_and_status(hass, smoker, entry):
    await setup(hass, entry)
    assert value(hass, "sensor.smoker_status") == "ready"
    assert value(hass, "climate.smoker") == "off"
    assert float(value(hass, "number.smoker_minimum_feed_rate")) == 6
    await call(hass, "number", "set_value", "number.smoker_minimum_feed_rate", value=6.5)
    assert smoker.dps[103] == 65
    await call(hass, "climate", "turn_on", "climate.smoker")
    assert smoker.dps[1] is True
    await poll(hass)
    assert value(hass, "sensor.smoker_status") == "igniting"
    smoker.dps[109] = True
    await poll(hass)
    assert value(hass, "sensor.smoker_status") == "error"
    assert value(hass, "binary_sensor.smoker_ignition_failure") == "on"


async def test_unplugged_and_back(hass, smoker, entry):
    await setup(hass, entry)
    smoker.online = False
    await poll(hass, 4)
    assert value(hass, "sensor.smoker_status") == "off"
    assert value(hass, "climate.smoker") == "unavailable"
    smoker.online = True
    await poll(hass)
    assert value(hass, "sensor.smoker_status") == "ready"
    assert value(hass, "climate.smoker") == "off"


async def test_starts_while_unplugged(hass, smoker, entry):
    smoker.online = False
    await setup(hass, entry)
    assert value(hass, "sensor.smoker_status") == "offline"
    smoker.online = True
    await poll(hass)
    assert value(hass, "climate.smoker") == "off"


async def test_new_key_triggers_reauth(hass, smoker, entry):
    await setup(hass, entry)
    smoker.key = "fedcba9876543210"
    await poll(hass, 12)
    flow = hass.config_entries.flow.async_progress()[0]
    assert flow["context"]["source"] == "reauth"
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"host": "10.0.0.6", "local_key": smoker.key}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data["host"] == "10.0.0.6"
    assert value(hass, "climate.smoker") == "off"


async def test_legacy_layout(hass, smoker, entry):
    smoker.dps = {**LEGACY, 1: True, 103: 225, 106: 150}
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "known_dps": sorted(LEGACY)}
    )
    await setup(hass, entry)
    assert hass.states.get("climate.smoker").attributes["temperature"] == 149
    assert float(value(hass, "sensor.smoker_probe_b")) == pytest.approx(65.6, abs=0.1)
    assert hass.states.get("number.smoker_tolerance_range") is None


async def test_diagnostics_hide_secrets(hass, smoker, entry):
    from custom_components.recteq_smoker.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    await setup(hass, entry)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["datapoints"]["101"] == 225
    assert "0123456789abcdef" not in str(result) and "dev1" not in str(result)
