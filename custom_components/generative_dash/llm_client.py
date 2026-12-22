"""OpenAI-compatible chat completions over aiohttp. Keys never appear in errors or logs.

Not named llm.py: Home Assistant loads <integration>/llm.py as an LLM tools platform.
"""

from __future__ import annotations

import asyncio
import codecs
import json
import logging
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

import aiohttp

_LOGGER = logging.getLogger(__name__)
Message = dict[str, str]


class LlmError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    api_key: str
    model: str
    secrets: Sequence[str] = field(default_factory=tuple)
    extra_body: Mapping[str, Any] | None = None  # merged into the chat/completions body (e.g. chat_template_kwargs)
    local: bool = False

    @property
    def key(self) -> str:
        return f"{self.base_url}|{self.model}"


class Llm(Protocol):
    """What plan/render need: a non-stream and a stream call."""

    async def complete(self, messages: list[Message], timeout: float, tool: Mapping[str, Any] | None = None) -> str: ...

    def stream(self, messages: list[Message], timeout: float) -> AsyncIterator[str]: ...


def scrub(text: str, secrets: Sequence[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "[redacted]")
    return text


class HttpLlm:
    def __init__(self, session: aiohttp.ClientSession, endpoint: Endpoint, rejected_extra: set[str] | None = None) -> None:
        self._session = session
        self._ep = endpoint
        # Endpoint keys whose provider answered 400/422 to extra_body; shared so the choice outlives this object.
        self._rejected = rejected_extra if rejected_extra is not None else set()
        self._secrets = [endpoint.api_key, *endpoint.secrets]

    def _headers(self) -> dict[str, str]:
        h = {"content-type": "application/json"}
        if self._ep.api_key:
            h["authorization"] = f"Bearer {self._ep.api_key}"
        return h

    def _err(self, e: BaseException) -> LlmError:
        text = scrub(f"{type(e).__name__}: {e}", self._secrets)
        _LOGGER.warning("LLM request failed: %s", text)
        if isinstance(e, asyncio.TimeoutError):
            return LlmError("llm timed out")
        return LlmError(text)

    async def _post(
        self, messages: list[Message], stream: bool, timeout: float, tool: Mapping[str, Any] | None = None
    ) -> aiohttp.ClientResponse:
        base: dict[str, Any] = {"model": self._ep.model, "stream": stream, "messages": messages}
        if tool:
            base["tools"] = [tool]
            if f"{self._ep.key}|tool_choice" not in self._rejected:
                base["tool_choice"] = "required"
        extra = self._ep.extra_body
        if extra and self._ep.key not in self._rejected:
            try:
                return await self._send({**extra, **base}, timeout)
            except LlmError as e:
                if e.status not in (400, 422):
                    raise
                self._rejected.add(self._ep.key)
                _LOGGER.info("provider rejected extra request options (HTTP %s); retrying without them", e.status)
        try:
            return await self._send(base, timeout)
        except LlmError as e:
            if e.status not in (400, 422) or "tool_choice" not in base:
                raise
            self._rejected.add(f"{self._ep.key}|tool_choice")
            _LOGGER.info("provider rejected a required tool call (HTTP %s); retrying with an optional one", e.status)
        return await self._send({k: v for k, v in base.items() if k != "tool_choice"}, timeout)

    async def _send(self, body: dict[str, Any], timeout: float) -> aiohttp.ClientResponse:
        try:
            res = await self._session.post(
                f"{self._ep.base_url.rstrip('/')}/chat/completions",
                headers=self._headers(),
                data=json.dumps(body),
                timeout=aiohttp.ClientTimeout(total=timeout),
            )
            error_body = await res.text() if res.status >= 400 else ""
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise self._err(e) from None
        if res.status >= 400:
            detail = scrub(error_body[:200], self._secrets)
            res.release()
            _LOGGER.warning("LLM responded %s: %s", res.status, detail)
            if res.status in (401, 403):
                raise LlmError(
                    f"provider rejected the API key (HTTP {res.status}): set the key in the integration options "
                    "or let Home Assistant discover one",
                    res.status,
                )
            # The upstream body (scrubbed, short) is what makes a 400/404/507 diagnosable from the card,
            # because custom integrations are often logged at ERROR only.
            reason = " ".join(detail.split())[:140]
            raise LlmError(f"llm responded {res.status}" + (f": {reason}" if reason else ""), res.status)
        return res

    async def complete(self, messages: list[Message], timeout: float, tool: Mapping[str, Any] | None = None) -> str:
        """The reply text, or with a tool the arguments (JSON) of the first call to it."""
        res = await self._post(messages, False, timeout, tool)
        try:
            data: Any = await res.json(content_type=None)
            reply = data["choices"][0]["message"]
            for call in (reply.get("tool_calls") or []) if tool else []:
                if call["function"]["name"] == tool["function"]["name"]:
                    args = call["function"]["arguments"]
                    return args if isinstance(args, str) else json.dumps(args)
            content = reply.get("content")
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise self._err(e) from None
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise LlmError("llm returned an unexpected reply") from None
        finally:
            res.release()
        return content if isinstance(content, str) else ""

    async def stream(self, messages: list[Message], timeout: float) -> AsyncIterator[str]:
        res = await self._post(messages, True, timeout)
        buf = ""
        decoder = codecs.getincrementaldecoder("utf-8")("replace")  # a chunk can end inside a character
        try:
            async for raw in res.content.iter_any():
                buf += decoder.decode(raw)
                *lines, buf = buf.split("\n")
                for line in lines:
                    if delta := parse_sse_line(line):
                        yield delta
            if delta := parse_sse_line(buf):
                yield delta
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise self._err(e) from None
        finally:
            res.release()


def parse_sse_line(line: str) -> str:
    if not line.startswith("data:"):
        return ""
    data = line[5:].strip()
    if not data or data == "[DONE]":
        return ""
    try:
        delta = json.loads(data)["choices"][0]["delta"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        return ""
    return delta if isinstance(delta, str) else ""
