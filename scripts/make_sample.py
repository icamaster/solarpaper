"""Generate trmnl/sample-data.json: a simulated winter day, run through the
integration's own build_payload, so previews always match the real format.

The day (Europe/London, 'now' = 19:30, 10 kWh battery):
  02:00-05:00  cheap-rate grid charging at 2.5 kW (so not all battery
               energy is solar; the energy split must show that)
  08:00-16:00  solar with passing clouds, ~2.6 kW peak
  surplus solar charges the battery, then is exported; the battery
  covers the home when solar is short, down to 10 %.

Needs Home Assistant installed (imports the integration package), e.g.
in the WSL test venv:
    ~/papersolar-venv/bin/python scripts/make_sample.py
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from custom_components.solarpaper.aggregate import build_payload  # noqa: E402

TZ = ZoneInfo("Europe/London")
DAY_START = datetime(2026, 11, 28, tzinfo=TZ)
NOW = DAY_START + timedelta(hours=19, minutes=30)
CAPACITY_KWH = 10.0
MAX_BATTERY_W = 2500.0
STEP_H = 5 / 60

CONFIG = {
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
}


def solar_w(h: float) -> float:
    if not 8 <= h <= 16:
        return 0.0
    clear = 2600 * math.sin(math.pi * (h - 8) / 8) ** 1.5
    clouds = 0.75 + 0.25 * math.cos(h * 5.3) * math.cos(h * 2.1)
    return max(clear * clouds, 0.0)


def load_w(h: float) -> float:
    base = 320
    morning = 1400 * math.exp(-((h - 7.6) ** 2) / 0.15)
    lunch = 900 * math.exp(-((h - 12.5) ** 2) / 0.1)
    evening = 1700 * math.exp(-((h - 18.3) ** 2) / 0.6)
    return base + morning + lunch + evening


def simulate() -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {}

    def add(entity: str, ts: float, **values: float) -> None:
        rows.setdefault(entity, []).append({"start": ts, **values})

    soc = 34.0
    t = DAY_START.astimezone(ZoneInfo("UTC"))
    end = NOW.astimezone(ZoneInfo("UTC"))
    while t < end:
        local = t.astimezone(TZ)
        h = local.hour + local.minute / 60
        solar, load = solar_w(h), load_w(h)
        room_w = (100 - soc) / 100 * CAPACITY_KWH * 1000 / STEP_H
        avail_w = (soc - 10) / 100 * CAPACITY_KWH * 1000 / STEP_H

        if 2 <= h < 5:  # cheap-rate charging from the grid
            battery = min(MAX_BATTERY_W, room_w)
        elif solar >= load:
            battery = min(solar - load, MAX_BATTERY_W, room_w)
        else:
            battery = -min(load - solar, MAX_BATTERY_W, avail_w)
        grid = load - solar + battery  # > 0 import
        soc += battery * STEP_H / 1000 / CAPACITY_KWH * 100

        ts = t.timestamp()
        add("sensor.pv1_power", ts, mean=solar * 0.6)
        add("sensor.pv2_power", ts, mean=solar * 0.4)
        add("sensor.load_power", ts, mean=load)
        add("sensor.grid_consumption", ts, mean=max(grid, 0))
        add("sensor.feed_in", ts, mean=max(-grid, 0))
        add("sensor.battery_charge", ts, mean=max(battery, 0))
        add("sensor.battery_discharge", ts, mean=max(-battery, 0))
        add("sensor.battery_soc", ts, mean=soc)
        kwh = lambda w: w * STEP_H / 1000  # noqa: E731
        add("sensor.solar_energy_today", ts, change=kwh(solar))
        add("sensor.load_energy_today", ts, change=kwh(load))
        add("sensor.grid_consumption_energy_today", ts, change=kwh(max(grid, 0)))
        add("sensor.feed_in_energy_today", ts, change=kwh(max(-grid, 0)))
        add("sensor.battery_charge_today", ts, change=kwh(max(battery, 0)))
        add("sensor.battery_discharge_today", ts, change=kwh(max(-battery, 0)))
        t += timedelta(minutes=5)
    return rows, soc


def main() -> None:
    rows, soc = simulate()
    payload = build_payload(CONFIG, rows, now=NOW, day_start=DAY_START, soc_now=soc)
    out = ROOT / "trmnl" / "sample-data.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    print(json.dumps({k: payload[k] for k in ("recent", "today")}, indent=1))


if __name__ == "__main__":
    main()
