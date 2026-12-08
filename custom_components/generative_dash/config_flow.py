"""Config and options flow (structure validation only, no network)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import const as c
from .validate import validate_input
from .discover import build_options, discover
from .snapshots import entry_snapshots


def _text(password: bool = False) -> selector.TextSelector:
    kind = selector.TextSelectorType.PASSWORD if password else selector.TextSelectorType.TEXT
    return selector.TextSelector(selector.TextSelectorConfig(type=kind))


MANUAL_LABELS = {"openrouter": "OpenRouter", "omlx": "oMLX (local)", "openai_compatible": "OpenAI-compatible"}


def _provider(options: list[dict[str, str]]) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[selector.SelectOptionDict(value=o["value"], label=o["label"]) for o in options],
            custom_value=False,
        )
    )


def provider_options(hass: Any, stored: Iterable[str] = ()) -> list[dict[str, str]]:
    found = discover(entry_snapshots(hass)) if hass is not None else []
    return build_options(found, MANUAL_LABELS, stored)


def _schema(d: dict[str, Any], options: list[dict[str, str]]) -> vol.Schema:
    def opt(key: str) -> vol.Optional:
        return vol.Optional(key, default=d.get(key, c.DEFAULTS[key]))

    return vol.Schema(
        {
            opt(c.CONF_PLAN_PROVIDER): _provider(options),
            opt(c.CONF_PLAN_MODEL): _text(),
            opt(c.CONF_RENDER_PROVIDER): _provider(options),
            opt(c.CONF_RENDER_MODEL): _text(),
            opt(c.CONF_RENDER_PROMPT): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(c.RENDER_PROMPTS), translation_key="render_prompt")
            ),
            opt(c.CONF_PLAN_THINKING): selector.SelectSelector(
                selector.SelectSelectorConfig(options=list(c.PLAN_THINKING), translation_key="plan_thinking")
            ),
            opt(c.CONF_OPENROUTER_URL): _text(),
            opt(c.CONF_OPENROUTER_KEY): _text(True),
            opt(c.CONF_OMLX_URL): _text(),
            opt(c.CONF_OMLX_KEY): _text(True),
            opt(c.CONF_COMPAT_URL): _text(),
            opt(c.CONF_COMPAT_KEY): _text(True),
        }
    )


class GenerativeDashFlow(config_entries.ConfigFlow, domain=c.DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = validate_input(user_input)
            if not errors:
                return self.async_create_entry(title="Generative Dash", data=user_input)
        form = user_input or {}
        stored = [form.get(c.CONF_PLAN_PROVIDER, ""), form.get(c.CONF_RENDER_PROVIDER, "")]
        schema = _schema(form, provider_options(self.hass, stored))
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        return GenerativeDashOptions()


try:  # newer HA reloads the entry itself when options change
    from homeassistant.config_entries import OptionsFlowWithReload as _OptionsBase
except ImportError:  # pragma: no cover - older HA; __init__ adds an update listener
    _OptionsBase = config_entries.OptionsFlow

RELOADS_ITSELF = _OptionsBase is not config_entries.OptionsFlow


class GenerativeDashOptions(_OptionsBase):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            errors = validate_input(user_input)
            if not errors:
                return self.async_create_entry(title="", data=user_input)
        form = user_input or current
        stored = [form.get(c.CONF_PLAN_PROVIDER, ""), form.get(c.CONF_RENDER_PROVIDER, "")]
        schema = _schema(form, provider_options(self.hass, stored))
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
