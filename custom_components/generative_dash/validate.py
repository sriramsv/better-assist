"""Structure-only validation of the options form (pure)."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from . import const as c


def validate_input(data: dict[str, Any]) -> dict[str, str]:
    """Structure-only checks; returns {field: error_key}."""
    errors: dict[str, str] = {}
    if data.get(c.CONF_PLAN_THINKING, c.DEFAULTS[c.CONF_PLAN_THINKING]) not in c.PLAN_THINKING:
        errors[c.CONF_PLAN_THINKING] = "invalid_plan_thinking"
    for provider_key, model_key in ((c.CONF_PLAN_PROVIDER, c.CONF_PLAN_MODEL), (c.CONF_RENDER_PROVIDER, c.CONF_RENDER_MODEL)):
        provider = data.get(provider_key, c.DEFAULTS[provider_key])
        url_key = {"openrouter": c.CONF_OPENROUTER_URL, "omlx": c.CONF_OMLX_URL, "openai_compatible": c.CONF_COMPAT_URL}.get(provider)
        if url_key is None:  # auto or ha:<entry>:<sub>: nothing to validate, models are optional overrides
            continue
        if not str(data.get(model_key, "")).strip():
            errors[model_key] = "model_required"
        parsed = urlparse(str(data.get(url_key, "")))
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors[url_key] = "invalid_url"
    return errors
