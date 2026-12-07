"""Glue: snapshot other AI integrations' config entries for discover() (needs homeassistant)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .discover import _SOURCE_NAMES


def entry_snapshots(hass: HomeAssistant) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for domain in _SOURCE_NAMES:
        for entry in hass.config_entries.async_entries(domain):
            out.append(
                {
                    "domain": domain,
                    "entry_id": entry.entry_id,
                    "title": entry.title,
                    "data": dict(entry.data),
                    "loaded": entry.state is ConfigEntryState.LOADED,
                    "disabled": entry.disabled_by is not None,
                    "subentries": [
                        {
                            "subentry_id": sid,
                            "title": sub.title,
                            "subentry_type": sub.subentry_type,
                            "data": dict(sub.data),
                        }
                        for sid, sub in getattr(entry, "subentries", {}).items()
                    ],
                }
            )
    return out
