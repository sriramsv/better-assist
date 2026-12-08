"""Request handlers over aiohttp.web (pure: no homeassistant imports)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from aiohttp import web

from .const import MAX_BODY_BYTES, MAX_MESSAGE
from .llm import Llm
from .plan import make_plan
from .ratelimit import RateLimiter
from .render import RenderInputError, build_render_messages, render_stream, validate_results

_LOGGER = logging.getLogger(__name__)
_NO_STORE = {"Cache-Control": "no-store"}


@dataclass(frozen=True)
class Backend:
    plan_llm: Llm
    render_llm: Llm
    render_prompt: str
    limiter: RateLimiter
    resolver: Any = None  # resolve.Resolver; describes the effective provider for /providers


def _err(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status, headers=_NO_STORE)


async def _read_json(request: web.Request, limiter: RateLimiter, user: str) -> tuple[dict[str, Any] | None, web.Response | None]:
    if not limiter.allow(user):
        return None, _err(429, "rate limit exceeded")
    if request.content_type != "application/json":
        return None, _err(415, "content-type must be application/json")
    if request.content_length is not None and request.content_length > MAX_BODY_BYTES:
        return None, _err(413, "body too large")
    raw = b""
    async for chunk in request.content.iter_any():  # read() may return a partial body
        raw += chunk
        if len(raw) > MAX_BODY_BYTES:
            return None, _err(413, "body too large")
    try:
        body = json.loads(raw)
    except ValueError:
        return None, _err(400, "invalid JSON")
    if not isinstance(body, dict):
        return None, _err(400, "body must be an object")
    return body, None


def _message(body: dict[str, Any]) -> str | None:
    msg = body.get("message")
    return msg if isinstance(msg, str) and 1 <= len(msg) <= MAX_MESSAGE else None


async def handle_plan(request: web.Request, backend: Backend, user: str) -> web.Response:
    body, error = await _read_json(request, backend.limiter, user)
    if error or body is None:
        return error or _err(400, "invalid body")
    message = _message(body)
    if message is None:
        return _err(400, f"message must be a string of 1..{MAX_MESSAGE} characters")
    calls, degraded = await make_plan(backend.plan_llm, message)
    return web.json_response({"calls": calls, "degraded": degraded}, headers=_NO_STORE)


async def handle_render(request: web.Request, backend: Backend, user: str) -> web.StreamResponse:
    body, error = await _read_json(request, backend.limiter, user)
    if error or body is None:
        return error or _err(400, "invalid body")
    message = _message(body)
    if message is None:
        return _err(400, f"message must be a string of 1..{MAX_MESSAGE} characters")
    try:
        results = validate_results(body.get("results", []))
    except RenderInputError as e:
        return _err(400, str(e))
    messages = build_render_messages(message, results, backend.render_prompt)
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
    if backend.resolver is None:
        return web.json_response({"plan": None, "render": None, "discovered": []}, headers=_NO_STORE)
    return web.json_response(backend.resolver.describe(), headers=_NO_STORE)
