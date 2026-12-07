"""Config and options flow (structure validation only, no network)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import const as c


def _text(password: bool = False) -> selector.TextSelector:
    kind = selector.TextSelectorType.PASSWORD if password else selector.TextSelectorType.TEXT
    return selector.TextSelector(selector.TextSelectorConfig(type=kind))


def _provider() -> selector.SelectSelector:
    return selector.SelectSelector(selector.SelectSelectorConfig(options=list(c.PROVIDERS), translation_key="provider"))


def _schema(d: dict[str, Any]) -> vol.Schema:
    def opt(key: str) -> vol.Optional:
        return vol.Optional(key, default=d.get(key, c.DEFAULTS[key]))

    return vol.Schema(
        {
            opt(c.CONF_PLAN_PROVIDER): _provider(),
            opt(c.CONF_PLAN_MODEL): _text(),
            opt(c.CONF_RENDER_PROVIDER): _provider(),
            opt(c.CONF_RENDER_MODEL): _text(),
            opt(c.CONF_RENDER_PROMPT): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(c.RENDER_PROMPTS), translation_key="render_prompt")
            ),
            opt(c.CONF_OPENROUTER_URL): _text(),
            opt(c.CONF_OPENROUTER_KEY): _text(True),
            opt(c.CONF_OMLX_URL): _text(),
            opt(c.CONF_OMLX_KEY): _text(True),
            opt(c.CONF_COMPAT_URL): _text(),
            opt(c.CONF_COMPAT_KEY): _text(True),
            opt(c.CONF_SIDEBAR_TITLE): _text(),
            opt(c.CONF_ADMIN_ONLY): selector.BooleanSelector(),
        }
    )


def validate_input(data: dict[str, Any]) -> dict[str, str]:
    """Structure-only checks; returns {field: error_key}."""
    errors: dict[str, str] = {}
    for provider_key, model_key in ((c.CONF_PLAN_PROVIDER, c.CONF_PLAN_MODEL), (c.CONF_RENDER_PROVIDER, c.CONF_RENDER_MODEL)):
        if not str(data.get(model_key, "")).strip():
            errors[model_key] = "model_required"
        url_key = {"openrouter": c.CONF_OPENROUTER_URL, "omlx": c.CONF_OMLX_URL, "openai_compatible": c.CONF_COMPAT_URL}[data[provider_key]]
        parsed = urlparse(str(data.get(url_key, "")))
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors[url_key] = "invalid_url"
    if not str(data.get(c.CONF_SIDEBAR_TITLE, "")).strip():
        errors[c.CONF_SIDEBAR_TITLE] = "title_required"
    return errors


class HomelabGenuiFlow(config_entries.ConfigFlow, domain=c.DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_input(user_input)
            if not errors:
                return self.async_create_entry(title="Homelab GenUI", data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        return HomelabGenuiOptions()


try:  # newer HA reloads the entry itself when options change
    from homeassistant.config_entries import OptionsFlowWithReload as _OptionsBase
except ImportError:  # pragma: no cover - older HA; __init__ adds an update listener
    _OptionsBase = config_entries.OptionsFlow

RELOADS_ITSELF = _OptionsBase is not config_entries.OptionsFlow


class HomelabGenuiOptions(_OptionsBase):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            errors = validate_input(user_input)
            if not errors:
                return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(step_id="init", data_schema=_schema(user_input or current), errors=errors)
