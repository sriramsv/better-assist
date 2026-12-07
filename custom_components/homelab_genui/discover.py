"""Discover OpenAI-compatible LLM providers from other AI integrations (pure: no homeassistant imports).

Snapshot shape (built by the glue from hass.config_entries.async_entries()):
  {"domain", "entry_id", "title", "data": Mapping, "loaded": bool, "disabled": bool,
   "subentries": [{"subentry_id", "title", "subentry_type", "data": Mapping}]}
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

HA_PREFIX = "ha:"
AUTO = "auto"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
OPENAI_BASE = "https://api.openai.com/v1"
_SOURCE_NAMES = {
    "llama_cpp": "llama.cpp",
    "open_router": "OpenRouter",
    "openai_conversation": "OpenAI",
    "ollama": "Ollama",
}
_SOURCE_ORDER = {name: i for i, name in enumerate(_SOURCE_NAMES)}
_SIZE = re.compile(r"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)[bB](?![A-Za-z])")


@dataclass(frozen=True)
class Discovered:
    source: str
    entry_id: str
    subentry_id: str
    title: str
    base_url: str
    api_key: str
    model: str
    local: bool
    size_hint: float | None
    usable: bool

    def __repr__(self) -> str:
        key = "<redacted>" if self.api_key else "<none>"
        return (
            f"Discovered(source={self.source!r}, entry_id={self.entry_id!r}, subentry_id={self.subentry_id!r}, "
            f"model={self.model!r}, base_url={self.base_url!r}, api_key={key}, local={self.local}, usable={self.usable})"
        )

    __str__ = __repr__


def size_hint(model: str) -> float | None:
    sizes = [float(m) for m in _SIZE.findall(model)]
    return max(sizes) if sizes else None


def is_local_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    if host == "localhost" or host.endswith((".local", ".lan", ".home.arpa", ".internal")) or "." not in host:
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def _valid_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ("http", "https") and bool(p.netloc)


def _s(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _endpoint(domain: str, data: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """(base_url, api_key, model_key) for a supported domain, else None."""
    key = _s(data.get("api_key"))
    if domain == "llama_cpp":
        return _s(data.get("base_url")), key, "chat_model"
    if domain == "open_router":
        return OPENROUTER_BASE, key, "model"
    if domain == "openai_conversation":
        return OPENAI_BASE, key, "chat_model"
    if domain == "ollama":
        url = _s(data.get("url")).rstrip("/")
        return (f"{url}/v1" if url else ""), key, "model"
    return None


def discover(entries: Iterable[Mapping[str, Any]]) -> list[Discovered]:
    found: list[Discovered] = []
    for entry in entries:
        domain = str(entry.get("domain", ""))
        if not entry.get("loaded") or entry.get("disabled"):
            continue
        ep = _endpoint(domain, entry.get("data") or {})
        if ep is None:
            continue
        base_url, key, model_key = ep
        local = is_local_url(base_url)
        for sub in entry.get("subentries") or []:
            if sub.get("subentry_type") != "conversation":
                continue
            model = _s((sub.get("data") or {}).get(model_key))
            if not model:
                continue
            found.append(
                Discovered(
                    source=domain,
                    entry_id=str(entry.get("entry_id", "")),
                    subentry_id=str(sub.get("subentry_id", "")),
                    title=str(sub.get("title") or entry.get("title") or domain),
                    base_url=base_url,
                    api_key=key,
                    model=model,
                    local=local,
                    size_hint=size_hint(model),
                    usable=_valid_url(base_url) and (bool(key) or local),
                )
            )
    return found


def _rank(d: Discovered) -> tuple[int, float, int, str]:
    tier = 0 if d.local and d.size_hint is not None else 1 if d.local else 2
    return tier, -(d.size_hint or 0.0), _SOURCE_ORDER.get(d.source, 99), d.model


def pick(discovered: Sequence[Discovered], role: str) -> Discovered | None:
    """Best usable provider; same policy for 'plan' and 'render'. Deterministic."""
    usable = sorted((d for d in discovered if d.usable), key=_rank)
    return usable[0] if usable else None


def ha_value(d: Discovered) -> str:
    return f"{HA_PREFIX}{d.entry_id}:{d.subentry_id or '-'}"


def find_by_value(discovered: Sequence[Discovered], value: str) -> Discovered | None:
    if not value.startswith(HA_PREFIX):
        return None
    entry_id, _, sub = value[len(HA_PREFIX) :].partition(":")
    for d in discovered:
        if d.entry_id == entry_id and (d.subentry_id or "-") == (sub or "-"):
            return d
    return None


def pretty_model(model: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in re.split(r"[-_ ]+", model) if w)


def label(d: Discovered) -> str:
    name = _SOURCE_NAMES.get(d.source, d.source)
    model = pretty_model(d.model) if d.source == "llama_cpp" else d.model
    return f"{name}: {model} ({'local' if d.local else 'cloud'})"


def build_options(discovered: Sequence[Discovered], manual: Mapping[str, str], stored: Iterable[str] = ()) -> list[dict[str, str]]:
    """Explicit {value,label} dropdown options: auto, discovered models, manual, then stale stored values."""
    options = [{"value": AUTO, "label": "Auto (best available)"}]
    options += [{"value": ha_value(d), "label": label(d)} for d in sorted((d for d in discovered if d.usable), key=_rank)]
    options += [{"value": v, "label": f"Manual: {name}"} for v, name in manual.items()]
    known = {o["value"] for o in options}
    for value in stored:
        if value and value not in known:
            known.add(value)
            options.append({"value": value, "label": f"Unavailable: {value}"})
    return options
