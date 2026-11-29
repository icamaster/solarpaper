"""A synthetic day with known answers, used by the aggregation tests.

Local time Europe/London, 'now' = 12:00:
  00:00-02:00  home 400 W from the grid
  02:00-10:00  home 400 W from the battery (discharging 400 W)
  10:00-12:00  solar 2000 W (pv1 1200 + pv2 800): home 500 W,
               battery charging 1000 W, export 500 W

Expected totals (kWh): solar 4.0, home 5.0, import 0.8, export 1.0,
charge 2.0, discharge 3.2; self-sufficiency 84 %.
solar_to: home 1.0, battery 2.0, grid 1.0.
home_from: solar 1.0, battery 3.2, grid 0.8.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/London")
DAY_START = datetime(2026, 11, 28, tzinfo=TZ)
NOW = DAY_START + timedelta(hours=12)

FOXESS_CONFIG = {
    "solar_power": ["sensor.pv1_power", "sensor.pv2_power"],
    "solar_energy": "sensor.solar_energy_today",
    "load_power": "sensor.load_power",
    "load_energy": "sensor.load_energy_today",
    "grid_mode": "split",
    "grid_import_power": "sensor.grid_consumption",
    "grid_export_power": "sensor.feed_in",
    "grid_import_energy": "sensor.grid_consumption_energy_today",
    "grid_export_energy": "sensor.feed_in_energy_today",
    "battery_mode": "split",
    "battery_charge_power": "sensor.battery_charge",
    "battery_discharge_power": "sensor.battery_discharge",
    "battery_charge_energy": "sensor.battery_charge_today",
    "battery_discharge_energy": "sensor.battery_discharge_today",
    "battery_soc": "sensor.battery_soc",
    "api_secret": "x" * 43,
}

# entity -> (kind, function of local hour -> W or %)
POWER = {
    "sensor.pv1_power": lambda h: 1200 if h >= 10 else 0,
    "sensor.pv2_power": lambda h: 800 if h >= 10 else 0,
    "sensor.load_power": lambda h: 500 if h >= 10 else 400,
    "sensor.grid_consumption": lambda h: 400 if h < 2 else 0,
    "sensor.feed_in": lambda h: 500 if h >= 10 else 0,
    "sensor.battery_charge": lambda h: 1000 if h >= 10 else 0,
    "sensor.battery_discharge": lambda h: 400 if 2 <= h < 10 else 0,
}
SOC = {"sensor.battery_soc": lambda h: 60 - 5 * min(max(h - 2, 0), 8) + 10 * max(h - 10, 0)}
# energy counter -> power entity whose integral it is
ENERGY = {
    "sensor.solar_energy_today": ["sensor.pv1_power", "sensor.pv2_power"],
    "sensor.load_energy_today": ["sensor.load_power"],
    "sensor.grid_consumption_energy_today": ["sensor.grid_consumption"],
    "sensor.feed_in_energy_today": ["sensor.feed_in"],
    "sensor.battery_charge_today": ["sensor.battery_charge"],
    "sensor.battery_discharge_today": ["sensor.battery_discharge"],
}

STEP = timedelta(minutes=5)


def slot_starts(start: datetime = DAY_START, end: datetime = NOW):
    """5-minute slot starts in [start, end), stepping in UTC (DST-safe)."""
    t = start.astimezone(ZoneInfo("UTC"))
    end_utc = end.astimezone(ZoneInfo("UTC"))
    while t < end_utc:
        yield t
        t += STEP


def _hour(t: datetime) -> float:
    local = t.astimezone(TZ)
    return local.hour + local.minute / 60


def rows(start: datetime = DAY_START, end: datetime = NOW) -> dict[str, list[dict]]:
    """Rows as statistics_during_period returns them (W, kWh, timestamps)."""
    out: dict[str, list[dict]] = {}
    for entity, fn in {**POWER, **SOC}.items():
        out[entity] = [
            {"start": t.timestamp(), "mean": float(fn(_hour(t)))}
            for t in slot_starts(start, end)
        ]
    for entity, sources in ENERGY.items():
        out[entity] = [
            {
                "start": t.timestamp(),
                "change": sum(POWER[s](_hour(t)) for s in sources) * 5 / 60 / 1000,
            }
            for t in slot_starts(start, end)
        ]
    return out
