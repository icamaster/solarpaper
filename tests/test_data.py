"""End to end: real recorder short-term statistics -> endpoint payload."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.db_schema import StatisticsShortTerm
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.solarpaper.const import API_PATH, DOMAIN
from custom_components.solarpaper.data import async_get_payload

from .scenario import DAY_START, ENERGY, FOXESS_CONFIG, NOW, POWER, SOC, slot_starts

SECRET = FOXESS_CONFIG["api_secret"]


def _meta(entity_id: str, unit: str, unit_class: str | None, has_sum: bool) -> dict:
    return {
        "statistic_id": entity_id,
        "source": "recorder",
        "name": None,
        "unit_of_measurement": unit,
        "unit_class": unit_class,
        "has_sum": has_sum,
        "mean_type": StatisticMeanType.NONE if has_sum else StatisticMeanType.ARITHMETIC,
    }


def _hour(t) -> float:
    local = t.astimezone(DAY_START.tzinfo)
    return local.hour + local.minute / 60


async def _import_scenario(hass: HomeAssistant) -> None:
    """Store the scenario like foxess_modbus would produce it: kW and kWh."""
    recorder = get_instance(hass)
    slots = list(slot_starts())
    for entity, fn in POWER.items():
        stats = [
            {"start": t, "mean": fn(_hour(t)) / 1000, "min": 0.0, "max": 5.0}
            for t in slots
        ]
        recorder.async_import_statistics(
            _meta(entity, "kW", "power", False), stats, StatisticsShortTerm
        )
    for entity, fn in SOC.items():
        stats = [{"start": t, "mean": float(fn(_hour(t)))} for t in slots]
        recorder.async_import_statistics(
            _meta(entity, "%", None, False), stats, StatisticsShortTerm
        )
    for entity, sources in ENERGY.items():
        total = 0.0
        # Anchor row before midnight, so the first slot has a change too.
        stats = [{"start": slots[0] - timedelta(minutes=5), "sum": 0.0, "state": 0.0}]
        for t in slots:
            total += sum(POWER[s](_hour(t)) for s in sources) * 5 / 60 / 1000
            stats.append({"start": t, "sum": total, "state": total})
        recorder.async_import_statistics(
            _meta(entity, "kWh", "energy", True), stats, StatisticsShortTerm
        )
    await async_wait_recording_done(hass)


async def _setup(hass: HomeAssistant, freezer) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/London")
    freezer.move_to(NOW)
    entry = MockConfigEntry(domain=DOMAIN, data=FOXESS_CONFIG, title="solarpaper")
    entry.add_to_hass(hass)
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    await _import_scenario(hass)
    hass.states.async_set("sensor.battery_soc", "40", {"unit_of_measurement": "%"})
    return entry


async def test_endpoint_with_real_statistics(
    hass: HomeAssistant, hass_client_no_auth, freezer
) -> None:
    await _setup(hass, freezer)
    client = await hass_client_no_auth()
    resp = await client.get(API_PATH, headers={"Authorization": f"Bearer {SECRET}"})
    assert resp.status == 200
    p = await resp.json()

    assert p["timezone"] == "Europe/London"
    assert p["recent"] == {
        "avg_min": 30,
        "solar_w": 2000,
        "load_w": 500,
        "grid_w": -500,
        "battery_w": 1000,
        "battery_soc": 40,
    }
    t = p["today"]
    assert (t["solar_kwh"], t["load_kwh"]) == (4.0, 5.0)
    assert (t["grid_import_kwh"], t["grid_export_kwh"]) == (0.8, 1.0)
    assert (t["battery_charge_kwh"], t["battery_discharge_kwh"]) == (2.0, 3.2)
    assert t["self_sufficiency_pct"] == 84
    assert t["solar_to"] == {"home_kwh": 1.0, "battery_kwh": 2.0, "grid_kwh": 1.0}
    assert t["home_from"] == {"solar_kwh": 1.0, "battery_kwh": 3.2, "grid_kwh": 0.8}
    assert p["series"]["solar_w"][40] == 2000
    assert p["series"]["solar_w"][48] is None
    assert p["grid_hourly"]["import_kwh"][0] == 0.4


async def test_payload_is_cached(hass: HomeAssistant, freezer) -> None:
    entry = await _setup(hass, freezer)
    with patch(
        "custom_components.solarpaper.data.statistics_during_period",
        wraps=statistics_during_period,
    ) as query:
        first = await async_get_payload(hass, entry)
        second = await async_get_payload(hass, entry)
        assert query.call_count == 1
        assert second is first

        freezer.tick(timedelta(minutes=3))  # past the 2-minute cache
        await async_get_payload(hass, entry)
        assert query.call_count == 2
