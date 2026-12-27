"""Setup, account login and options."""

from unittest.mock import patch

from custom_components.recteq_smoker.cloud import CloudDevice, CloudError
from custom_components.recteq_smoker.const import DOMAIN

from .conftest import KEY

FLOW = "custom_components.recteq_smoker.config_flow"


async def start(hass, step):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "menu"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def test_manual_with_errors(hass, smoker):
    smoker.version = 3.4
    result = await start(hass, "connect")
    configure = hass.config_entries.flow.async_configure
    data = {"host": "10.0.0.5", "device_id": "dev1", "local_key": "short"}
    result = await configure(result["flow_id"], data)
    assert result["errors"] == {"local_key": "key_length"}
    result = await configure(result["flow_id"], {**data, "local_key": "x" * 16})
    assert result["errors"] == {"base": "key_rejected"}
    smoker.online = False
    data["local_key"] = f" {KEY} "
    result = await configure(result["flow_id"], data)
    assert result["errors"] == {"base": "cannot_connect"}
    smoker.online = True
    result = await configure(result["flow_id"], data)
    assert result["type"] == "create_entry"
    assert result["data"]["protocol_version"] == 3.4
    assert result["data"]["local_key"] == KEY


async def test_cloud(hass, smoker):
    configure = hass.config_entries.flow.async_configure
    result = await start(hass, "cloud")
    login = {"email": "a@example.com", "password": "secret", "region": "auto"}
    with patch(f"{FLOW}.fetch_devices", side_effect=CloudError("us: nope")):
        result = await configure(result["flow_id"], login)
    assert result["errors"] == {"base": "cloud"}
    assert "secret" not in str(result["data_schema"].schema)
    devices = [CloudDevice("RT-590", "dev1", KEY), CloudDevice("Lamp", "dev2", KEY)]
    with (
        patch(f"{FLOW}.fetch_devices", return_value=devices),
        patch(f"{FLOW}.find_host", return_value="10.0.0.5"),
    ):
        result = await configure(result["flow_id"], login)
        assert result["step_id"] == "pick"
        result = await configure(result["flow_id"], {"device_id": "dev1"})
    assert result["step_id"] == "connect"
    result = await configure(
        result["flow_id"], {"host": "10.0.0.5", "device_id": "dev1", "local_key": KEY}
    )
    assert result["title"] == "RT-590"
    assert "secret" not in str(result["data"])


async def test_options_and_reconfigure(hass, smoker, entry):
    smoker.dps[102] = 100
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"device_unit": "°C", "layout": "auto"}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.device_unit == "°C"
    assert float(hass.states.get("sensor.smoker_grill").state) == 100

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "10.0.0.9", "local_key": KEY}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == "10.0.0.9"
