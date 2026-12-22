"""Resolve which LLM endpoint serves plan/render at call time (pure: no homeassistant imports)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import aiohttp

from . import const as c
from .discover import HA_PREFIX, Discovered, discover, find_by_value, is_local_url, pick, valid_url
from .llm_client import Endpoint, HttpLlm, LlmError, Message

_LOGGER = logging.getLogger(__name__)
SnapshotFn = Callable[[], list[dict[str, Any]]]


@dataclass(frozen=True)
class Resolved:
    """An endpoint plus the safe-to-expose facts about where it came from."""

    endpoint: Endpoint
    source: str
    title: str


class Resolver:
    def __init__(self, cfg: Mapping[str, Any], snapshots: SnapshotFn | None = None) -> None:
        self._cfg = {**c.DEFAULTS, **cfg}
        self._snapshots = snapshots or (lambda: [])
        self.rejected_extra: set[str] = set()  # endpoint keys that answered 400/422 to the no-thinking body

    def _secrets(self, found: list[Discovered]) -> tuple[str, ...]:
        manual = [str(self._cfg.get(k, "")) for _, k in c.MANUAL.values()]
        return tuple(k for k in (*manual, *(d.api_key for d in found)) if k)

    def _override(self, role: str) -> str:
        value = str(self._cfg.get(c.ROLES[role][1], "")).strip()
        return "" if value in c.LEGACY_MODELS else value

    def _extra(self, role: str, local: bool) -> Mapping[str, Any] | None:
        """Plan calls on local endpoints turn thinking off unless plan_thinking is "on"; cloud and render never."""
        if role == "plan" and local and self._cfg.get(c.CONF_PLAN_THINKING) != "on":
            return c.NO_THINKING_BODY
        return None

    def _from_discovered(self, d: Discovered, role: str, found: list[Discovered]) -> Resolved:
        model = self._override(role) or d.model
        ep = Endpoint(d.base_url, d.api_key, model, self._secrets(found), self._extra(role, d.local), d.local)
        return Resolved(ep, d.source, d.title)

    def _manual(self, provider: str, role: str, found: list[Discovered]) -> Resolved | None:
        url_key, key_key = c.MANUAL[provider]
        url, key = str(self._cfg.get(url_key, "")), str(self._cfg.get(key_key, ""))
        model = str(self._cfg.get(c.ROLES[role][1], "")).strip()
        if not model or not valid_url(url) or not (key or is_local_url(url)):
            return None
        local = provider == "omlx" or is_local_url(url)
        return Resolved(Endpoint(url, key, model, self._secrets(found), self._extra(role, local), local), provider, provider)

    def resolve(self, role: str) -> Resolved | None:
        found = discover(self._snapshots())
        provider = str(self._cfg[c.ROLES[role][0]])
        if provider.startswith(HA_PREFIX):
            hit = find_by_value(found, provider)
            if hit is not None and hit.usable:
                return self._from_discovered(hit, role, found)
            _LOGGER.warning("%s provider %s is unavailable; falling back to auto", role, provider)
        elif provider in c.MANUAL:
            manual = self._manual(provider, role, found)
            if manual is not None:
                return manual
            _LOGGER.warning("%s provider %s needs a model, a valid URL and (unless local) a key; falling back to auto", role, provider)
        best = pick(found)
        return self._from_discovered(best, role, found) if best else None

    def endpoint(self, role: str) -> Endpoint:
        resolved = self.resolve(role)
        if resolved is None:
            raise LlmError(c.NO_PROVIDER_MSG)
        return resolved.endpoint

    def describe(self) -> dict[str, Any]:
        def choice(role: str) -> dict[str, Any] | None:
            r = self.resolve(role)
            return None if r is None else {"source": r.source, "title": r.title, "model": r.endpoint.model, "local": r.endpoint.local}

        found = discover(self._snapshots())
        return {
            "plan": choice("plan"),
            "render": choice("render"),
            "discovered": [{"source": d.source, "title": d.title, "model": d.model, "local": d.local, "usable": d.usable} for d in found],
        }


class LazyLlm:
    """Llm that resolves its endpoint on every call, so discovery tracks HA's live config."""

    def __init__(self, session: aiohttp.ClientSession, resolver: Resolver, role: str) -> None:
        self._session = session
        self._resolver = resolver
        self._role = role

    def _llm(self) -> tuple[HttpLlm, Endpoint]:
        ep = self._resolver.endpoint(self._role)
        return HttpLlm(self._session, ep, self._resolver.rejected_extra), ep

    async def complete(self, messages: list[Message], timeout: float, tool: Mapping[str, Any] | None = None) -> str:
        llm, ep = self._llm()
        if self._role == "plan" and ep.local:
            timeout = min(timeout, c.PLAN_TIMEOUT_LOCAL)
        return await llm.complete(messages, timeout, tool)

    async def stream(self, messages: list[Message], timeout: float) -> AsyncIterator[str]:
        async for chunk in self._llm()[0].stream(messages, timeout):
            yield chunk
