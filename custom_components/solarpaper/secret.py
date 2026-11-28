"""Endpoint secret: generation and lookup."""

from __future__ import annotations

import hmac
import secrets

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_API_SECRET, DOMAIN

_SECRET_BYTES = 32  # 256 bits


def generate_secret() -> str:
    """Return a new random secret (URL-safe, 43 characters)."""
    return secrets.token_urlsafe(_SECRET_BYTES)


def find_entry(hass: HomeAssistant, presented: str) -> ConfigEntry | None:
    """Return the entry whose secret matches, comparing in constant time.

    Every entry is compared, even after a match, so timing does not reveal
    how many entries exist or which one matched.
    """
    presented_b = presented.encode()
    found: ConfigEntry | None = None
    for entry in hass.config_entries.async_entries(DOMAIN):
        stored = entry.data.get(CONF_API_SECRET)
        if stored and hmac.compare_digest(presented_b, stored.encode()):
            found = entry
    return found
