"""Keyword route hints mapped to client tools (port of route-hints.ts)."""

from __future__ import annotations

import re
from typing import Any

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
    return calls
