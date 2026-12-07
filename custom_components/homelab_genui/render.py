"""Render stage: message building, truncation, validation, cleaned streaming."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from .catalog import TOOLS
from .clean import clean_stream, has_statement
from .const import MAX_ARRAY, MAX_STRING, MAX_TOTAL_CHARS, RENDER_TIMEOUT
from .llm import Llm, LlmError, Message

_LOGGER = logging.getLogger(__name__)
_PROMPTS: dict[str, str] = json.loads((Path(__file__).parent / "prompts.json").read_text(encoding="utf-8"))


class RenderInputError(ValueError):
    pass


def system_prompt(mode: str) -> str:
    return _PROMPTS["render_compact" if mode == "compact" else "render_full"]


def truncate(value: Any, depth: int = 0) -> Any:
    if isinstance(value, str):
        return value if len(value) <= MAX_STRING else value[:MAX_STRING] + "...[truncated]"
    if depth > 8:
        return "[deep]"
    if isinstance(value, list):
        items = [truncate(v, depth + 1) for v in value[:MAX_ARRAY]]
        return items + [f"...[{len(value) - MAX_ARRAY} more]"] if len(value) > MAX_ARRAY else items
    if isinstance(value, dict):
        return {str(k)[:100]: truncate(v, depth + 1) for k, v in value.items()}
    return value


def validate_results(results: Any) -> list[dict[str, Any]]:
    if not isinstance(results, list) or len(results) > 12:
        raise RenderInputError("results must be a list of at most 12 entries")
    out: list[dict[str, Any]] = []
    for r in results:
        if not isinstance(r, dict) or r.get("tool") not in TOOLS:
            raise RenderInputError("unknown tool in results")
        args = r.get("args", {})
        if not isinstance(args, dict):
            raise RenderInputError("args must be an object")
        out.append({"tool": r["tool"], "args": truncate(args), "result": truncate(r.get("result"))})
    return out


def _fit(results: list[dict[str, Any]]) -> str:
    data = json.dumps(results) if results else "[] (no data was fetched)"
    while len(data) > MAX_TOTAL_CHARS and results:
        results = [{**r, "result": _shrink(r["result"])} for r in results]
        data = json.dumps(results)
        if len(data) > MAX_TOTAL_CHARS and all(r["result"] == "[truncated]" for r in results):
            return data[:MAX_TOTAL_CHARS]
    return data


def _shrink(result: Any) -> Any:
    if isinstance(result, list) and len(result) > 1:
        return result[: len(result) // 2]
    if isinstance(result, str) and len(result) > 200:
        return result[:200]
    return "[truncated]" if result not in (None, "[truncated]") else result


def build_render_messages(message: str, results: list[dict[str, Any]], mode: str = "full") -> list[Message]:
    # keep the fence intact: untrusted text may not close it early
    data = _fit(results).replace("</data>", "<\\/data>")
    return [
        {"role": "system", "content": system_prompt(mode)},
        {"role": "user", "content": f"<data>\n{data}\n</data>\n\nRequest: {message}"},
    ]


def error_dashboard(cause: str) -> str:
    safe = cause.replace('"', "'").replace("\n", " ")[:120]
    return f'root = Dashboard("Render failed", [HealthTile("Status", "crit", "{safe}")])'


async def render_stream(llm: Llm, messages: list[Message]) -> AsyncIterator[str]:
    emitted = ""
    raw_len = 0

    async def tap() -> AsyncIterator[str]:
        nonlocal raw_len
        async for c in llm.stream(messages, RENDER_TIMEOUT):
            raw_len += len(c)
            yield c

    try:
        async for chunk in clean_stream(tap()):
            emitted += chunk
            yield chunk
    except LlmError as e:
        _LOGGER.warning("render llm failed: %s", e)
        yield "\n" + error_dashboard(f"render model error: {e}")
        return
    if not has_statement(emitted):
        yield error_dashboard("empty output" if raw_len == 0 else "model returned no openui output")
