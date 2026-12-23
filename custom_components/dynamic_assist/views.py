"""Home Assistant glue: authenticated views delegating to pure handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .handlers import handle_plan, handle_providers, handle_render
from .snapshots import chosen_pipeline


def _user(request: web.Request) -> str:
    user = request.get("hass_user")
    return getattr(user, "id", None) or "anonymous"


class _Base(HomeAssistantView):
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    async def _run(self, handler: Callable[..., Awaitable[web.StreamResponse]], request: web.Request) -> web.StreamResponse:
        backend = self._hass.data.get(DOMAIN, {}).get("backend")
        if backend is None:
            return web.json_response({"error": "not configured"}, status=503)
        return await handler(request, backend, _user(request))


class PlanView(_Base):
    url = "/api/dynamic_assist/plan"
    name = "api:dynamic_assist:plan"

    async def post(self, request: web.Request) -> web.StreamResponse:
        return await self._run(handle_plan, request)


class RenderView(_Base):
    url = "/api/dynamic_assist/render"
    name = "api:dynamic_assist:render"

    async def post(self, request: web.Request) -> web.StreamResponse:
        return await self._run(handle_render, request)


class ProvidersView(_Base):
    url = "/api/dynamic_assist/providers"
    name = "api:dynamic_assist:providers"

    async def get(self, request: web.Request) -> web.StreamResponse:
        return await self._run(handle_providers, request)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/pipeline"})
@callback
def ws_pipeline(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Which pipeline the card runs; null for the preferred one."""
    entry = hass.data.get(DOMAIN, {}).get("entry")
    if entry is None:
        connection.send_error(msg["id"], "not_configured", "Dynamic Assist is not set up")
        return
    connection.send_result(msg["id"], {"pipeline": chosen_pipeline(entry)})
