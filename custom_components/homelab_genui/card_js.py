"""Load the card bundle on every dashboard page (pure: the HA call is injected, so it is testable with fakes)."""

from __future__ import annotations

from collections.abc import Callable, MutableMapping
from typing import Any

from . import const as c

FLAG = "_extra_js"


def register_card_js(hass: Any, add_extra_js_url: Callable[[Any, str], None]) -> bool:
    """Register the bundle as an extra JS module once per HA run; returns True when it was added.

    HA has no API to remove an extra JS url, so the flag lives in hass.data (which survives config entry
    reloads, unlike the entry) and an unload leaves the module registered. That is harmless: the bundle
    guards against defining its custom elements twice.
    """
    domain_data: MutableMapping[str, Any] = hass.data.setdefault(c.DOMAIN, {})
    if domain_data.get(FLAG):
        return False
    add_extra_js_url(hass, f"{c.URL_BASE}/{c.PANEL_JS}?v={c.VERSION}")
    domain_data[FLAG] = True
    return True
