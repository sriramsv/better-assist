"""Config flow: one confirmation. The AI model comes from the Assist pipeline, so there is nothing to set."""

from __future__ import annotations

from typing import Any

from homeassistant import config_entries

from .const import DOMAIN


class BetterAssistFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Better-Assist", data={})
        return self.async_show_form(step_id="user")
