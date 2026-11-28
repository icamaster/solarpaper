"""Static sample payload, served until real aggregation exists (build step 3).

A plausible winter day up to 22:30, matching the v1 contract in CLAUDE.md.
Deterministic, so previews and tests don't change between runs.
"""

from __future__ import annotations

import math
from typing import Any

from .const import PAYLOAD_VERSION

INTERVAL_MIN = 15
SLOTS = 24 * 60 // INTERVAL_MIN  # 96
NOW_SLOT = (22 * 60 + 30) // INTERVAL_MIN  # 22:30 -> 90 filled slots


def _solar_w(slot: int) -> float:
    """Sine bell from 08:00 to 16:00, ~1.9 kW peak (~9.8 kWh)."""
    hours = slot * INTERVAL_MIN / 60
    if not 8 <= hours <= 16:
        return 0
    return round(1920 * math.sin(math.pi * (hours - 8) / 8))


def _load_w(slot: int) -> float:
    hours = slot * INTERVAL_MIN / 60
    base = 380
    morning = 900 * math.exp(-((hours - 7.5) ** 2) / 0.5)
    evening = 1500 * math.exp(-((hours - 18.5) ** 2) / 2)
    return round(base + morning + evening)


def _soc(slot: int) -> int:
    """Overnight drain, solar charge midday, evening discharge."""
    hours = slot * INTERVAL_MIN / 60
    if hours < 7:
        return round(42 - hours * 3)  # 42 -> 21
    if hours < 9:
        return 21
    if hours < 14:
        return round(21 + (hours - 9) * 14)  # -> 91
    if hours < 16.5:
        return 90
    return round(max(10, 90 - (hours - 16.5) * 14))  # evening discharge


def _series(fn) -> list[float | None]:
    return [fn(i) if i < NOW_SLOT else None for i in range(SLOTS)]


def build_sample() -> dict[str, Any]:
    """Return the sample payload (without generated_at, the view stamps it)."""
    import_kwh = [0.3, 0.3, 0.3, 0.2, 0.2, 0.2, 0.3, 0.6, 0.4, 0.1, 0, 0, 0, 0,
                  0, 0, 0.1, 0.4, 0.6, 0.5, 0.4, 0.3, 0.4]
    export_kwh = [0] * 11 + [0.1, 0.2, 0.1] + [0] * 9
    pad = [None] * (24 - len(import_kwh))
    return {
        "version": PAYLOAD_VERSION,
        "timezone": "Europe/London",
        "recent": {
            "avg_min": 30,
            "solar_w": 0,
            "load_w": 512,
            "grid_w": 0,
            "battery_w": -500,
            "battery_soc": 64,
        },
        "today": {
            "solar_kwh": 9.8,
            "load_kwh": 14.2,
            "grid_import_kwh": 6.1,
            "grid_export_kwh": 0.4,
            "battery_charge_kwh": 6.8,
            "battery_discharge_kwh": 5.9,
            "self_sufficiency_pct": 57,
            "solar_to": {"home_kwh": 4.6, "battery_kwh": 4.8, "grid_kwh": 0.4},
            "home_from": {"solar_kwh": 4.6, "battery_kwh": 5.9, "grid_kwh": 3.7},
        },
        "series": {
            "interval_min": INTERVAL_MIN,
            "start": "00:00",
            "solar_w": _series(_solar_w),
            "load_w": _series(_load_w),
            "battery_soc": _series(_soc),
        },
        "grid_hourly": {
            "import_kwh": import_kwh + pad,
            "export_kwh": export_kwh + pad,
        },
    }
