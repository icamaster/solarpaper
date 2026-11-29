"""Fetch recorder statistics for an entry and build its payload, with a cache."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .aggregate import build_payload, statistic_ids
from .const import CONF_BATTERY_SOC

# Statistics only change every 5 minutes; this mostly protects the recorder
# from a client polling in a loop.
CACHE_SECONDS = 120

# Convert everything to the payload's units while reading.
_UNITS = {"power": "W", "energy": "kWh"}


@dataclass
class SolarpaperData:
    """Per-entry runtime data (entry.runtime_data)."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    payload: dict[str, Any] | None = None
    expires: float = 0.0


type SolarpaperConfigEntry = ConfigEntry[SolarpaperData]


def _soc_now(hass: HomeAssistant, entity_id: str | None) -> float | None:
    if not entity_id or (state := hass.states.get(entity_id)) is None:
        return None
    try:
        return float(state.state)
    except ValueError:  # unknown / unavailable
        return None


async def async_get_payload(
    hass: HomeAssistant, entry: SolarpaperConfigEntry
) -> dict[str, Any]:
    """Return the payload, from cache when fresh."""
    data = entry.runtime_data
    async with data.lock:
        if data.payload is not None and time.monotonic() < data.expires:
            return data.payload

        now = dt_util.now()
        day_start = dt_util.start_of_local_day(now)
        ids = statistic_ids(entry.data)
        rows = {}
        if ids:  # an empty set would mean "all statistics" to the recorder
            rows = await get_instance(hass).async_add_executor_job(
                statistics_during_period,
                hass,
                day_start,
                None,
                ids,
                "5minute",
                _UNITS,
                {"mean", "change"},
            )
        data.payload = build_payload(
            entry.data,
            rows,
            now=now,
            day_start=day_start,
            soc_now=_soc_now(hass, entry.data.get(CONF_BATTERY_SOC)),
        )
        data.expires = time.monotonic() + CACHE_SECONDS
        return data.payload
