"""Structure-only validation of the options form (pure)."""

from __future__ import annotations

from typing import Any

from . import const as c
from .discover import valid_url


def validate_input(data: dict[str, Any]) -> dict[str, str]:
    """Structure-only checks; returns {field: error_key}."""
    errors: dict[str, str] = {}
    if data.get(c.CONF_PLAN_THINKING, c.DEFAULTS[c.CONF_PLAN_THINKING]) not in c.PLAN_THINKING:
        errors[c.CONF_PLAN_THINKING] = "invalid_plan_thinking"
    for provider_key, model_key in c.ROLES.values():
        provider = data.get(provider_key)
        if provider not in c.MANUAL:  # auto or ha:<entry>:<sub>: nothing to validate, models are optional overrides
            continue
        if not str(data.get(model_key, "")).strip():
            errors[model_key] = "model_required"
        url_key = c.MANUAL[provider][0]
        if not valid_url(str(data.get(url_key, ""))):
            errors[url_key] = "invalid_url"
    return errors
