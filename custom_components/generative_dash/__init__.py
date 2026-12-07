"""Generative Dash: a search-first Lovelace card (plus optional LLM plan/render endpoints for Ask AI)."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import const as c
from .backend import build_backend
from .card_js import register_card_js
from .config_flow import RELOADS_ITSELF
from .snapshots import entry_snapshots
from .views import PlanView, ProvidersView, RenderView

_LOGGER = logging.getLogger(__name__)
_FRONTEND_DIR = Path(__file__).parent / "frontend"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    cfg = {**entry.data, **entry.options}
    domain_data = hass.data.setdefault(c.DOMAIN, {})
    first = not domain_data.get("_views")
    domain_data["backend"] = build_backend(async_get_clientsession(hass), cfg, lambda: entry_snapshots(hass))
    if first:
        hass.http.register_view(PlanView(hass))
        hass.http.register_view(RenderView(hass))
        hass.http.register_view(ProvidersView(hass))
        domain_data["_views"] = True
        if _FRONTEND_DIR.is_dir():
            await hass.http.async_register_static_paths([StaticPathConfig(c.URL_BASE, str(_FRONTEND_DIR), False)])
    if not (_FRONTEND_DIR / c.CARD_JS).is_file():
        _LOGGER.warning("%s not found in %s; the card will not load until the frontend is built", c.CARD_JS, _FRONTEND_DIR)
    register_card_js(hass, frontend.add_extra_js_url)  # defines custom:generative-dash-card on every dashboard
    if not RELOADS_ITSELF:
        entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.get(c.DOMAIN, {}).pop("backend", None)
    return True
