"""Turn recorder 5-minute statistics into the v1 payload.

Pure functions, no Home Assistant calls, so they are easy to test.

Input rows are what `statistics_during_period(..., "5minute", units=W/kWh,
types={"mean", "change"})` returns: per statistic id, a list of rows with
`start` (UTC timestamp, seconds) and `mean` (power sensors) or `change`
(energy sensors, already converted to W / kWh).

Sign conventions (payload and internal):
  grid    > 0 = import,   < 0 = export
  battery > 0 = charging, < 0 = discharging
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_INVERT,
    CONF_BATTERY_MODE,
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_GRID_EXPORT_ENERGY,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_ENERGY,
    CONF_GRID_IMPORT_POWER,
    CONF_GRID_INVERT,
    CONF_GRID_MODE,
    CONF_GRID_POWER,
    CONF_LOAD_ENERGY,
    CONF_LOAD_POWER,
    CONF_SOLAR_ENERGY,
    CONF_SOLAR_POWER,
    MODE_NONE,
    MODE_SIGNED,
    PAYLOAD_VERSION,
)

STAT_MINUTES = 5
SERIES_MINUTES = 15
SERIES_SLOTS = 24 * 60 // SERIES_MINUTES  # 96
RECENT_MINUTES = 30

Rows = Mapping[str, list[Mapping[str, Any]]]
Series = dict[float, float]  # slot start timestamp -> value


# --- which statistics a config needs ----------------------------------------


def statistic_ids(config: Mapping[str, Any]) -> set[str]:
    """All statistic ids (= entity ids) the payload needs."""
    ids: set[str] = set(config.get(CONF_SOLAR_POWER) or [])
    for key in (
        CONF_SOLAR_ENERGY,
        CONF_LOAD_POWER,
        CONF_LOAD_ENERGY,
        CONF_GRID_IMPORT_POWER,
        CONF_GRID_EXPORT_POWER,
        CONF_GRID_POWER,
        CONF_GRID_IMPORT_ENERGY,
        CONF_GRID_EXPORT_ENERGY,
        CONF_BATTERY_CHARGE_POWER,
        CONF_BATTERY_DISCHARGE_POWER,
        CONF_BATTERY_POWER,
        CONF_BATTERY_CHARGE_ENERGY,
        CONF_BATTERY_DISCHARGE_ENERGY,
        CONF_BATTERY_SOC,
    ):
        if config.get(key):
            ids.add(config[key])
    return ids


# --- small helpers ----------------------------------------------------------


def _column(rows: Rows, entity_id: str | None, field: str) -> Series:
    if not entity_id:
        return {}
    return {
        row["start"]: row[field]
        for row in rows.get(entity_id, [])
        if row.get(field) is not None
    }


def _combine(parts: Iterable[tuple[float, Series]]) -> Series:
    """Weighted sum per slot; a slot exists if at least one part has it.

    Missing parts count as 0 in a slot where another part has data (e.g.
    one PV string offline, or export = 0 when only import was recorded).
    """
    out: dict[float, float] = defaultdict(float)
    for weight, series in parts:
        for ts, value in series.items():
            out[ts] += weight * value
    return dict(out)


def _total(series: Series) -> float | None:
    return sum(series.values()) if series else None


def _round(value: float | None, digits: int = 1) -> float | None:
    if value is None:
        return None
    rounded = round(value, digits)
    return 0.0 if rounded == 0 else rounded  # no "-0.0"


def _round_int(value: float | None) -> int | None:
    return None if value is None else int(round(value))


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


# --- the per-slot model -----------------------------------------------------


@dataclass
class Flows:
    """Per 5-minute slot: power (W) and energy (kWh) for every flow."""

    solar_w: Series
    load_w: Series
    grid_w: Series
    battery_w: Series | None  # None = no battery configured
    soc: Series
    solar_kwh: Series
    load_kwh: Series
    import_kwh: Series
    export_kwh: Series
    charge_kwh: Series
    discharge_kwh: Series


def build_flows(config: Mapping[str, Any], rows: Rows) -> Flows:
    """Apply the config (modes, signs, sums, derived load) to raw rows."""

    def mean(key: str) -> Series:
        return _column(rows, config.get(key), "mean")

    def change(key: str) -> Series:
        return _column(rows, config.get(key), "change")

    solar_w = _combine(
        (1, _column(rows, e, "mean")) for e in config.get(CONF_SOLAR_POWER) or []
    )

    if config.get(CONF_GRID_MODE) == MODE_SIGNED:
        grid_w = _combine([(-1 if config.get(CONF_GRID_INVERT) else 1, mean(CONF_GRID_POWER))])
    else:
        grid_w = _combine(
            [(1, mean(CONF_GRID_IMPORT_POWER)), (-1, mean(CONF_GRID_EXPORT_POWER))]
        )

    battery_mode = config.get(CONF_BATTERY_MODE)
    if battery_mode == MODE_NONE:
        battery_w: Series | None = None
    elif battery_mode == MODE_SIGNED:
        battery_w = _combine(
            [(-1 if config.get(CONF_BATTERY_INVERT) else 1, mean(CONF_BATTERY_POWER))]
        )
    else:
        battery_w = _combine(
            [
                (1, mean(CONF_BATTERY_CHARGE_POWER)),
                (-1, mean(CONF_BATTERY_DISCHARGE_POWER)),
            ]
        )

    solar_kwh = change(CONF_SOLAR_ENERGY)
    import_kwh = change(CONF_GRID_IMPORT_ENERGY)
    export_kwh = change(CONF_GRID_EXPORT_ENERGY)
    charge_kwh = change(CONF_BATTERY_CHARGE_ENERGY)
    discharge_kwh = change(CONF_BATTERY_DISCHARGE_ENERGY)

    # Home = solar + grid - battery (charging takes power away from the home).
    load_w = mean(CONF_LOAD_POWER) if config.get(CONF_LOAD_POWER) else _combine(
        [(1, solar_w), (1, grid_w), (-1, battery_w or {})]
    )
    load_kwh = change(CONF_LOAD_ENERGY) if config.get(CONF_LOAD_ENERGY) else _combine(
        [
            (1, solar_kwh),
            (1, import_kwh),
            (-1, export_kwh),
            (1, discharge_kwh),
            (-1, charge_kwh),
        ]
    )

    return Flows(
        solar_w=solar_w,
        load_w=load_w,
        grid_w=grid_w,
        battery_w=battery_w,
        soc=mean(CONF_BATTERY_SOC) if battery_mode != MODE_NONE else {},
        solar_kwh=solar_kwh,
        load_kwh=load_kwh,
        import_kwh=import_kwh,
        export_kwh=export_kwh,
        charge_kwh=charge_kwh,
        discharge_kwh=discharge_kwh,
    )


# --- payload sections -------------------------------------------------------


def _recent(flows: Flows, soc_now: float | None) -> dict[str, Any]:
    """Averages over the last 30 minutes of available 5-minute statistics."""
    starts = [
        ts
        for series in (flows.solar_w, flows.load_w, flows.grid_w, flows.battery_w or {})
        for ts in series
    ]
    if not starts:
        window: set[float] = set()
    else:
        latest = max(starts)
        first = latest - (RECENT_MINUTES - STAT_MINUTES) * 60
        window = {ts for ts in starts if ts >= first}

    def avg(series: Series | None) -> int | None:
        if series is None:
            return None
        return _round_int(_mean([v for ts, v in series.items() if ts in window]))

    soc = soc_now
    if soc is None and flows.soc:
        soc = flows.soc[max(flows.soc)]
    return {
        "avg_min": RECENT_MINUTES,
        "solar_w": avg(flows.solar_w),
        "load_w": avg(flows.load_w),
        "grid_w": avg(flows.grid_w),
        "battery_w": avg(flows.battery_w),
        "battery_soc": _round_int(soc) if flows.battery_w is not None else None,
    }


def _balance(flows: Flows) -> tuple[dict[str, float], dict[str, float]]:
    """Split solar and home energy by source/destination, slot by slot.

    Daily totals can't tell whether the battery was charged from solar or
    from the grid, so this works per 5-minute slot from the power means:
      solar goes first to the home, then the battery, the rest is exported;
      the home takes solar first, then battery, the rest comes from the grid.
    """
    hours = STAT_MINUTES / 60
    solar_to = {"home": 0.0, "battery": 0.0, "grid": 0.0}
    home_from = {"solar": 0.0, "battery": 0.0, "grid": 0.0}
    battery = flows.battery_w or {}
    for ts in set(flows.solar_w) | set(flows.load_w):
        s = max(flows.solar_w.get(ts, 0.0), 0.0) * hours / 1000
        l = max(flows.load_w.get(ts, 0.0), 0.0) * hours / 1000  # noqa: E741
        b = battery.get(ts, 0.0) * hours / 1000
        charge, discharge = max(b, 0.0), max(-b, 0.0)

        s_home = min(s, l)
        s_batt = min(s - s_home, charge)
        solar_to["home"] += s_home
        solar_to["battery"] += s_batt
        solar_to["grid"] += s - s_home - s_batt

        b_home = min(discharge, l - s_home)
        home_from["solar"] += s_home
        home_from["battery"] += b_home
        home_from["grid"] += l - s_home - b_home
    return solar_to, home_from


def _scaled(parts: dict[str, float], total: float | None) -> dict[str, float]:
    """Scale shares so they add up to the measured energy total.

    The split comes from power means; the tiles show energy counters.
    Scaling keeps both consistent on screen.
    """
    raw = sum(parts.values())
    if total is not None and raw > 0:
        parts = {k: v * total / raw for k, v in parts.items()}
    return {f"{k}_kwh": _round(v) for k, v in parts.items()}


def _today(flows: Flows) -> dict[str, Any]:
    solar = _total(flows.solar_kwh)
    load = _total(flows.load_kwh)
    grid_import = _total(flows.import_kwh)
    has_battery = flows.battery_w is not None

    self_sufficiency = None
    # Same as Home Assistant's Energy dashboard gauge:
    # (1 - min(1, grid import / home usage)) * 100, only when usage > 0.
    # Like HA, grid energy that charges the battery counts as "from grid".
    if load is not None and load > 0 and grid_import is not None:
        self_sufficiency = _round_int(
            min(max(100 * (1 - grid_import / load), 0), 100)
        )

    solar_to, home_from = _balance(flows)
    return {
        "solar_kwh": _round(solar),
        "load_kwh": _round(load),
        "grid_import_kwh": _round(grid_import),
        "grid_export_kwh": _round(_total(flows.export_kwh)),
        "battery_charge_kwh": _round(_total(flows.charge_kwh)) if has_battery else None,
        "battery_discharge_kwh": (
            _round(_total(flows.discharge_kwh)) if has_battery else None
        ),
        "self_sufficiency_pct": self_sufficiency,
        "solar_to": _scaled(solar_to, solar),
        "home_from": _scaled(home_from, load),
    }


def _bucket(series: Series, tz, minutes: int, slots: int) -> list[list[float]]:
    """Group 5-minute values into local wall-clock buckets of `minutes`.

    Keyed by local time, so on DST days the repeated hour is merged and the
    skipped hour stays empty.
    """
    buckets: list[list[float]] = [[] for _ in range(slots)]
    for ts, value in series.items():
        local = datetime.fromtimestamp(ts, tz)
        index = (local.hour * 60 + local.minute) // minutes
        buckets[index].append(value)
    return buckets


def _series(flows: Flows, tz) -> dict[str, Any]:
    def avg(series: Series) -> list[int | None]:
        return [
            _round_int(_mean(b))
            for b in _bucket(series, tz, SERIES_MINUTES, SERIES_SLOTS)
        ]

    return {
        "interval_min": SERIES_MINUTES,
        "start": "00:00",
        "solar_w": avg(flows.solar_w),
        "load_w": avg(flows.load_w),
        "battery_soc": avg(flows.soc),
    }


def _grid_hourly(flows: Flows, tz) -> dict[str, Any]:
    def total(series: Series) -> list[float | None]:
        return [
            _round(sum(b), 2) if b else None for b in _bucket(series, tz, 60, 24)
        ]

    return {
        "import_kwh": total(flows.import_kwh),
        "export_kwh": total(flows.export_kwh),
    }


# --- entry point --------------------------------------------------------------


def build_payload(
    config: Mapping[str, Any],
    rows: Rows,
    *,
    now: datetime,
    day_start: datetime,
    soc_now: float | None,
) -> dict[str, Any]:
    """Build the v1 payload for the local day that starts at `day_start`.

    `rows` should cover day_start..now; anything outside is ignored.
    """
    tz = day_start.tzinfo
    lo = day_start.timestamp()
    hi = (day_start + timedelta(days=1)).timestamp()
    in_day = {
        sid: [r for r in rs if lo <= r["start"] < hi] for sid, rs in rows.items()
    }
    flows = build_flows(config, in_day)
    return {
        "version": PAYLOAD_VERSION,
        "generated_at": now.isoformat(timespec="seconds"),
        "timezone": str(tz),
        "recent": _recent(flows, soc_now),
        "today": _today(flows),
        "series": _series(flows, tz),
        "grid_hourly": _grid_hourly(flows, tz),
    }
