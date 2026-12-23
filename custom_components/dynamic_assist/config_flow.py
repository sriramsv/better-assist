"""Config and options flow: which Assist assistant to use. It brings the AI model, so there is nothing else to set."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_PIPELINE, DOMAIN, PREFERRED


def _schema(current: str = PREFERRED) -> vol.Schema:
    return vol.Schema({vol.Required(CONF_PIPELINE, default=current): selector.AssistPipelineSelector()})


class DynamicAssistFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Dynamic Assist", data={}, options=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema())

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        return DynamicAssistOptions()


class DynamicAssistOptions(config_entries.OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id="init", data_schema=_schema(self.config_entry.options.get(CONF_PIPELINE, PREFERRED)))
