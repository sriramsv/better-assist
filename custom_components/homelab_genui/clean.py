"""Incremental cleaning of render output (port of clean-output.ts)."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

_OPEN = "<think>"
_CLOSE = "</think>"
_STATEMENT = re.compile(r"^\s*[A-Za-z_]\w*\s*=")
_FENCE = re.compile(r"^\s*```")


def has_statement(text: str) -> bool:
    return re.search(r"^\s*[A-Za-z_]\w*\s*=", text, re.M) is not None


def _partial_suffix(text: str, tag: str) -> int:
    for n in range(min(len(tag) - 1, len(text)), 0, -1):
        if tag.startswith(text[len(text) - n :]):
            return n
    return 0


class _ThinkStripper:
    def __init__(self) -> None:
        self.pending = ""
        self.in_think = False

    def _drain(self, final: bool) -> str:
        out = ""
        while True:
            tag = _CLOSE if self.in_think else _OPEN
            at = self.pending.find(tag)
            if at >= 0:
                if not self.in_think:
                    out += self.pending[:at]
                self.pending = self.pending[at + len(tag) :]
                self.in_think = not self.in_think
                continue
            keep = 0 if final else _partial_suffix(self.pending, tag)
            cut = len(self.pending) - keep
            if not self.in_think:
                out += self.pending[:cut]
            self.pending = self.pending[cut:]
            return out

    def push(self, chunk: str) -> str:
        self.pending += chunk
        return self._drain(False)

    def flush(self) -> str:
        return self._drain(True)


def _depth_delta(line: str, in_string: bool) -> tuple[int, bool]:
    delta = 0
    i = 0
    while i < len(line):
        ch = line[i]
        if in_string:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "([{":
            delta += 1
        elif ch in ")]}":
            delta -= 1
        i += 1
    return delta, in_string


class _StatementFilter:
    def __init__(self) -> None:
        self.phase = "lead"
        self.line = ""
        self.depth = 0
        self.in_string = False
        self.lead_text = ""
        self.emitted = False

    def _handle(self, line: str, last: bool) -> str:
        nl = "" if last else "\n"
        if self.phase == "done":
            return ""
        if self.phase == "lead":
            if _FENCE.match(line):
                return ""
            if not _STATEMENT.match(line):
                self.lead_text += line + nl
                return ""
            self.phase = "body"
        elif _FENCE.match(line):
            self.phase = "done"
            return ""
        elif self.depth <= 0 and line.strip() != "" and not _STATEMENT.match(line):
            self.phase = "done"
            return ""
        d, self.in_string = _depth_delta(line, self.in_string)
        self.depth += d
        self.emitted = True
        return line + nl

    def push(self, chunk: str) -> str:
        parts = (self.line + chunk).split("\n")
        self.line = parts.pop()
        return "".join(self._handle(p, False) for p in parts)

    def flush(self) -> str:
        rest = self._handle(self.line, True)
        self.line = ""
        if rest == "" and not self.emitted and self.phase == "lead":
            return self.lead_text.strip()
        return rest


class OutputCleaner:
    def __init__(self) -> None:
        self._think = _ThinkStripper()
        self._stmts = _StatementFilter()

    def push(self, chunk: str) -> str:
        return self._stmts.push(self._think.push(chunk))

    def flush(self) -> str:
        return self._stmts.push(self._think.flush()) + self._stmts.flush()


def clean_render_output(text: str) -> str:
    c = OutputCleaner()
    return (c.push(text) + c.flush()).rstrip("\n")


async def clean_stream(source: AsyncIterator[str]) -> AsyncIterator[str]:
    c = OutputCleaner()
    async for chunk in source:
        out = c.push(chunk)
        if out:
            yield out
    tail = c.flush()
    if tail:
        yield tail
