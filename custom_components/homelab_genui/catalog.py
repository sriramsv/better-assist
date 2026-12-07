"""Client tool catalog and call validation (pure)."""

from __future__ import annotations

import re
from typing import Any

TOOLS = ("search_entities", "get_entity", "list_areas")
ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
_STR_LIMITS = {"query": 80, "domain": 40, "area": 60, "state": 40}

CATALOG_TEXT = (
    "search_entities{query?:string<=80, domain?:string<=40, area?:string<=60, state?:string<=40, limit?:int 1..50}"
    " - find entities by text/domain/area/state\n"
    'get_entity{entity_id*:string like "light.kitchen"} - full state of one entity, no wildcards\n'
    "list_areas{} - list all areas"
)


def validate_args(tool: str, args: Any) -> dict[str, Any] | None:
    """Return cleaned args if valid for the tool, else None."""
    if tool not in TOOLS or not isinstance(args, dict):
        return None
    if tool == "list_areas":
        return {} if not args else None
    if tool == "get_entity":
        eid = args.get("entity_id")
        if set(args) != {"entity_id"} or not isinstance(eid, str) or not ENTITY_ID.match(eid):
            return None
        return {"entity_id": eid}
    out: dict[str, Any] = {}
    for key, val in args.items():
        if key in _STR_LIMITS:
            if not isinstance(val, str) or len(val) > _STR_LIMITS[key]:
                return None
        elif key == "limit":
            if isinstance(val, bool) or not isinstance(val, int) or not 1 <= val <= 50:
                return None
        else:
            return None
        out[key] = val
    return out


def validate_calls(raw: list[Any], max_calls: int = 6) -> tuple[list[dict[str, Any]], int]:
    """Validate raw call dicts; returns (valid calls, invalid count)."""
    calls: list[dict[str, Any]] = []
    invalid = 0
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("tool"), str):
            invalid += 1
            continue
        args = validate_args(item["tool"], item.get("args", {}))
        if args is None:
            invalid += 1
            continue
        calls.append({"tool": item["tool"], "args": args})
    return calls[:max_calls], invalid
