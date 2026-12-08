"""Plan stage: LLM -> tolerant parse -> catalog validation -> retry -> hints."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from .catalog import CATALOG_TEXT, PLAN_EXAMPLES, PLAN_RULES, validate_calls
from .const import MAX_CALLS, PLAN_TIMEOUT
from .hints import route_hints
from .llm import Llm, LlmError, Message
from .repair import repair_json, split_repeated_tools

_LOGGER = logging.getLogger(__name__)

PLAN_SYSTEM = f"""You plan data fetches for a read-only Home Assistant dashboard.
Reply with ONLY strict JSON, no prose, no markdown: {{"calls":[{{"tool":"<name>","args":{{...}}}}]}}
Rules: at most {MAX_CALLS} calls; use {{"calls":[]}} when the request needs no data; use only tool names from <catalog>; follow each tool's argument names (* = required); entity ids must be exact, never wildcards.
{PLAN_RULES}"""

RETRY_NUDGE = 'Reply with ONLY the JSON object {"calls":[...]} and nothing else: no prose, no markdown, no thinking.'


class PlanParseError(Exception):
    pass


def build_plan_messages(message: str) -> list[Message]:
    return [
        {"role": "system", "content": PLAN_SYSTEM},
        {"role": "user", "content": f"<catalog>\n{CATALOG_TEXT}\n</catalog>\n\n{PLAN_EXAMPLES}\n\nRequest: {message}"},
    ]


def parse_plan(text: str) -> list[Any]:
    """Return the raw calls list or raise PlanParseError."""
    stripped = re.sub(r"<think>[\s\S]*?</think>", "", text)
    start = stripped.find("{")
    if start < 0:
        raise PlanParseError("no JSON in reply")
    parsed = repair_json(split_repeated_tools(stripped[start:]))
    if not isinstance(parsed, dict) or not isinstance(parsed.get("calls"), list):
        raise PlanParseError("wrong JSON shape")
    return parsed["calls"]


async def _attempt(llm: Llm, messages: list[Message]) -> tuple[list[dict[str, Any]], str, bool]:
    """Returns (valid calls, raw reply, usable)."""
    raw = await llm.complete(messages, PLAN_TIMEOUT)
    try:
        calls, invalid = validate_calls(parse_plan(raw), MAX_CALLS)
    except PlanParseError:
        return [], raw, False
    return calls, raw, bool(calls) or invalid == 0


async def make_plan(llm: Llm, message: str) -> tuple[list[dict[str, Any]], bool]:
    """Returns (calls, degraded). Never raises for model problems.

    The model's valid calls win. Only when it returned none (empty, unparsable, invalid or failed) do route hints
    stand in, and degraded is True.
    """
    base = build_plan_messages(message)
    calls: list[dict[str, Any]] = []
    try:
        calls, raw, ok = await _attempt(llm, base)
        if not ok:
            retry = [*base, {"role": "assistant", "content": raw[:2000] or "(empty)"}, {"role": "user", "content": RETRY_NUDGE}]
            calls, _raw, ok = await _attempt(llm, retry)
            if not ok:
                calls = []
    except LlmError as e:
        _LOGGER.warning("plan llm failed: %s", e)
        calls = []
    if calls:
        return calls, False
    return route_hints(message), True


def plan_json(calls: list[dict[str, Any]]) -> str:
    return json.dumps({"calls": calls})
