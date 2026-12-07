"""Build a Backend from config entry data (pure)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp

from . import const as c
from .handlers import Backend
from .ratelimit import RateLimiter
from .resolve import LazyLlm, Resolver, SnapshotFn


def build_backend(session: aiohttp.ClientSession, cfg: Mapping[str, Any], snapshots: SnapshotFn | None = None) -> Backend:
    merged = {**c.DEFAULTS, **cfg}
    resolver = Resolver(merged, snapshots)
    return Backend(
        LazyLlm(session, resolver, "plan"),
        LazyLlm(session, resolver, "render"),
        merged[c.CONF_RENDER_PROMPT],
        RateLimiter(c.RATE_LIMIT, c.RATE_WINDOW),
        resolver,
    )
