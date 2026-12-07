"""Homelab GenUI: generative dashboard panel backed by LLM plan/render endpoints."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from . import const as c
from .backend import build_backend
from .card_js import register_card_js
from .config_flow import RELOADS_ITSELF
from .views import PlanView, RenderView

_LOGGER = logging.getLogger(__name__)
_FRONTEND_DIR = Path(__file__).parent / "frontend"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    cfg = {**entry.data, **entry.options}
    domain_data = hass.data.setdefault(c.DOMAIN, {})
    first = not domain_data.get("_views")
    domain_data["backend"] = build_backend(async_get_clientsession(hass), cfg)
    if first:
        hass.http.register_view(PlanView(hass))
        hass.http.register_view(RenderView(hass))
        domain_data["_views"] = True
        if _FRONTEND_DIR.is_dir():
            await hass.http.async_register_static_paths([StaticPathConfig(c.URL_BASE, str(_FRONTEND_DIR), False)])
    if not (_FRONTEND_DIR / c.PANEL_JS).is_file():
        _LOGGER.warning("%s not found in %s; the panel will be empty until the frontend is built", c.PANEL_JS, _FRONTEND_DIR)
    await _register_panel(hass, cfg)
    register_card_js(hass, frontend.add_extra_js_url)  # defines custom:homelab-genui-card on every dashboard
    if not RELOADS_ITSELF:
        entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True


async def _register_panel(hass: HomeAssistant, cfg: Mapping[str, Any]) -> None:
    """Single place for the panel_custom call (signature unverified: check on first load)."""
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=c.PANEL_ELEMENT,
        frontend_url_path=c.PANEL_URL_PATH,
        module_url=f"{c.URL_BASE}/{c.PANEL_JS}?v={c.VERSION}",
        sidebar_title=cfg.get(c.CONF_SIDEBAR_TITLE, "GenUI"),
        sidebar_icon=c.PANEL_ICON,
        require_admin=bool(cfg.get(c.CONF_ADMIN_ONLY, False)),
        config={},
    )


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    frontend.async_remove_panel(hass, c.PANEL_URL_PATH)
    hass.data.get(c.DOMAIN, {}).pop("backend", None)
    return True
