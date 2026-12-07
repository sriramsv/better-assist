"""Keyword route hints mapped to client tools (port of route-hints.ts)."""

from __future__ import annotations

import json
import re
from typing import Any

from .const import MAX_CALLS

_AREA = re.compile(r"\b(areas?|rooms?|floors?|upstairs|downstairs|kitchen|bedroom|living room)\b")
_LIGHT = re.compile(r"\b(lights?|lamps?)\b")
_PRESENCE = re.compile(r"\b(presence|input_boolean|occupancy)\b")


def route_hints(message: str) -> list[dict[str, Any]]:
    text = message.lower()
    calls: list[dict[str, Any]] = []
    if _LIGHT.search(text):
        calls.append({"tool": "search_entities", "args": {"domain": "light", "limit": 50}})
    if _PRESENCE.search(text):
        calls.append({"tool": "search_entities", "args": {"domain": "input_boolean", "query": "presence"}})
    if _AREA.search(text):
        calls.append({"tool": "list_areas", "args": {}})
    return dedupe_calls(calls)


def call_key(call: dict[str, Any]) -> str:
    return f"{call['tool']}:{json.dumps(sorted(call['args'].items()), default=str)}"


def dedupe_calls(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for c in calls:
        k = call_key(c)
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def merge_calls(model: list[dict[str, Any]], hints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return dedupe_calls([*model, *hints])[:MAX_CALLS]
