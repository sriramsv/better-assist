"""Build a Backend from config entry data (pure)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp

from . import const as c
from .handlers import Backend
from .llm import Endpoint, HttpLlm
from .ratelimit import RateLimiter

_PROVIDER_KEYS = {
    "openrouter": (c.CONF_OPENROUTER_URL, c.CONF_OPENROUTER_KEY),
    "omlx": (c.CONF_OMLX_URL, c.CONF_OMLX_KEY),
    "openai_compatible": (c.CONF_COMPAT_URL, c.CONF_COMPAT_KEY),
}


def _endpoint(cfg: Mapping[str, Any], provider: str, model: str) -> Endpoint:
    url_key, key_key = _PROVIDER_KEYS[provider]
    all_keys = tuple(cfg.get(k, "") for _, k in _PROVIDER_KEYS.values())
    return Endpoint(cfg.get(url_key, ""), cfg.get(key_key, ""), model, all_keys)


def build_backend(session: aiohttp.ClientSession, cfg: Mapping[str, Any]) -> Backend:
    merged = {**c.DEFAULTS, **cfg}
    plan_ep = _endpoint(merged, merged[c.CONF_PLAN_PROVIDER], merged[c.CONF_PLAN_MODEL])
    render_ep = _endpoint(merged, merged[c.CONF_RENDER_PROVIDER], merged[c.CONF_RENDER_MODEL])
    return Backend(
        HttpLlm(session, plan_ep),
        HttpLlm(session, render_ep),
        merged[c.CONF_RENDER_PROMPT],
        RateLimiter(c.RATE_LIMIT, c.RATE_WINDOW),
    )
