"""Set up or reconfigure PyPotter from the Home Assistant UI."""

import voluptuous as vol
from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigFlow
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import ApiError, PyPotterClient, normalize_url
from .const import CONF_TOPIC_PREFIX, DOMAIN


class PyPotterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pair a PyPotter server with the MQTT instance in Home Assistant."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if not mqtt.mqtt_config_entry_enabled(self.hass):
            return self.async_abort(reason="mqtt_required")
        return await self._async_setup("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._async_setup("reconfigure", user_input)

    async def _async_setup(self, step_id, user_input):
        errors = {}
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        if user_input is not None:
            try:
                url = normalize_url(user_input[CONF_URL])
                token = user_input[CONF_API_TOKEN].strip()
                if not token or not token.isascii() or any(c.isspace() for c in token):
                    errors[CONF_API_TOKEN] = "invalid_auth"
            except ValueError:
                errors[CONF_URL] = "invalid_url"
            if not errors:
                client = PyPotterClient(async_get_clientsession(self.hass), url, token)
                try:
                    instance = await client.instance()
                except ApiError as err:
                    if err.status == 401:
                        errors[CONF_API_TOKEN] = "invalid_auth"
                    else:
                        errors["base"] = "mqtt_disabled" if err.status == 400 else "cannot_connect"
                else:
                    await self.async_set_unique_id(instance.instance_id)
                    data = {CONF_URL: url, CONF_API_TOKEN: token, **instance.as_dict()}
                    if entry:
                        self._abort_if_unique_id_mismatch()
                    else:
                        self._abort_if_unique_id_configured()
                    if any(
                        other.entry_id != (entry.entry_id if entry else None)
                        and other.data.get(CONF_TOPIC_PREFIX) == instance.topic_prefix
                        for other in self._async_current_entries()
                    ):
                        errors["base"] = "duplicate_topic"
                    elif entry:
                        return self.async_update_reload_and_abort(entry, data_updates=data)
                    else:
                        return self.async_create_entry(
                            title=f"PyPotter ({instance.instance_id})", data=data
                        )

        schema = vol.Schema(
            {
                vol.Required(CONF_URL): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
                vol.Required(CONF_API_TOKEN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        if entry:
            schema = self.add_suggested_values_to_schema(schema, {CONF_URL: entry.data[CONF_URL]})
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)
