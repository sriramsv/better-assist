"""Resolve which LLM endpoint answers at call time: the one behind the chosen Assist pipeline (pure: no homeassistant imports)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Mapping
from typing import Any

import aiohttp

from . import const as c
from .discover import Discovered, discover
from .llm_client import Endpoint, HttpLlm, LlmError, Message

AgentFn = Callable[[], Mapping[str, Any] | None]


class Resolver:
    def __init__(self, agent: AgentFn) -> None:
        self._agent = agent
        self.rejected_extra: set[str] = set()  # endpoint keys that answered 400/422 to the no-thinking body

    def resolve(self) -> Discovered | None:
        return discover(self._agent())

    def endpoint(self, role: str) -> Endpoint:
        """Plan calls on local endpoints turn thinking off; cloud and render never."""
        d = self.resolve()
        if d is None:
            raise LlmError(c.NO_PROVIDER_MSG)
        extra = c.NO_THINKING_BODY if role == "plan" and d.local else None
        return Endpoint(d.base_url, d.api_key, d.model, extra_body=extra, local=d.local)

    def describe(self) -> dict[str, Any]:
        d = self.resolve()
        return {"ai": d and {"source": d.source, "title": d.title, "model": d.model, "local": d.local}}


class LazyLlm:
    """Llm that resolves its endpoint on every call, so it follows the pipeline without a reload."""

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
