"""Setup via recteq account or local key."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

try:  # Home Assistant replaced voluptuous by the compatible probatio in 2026
    import probatio as vol
except ImportError:
    import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_EMAIL,
    CONF_HOST,
    CONF_PASSWORD,
    CONF_REGION,
    UnitOfTemperature,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .cloud import CloudDevice, CloudError, fetch_devices
from .const import (
    CONF_KNOWN_DPS,
    CONF_LOCAL_KEY,
    CONF_VERSION,
    DOMAIN,
    LAYOUT_AUTO,
    OPT_DEVICE_UNIT,
    OPT_LAYOUT,
)
from .device import (
    LAYOUTS,
    SmokerKeyError,
    SmokerUnreachable,
    detect_layout,
    find_host,
    probe_connection,
)

_LOGGER = logging.getLogger(__name__)

CONF_COUNTRY_CODE = "country_code"
DEFAULT_NAME = "recteq Smoker"

CLOUD_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL)),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        vol.Required(CONF_REGION, default="auto"): SelectSelector(
            SelectSelectorConfig(options=["auto", "us", "eu"], translation_key="region")
        ),
        vol.Optional(CONF_COUNTRY_CODE): str,
    }
)


class RecteqSmokerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a smoker."""

    def __init__(self) -> None:
        self._devices: list[CloudDevice] = []
        self._name = DEFAULT_NAME
        self._defaults: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> SmokerOptionsFlow:
        """Return the options flow."""
        return SmokerOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the way to get the local key."""
        return self.async_show_menu(step_id="user", menu_options=["cloud", "connect"])

    async def async_step_cloud(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Read the local key with the recteq account."""
        errors: dict[str, str] = {}
        details = ""
        if user_input is not None:
            try:
                self._devices = await self.hass.async_add_executor_job(
                    fetch_devices,
                    user_input[CONF_EMAIL].strip(),
                    user_input[CONF_PASSWORD],
                    user_input[CONF_REGION],
                    user_input.get(CONF_COUNTRY_CODE),
                )
            except CloudError as exc:
                errors["base"] = "cloud"
                details = str(exc)
            else:
                if len(self._devices) == 1:
                    return await self._async_use(self._devices[0])
                if self._devices:
                    return await self.async_step_pick()
                errors["base"] = "no_devices"
            # Never send the password back to the browser.
            user_input = {k: v for k, v in user_input.items() if k != CONF_PASSWORD}
        return self.async_show_form(
            step_id="cloud",
            data_schema=self.add_suggested_values_to_schema(CLOUD_SCHEMA, user_input),
            errors=errors,
            description_placeholders={"details": details},
        )

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose one of several devices."""
        if user_input is not None:
            chosen = user_input[CONF_DEVICE_ID]
            return await self._async_use(next(d for d in self._devices if d.device_id == chosen))
        options = {device.device_id: device.name for device in self._devices}
        return self.async_show_form(
            step_id="pick",
            data_schema=vol.Schema({vol.Required(CONF_DEVICE_ID): vol.In(options)}),
        )

    async def _async_use(self, device: CloudDevice) -> ConfigFlowResult:
        await self.async_set_unique_id(device.device_id)
        self._abort_if_unique_id_configured()
        host = await self.hass.async_add_executor_job(find_host, device.device_id)
        self._name = device.name
        self._defaults = {
            CONF_DEVICE_ID: device.device_id,
            CONF_LOCAL_KEY: device.local_key,
            CONF_HOST: host,
        }
        return await self.async_step_connect()

    async def async_step_connect(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter and check the connection data."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = {key: value.strip() for key, value in user_input.items()}
            await self.async_set_unique_id(user_input[CONF_DEVICE_ID])
            self._abort_if_unique_id_configured()
            data, errors = await self._async_check(user_input)
            if data:
                return self.async_create_entry(title=self._name, data=data)
        return self.async_show_form(
            step_id="connect",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_HOST): str,
                        vol.Required(CONF_DEVICE_ID): str,
                        vol.Required(CONF_LOCAL_KEY): str,
                    }
                ),
                user_input or self._defaults,
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Ask for a new key after the smoker rejected the old one."""
        return await self.async_step_reconfigure()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change address or local key."""
        entry = (
            self._get_reauth_entry()
            if self.source == SOURCE_REAUTH
            else self._get_reconfigure_entry()
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = {key: value.strip() for key, value in user_input.items()}
            data, errors = await self._async_check(
                {CONF_DEVICE_ID: entry.data[CONF_DEVICE_ID], **user_input}
            )
            if data:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {vol.Required(CONF_HOST): str, vol.Required(CONF_LOCAL_KEY): str}
                ),
                user_input or entry.data,
            ),
            errors=errors,
        )

    async def _async_check(
        self, connection: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, dict[str, str]]:
        """Talk to the smoker; return the entry data or errors."""
        if len(connection[CONF_LOCAL_KEY]) != 16:
            return None, {CONF_LOCAL_KEY: "key_length"}
        try:
            version, dps = await self.hass.async_add_executor_job(
                probe_connection,
                connection[CONF_DEVICE_ID],
                connection[CONF_HOST],
                connection[CONF_LOCAL_KEY],
            )
        except SmokerUnreachable:
            return None, {"base": "cannot_connect"}
        except SmokerKeyError:
            return None, {"base": "key_rejected"}
        if detect_layout(set(dps)) is None:
            _LOGGER.error("Unknown datapoints, please open an issue: %s", dps)
            return None, {"base": "unknown_model"}
        return {**connection, CONF_VERSION: version, CONF_KNOWN_DPS: sorted(dps)}, {}


class SmokerOptionsFlow(OptionsFlowWithReload):
    """Corrections for controllers that behave differently."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the options."""
        options = self.config_entry.options
        if user_input is not None:
            # Keep the display unit, which is changed by the select entity.
            return self.async_create_entry(data={**options, **user_input})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        OPT_DEVICE_UNIT,
                        default=options.get(OPT_DEVICE_UNIT, UnitOfTemperature.FAHRENHEIT.value),
                    ): vol.In(
                        [UnitOfTemperature.FAHRENHEIT.value, UnitOfTemperature.CELSIUS.value]
                    ),
                    vol.Required(
                        OPT_LAYOUT, default=options.get(OPT_LAYOUT, LAYOUT_AUTO)
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[LAYOUT_AUTO, *LAYOUTS], translation_key="layout"
                        )
                    ),
                }
            ),
        )
