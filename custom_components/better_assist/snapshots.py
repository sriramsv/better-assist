"""Glue: the conversation agent of the preferred Assist pipeline, for discover() (needs homeassistant)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.assist_pipeline import PipelineNotFound, async_get_pipeline
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


def pipeline_agent(hass: HomeAssistant) -> dict[str, Any] | None:
    """None for the built-in agent and for agents without a loaded config entry."""
    try:
        engine = async_get_pipeline(hass).conversation_engine
    except PipelineNotFound:
        return None
    entity = er.async_get(hass).async_get(engine)
    if entity is None or entity.config_entry_id is None or entity.config_subentry_id is None:
        return None
    entry = hass.config_entries.async_get_entry(entity.config_entry_id)
    sub = entry.subentries.get(entity.config_subentry_id) if entry else None
    if entry is None or sub is None or entry.state is not ConfigEntryState.LOADED:
        return None
    return {"domain": entry.domain, "title": sub.title, "data": entry.data, "options": sub.data}
