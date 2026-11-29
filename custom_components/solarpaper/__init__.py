"""solarpaper: solar / battery / grid dashboard payload for e-paper screens."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .data import SolarpaperConfigEntry, SolarpaperData
from .view import SolarpaperView

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the HTTP view once; it looks up config entries per request."""
    hass.http.register_view(SolarpaperView())
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SolarpaperConfigEntry) -> bool:
    """Set up a solarpaper entry. Nothing polls: the view reads on demand."""
    entry.runtime_data = SolarpaperData()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SolarpaperConfigEntry) -> bool:
    """Unload an entry; the view then answers 503 for it."""
    return True
