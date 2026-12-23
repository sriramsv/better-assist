"""Turn the Assist pipeline's conversation agent into an OpenAI-compatible endpoint (pure: no homeassistant imports).

Agent shape (built by the glue in snapshots.py):
  {"domain", "title", "data": Mapping of its config entry, "options": Mapping of its conversation subentry}
"""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
OPENAI_BASE = "https://api.openai.com/v1"


@dataclass(frozen=True)
class Discovered:
    source: str
    title: str
    base_url: str
    api_key: str = field(repr=False)
    model: str
    local: bool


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


def valid_url(url: str) -> bool:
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


def discover(agent: Mapping[str, Any] | None) -> Discovered | None:
    """The model behind the agent, or None when it cannot be called directly."""
    if agent is None or (ep := _endpoint(agent["domain"], agent["data"])) is None:
        return None
    base_url, key, model_key = ep
    model, local = _s(agent["options"].get(model_key)), is_local_url(base_url)
    if not model or not valid_url(base_url) or not (key or local):
        return None
    return Discovered(agent["domain"], agent["title"], base_url, key, model, local)
