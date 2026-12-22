"""Home Assistant glue: authenticated views delegating to pure handlers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .handlers import handle_plan, handle_providers, handle_render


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
    url = "/api/generative_dash/plan"
    name = "api:generative_dash:plan"

    async def post(self, request: web.Request) -> web.StreamResponse:
        return await self._run(handle_plan, request)


class RenderView(_Base):
    url = "/api/generative_dash/render"
    name = "api:generative_dash:render"

    async def post(self, request: web.Request) -> web.StreamResponse:
        return await self._run(handle_render, request)


class ProvidersView(_Base):
    url = "/api/generative_dash/providers"
    name = "api:generative_dash:providers"

    async def get(self, request: web.Request) -> web.StreamResponse:
        return await self._run(handle_providers, request)
