"""Request handlers over aiohttp.web (pure: no homeassistant imports)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from .answer import clean_devices, make_answer
from .const import MAX_BODY_BYTES, MAX_MESSAGE
from .llm_client import Llm
from .plan import make_plan
from .ratelimit import RateLimiter
from .render import RenderInputError, build_render_messages, render_stream, validate_results
from .resolve import Resolver

_LOGGER = logging.getLogger(__name__)
_NO_STORE = {"Cache-Control": "no-store"}


@dataclass(frozen=True)
class Backend:
    plan_llm: Llm
    render_llm: Llm
    render_prompt: str
    limiter: RateLimiter
    resolver: Resolver  # describes the effective provider for /providers


def _err(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status, headers=_NO_STORE)


async def _read_body(request: web.Request, limiter: RateLimiter, user: str) -> tuple[dict[str, Any], web.Response | None]:
    """The JSON body with a valid "message", or an error response."""
    if not limiter.allow(user):
        return {}, _err(429, "rate limit exceeded")
    if request.content_type != "application/json":
        return {}, _err(415, "content-type must be application/json")
    if request.content_length is not None and request.content_length > MAX_BODY_BYTES:
        return {}, _err(413, "body too large")
    raw = b""
    async for chunk in request.content.iter_any():  # read() may return a partial body
        raw += chunk
        if len(raw) > MAX_BODY_BYTES:
            return {}, _err(413, "body too large")
    try:
        body = json.loads(raw)
    except ValueError:
        return {}, _err(400, "invalid JSON")
    if not isinstance(body, dict):
        return {}, _err(400, "body must be an object")
    message = body.get("message")
    if not isinstance(message, str) or not 1 <= len(message) <= MAX_MESSAGE:
        return {}, _err(400, f"message must be a string of 1..{MAX_MESSAGE} characters")
    return body, None


async def handle_plan(request: web.Request, backend: Backend, user: str) -> web.Response:
    body, error = await _read_body(request, backend.limiter, user)
    if error:
        return error
    if devices := clean_devices(body.get("devices")):
        now = body["now"][:60] if isinstance(body.get("now"), str) else "unknown"
        calls, degraded = await make_answer(backend.plan_llm, body["message"], devices, now)
    else:
        calls, degraded = await make_plan(backend.plan_llm, body["message"])
    return web.json_response({"calls": calls, "degraded": degraded}, headers=_NO_STORE)


async def handle_render(request: web.Request, backend: Backend, user: str) -> web.StreamResponse:
    body, error = await _read_body(request, backend.limiter, user)
    if error:
        return error
    try:
        results = validate_results(body.get("results", []))
    except RenderInputError as e:
        return _err(400, str(e))
    messages = build_render_messages(body["message"], results, backend.render_prompt)
    resp = web.StreamResponse(headers={"Content-Type": "text/plain; charset=utf-8", **_NO_STORE})
    await resp.prepare(request)
    try:
        async for chunk in render_stream(backend.render_llm, messages):
            await resp.write(chunk.encode("utf-8"))
    except ConnectionResetError:
        _LOGGER.debug("client disconnected during render")
    await resp.write_eof()
    return resp


async def handle_providers(request: web.Request, backend: Backend, user: str) -> web.Response:
    """Which providers are discovered and chosen; never includes keys or URLs."""
    if not backend.limiter.allow(user):
        return _err(429, "rate limit exceeded")
    return web.json_response(backend.resolver.describe(), headers=_NO_STORE)
