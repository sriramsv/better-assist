"""Tolerant JSON repair for small-model plans (port of plan-repair.ts)."""

from __future__ import annotations

import json
import re
from typing import Any

_MAX_CUTS = 40
_KEY_AHEAD = re.compile(r"^\s*:")


def _read_string(text: str, i: int) -> int:
    j = i + 1
    while j < len(text) and text[j] != '"':
        j += 2 if text[j] == "\\" else 1
    return j


def split_repeated_tools(text: str) -> str:
    """Split objects repeating the "tool" key; close a call missing its brace."""
    stack: list[list[Any]] = []
    out = ""
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '"':
            j = _read_string(text, i)
            token = text[i : j + 1]
            top = stack[-1] if stack else None
            is_key = top is not None and top[0] == "{" and _KEY_AHEAD.match(text[j + 1 : j + 8])
            if is_key and token == '"tool"':
                if top[1] >= 1:
                    out = re.sub(r",\s*$", "", out) + "},{"
                top[1] = 1
            out += token
            i = j + 1
            continue
        if ch == "{" and len(stack) > 1 and stack[-1][0] == "{" and out.rstrip()[-1:] == ",":
            stack.pop()
            out = re.sub(r",\s*$", "", out) + "},"
        if ch in "{[":
            stack.append([ch, 0])
        elif ch in "}]" and stack:
            stack.pop()
        out += ch
        i += 1
    return out


def balance(text: str) -> str:
    """Drop trailing commas, close open strings, append missing closers."""
    stack: list[str] = []
    out: list[str] = []
    in_str = False
    i = 0
    while i < len(text):
        ch = text[i]
        if in_str:
            out.append(ch)
            if ch == "\\":
                out.append(text[i + 1 : i + 2])
                i += 1
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
        if ch in "}]":
            joined = "".join(out)
            if re.search(r",\s*$", joined):
                out = [re.sub(r",\s*$", "", joined)]
        if ch in "{[":
            stack.append("}" if ch == "{" else "]")
        if ch in "}]":
            if not stack or stack[-1] != ch:
                i += 1
                continue
            stack.pop()
        out.append(ch)
        i += 1
    res = "".join(out)
    if in_str:
        res += '"'
    res = re.sub(r"[,:]\s*$", "", res)
    return res + "".join(reversed(stack))


def _try(s: str) -> Any:
    try:
        return json.loads(s)
    except ValueError:
        return None


def _has_calls(v: Any) -> bool:
    return isinstance(v, dict) and isinstance(v.get("calls"), list)


def repair_json(text: str) -> Any:
    """Strict parse, then balanced, then longest balanced prefix. None if nothing parses."""
    strict = _try(text)
    if strict is not None:
        return strict
    whole = _try(balance(text))
    if _has_calls(whole):
        return whole
    cuts = [i for i in range(len(text) - 1, -1, -1) if text[i] in "}]"][:_MAX_CUTS]
    for c in cuts:
        v = _try(balance(text[: c + 1]))
        if _has_calls(v):
            return v
    return None
