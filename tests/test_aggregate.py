"""Aggregation tests (pure functions, no Home Assistant needed)."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from custom_components.solarpaper.aggregate import build_payload, statistic_ids

from .scenario import DAY_START, FOXESS_CONFIG, NOW, TZ, rows


def _payload(config=FOXESS_CONFIG, data=None, soc_now=40.0, **kw):
    return build_payload(
        config,
        rows() if data is None else data,
        now=kw.get("now", NOW),
        day_start=kw.get("day_start", DAY_START),
        soc_now=soc_now,
    )


def test_statistic_ids() -> None:
    ids = statistic_ids(FOXESS_CONFIG)
    assert "sensor.pv1_power" in ids and "sensor.pv2_power" in ids
    assert "sensor.battery_soc" in ids
    assert len(ids) == 14  # 2 solar + 12 single sensors; api_secret excluded


def test_header() -> None:
    p = _payload()
    assert p["version"] == 1
    assert p["timezone"] == "Europe/London"
    assert p["generated_at"] == NOW.isoformat(timespec="seconds")


def test_today_totals() -> None:
    t = _payload()["today"]
    assert t["solar_kwh"] == 4.0
    assert t["load_kwh"] == 5.0
    assert t["grid_import_kwh"] == 0.8
    assert t["grid_export_kwh"] == 1.0
    assert t["battery_charge_kwh"] == 2.0
    assert t["battery_discharge_kwh"] == 3.2
    assert t["self_sufficiency_pct"] == 84


def test_energy_split() -> None:
    t = _payload()["today"]
    assert t["solar_to"] == {"home_kwh": 1.0, "battery_kwh": 2.0, "grid_kwh": 1.0}
    assert t["home_from"] == {"solar_kwh": 1.0, "battery_kwh": 3.2, "grid_kwh": 0.8}


def test_battery_charged_from_grid_is_not_solar() -> None:
    """Night charging from the grid must not count as solar to battery."""
    data = rows()
    for r in data["sensor.battery_charge"]:
        if r["start"] < (DAY_START + timedelta(hours=2)).timestamp():
            r["mean"] = 3000.0  # 00:00-02:00 charge 3 kW from the grid
    for r in data["sensor.grid_consumption"]:
        if r["start"] < (DAY_START + timedelta(hours=2)).timestamp():
            r["mean"] = 3400.0
    t = _payload(data=data)["today"]
    assert t["solar_to"]["battery_kwh"] == 2.0
    assert t["home_from"]["grid_kwh"] == 0.8


def test_recent() -> None:
    r = _payload()["recent"]
    assert r == {
        "avg_min": 30,
        "solar_w": 2000,
        "load_w": 500,
        "grid_w": -500,  # exporting
        "battery_w": 1000,  # charging
        "battery_soc": 40,
    }


def test_recent_soc_falls_back_to_statistics() -> None:
    # Last 5-minute mean (11:55-12:00) when the live state is unavailable.
    assert _payload(soc_now=None)["recent"]["battery_soc"] == 39


def test_series() -> None:
    s = _payload()["series"]
    assert s["interval_min"] == 15 and s["start"] == "00:00"
    for key in ("solar_w", "load_w", "battery_soc"):
        assert len(s[key]) == 96
        assert s[key][48:] == [None] * 48  # 12:00 onwards is the future
    assert s["solar_w"][39] == 0 and s["solar_w"][40] == 2000
    assert s["load_w"][0] == 400 and s["load_w"][47] == 500
    assert s["battery_soc"][0] == 60


def test_grid_hourly() -> None:
    g = _payload()["grid_hourly"]
    assert len(g["import_kwh"]) == len(g["export_kwh"]) == 24
    assert g["import_kwh"][:3] == [0.4, 0.4, 0.0]
    assert g["export_kwh"][10:12] == [0.5, 0.5]
    assert g["import_kwh"][12:] == [None] * 12


def test_derived_load() -> None:
    """Without home sensors, home = solar + grid - battery."""
    config = {
        k: v for k, v in FOXESS_CONFIG.items() if k not in ("load_power", "load_energy")
    }
    p = _payload(config)
    assert p["today"]["load_kwh"] == 5.0
    assert p["recent"]["load_w"] == 500
    assert p["series"]["load_w"][0] == 400


def test_signed_sensors_with_invert() -> None:
    """FoxESS grid_ct / invbatpower use the opposite signs; invert fixes it."""
    data = rows()
    imp = {r["start"]: r["mean"] for r in data["sensor.grid_consumption"]}
    exp = {r["start"]: r["mean"] for r in data["sensor.feed_in"]}
    chg = {r["start"]: r["mean"] for r in data["sensor.battery_charge"]}
    dis = {r["start"]: r["mean"] for r in data["sensor.battery_discharge"]}
    data["sensor.grid_ct"] = [{"start": t, "mean": -(imp[t] - exp[t])} for t in imp]
    data["sensor.invbatpower"] = [{"start": t, "mean": dis[t] - chg[t]} for t in chg]
    config = {
        **FOXESS_CONFIG,
        "grid_mode": "signed",
        "grid_power": "sensor.grid_ct",
        "grid_invert": True,
        "battery_mode": "signed",
        "battery_power": "sensor.invbatpower",
        "battery_invert": True,
    }
    assert _payload(config, data) == _payload()


def test_no_battery() -> None:
    config = {**FOXESS_CONFIG, "battery_mode": "none"}
    p = _payload(config)
    assert p["recent"]["battery_w"] is None
    assert p["recent"]["battery_soc"] is None
    assert p["today"]["battery_charge_kwh"] is None
    assert p["series"]["battery_soc"] == [None] * 96
    assert p["today"]["solar_to"]["battery_kwh"] == 0.0


def test_no_data_yet() -> None:
    """Just after midnight, or a brand-new install."""
    p = _payload(data={}, soc_now=None)
    assert p["today"]["solar_kwh"] is None
    assert p["today"]["self_sufficiency_pct"] is None
    assert p["recent"]["load_w"] is None
    assert p["series"]["load_w"] == [None] * 96
    assert p["grid_hourly"]["import_kwh"] == [None] * 24


def test_gap_in_statistics() -> None:
    """HA down for an hour: those slots are null, totals skip them."""
    data = rows()
    lo = (DAY_START + timedelta(hours=1)).timestamp()
    hi = (DAY_START + timedelta(hours=2)).timestamp()
    data = {k: [r for r in v if not lo <= r["start"] < hi] for k, v in data.items()}
    p = _payload(data=data)
    assert p["series"]["load_w"][4:8] == [None] * 4
    assert p["grid_hourly"]["import_kwh"][1] is None
    assert p["today"]["grid_import_kwh"] == 0.4


def test_rows_outside_the_day_are_ignored() -> None:
    yesterday = rows(DAY_START - timedelta(days=1), DAY_START)
    data = {k: yesterday[k] + v for k, v in rows().items()}
    assert _payload(data=data) == _payload()


@pytest.mark.parametrize(
    ("day", "hours"),
    [((2026, 10, 25), 25), ((2026, 3, 29), 23)],  # UK clocks back / forward
)
def test_dst_days(day, hours) -> None:
    day_start = datetime(*day, tzinfo=TZ)
    end = day_start + timedelta(days=1)
    data = rows(day_start, end)
    assert len(data["sensor.load_power"]) == hours * 12
    p = _payload(data=data, day_start=day_start, now=end)
    g = p["grid_hourly"]["import_kwh"]
    assert len(g) == 24
    # Every bit of energy lands in some hour, nothing is lost or doubled.
    assert sum(v for v in g if v) == pytest.approx(p["today"]["grid_import_kwh"], abs=0.05)
    assert len(p["series"]["load_w"]) == 96


def test_self_sufficiency_needs_positive_usage() -> None:
    """Like HA's gauge: no value when home usage is zero or negative."""
    data = rows()
    for r in data["sensor.load_energy_today"]:
        r["change"] = 0.0
    assert _payload(data=data)["today"]["self_sufficiency_pct"] is None
