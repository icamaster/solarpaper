"""Shared fixtures."""

from __future__ import annotations

import pytest

from homeassistant.core import HomeAssistant

pytest_plugins = ["pytest_homeassistant_custom_component"]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Load custom_components/ and a mock recorder (a manifest dependency).

    recorder_mock must be set up before hass, hence autouse here.
    """
    return


def _set(
    hass: HomeAssistant,
    entity_id: str,
    state: str,
    unit: str | None,
    device_class: str,
    state_class: str | None = "measurement",
) -> None:
    attrs = {"device_class": device_class}
    if unit is not None:
        attrs["unit_of_measurement"] = unit
    if state_class is not None:
        attrs["state_class"] = state_class
    hass.states.async_set(entity_id, state, attrs)


@pytest.fixture
def foxess_sensors(hass: HomeAssistant) -> None:
    """The real FoxESS sensor set from CLAUDE.md (kW / kWh)."""
    for e in [
        "pv1_power",
        "pv2_power",
        "load_power",
        "grid_consumption",
        "feed_in",
        "battery_charge",
        "battery_discharge",
    ]:
        _set(hass, f"sensor.{e}", "0.1", "kW", "power")
    _set(hass, "sensor.grid_ct", "-0.3", "kW", "power")
    _set(hass, "sensor.invbatpower", "0.01", "kW", "power")
    for e in [
        "solar_energy_today",
        "load_energy_today",
        "grid_consumption_energy_today",
        "feed_in_energy_today",
        "battery_charge_today",
        "battery_discharge_today",
    ]:
        _set(hass, f"sensor.{e}", "1.0", "kWh", "energy", "total_increasing")
    _set(hass, "sensor.battery_soc", "64", "%", "battery")
    # Unusable ones, for validation tests
    _set(hass, "sensor.no_stats_power", "1", "kW", "power", state_class=None)
    _set(hass, "sensor.weird_unit_power", "1", "hp", "power")
