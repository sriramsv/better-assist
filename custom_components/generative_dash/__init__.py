"""Generative Dash: a search-first Lovelace card (plus optional LLM plan/render endpoints for Ask AI)."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import const as c
from .config_flow import RELOADS_ITSELF
from .handlers import Backend
from .ratelimit import RateLimiter
from .resolve import LazyLlm, Resolver
from .snapshots import entry_snapshots
from .views import PlanView, ProvidersView, RenderView

_LOGGER = logging.getLogger(__name__)
_FRONTEND_DIR = Path(__file__).parent / "frontend"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    cfg = {**c.DEFAULTS, **entry.data, **entry.options}
    session = async_get_clientsession(hass)
    resolver = Resolver(cfg, lambda: entry_snapshots(hass))
    domain_data = hass.data.setdefault(c.DOMAIN, {})
    domain_data["backend"] = Backend(
        LazyLlm(session, resolver, "plan"),
        LazyLlm(session, resolver, "render"),
        cfg[c.CONF_RENDER_PROMPT],
        RateLimiter(c.RATE_LIMIT, c.RATE_WINDOW),
        resolver,
    )
    if not domain_data.get("_views"):  # once per HA run: views, static paths and extra JS cannot be unregistered
        hass.http.register_view(PlanView(hass))
        hass.http.register_view(RenderView(hass))
        hass.http.register_view(ProvidersView(hass))
        domain_data["_views"] = True
        if _FRONTEND_DIR.is_dir():
            await hass.http.async_register_static_paths([StaticPathConfig(c.URL_BASE, str(_FRONTEND_DIR), False)])
        # defines custom:generative-dash-card on every dashboard
        frontend.add_extra_js_url(hass, f"{c.URL_BASE}/{c.CARD_JS}?v={c.VERSION}")
    if not (_FRONTEND_DIR / c.CARD_JS).is_file():
        _LOGGER.warning("%s not found in %s; the card will not load until the frontend is built", c.CARD_JS, _FRONTEND_DIR)
    if not RELOADS_ITSELF:
        entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.get(c.DOMAIN, {}).pop("backend", None)
    return True
